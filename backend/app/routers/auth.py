"""Auth, profile and consent endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.models import ConsentRecord, Profile, RefreshSession, User
from app.schemas import (
    AuthResponse,
    ConsentUpdateRequest,
    DemoLoginRequest,
    GoogleLoginRequest,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserOut,
)
from app.security import (
    create_access_token,
    get_current_user,
    hash_password,
    issue_refresh_session,
    sha256_str,
    verify_password,
)
from app.seed import PERSONAS

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _user_out(db: Session, user: User) -> UserOut:
    profile = db.get(Profile, user.id)
    records = db.scalars(
        select(ConsentRecord)
        .where(ConsentRecord.user_id == user.id)
        .order_by(ConsentRecord.created_at.asc())
    ).all()
    consents: dict[str, bool] = {}
    for rec in records:
        consents[rec.consent_type] = rec.granted
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_seed_persona=user.is_seed_persona,
        date_of_birth=profile.date_of_birth if profile else None,
        sex=profile.sex if profile else None,
        timezone=profile.timezone if profile else "Asia/Kolkata",
        consents=consents,
    )


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    s = get_settings()
    response.set_cookie(
        "yc_access_token",
        access_token,
        httponly=True,
        samesite="lax",
        secure=s.cookie_secure,
        max_age=s.access_token_ttl_minutes * 60,
    )
    response.set_cookie(
        "yc_refresh_token",
        refresh_token,
        httponly=True,
        samesite="lax",
        secure=s.cookie_secure,
        max_age=s.refresh_token_ttl_days * 86400,
    )


@router.get("/config")
def auth_config() -> dict:
    s = get_settings()
    return {
        "google_enabled": bool(s.google_client_id),
        "google_client_id": s.google_client_id or None,
        "llm_available": s.llm_available,
        "consent_version": s.consent_version,
        "demo_personas": [
            {"key": p["key"], "name": p["display_name"], "email": p["email"]} for p in PERSONAS
        ],
    }


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    if not body.consent_health_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit health data processing consent is required to create an account.",
        )
    email = body.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    s = get_settings()
    user = User(
        email=email,
        password_hash=hash_password(body.password),
        display_name=body.display_name.strip() or email.split("@")[0],
    )
    db.add(user)
    db.flush()
    db.add(
        Profile(
            user_id=user.id,
            date_of_birth=body.date_of_birth,
            sex=body.sex,
            timezone=body.timezone,
        )
    )
    ua = request.headers.get("user-agent")
    ip = request.client.host if request.client else None
    db.add(
        ConsentRecord(
            user_id=user.id,
            consent_type="health_data_processing",
            version=s.consent_version,
            granted=True,
            ip_address=ip,
            user_agent=ua,
        )
    )
    if body.consent_llm_fallback:
        db.add(
            ConsentRecord(
                user_id=user.id,
                consent_type="llm_pdf_fallback",
                version=s.consent_version,
                granted=True,
                ip_address=ip,
                user_agent=ua,
            )
        )
    refresh, _ = issue_refresh_session(db, user, ua)
    db.commit()
    access = create_access_token(user)
    _set_auth_cookies(response, access, refresh)
    return AuthResponse(access_token=access, user=_user_out(db, user))


@router.post("/login", response_model=AuthResponse)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    user = db.scalar(select(User).where(User.email == body.email.lower().strip()))
    if not user or not user.password_hash or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    refresh, _ = issue_refresh_session(db, user, request.headers.get("user-agent"))
    db.commit()
    access = create_access_token(user)
    _set_auth_cookies(response, access, refresh)
    return AuthResponse(access_token=access, user=_user_out(db, user))


@router.post("/demo", response_model=AuthResponse)
def demo_login(body: DemoLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    persona = next((p for p in PERSONAS if p["key"] == body.persona), None)
    if not persona:
        raise HTTPException(status_code=404, detail="Unknown demo persona")
    user = db.scalar(select(User).where(User.email == persona["email"]))
    if not user:
        raise HTTPException(status_code=404, detail="Demo persona not seeded")
    refresh, _ = issue_refresh_session(db, user, request.headers.get("user-agent"))
    db.commit()
    access = create_access_token(user)
    _set_auth_cookies(response, access, refresh)
    return AuthResponse(access_token=access, user=_user_out(db, user))


@router.post("/google", response_model=AuthResponse)
def google_login(body: GoogleLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    s = get_settings()
    if not s.google_client_id:
        raise HTTPException(status_code=501, detail="Google Sign-In is not configured (set YC_GOOGLE_CLIENT_ID).")
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    try:
        info = google_id_token.verify_oauth2_token(body.id_token, google_requests.Request(), s.google_client_id)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid Google ID token") from exc

    sub = info["sub"]
    email = info["email"].lower()
    user = db.scalar(select(User).where((User.google_sub == sub) | (User.email == email)))
    if not user:
        if not body.consent_health_data:
            raise HTTPException(status_code=400, detail="Health data processing consent is required.")
        user = User(email=email, google_sub=sub, display_name=info.get("name") or email.split("@")[0])
        db.add(user)
        db.flush()
        db.add(Profile(user_id=user.id, timezone="Asia/Kolkata"))
        db.add(
            ConsentRecord(
                user_id=user.id,
                consent_type="health_data_processing",
                version=s.consent_version,
                granted=True,
                ip_address=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
            )
        )
    elif not user.google_sub:
        user.google_sub = sub

    refresh, _ = issue_refresh_session(db, user, request.headers.get("user-agent"))
    db.commit()
    access = create_access_token(user)
    _set_auth_cookies(response, access, refresh)
    return AuthResponse(access_token=access, user=_user_out(db, user))


@router.post("/refresh", response_model=AuthResponse)
def refresh_session(request: Request, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    raw = request.cookies.get("yc_refresh_token")
    if not raw:
        raise HTTPException(status_code=401, detail="Missing refresh token")
    sess = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == sha256_str(raw)))
    if not sess or sess.revoked_at is not None or sess.expires_at < utcnow():
        raise HTTPException(status_code=401, detail="Invalid or expired refresh session")
    user = db.get(User, sess.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    new_raw, new_sess = issue_refresh_session(db, user, request.headers.get("user-agent"))
    sess.revoked_at = utcnow()
    sess.replaced_by = new_sess.id
    db.commit()
    access = create_access_token(user)
    _set_auth_cookies(response, access, new_raw)
    return AuthResponse(access_token=access, user=_user_out(db, user))


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    raw = request.cookies.get("yc_refresh_token")
    if raw:
        sess = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == sha256_str(raw)))
        if sess and sess.revoked_at is None:
            sess.revoked_at = utcnow()
            db.commit()
    response.delete_cookie("yc_access_token")
    response.delete_cookie("yc_refresh_token")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserOut:
    return _user_out(db, user)


@router.patch("/profile", response_model=UserOut)
def update_profile(
    body: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    profile = db.get(Profile, user.id)
    if not profile:
        profile = Profile(user_id=user.id)
        db.add(profile)
    if body.display_name is not None:
        user.display_name = body.display_name.strip()
    if body.date_of_birth is not None:
        profile.date_of_birth = body.date_of_birth
    if body.sex is not None:
        profile.sex = body.sex
    if body.timezone is not None:
        profile.timezone = body.timezone
    db.commit()
    return _user_out(db, user)


@router.post("/consents", response_model=UserOut)
def update_consent(
    body: ConsentUpdateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    db.add(
        ConsentRecord(
            user_id=user.id,
            consent_type=body.consent_type,
            version=get_settings().consent_version,
            granted=body.granted,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
    )
    db.commit()
    return _user_out(db, user)
