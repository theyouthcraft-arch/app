"""End-to-end API & scoring tests for YouthCraft Milestone 1."""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Use an isolated temporary database & blob dir for tests.
_tmp = tempfile.TemporaryDirectory()
os.environ["YC_DATA_DIR"] = _tmp.name
os.environ["YC_RUN_WORKER_IN_PROCESS"] = "false"

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.worker import run_once  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _signup(client: TestClient, email: str, password: str = "StrongPass123!") -> str:
    r = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "display_name": "Test User",
            "consent_health_data": True,
            "sex": "male",
            "timezone": "Asia/Kolkata",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["access_token"]


def test_healthz(client: TestClient):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert r.json()["lean_core_available"] is True


def test_signup_requires_consent(client: TestClient):
    r = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "noconsent@example.com",
            "password": "StrongPass123!",
            "consent_health_data": False,
        },
    )
    assert r.status_code == 400


def test_demo_personas_and_critical_banner(client: TestClient):
    r = client.post("/api/v1/auth/demo", json={"persona": "arjun"})
    assert r.status_code == 200
    tok = r.json()["access_token"]
    score = client.get("/api/v1/score/current", headers={"Authorization": f"Bearer {tok}"}).json()
    assert score["engine"] == "lean4"
    assert score["youth_score"] is not None
    assert score["verified_lab_count"] == 12
    assert score["safety_flags"] == []

    r2 = client.post("/api/v1/auth/demo", json={"persona": "ananya"})
    assert r2.status_code == 200
    tok2 = r2.json()["access_token"]
    score2 = client.get("/api/v1/score/current", headers={"Authorization": f"Bearer {tok2}"}).json()
    assert score2["engine"] == "lean4"
    flagged_metrics = {f["metric_id"] for f in score2["safety_flags"]}
    assert "hemoglobin" in flagged_metrics
    assert "potassium" in flagged_metrics


def test_manual_entry_unit_conversion_and_immutable_correction(client: TestClient):
    tok = _signup(client, "manual@example.com")
    headers = {"Authorization": f"Bearer {tok}"}

    # 5.0 mmol/L glucose -> 90.08 mg/dL (optimal/suboptimal boundary)
    r = client.post(
        "/api/v1/observations",
        headers=headers,
        json={"metric_id": "glucose_fasting", "value": "5.0", "unit_source": "mmol/L"},
    )
    assert r.status_code == 201, r.text
    obs = r.json()
    assert obs["unit_normalized"] == "mg/dL"
    assert float(obs["value_normalized"]) == pytest.approx(90.08, abs=0.05)

    # Incompatible unit rejected
    bad = client.post(
        "/api/v1/observations",
        headers=headers,
        json={"metric_id": "glucose_fasting", "value": "5.0", "unit_source": "%"},
    )
    assert bad.status_code == 400

    # Pending observation must not enter Youth Score
    client.post(
        "/api/v1/observations",
        headers=headers,
        json={"metric_id": "hba1c", "value": "9.0", "unit_source": "%", "review_status": "pending"},
    )
    s1 = client.get("/api/v1/score/current", headers=headers).json()
    assert s1["engine"] == "lean4"
    assert {b["metric_id"] for b in s1["biomarkers"]} == {"glucose_fasting"}

    # Immutable correction appends revision 2 superseding revision 1
    corr = client.post(
        f"/api/v1/observations/{obs['id']}/correction",
        headers=headers,
        json={"value": "85", "unit_source": "mg/dL", "reason": "Corrected typo from lab slip"},
    )
    assert corr.status_code == 201, corr.text
    rev2 = corr.json()
    assert rev2["revision"] == 2
    assert rev2["supersedes_id"] == obs["id"]
    current = client.get("/api/v1/observations", headers=headers).json()
    assert obs["id"] not in {o["id"] for o in current}
    assert rev2["id"] in {o["id"] for o in current}


