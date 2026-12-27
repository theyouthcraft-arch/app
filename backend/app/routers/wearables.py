"""Wearable sync API (Android Health Connect v1)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db, utcnow
from app.models import (
    MissionCheckin,
    Observation,
    User,
    WearableConnection,
    WearableSyncCursor,
)
from app.routers.journey import _load_missions, _period_key, _rate_action
from app.schemas import ObservationOut
from app.scoring.engine import current_observations
from app.security import get_current_user

router = APIRouter(prefix="/api/v1", tags=["wearables"])

CATALOG_PATH = Path(__file__).resolve().parent.parent / "catalog" / "wearables.json"


@lru_cache(maxsize=1)
def load_wearable_catalog() -> dict[str, Any]:
    return json.loads(CATALOG_PATH.read_text())


def _default_settings() -> dict[str, Any]:
    cat = load_wearable_catalog()
    return {
        "enabled_groups": {g["id"]: g.get("default_enabled", True) for g in cat["groups"]},
        "auto_fill_missions": True,
    }


def _parse_iso(raw: str) -> datetime:
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


def _connection_out(conn: WearableConnection, cursors: list[WearableSyncCursor]) -> dict[str, Any]:
    settings = _default_settings()
    settings.update(conn.settings or {})
    return {
        "id": conn.id,
        "provider": conn.provider,
        "device_label": conn.device_label,
        "status": conn.status,
        "settings": settings,
        "last_synced_at": conn.last_synced_at.isoformat() if conn.last_synced_at else None,
        "last_record_count": conn.last_record_count,
        "cursors": {c.record_type: c.change_token for c in cursors},
    }


class AuthorizeHealthConnectIn(BaseModel):
    device_label: str = Field(default="Android Phone", max_length=120)


class UpdateSettingsIn(BaseModel):
    enabled_groups: dict[str, bool] | None = None
    auto_fill_missions: bool | None = None


class WearableRecordIn(BaseModel):
    metric_id: str
    value: str
    unit: str
    source_name: str = Field(max_length=120)  # origin package name
    effective_start_datetime: str
    effective_end_datetime: str | None = None
    timezone: str = "Asia/Kolkata"
    raw_ref: str = Field(default="health_connect", max_length=255)
    deleted: bool = False


class WearableSyncIn(BaseModel):
    connection_id: str
    records: list[WearableRecordIn] = Field(default_factory=list, max_length=500)
    cursors: dict[str, str] = Field(default_factory=dict)


@router.get("/wearables/catalog")
def get_wearable_catalog() -> dict[str, Any]:
    return load_wearable_catalog()


@router.get("/connections")
def list_connections(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    conns = db.scalars(
        select(WearableConnection)
        .where(WearableConnection.user_id == user.id)
        .order_by(WearableConnection.created_at.desc())
    ).all()
    out = []
    for c in conns:
        cursors = list(db.scalars(select(WearableSyncCursor).where(WearableSyncCursor.connection_id == c.id)).all())
        out.append(_connection_out(c, cursors))
    return out


@router.post("/connections/health_connect/authorize", status_code=status.HTTP_201_CREATED)
def authorize_health_connect(
    body: AuthorizeHealthConnectIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    existing = db.scalar(
        select(WearableConnection).where(
            WearableConnection.user_id == user.id,
            WearableConnection.provider == "health_connect",
            WearableConnection.status == "active",
        )
    )
    if existing:
        existing.device_label = body.device_label.strip() or existing.device_label
        db.commit()
        cursors = list(
            db.scalars(select(WearableSyncCursor).where(WearableSyncCursor.connection_id == existing.id)).all()
        )
        return _connection_out(existing, cursors)

    conn = WearableConnection(
        user_id=user.id,
        provider="health_connect",
        device_label=body.device_label.strip() or "Android Phone",
        status="active",
        settings=_default_settings(),
    )
    db.add(conn)
    db.commit()
    db.refresh(conn)
    return _connection_out(conn, [])


@router.patch("/connections/{connection_id}/settings")
def update_connection_settings(
    connection_id: str,
    body: UpdateSettingsIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conn = db.get(WearableConnection, connection_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Connection not found")
    merged = _default_settings()
    merged.update(conn.settings or {})
    if body.enabled_groups is not None:
        eg = dict(merged.get("enabled_groups", {}))
        eg.update(body.enabled_groups)
        merged["enabled_groups"] = eg
    if body.auto_fill_missions is not None:
        merged["auto_fill_missions"] = body.auto_fill_missions
    conn.settings = merged
    db.commit()
    cursors = list(db.scalars(select(WearableSyncCursor).where(WearableSyncCursor.connection_id == conn.id)).all())
    return _connection_out(conn, cursors)


@router.delete("/connections/{connection_id}")
def revoke_connection(
    connection_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conn = db.get(WearableConnection, connection_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Connection not found")
    conn.status = "revoked"
    for c in db.scalars(select(WearableSyncCursor).where(WearableSyncCursor.connection_id == conn.id)).all():
        db.delete(c)
    db.commit()
    return {"ok": True, "id": conn.id, "status": conn.status}


@router.post("/wearables/sync")
def sync_wearables(
    body: WearableSyncIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conn = db.get(WearableConnection, body.connection_id)
    if not conn or conn.user_id != user.id or conn.status != "active":
        raise HTTPException(status_code=404, detail="Active wearable connection not found")

    cat = load_wearable_catalog()
    metrics_by_id = {m["id"]: m for m in cat["metrics"]}
    settings = _default_settings()
    settings.update(conn.settings or {})
    enabled_groups = settings["enabled_groups"]
    auto_fill = bool(settings.get("auto_fill_missions", True))

    ms_data = _load_missions()
    ms_rows_by_id = {r["i"]: r for r in ms_data["rows"]}

    inserted = 0
    deduped = 0
    skipped_disabled = 0
    mission_updates = 0

    for rec in body.records:
        m = metrics_by_id.get(rec.metric_id)
        if not m:
            continue
        if not enabled_groups.get(m["group"], True):
            skipped_disabled += 1
            continue

        start_dt = _parse_iso(rec.effective_start_datetime)
        end_iso = rec.effective_end_datetime.strip() if rec.effective_end_datetime else None

        # RFC §5.4 deduplication key: (user_id, source_name, metric_id, start, end)
        existing = db.scalar(
            select(Observation).where(
                Observation.user_id == user.id,
                Observation.source_type == "wearable",
                Observation.source_name == rec.source_name,
                Observation.metric_id == rec.metric_id,
                Observation.effective_start_datetime == start_dt.isoformat(),
                Observation.effective_end_datetime == end_iso,
            )
        )
        if existing:
            if rec.deleted and existing.status != "entered_in_error":
                # Append immutable tombstone revision
                db.add(
                    Observation(
                        user_id=user.id,
                        metric_id=existing.metric_id,
                        source_type="wearable",
                        source_name=existing.source_name,
                        value=existing.value,
                        unit_source=existing.unit_source,
                        value_normalized=existing.value_normalized,
                        unit_normalized=existing.unit_normalized,
                        effective_start_datetime=existing.effective_start_datetime,
                        effective_end_datetime=existing.effective_end_datetime,
                        effective_epoch=existing.effective_epoch,
                        timezone=existing.timezone,
                        status="entered_in_error",
                        quality_flags=["device_deleted"],
                        review_status="rejected",
                        raw_payload_reference=rec.raw_ref,
                        revision=existing.revision + 1,
                        supersedes_id=existing.id,
                        correction_reason="Deleted on source device",
                    )
                )
            else:
                deduped += 1
            continue

        if rec.deleted:
            continue

        obs = Observation(
            user_id=user.id,
            metric_id=rec.metric_id,
            source_type="wearable",
            source_name=rec.source_name,
            value=rec.value.strip(),
            unit_source=rec.unit.strip(),
            value_normalized=rec.value.strip(),
            unit_normalized=rec.unit.strip(),
            effective_start_datetime=start_dt.isoformat(),
            effective_end_datetime=end_iso,
            effective_epoch=int(start_dt.timestamp()),
            timezone=rec.timezone,
            status="final",
            quality_flags=[],
            review_status="approved",
            raw_payload_reference=rec.raw_ref,
        )
        db.add(obs)
        inserted += 1

        # Optional Mission auto-fill for device-trackable daily metrics
        action_id = m.get("mission_action")
        if auto_fill and action_id and action_id in ms_rows_by_id:
            try:
                num_val = float(rec.value)
                if rec.metric_id == "sleep_duration_min":
                    # Convert minutes to hours option index for AT-Q035-02
                    hrs = num_val / 60.0
                    val_for_mission: Any = 0 if hrs < 5 else (1 if hrs < 6 else (2 if hrs < 7 else (3 if hrs < 8 else (4 if hrs < 9 else 5))))
                else:
                    val_for_mission = round(num_val, 1)
                row = ms_rows_by_id[action_id]
                d = start_dt.date()
                pk = _period_key(row["P"], d)
                rating = _rate_action(row, val_for_mission, {pk: val_for_mission}, d)
                mc = db.scalar(
                    select(MissionCheckin).where(
                        MissionCheckin.user_id == user.id,
                        MissionCheckin.action_id == action_id,
                        MissionCheckin.period_key == pk,
                    )
                )
                if not mc:
                    db.add(
                        MissionCheckin(
                            user_id=user.id,
                            action_id=action_id,
                            period_key=pk,
                            value_json=val_for_mission,
                            rating=rating,
                        )
                    )
                    mission_updates += 1
                else:
                    mc.value_json = val_for_mission
                    mc.rating = rating
                    mission_updates += 1
            except (ValueError, TypeError):
                pass

    # Persist incremental change tokens
    for record_type, token in body.cursors.items():
        cur = db.scalar(
            select(WearableSyncCursor).where(
                WearableSyncCursor.connection_id == conn.id,
                WearableSyncCursor.record_type == record_type,
            )
        )
        if not cur:
            db.add(WearableSyncCursor(connection_id=conn.id, record_type=record_type, change_token=token))
        else:
            cur.change_token = token

    conn.last_synced_at = utcnow()
    conn.last_record_count = inserted
    db.commit()
    return {
        "ok": True,
        "inserted": inserted,
        "deduped": deduped,
        "skipped_disabled": skipped_disabled,
        "mission_updates": mission_updates,
        "last_synced_at": conn.last_synced_at.isoformat(),
    }


@router.get("/wearables/observations", response_model=list[ObservationOut])
def list_wearable_observations(
    metric_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Observation]:
    rows = [r for r in current_observations(db, user.id) if r.source_type == "wearable"]
    if metric_id:
        rows = [r for r in rows if r.metric_id == metric_id]
    return rows
