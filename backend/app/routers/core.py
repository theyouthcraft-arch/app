"""Canonical observations, corrections, catalog, score and M2 wearable connection stubs."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.catalog import get_catalog, parse_decimal
from app.db import get_db
from app.models import Observation, Profile, User
from app.schemas import (
    ObservationCorrectionRequest,
    ObservationCreateRequest,
    ObservationOut,
    ScoreResponse,
)
from app.scoring.engine import compute_score_for_user, current_observations, normalize_value
from app.security import get_current_user

router = APIRouter(prefix="/api/v1", tags=["core"])


def _parse_iso(raw: str | None) -> datetime:
    if not raw:
        return datetime.now(UTC)
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


@router.get("/catalog")
def get_public_catalog(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    catalog = get_catalog()
    profile = db.get(Profile, user.id)
    sex = profile.sex if profile else None
    return {
        "version": catalog.version,
        "domains": catalog.domains,
        "biomarkers": [b.to_public(sex) for b in catalog.biomarkers.values()],
    }


@router.get("/observations", response_model=list[ObservationOut])
def list_observations(
    metric_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Observation]:
    rows = current_observations(db, user.id)
    if metric_id:
        rows = [r for r in rows if r.metric_id == metric_id]
    return rows


@router.post("/observations", response_model=ObservationOut, status_code=status.HTTP_201_CREATED)
def create_observation(
    body: ObservationCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Observation:
    catalog = get_catalog()
    bm = catalog.get(body.metric_id)
    if not bm:
        raise HTTPException(status_code=400, detail=f"Unknown metric_id '{body.metric_id}'")
    if parse_decimal(body.value) is None:
        raise HTTPException(status_code=400, detail="Value must be a valid number")
    norm_v, norm_u, err = normalize_value(body.metric_id, body.unit_source, body.value)
    if err:
        raise HTTPException(
            status_code=400,
            detail=f"Unit '{body.unit_source}' not convertible for {bm.name} (allowed: {', '.join(bm.conversions.keys())})",
        )
    dt = _parse_iso(body.effective_start_datetime)
    obs = Observation(
        user_id=user.id,
        metric_id=body.metric_id,
        source_type="manual",
        source_name=body.source_name,
        value=body.value.strip(),
        unit_source=body.unit_source.strip(),
        value_normalized=norm_v,
        unit_normalized=norm_u,
        effective_start_datetime=dt.isoformat(),
        effective_epoch=int(dt.timestamp()),
        timezone=body.timezone,
        status="final",
        quality_flags=[],
        review_status=body.review_status,
        raw_payload_reference="manual_entry",
    )
    db.add(obs)
    db.commit()
    db.refresh(obs)
    return obs


@router.post("/observations/{obs_id}/correction", response_model=ObservationOut, status_code=status.HTTP_201_CREATED)
def correct_observation(
    obs_id: str,
    body: ObservationCorrectionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Observation:
    prev = db.get(Observation, obs_id)
    if not prev or prev.user_id != user.id:
        raise HTTPException(status_code=404, detail="Observation not found")

    value_str = body.value.strip() if body.value is not None else prev.value
    unit_str = body.unit_source.strip() if body.unit_source is not None else prev.unit_source
    dt = _parse_iso(body.effective_start_datetime) if body.effective_start_datetime else _parse_iso(prev.effective_start_datetime)

    if prev.source_type == "wearable":
        norm_v, norm_u = value_str, unit_str
    else:
        norm_v, norm_u, err = normalize_value(prev.metric_id, unit_str, value_str)
        if err:
            raise HTTPException(status_code=400, detail=f"Invalid value or unit ({err})")

    # Immutable revision: append a new row superseding the previous observation.
    rev = Observation(
        user_id=user.id,
        metric_id=prev.metric_id,
        source_type=prev.source_type,
        source_name=prev.source_name,
        value=value_str,
        unit_source=unit_str,
        value_normalized=norm_v,
        unit_normalized=norm_u,
        effective_start_datetime=dt.isoformat(),
        effective_epoch=int(dt.timestamp()),
        timezone=prev.timezone,
        status=body.status or prev.status,
        quality_flags=list(prev.quality_flags),
        review_status=body.review_status or prev.review_status,
        raw_payload_reference=prev.raw_payload_reference,
        report_id=prev.report_id,
        extracted_row_id=prev.extracted_row_id,
        revision=prev.revision + 1,
        supersedes_id=prev.id,
        correction_reason=body.reason,
    )
    db.add(rev)
    db.commit()
    db.refresh(rev)
    return rev


@router.get("/score/current", response_model=ScoreResponse)
def get_current_score(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return compute_score_for_user(db, user.id)


# --- Milestone 2 contract stubs (RFC section 5.2) ---


@router.post("/connections/{provider}/authorize")
def authorize_wearable(provider: str, user: User = Depends(get_current_user)) -> dict:
    raise HTTPException(
        status_code=501,
        detail=f"Cloud wearable sync for '{provider}' is scheduled for Milestone 2.",
    )


@router.post("/connections/{connection_id}/sync")
def sync_wearable(connection_id: str, user: User = Depends(get_current_user)) -> dict:
    raise HTTPException(status_code=501, detail="Wearable sync is scheduled for Milestone 2.")


@router.delete("/connections/{connection_id}")
def revoke_wearable(connection_id: str, user: User = Depends(get_current_user)) -> dict:
    raise HTTPException(status_code=501, detail="Wearable connection management is scheduled for Milestone 2.")