def test_m2_connection_stub(client: TestClient):
    tok = _signup(client, "m2@example.com")
    r = client.post("/api/v1/connections/garmin/authorize", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 501


def test_sample_pdf_upload_parse_dedup_and_confirm(client: TestClient):
    sample = (
        Path(__file__).resolve().parents[2]
        / "References/Annual Health Checkup-20261227T100626Z-1-001/Annual Health Checkup/2021/Thyrocare-Report-A38669100070143403_RLS.pdf"
    )
    if not sample.exists():
        pytest.skip("Local sample PDFs not present")

    tok = _signup(client, "pdf@example.com")
    headers = {"Authorization": f"Bearer {tok}"}

    pdf_bytes = sample.read_bytes()
    up = client.post(
        "/api/v1/lab-reports",
        headers=headers,
        files={"file": ("thyrocare.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 202, up.text
    job_id = up.json()["job_id"]
    assert up.json()["duplicate"] is False

    # Duplicate upload returns same job id
    dup = client.post(
        "/api/v1/lab-reports",
        headers=headers,
        files={"file": ("thyrocare_copy.pdf", pdf_bytes, "application/pdf")},
    )
    assert dup.status_code == 202
    assert dup.json()["duplicate"] is True
    assert dup.json()["job_id"] == job_id

    # Run background worker synchronously
    assert run_once() is True

    rep = client.get(f"/api/v1/lab-reports/{job_id}", headers=headers)
    assert rep.status_code == 200
    data = rep.json()
    assert data["status"] == "needs_review"
    assert data["lab_name"] == "Thyrocare"
    assert len(data["rows"]) >= 8

    # Raw PDF streams back decrypted
    fresp = client.get(f"/api/v1/lab-reports/{job_id}/file", headers=headers)
    assert fresp.status_code == 200
    assert fresp.content.startswith(b"%PDF")

    # Confirm with a fresh date so observations are not expired for scoring
    confirm_rows = [
        {"row_id": r["id"], "action": "approve", "metric_id": r["metric_id"], "value": r["value"], "unit": r["unit"]}
        for r in data["rows"]
        if r["metric_id"] and r["value"] and r["unit"]
    ]
    conf = client.post(
        f"/api/v1/lab-reports/{job_id}/confirm",
        headers=headers,
        json={"collected_at": time.strftime("%Y-%m-%dT09:00:00+05:30"), "rows": confirm_rows},
    )
    assert conf.status_code == 200, conf.text
    assert conf.json()["approved_count"] == len(confirm_rows)

    score = client.get("/api/v1/score/current", headers=headers).json()
    assert score["engine"] == "lean4"
    assert score["youth_score"] is not None
    assert score["verified_lab_count"] >= 5


def test_journey_quick_screen_missions_and_done_dusted(client: TestClient):
    tok = _signup(client, "journey@example.com")
    headers = {"Authorization": f"Bearer {tok}"}

    qs = client.get("/api/v1/journey/quick-screen", headers=headers)
    assert qs.status_code == 200
    assert len(qs.json()["questions"]) == 12

    # Answer and commit Q002
    ans = client.post(
        "/api/v1/journey/quick-screen/answer",
        headers=headers,
        json={"question_id": "Q002", "option_index": 3, "committed": True},
    )
    assert ans.status_code == 200
    assert ans.json()["scorecard"]["potential_loss_days"] == 450.0
    assert ans.json()["scorecard"]["committed_questions"] == 1

    # Load missions and log a check-in on AT-Q002-02 (Short intervals, weekly)
    ms = client.get("/api/v1/journey/missions", headers=headers)
    assert ms.status_code == 200
    assert len(ms.json()["items"]) == 51
    ci = client.post(
        "/api/v1/journey/missions/checkin",
        headers=headers,
        json={"action_id": "AT-Q002-02", "value": 2},
    )
    assert ci.status_code == 200
    assert ci.json()["rating"] == "Excellent"

    # Claim Life-days and verify Scorecard updates
    cl = client.post(
        "/api/v1/journey/missions/AT-Q002-02/state",
        headers=headers,
        json={"state": "claimed"},
    )
    assert cl.status_code == 200
    sc = cl.json()["scorecard"]
    assert sc["done_count"] == 1
    assert sc["claimed_days"] > 0
    assert sc["life_years_gained"] > 0

    # Restore back to active
    rs = client.post(
        "/api/v1/journey/missions/AT-Q002-02/state",
        headers=headers,
        json={"state": "active"},
    )
    assert rs.status_code == 200
    assert rs.json()["scorecard"]["done_count"] == 0


def test_blood_count_unit_parsing():
    from app.parser.lab_pdf import _try_parse_line
    from app.parser.units import canonicalize_unit

    cases = [
        ("Total Leucocyte Count (TLC)   7.2            10^3/uL     4.0-10.0", "7.2", "10*3/uL"),
        ("TOTAL LEUCOCYTES COUNT (WBC)   6.46   X 10³ / µL   4.0 - 10.0", "6.46", "10*3/uL"),
        ("TOTAL RBC                      5.46   X 10^6/µL    4.5-5.5", "5.46", "10*6/uL"),
        ("Platelet Count                 240    10^3/uL      150-410", "240", "10*3/uL"),
    ]
    for line, exp_val, exp_unit in cases:
        parsed = _try_parse_line(line)
        assert parsed is not None, f"Failed to parse: {line}"
        _, val, raw_unit, _ = parsed
        assert val == exp_val
        assert canonicalize_unit(raw_unit) == exp_unit, f"{line} -> {raw_unit!r}"


def test_wearable_health_connect_sync_dedup_settings_and_edit(client: TestClient):
    tok = _signup(client, "watch@example.com")
    headers = {"Authorization": f"Bearer {tok}"}

    # 1. Authorize Android Health Connect connection
    auth = client.post(
        "/api/v1/connections/health_connect/authorize",
        headers=headers,
        json={"device_label": "Pixel Watch 3"},
    )
    assert auth.status_code == 201, auth.text
    conn_id = auth.json()["id"]

    # 2. Sync steps + sleep records (plus a duplicate)
    payload = {
        "connection_id": conn_id,
        "records": [
            {
                "metric_id": "steps_daily",
                "value": "8420",
                "unit": "count",
                "source_name": "com.google.android.apps.fitness",
                "effective_start_datetime": "2026-12-27T00:00:00+05:30",
                "effective_end_datetime": "2026-12-27T23:59:59+05:30",
            },
            {
                "metric_id": "sleep_duration_min",
                "value": "455",
                "unit": "min",
                "source_name": "com.sec.android.app.shealth",
                "effective_start_datetime": "2026-12-26T23:10:00+05:30",
                "effective_end_datetime": "2026-12-27T06:45:00+05:30",
            },
        ],
        "cursors": {"Steps": "tok-steps-1", "SleepSession": "tok-sleep-1"},
    }
    s1 = client.post("/api/v1/wearables/sync", headers=headers, json=payload)
    assert s1.status_code == 200, s1.text
    assert s1.json()["inserted"] == 2
    assert s1.json()["mission_updates"] == 2

    # Repeat sync -> deduped cleanly
    s2 = client.post("/api/v1/wearables/sync", headers=headers, json=payload)
    assert s2.status_code == 200
    assert s2.json()["inserted"] == 0
    assert s2.json()["deduped"] == 2

    # 3. View synced observations & edit via immutable correction
    obs = client.get("/api/v1/wearables/observations", headers=headers).json()
    assert len(obs) == 2
    steps_obs = next(o for o in obs if o["metric_id"] == "steps_daily")
    corr = client.post(
        f"/api/v1/observations/{steps_obs['id']}/correction",
        headers=headers,
        json={"value": "9100", "reason": "Adjusted for treadmill walk"},
    )
    assert corr.status_code == 201, corr.text
    assert corr.json()["revision"] == 2

    # 4. Disable heart group in settings & confirm heart records are skipped
    upd = client.patch(
        f"/api/v1/connections/{conn_id}/settings",
        headers=headers,
        json={"enabled_groups": {"heart": False}, "auto_fill_missions": False},
    )
    assert upd.status_code == 200
    s3 = client.post(
        "/api/v1/wearables/sync",
        headers=headers,
        json={
            "connection_id": conn_id,
            "records": [
                {
                    "metric_id": "resting_hr_bpm",
                    "value": "58",
                    "unit": "bpm",
                    "source_name": "com.sec.android.app.shealth",
                    "effective_start_datetime": "2026-12-27T06:00:00+05:30",
                }
            ],
        },
    )
    assert s3.status_code == 200
    assert s3.json()["skipped_disabled"] == 1
    assert s3.json()["inserted"] == 0

    # 5. Revoke connection
    rev = client.delete(f"/api/v1/connections/{conn_id}", headers=headers)
    assert rev.status_code == 200
    assert rev.json()["status"] == "revoked"
