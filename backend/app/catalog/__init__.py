"""Biomarker catalog loading and per-user resolution.

The catalog JSON (``biomarkers.json``) is the single source of truth for metric ids,
canonical UCUM units, unit conversion factors, ranges and critical thresholds. It is
consumed by the PDF parser (aliases), the scoring engines (resolved ranges) and the
web client (names, units, insight copy).

All numeric values handed to the scoring engines are integers in *micro units*
(value x 10^6) so that the Lean 4 core and the Python reference engine perform
bit-identical integer arithmetic.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from typing import Any

MICRO = 1_000_000
CATALOG_PATH = Path(__file__).with_name("biomarkers.json")


def to_micro(value: str | int | float | Decimal) -> int:
    """Convert a decimal value to integer micro units (half away from zero)."""
    d = value if isinstance(value, Decimal) else Decimal(str(value))
    return int((d * MICRO).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def from_micro(value: int) -> Decimal:
    return (Decimal(value) / MICRO).normalize()


def micro_to_str(value: int) -> str:
    d = from_micro(value)
    s = format(d, "f")
    return s


def parse_decimal(text: str) -> Decimal | None:
    try:
        d = Decimal(text.strip())
    except (InvalidOperation, AttributeError):
        return None
    if not d.is_finite():
        return None
    return d


def factor_parts(factor: str) -> tuple[int, int]:
    """Split a decimal factor string into (mantissa, exponent): factor = mantissa / 10^exponent."""
    d = Decimal(factor).normalize()
    sign, digits, exp = d.as_tuple()
    if sign:
        raise ValueError("conversion factors must be positive")
    mantissa = int("".join(map(str, digits)))
    if exp >= 0:
        return mantissa * (10**exp), 0
    return mantissa, -exp


@dataclass(frozen=True)
class Range:
    lo: Decimal | None = None
    hi: Decimal | None = None

    def to_engine(self) -> dict[str, int | None]:
        return {
            "lo": to_micro(self.lo) if self.lo is not None else None,
            "hi": to_micro(self.hi) if self.hi is not None else None,
        }

    def as_text(self, unit: str) -> str:
        if self.lo is not None and self.hi is not None:
            return f"{self.lo}–{self.hi} {unit}"
        if self.hi is not None:
            return f"≤ {self.hi} {unit}"
        if self.lo is not None:
            return f"≥ {self.lo} {unit}"
        return "—"


def _range(raw: dict[str, Any] | None) -> Range:
    raw = raw or {}
    lo = raw.get("lo")
    hi = raw.get("hi")
    return Range(Decimal(lo) if lo is not None else None, Decimal(hi) if hi is not None else None)


def _resolve_range(raw: dict[str, Any] | None, sex: str | None) -> Range:
    """Resolve a possibly sex-specific range. Unknown sex -> widest (union) range."""
    raw = raw or {}
    if "male" in raw or "female" in raw:
        if sex in ("male", "female") and sex in raw:
            return _range(raw[sex])
        rs = [_range(raw[k]) for k in ("male", "female") if k in raw]
        los = [r.lo for r in rs]
        his = [r.hi for r in rs]
        lo = None if any(v is None for v in los) else min(los)  # type: ignore[type-var]
        hi = None if any(v is None for v in his) else max(his)  # type: ignore[type-var]
        return Range(lo, hi)
    return _range(raw)


@dataclass(frozen=True)
class Biomarker:
    id: str
    name: str
    domain: str
    unit: str
    conversions: dict[str, str]
    raw: dict[str, Any] = field(repr=False)

    @property
    def aliases(self) -> list[str]:
        return list(self.raw.get("aliases", []))

    @property
    def diagnostic_only(self) -> bool:
        return bool(self.raw.get("diagnostic_only", False))

    @property
    def weight(self) -> int:
        return int(self.raw.get("weight", 1))

    @property
    def validity_days(self) -> int:
        return int(self.raw.get("validity_days", 365))

    @property
    def plausible(self) -> Range:
        return _range(self.raw.get("plausible"))

    def optimal(self, sex: str | None) -> Range:
        return _resolve_range(self.raw.get("optimal"), sex)

    def reference(self, sex: str | None) -> Range:
        return _resolve_range(self.raw.get("reference"), sex)

    def critical(self) -> Range:
        return _range(self.raw.get("critical"))

    def label(self, direction: str) -> str | None:
        return (self.raw.get("labels") or {}).get(direction)

    def insight(self, key: str) -> str:
        return (self.raw.get("insights") or {}).get(key, "")

    def to_engine(self, sex: str | None) -> dict[str, Any]:
        """Serialise this biomarker into the engine's integer-only spec format."""
        convs = []
        for unit, factor in self.conversions.items():
            m, e = factor_parts(factor)
            convs.append({"unit": unit, "mantissa": m, "exponent": e})
        return {
            "id": self.id,
            "domain": self.domain,
            "canonical_unit": self.unit,
            "conversions": convs,
            "optimal": self.optimal(sex).to_engine(),
            "reference": self.reference(sex).to_engine(),
            "critical": self.critical().to_engine(),
            "validity_days": self.validity_days,
            "weight": self.weight,
            "diagnostic_only": self.diagnostic_only,
        }

    def to_public(self, sex: str | None) -> dict[str, Any]:
        opt, ref, crit = self.optimal(sex), self.reference(sex), self.critical()
        return {
            "id": self.id,
            "name": self.name,
            "domain": self.domain,
            "unit": self.unit,
            "units": list(self.conversions.keys()),
            "optimal": {"lo": _s(opt.lo), "hi": _s(opt.hi)},
            "reference": {"lo": _s(ref.lo), "hi": _s(ref.hi)},
            "critical": {"lo": _s(crit.lo), "hi": _s(crit.hi)},
            "diagnostic_only": self.diagnostic_only,
            "validity_days": self.validity_days,
        }


def _s(d: Decimal | None) -> str | None:
    return None if d is None else str(d)


@dataclass(frozen=True)
class Catalog:
    version: str
    domains: list[dict[str, str]]
    biomarkers: dict[str, Biomarker]

    def get(self, metric_id: str) -> Biomarker | None:
        return self.biomarkers.get(metric_id)

    @property
    def domain_ids(self) -> list[str]:
        return [d["id"] for d in self.domains]

    def domain_name(self, domain_id: str) -> str:
        for d in self.domains:
            if d["id"] == domain_id:
                return d["name"]
        return domain_id

    def engine_specs(self, sex: str | None) -> list[dict[str, Any]]:
        return [b.to_engine(sex) for b in self.biomarkers.values()]


def load_catalog(path: Path = CATALOG_PATH) -> Catalog:
    data = json.loads(path.read_text())
    bms: dict[str, Biomarker] = {}
    for raw in data["biomarkers"]:
        b = Biomarker(
            id=raw["id"],
            name=raw["name"],
            domain=raw["domain"],
            unit=raw["unit"],
            conversions=dict(raw["conversions"]),
            raw=raw,
        )
        if b.id in bms:
            raise ValueError(f"duplicate biomarker id {b.id}")
        if b.unit not in b.conversions or Decimal(b.conversions[b.unit]) != 1:
            raise ValueError(f"{b.id}: canonical unit must convert with factor 1")
        bms[b.id] = b
    return Catalog(version=data["version"], domains=data["domains"], biomarkers=bms)


@lru_cache(maxsize=1)
def get_catalog() -> Catalog:
    return load_catalog()
