"""Python reference implementation of the youthcraft-core scoring contract.

This module mirrors ``core-lean/YouthCraft/*.lean`` *exactly* (integer arithmetic,
ordering, tie-breaking). It exists for two reasons:

1. Parity testing: ``tests/test_engine_parity.py`` feeds random inputs to both engines
   and asserts identical JSON output, so the formally verified Lean core and this
   mirror cannot silently drift.
2. Developer fallback: if the Lean binary has not been built, the backend can fall
   back to this engine. Scores produced this way are labelled ``engine=python-reference``
   (not formally verified) in API responses and in the UI.

Contract (all numbers are integers; values are micro units = value x 10^6):

request  = {op: "score", as_of, domains[], catalog[], observations[]}
         | {op: "normalize", catalog[], items[]}
"""

from __future__ import annotations

from typing import Any

ENGINE_VERSION = "1.0.0"
DAY = 86_400
FUTURE_TOLERANCE = DAY  # readings up to 1 day in the future (timezone skew) are accepted

POINTS = {"optimal": 100, "suboptimal": 75, "out_of_range": 40, "critical": 0}


def round_div(a: int, b: int) -> int:
    """Integer division rounding half away from zero (b > 0)."""
    if b <= 0:
        raise ValueError("divisor must be positive")
    if a >= 0:
        return (2 * a + b) // (2 * b)
    return -((-2 * a + b) // (2 * b))


def apply_factor(mantissa: int, exponent: int, value: int) -> int:
    return round_div(value * mantissa, 10**exponent)


def in_range(r: dict[str, int | None], v: int) -> bool:
    lo, hi = r.get("lo"), r.get("hi")
    return (lo is None or lo <= v) and (hi is None or v <= hi)


def critical_side(spec: dict[str, Any], v: int) -> str | None:
    c = spec["critical"]
    if c.get("lo") is not None and v < c["lo"]:
        return "low"
    if c.get("hi") is not None and v > c["hi"]:
        return "high"
    return None


def classify(spec: dict[str, Any], v: int) -> str:
    if critical_side(spec, v) is not None:
        return "critical"
    if in_range(spec["optimal"], v):
        return "optimal"
    if in_range(spec["reference"], v):
        return "suboptimal"
    return "out_of_range"


def direction(spec: dict[str, Any], v: int) -> str:
    side = critical_side(spec, v)
    if side is not None:
        return side
    o = spec["optimal"]
    if o.get("lo") is not None and v < o["lo"]:
        return "low"
    if o.get("hi") is not None and v > o["hi"]:
        return "high"
    return "in_range"


def find_spec(catalog: list[dict[str, Any]], metric_id: str) -> dict[str, Any] | None:
    for s in catalog:
        if s["id"] == metric_id:
            return s
    return None


def normalize_one(catalog: list[dict[str, Any]], metric_id: str, unit: str, value: int) -> dict[str, Any]:
    spec = find_spec(catalog, metric_id)
    if spec is None:
        return {"ok": False, "normalized_value": None, "unit": None, "error": "unknown_metric"}
    for c in spec["conversions"]:
        if c["unit"] == unit:
            return {
                "ok": True,
                "normalized_value": apply_factor(c["mantissa"], c["exponent"], value),
                "unit": spec["canonical_unit"],
                "error": None,
            }
    return {"ok": False, "normalized_value": None, "unit": None, "error": "unit_not_convertible"}


def _key_le(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """(effective_at, id) lexicographic <= ."""
    return a["t"] < b["t"] or (a["t"] == b["t"] and a["id"] <= b["id"])


def score(req: dict[str, Any]) -> dict[str, Any]:
    as_of: int = req["as_of"]
    catalog = req["catalog"]
    domains: list[str] = req["domains"]
    observations = req["observations"]

    resolved: list[dict[str, Any]] = []  # every observation with a known metric + convertible unit
    excluded: list[dict[str, str]] = []
    safety: list[dict[str, Any]] = []
    scoring: list[dict[str, Any]] = []

    for o in observations:
        n = normalize_one(catalog, o["metric_id"], o["unit"], o["value"])
        if not n["ok"]:
            excluded.append({"observation_id": o["id"], "reason": n["error"]})
            continue
        spec = find_spec(catalog, o["metric_id"])
        assert spec is not None
        r = {"id": o["id"], "obs": o, "spec": spec, "v": n["normalized_value"], "t": o.get("effective_at")}
        resolved.append(r)
        side = critical_side(spec, r["v"])
        if side is not None:
            safety.append(
                {"observation_id": o["id"], "metric_id": spec["id"], "normalized_value": r["v"], "side": side}
            )
        t = r["t"]
        if o["review_status"] != "approved":
            excluded.append({"observation_id": o["id"], "reason": "not_approved"})
        elif t is None or t > as_of + FUTURE_TOLERANCE:
            excluded.append({"observation_id": o["id"], "reason": "invalid_timestamp"})
        elif t + spec["validity_days"] * DAY < as_of:
            excluded.append({"observation_id": o["id"], "reason": "expired"})
        elif spec["diagnostic_only"]:
            excluded.append({"observation_id": o["id"], "reason": "diagnostic_only"})
        else:
            scoring.append(r)

    picked = [
        r
        for r in scoring
        if all(_key_le(r2, r) for r2 in scoring if r2["spec"]["id"] == r["spec"]["id"])
    ]
    picked_ids = {r["id"] for r in picked}
    superseded = {r["id"] for r in scoring if r["id"] not in picked_ids}
    # keep excluded in input order
    order = {o["id"]: i for i, o in enumerate(observations)}
    excluded.extend({"observation_id": i, "reason": "superseded"} for i in superseded)
    excluded.sort(key=lambda e: order[e["observation_id"]])

    biomarkers = []
    for r in picked:
        st = classify(r["spec"], r["v"])
        biomarkers.append(
            {
                "observation_id": r["id"],
                "metric_id": r["spec"]["id"],
                "domain": r["spec"]["domain"],
                "normalized_value": r["v"],
                "unit": r["spec"]["canonical_unit"],
                "status": st,
                "direction": direction(r["spec"], r["v"]),
                "points": POINTS[st],
                "weight": max(1, r["spec"]["weight"]),
            }
        )

    domain_scores = []
    for d in domains:
        items = [b for b in biomarkers if b["domain"] == d]
        if not items:
            continue  # missing data is never imputed as zero
        total_w = sum(b["weight"] for b in items)
        domain_scores.append(
            {"domain": d, "score": round_div(sum(b["points"] * b["weight"] for b in items), total_w), "count": len(items)}
        )

    youth = (
        round_div(sum(d["score"] for d in domain_scores), len(domain_scores)) if domain_scores else None
    )

    return {
        "engine": "python-reference",
        "engine_version": ENGINE_VERSION,
        "youth_score": youth,
        "domains": domain_scores,
        "biomarkers": biomarkers,
        "contributing_observation_ids": [b["observation_id"] for b in biomarkers],
        "excluded": excluded,
        "safety_flags": safety,
    }


def normalize(req: dict[str, Any]) -> dict[str, Any]:
    return {
        "engine": "python-reference",
        "engine_version": ENGINE_VERSION,
        "results": [normalize_one(req["catalog"], i["metric_id"], i["unit"], i["value"]) for i in req["items"]],
    }


def run(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op")
    if op == "score":
        return score(req)
    if op == "normalize":
        return normalize(req)
    raise ValueError(f"unknown op {op!r}")
