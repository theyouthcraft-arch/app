"""Scoring engine facade: invokes the verified Lean 4 binary with Python fallback."""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import from_micro, get_catalog, to_micro
from app.config import get_settings
from app.models import Observation, Profile, ScoreRun
from app.scoring import reference
from app.security import sha256_str


def _select_engine() -> str:
    s = get_settings()
    if s.scoring_engine == "python":
        return "python"
    if s.scoring_engine == "lean":
        if not s.lean_core_bin.exists():
            raise RuntimeError(f"Lean binary missing at {s.lean_core_bin}")
        return "lean"
    # auto
    return "lean" if s.lean_core_bin.exists() else "python"


def run_engine(req: dict[str, Any]) -> dict[str, Any]:
    mode = _select_engine()
    if mode == "lean":
        s = get_settings()
        proc = subprocess.run(
            [str(s.lean_core_bin)],
            input=json.dumps(req),
            text=True,
            capture_output=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"youthcraft-core failed ({proc.returncode}): {proc.stdout or proc.stderr}")
        return json.loads(proc.stdout)
    return reference.run(req)


def current_observations(db: Session, user_id: str) -> list[Observation]:
    """Return latest revisions only (rows that are not superseded by another row)."""
    superseded_ids = {
        row[0]
        for row in db.execute(
            select(Observation.supersedes_id).where(
                Observation.user_id == user_id,
                Observation.supersedes_id.is_not(None),
            )
        )
    }
    rows = db.scalars(
        select(Observation)
        .where(Observation.user_id == user_id)
        .order_by(Observation.effective_epoch.desc(), Observation.created_at.desc())
    ).all()
    return [r for r in rows if r.id not in superseded_ids]


def compute_score_for_user(db: Session, user_id: str, as_of_epoch: int | None = None) -> dict[str, Any]:
    catalog = get_catalog()
    profile = db.get(Profile, user_id)
    sex = profile.sex if profile else None
    if as_of_epoch is None:
        as_of_epoch = int(datetime.now(UTC).timestamp())

    obs_rows = current_observations(db, user_id)
    obs_by_id = {o.id: o for o in obs_rows}

    engine_obs = []
    for o in obs_rows:
        if o.status == "entered_in_error":
            continue
        try:
            micro_val = to_micro(o.value)
        except Exception:
            continue
        engine_obs.append(
            {
                "id": o.id,
                "metric_id": o.metric_id,
                "unit": o.unit_source,
                "value": micro_val,
                "effective_at": o.effective_epoch,
                "review_status": o.review_status,
            }
        )

    req = {
        "op": "score",
        "as_of": as_of_epoch,
        "domains": catalog.domain_ids,
        "catalog": catalog.engine_specs(sex),
        "observations": engine_obs,
    }
    raw_result = run_engine(req)

    # Record immutable audit trail
    input_hash = sha256_str(json.dumps(req, sort_keys=True))
    audit = ScoreRun(
        user_id=user_id,
        engine=raw_result["engine"],
        engine_version=raw_result["engine_version"],
        catalog_version=catalog.version,
        input_sha256=input_hash,
        request={"as_of": as_of_epoch, "observation_count": len(engine_obs), "sex": sex},
        response=raw_result,
        youth_score=raw_result["youth_score"],
    )
    db.add(audit)
    db.commit()

    # Enrich with human-readable biomarker names, ranges, insights and provenance
    enriched_biomarkers = []
    for b in raw_result["biomarkers"]:
        bm = catalog.get(b["metric_id"])
        obs = obs_by_id.get(b["observation_id"])
        norm_val = str(from_micro(b["normalized_value"]))
        direction = b["direction"]
        insight_key = "optimal" if b["status"] == "optimal" else ("low" if direction == "low" else "high")
        label = (bm.label(direction) if bm and b["status"] != "optimal" else None) or {
            "optimal": "Optimal",
            "suboptimal": "Borderline",
            "out_of_range": "Out of Range",
            "critical": "Critical",
        }.get(b["status"], b["status"])
        enriched_biomarkers.append(
            {
                **b,
                "value": norm_val,
                "name": bm.name if bm else b["metric_id"],
                "domain_name": catalog.domain_name(b["domain"]),
                "status_label": label,
                "optimal_range": bm.optimal(sex).as_text(bm.unit) if bm else "—",
                "reference_range": bm.reference(sex).as_text(bm.unit) if bm else "—",
                "insight": bm.insight(insight_key) if bm else "",
                "source_type": obs.source_type if obs else None,
                "source_name": obs.source_name if obs else None,
                "report_id": obs.report_id if obs else None,
                "effective_start_datetime": obs.effective_start_datetime if obs else None,
                "raw_value": obs.value if obs else None,
                "raw_unit": obs.unit_source if obs else None,
                "raw_payload_reference": obs.raw_payload_reference if obs else None,
            }
        )

    enriched_domains = [
        {**d, "domain_name": catalog.domain_name(d["domain"])} for d in raw_result["domains"]
    ]

    enriched_safety = []
    for f in raw_result["safety_flags"]:
        bm = catalog.get(f["metric_id"])
        obs = obs_by_id.get(f["observation_id"])
        norm_val = str(from_micro(f["normalized_value"]))
        enriched_safety.append(
            {
                **f,
                "value": norm_val,
                "unit": bm.unit if bm else "",
                "name": bm.name if bm else f["metric_id"],
                "review_status": obs.review_status if obs else None,
                "message": (
                    f"{bm.name if bm else f['metric_id']} is critically "
                    f"{f['side']} ({norm_val} {bm.unit if bm else ''}). "
                    "Please contact a qualified healthcare professional promptly."
                ),
            }
        )

    return {
        "score_run_id": audit.id,
        "engine": raw_result["engine"],
        "engine_version": raw_result["engine_version"],
        "catalog_version": catalog.version,
        "as_of": datetime.fromtimestamp(as_of_epoch, UTC).isoformat(),
        "youth_score": raw_result["youth_score"],
        "domains": enriched_domains,
        "biomarkers": enriched_biomarkers,
        "contributing_observation_ids": raw_result["contributing_observation_ids"],
        "excluded": raw_result["excluded"],
        "safety_flags": enriched_safety,
        "verified_lab_count": len(enriched_biomarkers),
        "total_observation_count": len(obs_rows),
    }


def normalize_value(metric_id: str, unit: str, value_str: str) -> tuple[str | None, str | None, str | None]:
    """Normalize a decimal value string using the scoring engine. Returns (value_norm, unit_norm, error)."""
    catalog = get_catalog()
    try:
        micro = to_micro(value_str)
    except Exception:
        return None, None, "invalid_value"
    res = run_engine(
        {
            "op": "normalize",
            "catalog": catalog.engine_specs(None),
            "items": [{"metric_id": metric_id, "unit": unit, "value": micro}],
        }
    )
    item = res["results"][0]
    if not item["ok"]:
        return None, None, item["error"]
    return str(from_micro(item["normalized_value"])), item["unit"], None
