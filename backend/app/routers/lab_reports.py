"""Lab report upload, async job polling, raw PDF streaming and side-by-side review confirmation."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import get_catalog, parse_decimal
from app.config import get_settings
from app.db import get_db, utcnow
from app.models import ExtractedRow, LabReport, Observation, Profile, User
from app.schemas import ConfirmReportRequest, LabReportOut
from app.scoring.engine import normalize_value
from app.security import get_current_user, read_encrypted_blob, sha256_bytes, write_encrypted_blob
from app.worker import enqueue_lab_parse_job

router = APIRouter(prefix="/api/v1/lab-reports", tags=["lab-reports"])

ALLOWED_MIME = {"application/pdf", "application/x-pdf", "application/octet-stream"}


def _parse_iso_dt(raw: str | None) -> datetime:
    if not raw:
        return datetime.now(UTC)
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


@router.get("", response_model=list[LabReportOut])
def list_lab_reports(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[LabReport]:
    return list(
        db.scalars(
            select(LabReport)
            .where(LabReport.user_id == user.id)
            .order_by(LabReport.created_at.desc())
        ).all()
    )


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def upload_lab_report(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    s = get_settings()
    if file.content_type and file.content_type not in ALLOWED_MIME:
        raise HTTPException(status_code=415, detail="Only PDF files are supported.")
    data = await file.read()
    max_bytes = s.max_upload_mb * 1024 * 1024
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {s.max_upload_mb} MB limit.")
    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=415, detail="File does not appear to be a valid PDF.")

    digest = sha256_bytes(data)
    existing = db.scalar(
        select(LabReport).where(LabReport.user_id == user.id, LabReport.sha256 == digest)
    )
    if existing:
        return {
            "job_id": existing.id,
            "report_id": existing.id,
            "status": existing.status,
            "duplicate": True,
            "sha256": digest,
        }

    storage_key = f"{user.id}/{digest}.pdf.enc"
    write_encrypted_blob(storage_key, data)

    report = LabReport(
        user_id=user.id,
        filename=(file.filename or "report.pdf")[:255],
        mime_type="application/pdf",
        size_bytes=len(data),
        sha256=digest,
        storage_key=storage_key,
        status="queued",
    )
    db.add(report)
    db.flush()
    enqueue_lab_parse_job(db, report)
    db.commit()
    return {
        "job_id": report.id,
        "report_id": report.id,
        "status": report.status,
        "duplicate": False,
        "sha256": digest,
    }


@router.get("/{job_id}", response_model=LabReportOut)
def get_lab_report(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LabReport:
    report = db.get(LabReport, job_id)
    if not report or report.user_id != user.id:
        raise HTTPException(status_code=404, detail="Lab report not found")
    return report


@router.get("/{job_id}/file")
def get_lab_report_file(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    report = db.get(LabReport, job_id)
    if not report or report.user_id != user.id:
        raise HTTPException(status_code=404, detail="Lab report not found")
    pdf_bytes = read_encrypted_blob(report.storage_key)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{report.filename}"'},
    )


@router.post("/{job_id}/confirm")
def confirm_lab_report(
    job_id: str,
    body: ConfirmReportRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    report = db.get(LabReport, job_id)
    if not report or report.user_id != user.id:
        raise HTTPException(status_code=404, detail="Lab report not found")
    if report.status not in ("needs_review", "completed"):
        raise HTTPException(status_code=409, detail=f"Report is in status '{report.status}' and cannot be confirmed yet.")

    profile = db.get(Profile, user.id)
    tz = profile.timezone if profile else "Asia/Kolkata"
    collected_dt = _parse_iso_dt(body.collected_at or report.collected_at)
    if body.lab_name:
        report.lab_name = body.lab_name
    if body.collected_at:
        report.collected_at = collected_dt.isoformat()

    catalog = get_catalog()
    rows_by_id = {r.id: r for r in report.rows}
    created_ids: list[str] = []
    rejected_count = 0

    for item in body.rows:
        ext_row: ExtractedRow | None = rows_by_id.get(item.row_id) if item.row_id else None
        if item.action == "reject":
            rejected_count += 1
            continue

        metric_id = item.metric_id or (ext_row.metric_id if ext_row else None)
        value_str = item.value if item.value is not None else (ext_row.value if ext_row else None)
        unit_str = item.unit if item.unit is not None else (ext_row.unit if ext_row else None)
        if not metric_id or value_str is None or not unit_str:
            raise HTTPException(status_code=400, detail="Approved rows must include metric_id, value and unit.")
        bm = catalog.get(metric_id)
        if not bm:
            raise HTTPException(status_code=400, detail=f"Unknown metric_id '{metric_id}'.")
        if parse_decimal(value_str) is None:
            raise HTTPException(status_code=400, detail=f"Invalid numeric value '{value_str}' for {metric_id}.")
        norm_v, norm_u, err = normalize_value(metric_id, unit_str, value_str)
        if err:
            raise HTTPException(
                status_code=400,
                detail=f"Unit '{unit_str}' is not convertible for {bm.name} (allowed: {', '.join(bm.conversions.keys())}).",
            )

        obs = Observation(
            user_id=user.id,
            metric_id=metric_id,
            source_type="lab_report",
            source_name=report.lab_name or report.filename,
            value=value_str.strip(),
            unit_source=unit_str.strip(),
            value_normalized=norm_v,
            unit_normalized=norm_u,
            effective_start_datetime=collected_dt.isoformat(),
            effective_epoch=int(collected_dt.timestamp()),
            timezone=tz,
            status="final",
            quality_flags=list(ext_row.flags) if ext_row else ["manual_addition"],
            review_status="approved",
            raw_payload_reference=f"lab_report:{report.id}#sha256:{report.sha256[:12]}",
            report_id=report.id,
            extracted_row_id=ext_row.id if ext_row else None,
        )
        db.add(obs)
        db.flush()
        created_ids.append(obs.id)

    report.status = "completed"
    report.confirmed_at = utcnow()
    db.commit()
    return {
        "report_id": report.id,
        "status": report.status,
        "approved_count": len(created_ids),
        "rejected_count": rejected_count,
        "observation_ids": created_ids,
    }
