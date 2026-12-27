"""Parity checker: runs JSON requests through both the Lean 4 binary and reference.py.

Usage:
    backend/.venv/bin/python core-lean/scripts/parity_check.py
"""

from __future__ import annotations

import json
import random
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LEAN_BIN = REPO / "core-lean" / ".lake" / "build" / "bin" / "youthcraft-core"
sys.path.insert(0, str(REPO / "backend"))

from app.catalog import get_catalog  # noqa: E402
from app.scoring import reference  # noqa: E402

DAY = 86_400


def run_lean(req: dict) -> dict:
    proc = subprocess.run(
        [str(LEAN_BIN)],
        input=json.dumps(req),
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Lean binary failed ({proc.returncode}): {proc.stdout} {proc.stderr}")
    return json.loads(proc.stdout)


def assert_parity(req: dict, label: str) -> None:
    py = reference.run(req)
    lean = run_lean(req)
    assert lean.pop("engine") == "lean4", f"{label}: unexpected engine"
    assert py.pop("engine") == "python-reference"
    if lean != py:
        print(f"MISMATCH in {label}:")
        print("  REQ :", json.dumps(req)[:400])
        print("  LEAN:", json.dumps(lean, sort_keys=True))
        print("  PY  :", json.dumps(py, sort_keys=True))
        raise SystemExit(1)


def make_random_request(rng: random.Random, catalog_specs: list[dict], domain_ids: list[str]) -> dict:
    as_of = 1_767_000_000  # ~2025-12-29
    if rng.random() < 0.15:
        # Test normalize op
        items = []
        for _ in range(rng.randint(0, 12)):
            spec = rng.choice(catalog_specs)
            metric_id = "no_such_metric" if rng.random() < 0.1 else spec["id"]
            if rng.random() < 0.15:
                unit = "furlongs"
            else:
                unit = rng.choice(spec["conversions"])["unit"]
            value = rng.randint(-100_000, 500_000_000)
            items.append({"metric_id": metric_id, "unit": unit, "value": value})
        return {"op": "normalize", "catalog": catalog_specs, "items": items}

    obs = []
    n = rng.randint(0, 20)
    shared_ts = as_of - rng.randint(0, 100) * DAY
    for i in range(n):
        spec = rng.choice(catalog_specs)
        metric_id = "unknown_m" if rng.random() < 0.08 else spec["id"]
        unit = "bad_unit" if rng.random() < 0.08 else rng.choice(spec["conversions"])["unit"]
        val = rng.choice([
            0,
            rng.randint(1, 200_000_000),
            (spec["critical"]["lo"] - 1) if spec["critical"]["lo"] is not None else 1_000_000,
            (spec["critical"]["hi"] + 1) if spec["critical"]["hi"] is not None else 1_000_000,
            (spec["optimal"]["lo"] or 0),
            (spec["optimal"]["hi"] or 0),
        ])
        ts_choice = rng.random()
        if ts_choice < 0.08:
            eff = None
        elif ts_choice < 0.16:
            eff = as_of + 5 * DAY  # future invalid
        elif ts_choice < 0.28:
            eff = as_of - (spec["validity_days"] + 10) * DAY  # expired
        elif ts_choice < 0.55:
            eff = shared_ts  # force tie-breaks on id
        else:
            eff = as_of - rng.randint(0, spec["validity_days"]) * DAY
        rs = rng.choice(["approved", "approved", "approved", "pending", "rejected", "other"])
        obs.append({
            "id": f"obs-{rng.choice(['a', 'b', 'c', 'd'])}-{i}",
            "metric_id": metric_id,
            "unit": unit,
            "value": val,
            "effective_at": eff,
            "review_status": rs,
        })
    return {
        "op": "score",
        "as_of": as_of,
        "domains": domain_ids,
        "catalog": catalog_specs,
        "observations": obs,
    }


def main() -> None:
    if not LEAN_BIN.exists():
        raise SystemExit(f"Lean binary not found at {LEAN_BIN}. Run `lake build` in core-lean/.")

    cat = get_catalog()
    specs_m = cat.engine_specs("male")
    specs_f = cat.engine_specs("female")
    as_of = 1_767_000_000

    # Deterministic edge-case checks
    cases = [
        ("empty", {"op": "score", "as_of": as_of, "domains": cat.domain_ids, "catalog": specs_m, "observations": []}),
        ("critical_unapproved_potassium", {
            "op": "score", "as_of": as_of, "domains": cat.domain_ids, "catalog": specs_m,
            "observations": [{
                "id": "k-1", "metric_id": "potassium", "unit": "mmol/L",
                "value": 7_100_000, "effective_at": as_of, "review_status": "pending",
            }],
        }),
        ("expired_hba1c", {
            "op": "score", "as_of": as_of, "domains": cat.domain_ids, "catalog": specs_m,
            "observations": [{
                "id": "hb-old", "metric_id": "hba1c", "unit": "%",
                "value": 5_400_000, "effective_at": as_of - 200 * DAY, "review_status": "approved",
            }],
        }),
        ("diagnostic_only_vldl", {
            "op": "score", "as_of": as_of, "domains": cat.domain_ids, "catalog": specs_m,
            "observations": [{
                "id": "vldl-1", "metric_id": "vldl_c", "unit": "mg/dL",
                "value": 60_000_000, "effective_at": as_of, "review_status": "approved",
            }],
        }),
        ("mmol_conversion_glucose", {
            "op": "score", "as_of": as_of, "domains": cat.domain_ids, "catalog": specs_m,
            "observations": [{
                "id": "glu-1", "metric_id": "glucose_fasting", "unit": "mmol/L",
                "value": 5_000_000, "effective_at": as_of, "review_status": "approved",
            }],
        }),
        ("tie_break_by_id", {
            "op": "score", "as_of": as_of, "domains": cat.domain_ids, "catalog": specs_f,
            "observations": [
                {"id": "obs-a", "metric_id": "ldl_c", "unit": "mg/dL", "value": 90_000_000, "effective_at": as_of, "review_status": "approved"},
                {"id": "obs-z", "metric_id": "ldl_c", "unit": "mg/dL", "value": 140_000_000, "effective_at": as_of, "review_status": "approved"},
            ],
        }),
    ]
    for label, req in cases:
        assert_parity(req, label)
    print(f"PASS: {len(cases)} deterministic edge-case checks matched Lean 4 == Python reference")

    rng = random.Random(20261227)
    for i in range(500):
        specs = specs_m if i % 2 == 0 else specs_f
        assert_parity(make_random_request(rng, specs, cat.domain_ids), f"rand-{i}")
    print("PASS: 500 randomized parity checks matched Lean 4 == Python reference")


if __name__ == "__main__":
    main()
