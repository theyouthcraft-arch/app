"""Authentication, authorization and encrypted blob storage."""

from __future__ import annotations

import hashlib
import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.models import RefreshSession, User

_hasher = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)
JWT_ALG = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_str(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def create_access_token(user: User) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "typ": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=s.access_token_ttl_minutes)).timestamp()),
    }
    return jwt.encode(payload, s.jwt_key, algorithm=JWT_ALG)


def decode_access_token(token: str) -> dict:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_key, algorithms=[JWT_ALG])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc
    if payload.get("typ") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
    return payload


def issue_refresh_session(db: Session, user: User, user_agent: str | None = None) -> tuple[str, RefreshSession]:
    s = get_settings()
    raw = secrets.token_urlsafe(48)
    sess = RefreshSession(
        user_id=user.id,
        token_hash=sha256_str(raw),
        user_agent=(user_agent or "")[:512] or None,
        expires_at=utcnow() + timedelta(days=s.refresh_token_ttl_days),
    )
    db.add(sess)
    db.flush()
    return raw, sess


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    token: str | None = creds.credentials if creds else request.cookies.get("yc_access_token")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    payload = decode_access_token(token)
    user = db.get(User, payload["sub"])
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


# --- AES-256-GCM Encrypted local blob storage (S3 + KMS stand-in for local host) ---


def _blob_path(storage_key: str) -> Path:
    base = get_settings().blob_dir.resolve()
    target = (base / storage_key).resolve()
    if base not in target.parents:
        raise ValueError("Invalid storage key")
    return target


def write_encrypted_blob(storage_key: str, data: bytes) -> None:
    s = get_settings()
    aesgcm = AESGCM(s.storage_key_bytes)
    nonce = os.urandom(12)
    ciphertext = aesgcm.encrypt(nonce, data, storage_key.encode())
    path = _blob_path(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(nonce + ciphertext)
    os.chmod(path, 0o600)


def read_encrypted_blob(storage_key: str) -> bytes:
    s = get_settings()
    aesgcm = AESGCM(s.storage_key_bytes)
    blob = _blob_path(storage_key).read_bytes()
    nonce, ciphertext = blob[:12], blob[12:]
    return aesgcm.decrypt(nonce, ciphertext, storage_key.encode())


def delete_encrypted_blob(storage_key: str) -> None:
    path = _blob_path(storage_key)
    if path.exists():
        path.unlink()
