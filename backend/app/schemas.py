"""Pydantic v2 API request/response schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=120)
    consent_health_data: bool
    consent_llm_fallback: bool = False
    sex: str | None = Field(default=None, pattern="^(male|female|other)$")
    date_of_birth: date | None = None
    timezone: str = "Asia/Kolkata"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class GoogleLoginRequest(BaseModel):
    id_token: str
    consent_health_data: bool = True
    consent_llm_fallback: bool = False


class DemoLoginRequest(BaseModel):
    persona: str = Field(default="arjun", pattern="^(arjun|ananya)$")


class ProfileUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    date_of_birth: date | None = None
    sex: str | None = Field(default=None, pattern="^(male|female|other)$")
    timezone: str | None = Field(default=None, max_length=64)


class ConsentUpdateRequest(BaseModel):
    consent_type: str = Field(pattern="^(health_data_processing|llm_pdf_fallback)$")
    granted: bool


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    display_name: str
    role: str
    is_seed_persona: bool
    date_of_birth: date | None = None
    sex: str | None = None
    timezone: str = "Asia/Kolkata"
    consents: dict[str, bool] = {}


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ExtractedRowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    row_index: int
    page: int | None
    line_text: str
    raw_name: str
    raw_value: str
    raw_unit: str
    raw_reference_range: str
    metric_id: str | None
    value: str | None
    unit: str | None
    confidence: int
    flags: list[str]
    needs_review: bool
    source: str


class LabReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    status: str
    lab_name: str | None
    collected_at: str | None
    page_count: int | None
    extraction_method: str | None
    warnings: list[str]
    error: str | None
    created_at: datetime
    confirmed_at: datetime | None
    rows: list[ExtractedRowOut] = []


class ConfirmRowInput(BaseModel):
    row_id: str | None = None  # None when adding a brand new missed row during review
    action: str = Field(default="approve", pattern="^(approve|reject)$")
    metric_id: str | None = None
    value: str | None = None
    unit: str | None = None


class ConfirmReportRequest(BaseModel):
    collected_at: str | None = None
    lab_name: str | None = None
    rows: list[ConfirmRowInput]


class ObservationCreateRequest(BaseModel):
    metric_id: str
    value: str
    unit_source: str
    effective_start_datetime: str | None = None  # ISO 8601; defaults to now
    timezone: str = "Asia/Kolkata"
    source_name: str = "Manual Entry"
    review_status: str = Field(default="approved", pattern="^(approved|pending)$")


class ObservationCorrectionRequest(BaseModel):
    value: str | None = None
    unit_source: str | None = None
    effective_start_datetime: str | None = None
    review_status: str | None = Field(default=None, pattern="^(approved|pending|rejected)$")
    status: str | None = Field(default=None, pattern="^(final|entered_in_error)$")
    reason: str = Field(min_length=2, max_length=255)


class ObservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    user_id: str
    metric_id: str
    source_type: str
    source_name: str | None
    value: str
    unit_source: str
    value_normalized: str | None
    unit_normalized: str | None
    effective_start_datetime: str
    timezone: str
    status: str
    quality_flags: list[str]
    review_status: str
    raw_payload_reference: str
    report_id: str | None
    revision: int
    supersedes_id: str | None
    correction_reason: str | None
    created_at: datetime


class ScoreResponse(BaseModel):
    score_run_id: str
    engine: str
    engine_version: str
    catalog_version: str
    as_of: str
    youth_score: int | None
    domains: list[dict[str, Any]]
    biomarkers: list[dict[str, Any]]
    contributing_observation_ids: list[str]
    excluded: list[dict[str, str]]
    safety_flags: list[dict[str, Any]]
    verified_lab_count: int
    total_observation_count: int
