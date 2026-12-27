"""Durable DB-backed background job worker (Celery + Redis stand-in for local hosting)."""

from __future__ import annotations

import logging
import threading
import time
from datetime import timedelta

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal, utcnow
from app.models import ExtractedRow, Job, LabReport, Profile
from app.parser.lab_pdf import parse_lab_pdf
from app.security import read_encrypted_blob

logger = logging.getLogger("youthcraft.worker")


def enqueue_lab_parse_job(db, report: LabReport) -> Job:
    job = Job(
        kind="parse_lab_report",
        payload={"report_id": report.id},
        idempotency_key=f"parse:{report.id}",
        status="queued",
    )
    db.add(job)
    db.flush()
    return job


def _process_parse_lab_report(db, report_id: str) -> None:
    report = db.get(LabReport, report_id)
    if not report:
        return
    report.status = "processing"
    db.commit()

    try:
        profile = db.get(Profile, report.user_id)
        tz = profile.timezone if profile else "Asia/Kolkata"
        pdf_bytes = read_encrypted_blob(report.storage_key)
        res = parse_lab_pdf(pdf_bytes, timezone=tz)

        # Clear any partial rows from a previous crashed attempt
        for old in list(report.rows):
            db.delete(old)
        db.flush()

        for idx, r in enumerate(res.rows):
            db.add(
                ExtractedRow(
                    report_id=report.id,
                    row_index=idx,
                    page=r.page,
                    line_text=r.line_text,
                    raw_name=r.raw_name,
                    raw_value=r.raw_value,
                    raw_unit=r.raw_unit,
                    raw_reference_range=r.raw_reference_range,
                    metric_id=r.metric_id,
                    value=r.value,
                    unit=r.unit,
                    confidence=r.confidence,
                    flags=r.flags,
                    needs_review=r.needs_review,
                    source=r.source,
                )
            )
        report.lab_name = res.lab_name
        report.collected_at = res.collected_at
        report.page_count = res.page_count
        report.extraction_method = res.extraction_method
        report.warnings = res.warnings
        report.error = None
        report.status = "needs_review"
        db.commit()
    except Exception as exc:
        logger.exception("Failed parsing lab report %s", report_id)
        report.status = "failed"
        report.error = str(exc)
        db.commit()
        raise


def run_once() -> bool:
    """Process one queued job if available. Returns True if work was done."""
    db = SessionLocal()
    try:
        now = utcnow()
        job = db.scalar(
            select(Job)
            .where(Job.status == "queued", Job.run_after <= now)
            .order_by(Job.created_at.asc())
            .limit(1)
        )
        if not job:
            return False
        job.status = "running"
        job.locked_at = now
        job.attempts += 1
        db.commit()

        try:
            if job.kind == "parse_lab_report":
                _process_parse_lab_report(db, job.payload["report_id"])
            else:
                raise ValueError(f"Unknown job kind: {job.kind}")
            job.status = "succeeded"
            job.last_error = None
            db.commit()
        except Exception as exc:
            job.last_error = str(exc)
            if job.attempts >= job.max_attempts:
                job.status = "dead"
            else:
                job.status = "queued"
                job.run_after = utcnow() + timedelta(seconds=2 ** job.attempts)
            db.commit()
        return True
    finally:
        db.close()


class BackgroundWorker:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="yc-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _loop(self) -> None:
        poll = get_settings().worker_poll_seconds
        while not self._stop.is_set():
            try:
                did_work = run_once()
                if not did_work:
                    self._stop.wait(poll)
            except Exception:
                logger.exception("Worker loop error")
                self._stop.wait(poll)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("Starting YouthCraft standalone worker")
    poll = get_settings().worker_poll_seconds
    while True:
        if not run_once():
            time.sleep(poll)
