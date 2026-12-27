"""Relational schema.

Key invariants (RFC 1.2):
* ``observations`` rows are immutable. Approvals, edits and retractions append a new
  revision whose ``supersedes_id`` points at the previous one. The *current* view of an
  observation is the revision that nothing supersedes.
* Raw payloads (uploaded PDFs) are stored encrypted and never mutated; every observation
  carries a ``raw_payload_reference`` back to its source.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow


def new_id() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    display_name: Mapped[str] = mapped_column(String(120), default="")
    role: Mapped[str] = mapped_column(String(32), default="member")
    is_seed_persona: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    profile: Mapped[Profile] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class Profile(Base):
    __tablename__ = "profiles"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    sex: Mapped[str | None] = mapped_column(String(16))  # male | female | other
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(back_populates="profile")


class ConsentRecord(Base):
    """Append-only log of consent grants and withdrawals."""

    __tablename__ = "consent_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    consent_type: Mapped[str] = mapped_column(String(64))
    version: Mapped[str] = mapped_column(String(32))
    granted: Mapped[bool] = mapped_column(Boolean)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_agent: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)
    replaced_by: Mapped[str | None] = mapped_column(String(36))


class LabReport(Base):
    """An uploaded lab report PDF and its async extraction job (job_id == id)."""

    __tablename__ = "lab_reports"
    __table_args__ = (UniqueConstraint("user_id", "sha256", name="uq_lab_reports_user_sha256"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(512))
    # queued -> processing -> needs_review -> completed | failed
    status: Mapped[str] = mapped_column(String(32), default="queued")
    lab_name: Mapped[str | None] = mapped_column(String(120))
    collected_at: Mapped[str | None] = mapped_column(String(40))  # ISO 8601 with offset, as detected/confirmed
    page_count: Mapped[int | None] = mapped_column(Integer)
    extraction_method: Mapped[str | None] = mapped_column(String(32))  # text_layer | llm | none
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)

    rows: Mapped[list[ExtractedRow]] = relationship(
        back_populates="report", cascade="all, delete-orphan", order_by="ExtractedRow.row_index"
    )


class ExtractedRow(Base):
    """A candidate biomarker row extracted from a report (raw text + parsed interpretation)."""

    __tablename__ = "extracted_rows"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_id: Mapped[str] = mapped_column(ForeignKey("lab_reports.id", ondelete="CASCADE"), index=True)
    row_index: Mapped[int] = mapped_column(Integer)
    page: Mapped[int | None] = mapped_column(Integer)
    line_text: Mapped[str] = mapped_column(Text, default="")
    raw_name: Mapped[str] = mapped_column(String(255), default="")
    raw_value: Mapped[str] = mapped_column(String(64), default="")
    raw_unit: Mapped[str] = mapped_column(String(64), default="")
    raw_reference_range: Mapped[str] = mapped_column(String(128), default="")
    metric_id: Mapped[str | None] = mapped_column(String(64))
    value: Mapped[str | None] = mapped_column(String(64))
    unit: Mapped[str | None] = mapped_column(String(64))
    confidence: Mapped[int] = mapped_column(Integer, default=0)
    flags: Mapped[list[str]] = mapped_column(JSON, default=list)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=True)
    source: Mapped[str] = mapped_column(String(16), default="text")  # text | llm

    report: Mapped[LabReport] = relationship(back_populates="rows")


class Observation(Base):
    """Canonical Observation (RFC section 5.1). Immutable; corrections append revisions."""

    __tablename__ = "observations"
    __table_args__ = (
        Index("ix_observations_user_metric", "user_id", "metric_id"),
        UniqueConstraint("supersedes_id", name="uq_observations_supersedes"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    metric_id: Mapped[str] = mapped_column(String(64))
    source_type: Mapped[str] = mapped_column(String(32))  # lab_report | manual | seed
    source_name: Mapped[str | None] = mapped_column(String(120))
    value: Mapped[str] = mapped_column(String(64))  # decimal string as reported
    unit_source: Mapped[str] = mapped_column(String(64))  # UCUM code of the reported unit
    value_normalized: Mapped[str | None] = mapped_column(String(64))
    unit_normalized: Mapped[str | None] = mapped_column(String(64))
    effective_start_datetime: Mapped[str] = mapped_column(String(40))  # ISO 8601 with offset
    effective_end_datetime: Mapped[str | None] = mapped_column(String(40))
    effective_epoch: Mapped[int] = mapped_column(Integer)
    timezone: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="final")  # final | entered_in_error
    quality_flags: Mapped[list[str]] = mapped_column(JSON, default=list)
    review_status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | approved | rejected
    raw_payload_reference: Mapped[str] = mapped_column(String(255))
    report_id: Mapped[str | None] = mapped_column(ForeignKey("lab_reports.id", ondelete="SET NULL"), index=True)
    extracted_row_id: Mapped[str | None] = mapped_column(String(36))
    revision: Mapped[int] = mapped_column(Integer, default=1)
    supersedes_id: Mapped[str | None] = mapped_column(ForeignKey("observations.id"))
    correction_reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Job(Base):
    """Durable job queue row (stand-in for Celery+Redis in local mode)."""

    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued|running|succeeded|dead
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    run_after: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class ScoreRun(Base):
    """Audit record of every distinct scoring input/output (reproducibility)."""

    __tablename__ = "score_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    engine: Mapped[str] = mapped_column(String(32))
    engine_version: Mapped[str] = mapped_column(String(16))
    catalog_version: Mapped[str] = mapped_column(String(32))
    input_sha256: Mapped[str] = mapped_column(String(64))
    request: Mapped[dict[str, Any]] = mapped_column(JSON)
    response: Mapped[dict[str, Any]] = mapped_column(JSON)
    youth_score: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# --- Quick Screen, Missions & Done & Dusted (Life-days journey) ---


class QuickScreenAnswer(Base):
    __tablename__ = "quick_screen_answers"
    __table_args__ = (UniqueConstraint("user_id", "question_id", name="uq_qs_user_question"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[str] = mapped_column(String(32))
    option_index: Mapped[int | None] = mapped_column(Integer)
    committed: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class MissionCheckin(Base):
    __tablename__ = "mission_checkins"
    __table_args__ = (UniqueConstraint("user_id", "action_id", "period_key", name="uq_mission_checkin_period"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    action_id: Mapped[str] = mapped_column(String(32))
    period_key: Mapped[str] = mapped_column(String(16))
    value_json: Mapped[Any] = mapped_column(JSON)
    rating: Mapped[str] = mapped_column(String(24))  # Excellent | Good | Needs action | Logged
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class MissionState(Base):
    __tablename__ = "mission_states"
    __table_args__ = (UniqueConstraint("user_id", "action_id", name="uq_mission_state"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    action_id: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(16))  # claimed | skipped
    claimed_days: Mapped[str] = mapped_column(String(24), default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


# --- Wearable Sync (Android Health Connect & future cloud providers) ---


class WearableConnection(Base):
    __tablename__ = "wearable_connections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="health_connect")
    device_label: Mapped[str] = mapped_column(String(120), default="Android Phone")
    status: Mapped[str] = mapped_column(String(24), default="active")  # active | revoked
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_record_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class WearableSyncCursor(Base):
    __tablename__ = "wearable_sync_cursors"
    __table_args__ = (UniqueConstraint("connection_id", "record_type", name="uq_wearable_cursor"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    connection_id: Mapped[str] = mapped_column(ForeignKey("wearable_connections.id", ondelete="CASCADE"), index=True)
    record_type: Mapped[str] = mapped_column(String(64))
    change_token: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
