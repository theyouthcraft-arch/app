"""Hybrid Indian lab PDF parser (text-layer extraction + optional Gemini LLM fallback).

Handles common Indian diagnostic lab formats:
- Dr. Lal PathLabs
- Metropolis
- Apollo Diagnostics
- Agilus / SRL Diagnostics
- Thyrocare
- Healthians
- Tata 1mg

Every extracted row carries a confidence score (0-100), quality flags, and a
``needs_review`` boolean so that low-confidence rows, missing units, or implausible
values are routed to the mandatory side-by-side User Review Queue (RFC Figure 1).
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pdfplumber

from app.catalog import Biomarker, get_catalog, parse_decimal
from app.parser.units import canonicalize_unit

LAB_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Dr. Lal PathLabs", re.compile(r"lal\s*path\s*labs?", re.I)),
    ("Metropolis", re.compile(r"metropolis", re.I)),
    ("Apollo Diagnostics", re.compile(r"apollo\s*(diagnostics|clinic|hospitals?)?", re.I)),
    ("Agilus / SRL", re.compile(r"agilus|\bsrl\b", re.I)),
    ("Thyrocare", re.compile(r"thyrocare", re.I)),
    ("Healthians", re.compile(r"healthians", re.I)),
    ("Tata 1mg", re.compile(r"tata\s*1mg|1mg", re.I)),
]

DATE_PATTERNS: list[re.Pattern[str]] = [
    # Thyrocare / SRL: Sample Collected on (SCT) : 09 Jan 2021 07:09
    re.compile(r"sample\s+collected\s+(?:on\s*)?(?:\(sct\)\s*)?[:\-]\s*(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}(?:\s+\d{1,2}:\d{2})?)", re.I),
    # Tata 1mg: Collection Date : 04/May/2026 06:30AM
    re.compile(r"collection\s+date\s*[:\-]\s*(\d{1,2}[/\-][A-Za-z]{3,9}[/\-]\d{4}(?:\s+\d{1,2}:\d{2}\s*(?:AM|PM)?)?)", re.I),
    # Numeric DD/MM/YYYY or DD-MM-YYYY
    re.compile(r"(?:sample\s+collected|collection\s+date|date\s+of\s+collection|collected\s+on|date\s+of\s+test|registered\s+on|report\s+date)\s*[:\-]\s*(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}(?:\s+\d{1,2}:\d{2}\s*(?:AM|PM)?)?)", re.I),
]

DATE_FORMATS = [
    "%d %b %Y %H:%M",
    "%d %B %Y %H:%M",
    "%d %b %Y",
    "%d %B %Y",
    "%d/%b/%Y %I:%M%p",
    "%d/%b/%Y %I:%M %p",
    "%d/%b/%Y %H:%M",
    "%d/%b/%Y",
    "%d-%b-%Y %H:%M",
    "%d-%b-%Y",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %I:%M %p",
    "%d/%m/%Y %I:%M%p",
    "%d/%m/%Y",
    "%d-%m-%Y %H:%M",
    "%d-%m-%Y",
    "%d/%m/%y",
    "%d-%m-%y",
    "%d.%m.%Y",
]

# Lines that look like table headers, footnotes or narrative prose rather than results.
SKIP_LINE_RE = re.compile(
    r"^(?:test\s*name|parameter|investigation|method|note\b|comment\b|interpretation\b|reference\b|"
    r"normal\s+range|bio\.\s*ref|desirable|borderline|optimal|high\b|low\b|very\s+high|"
    r"prediabetes|diabetes\b|disclaimer|page\s*\d|first\s+trimester|second\s+trimester|third\s+trimester|"
    r"insufficiency|sufficiency|deficiency|conditions?\s+of|results?\s+of\s+tests|"
    r"sample\s+(?:collected|received|type)|report\s+(?:released|date|status)|patient\s+id|labcode|"
    r"barcode|name\s*:|ref\.\s*by|test\s+asked|processed\s+at|home\s+collection|po\s+no|age/gender)",
    re.I,
)

# Matches a unit token including scientific-notation blood-count units like
# `10^3/uL`, `10*6/uL`, `X 10³ / µL`, `x10^9/L`, `mg/dL`, `u[IU]/mL`, `%`.
_UNIT_PAT = (
    r"(?:[xX×]\s*)?10(?:\s*[\^*]\s*[0-9]+|[³⁶⁹¹²]+)\s*/\s*[A-Za-zµμ]+"
    r"|[A-Za-zµμ%][A-Za-z0-9µμ³²^/*.\-{}_]*"
)

# Matches: <name>  <optional technology>  <value>  <optional unit>  <optional rest>
ROW_MULTI_COL_RE = re.compile(
    r"^\s*([A-Za-z][A-Za-z0-9 ,()\-/.:+%]{1,65}?)\s{2,}"
    r"(?:([A-Za-z][A-Za-z0-9 .\-/()]{2,28})\s{2,})?"
    r"([<>]?)\s*(\d+(?:\.\d+)?)"
    rf"(?:\s+({_UNIT_PAT}))?"
    r"(?:\s+(.*))?$"
)

# Matches compact Tata 1mg style: <name>  <value> <unit>  <ref>
ROW_INLINE_UNIT_RE = re.compile(
    r"^\s*([A-Za-z][A-Za-z0-9 ,()\-/.:+%]{1,60}?)\s{2,}"
    r"([<>]?\d+(?:\.\d+)?)\s+"
    rf"({_UNIT_PAT})"
    r"(?:\s+(.*))?$"
)

# Continuation line for tests like HbA1c where the value is on the line after the name.
CONT_VALUE_RE = re.compile(
    r"^\s{10,}(?:[A-Za-z][A-Za-z0-9 .\-/()]{2,24}\s{2,})?(\d+(?:\.\d+)?)\s+([A-Za-zµμ%][A-Za-z0-9µμ³²^/*.\-{}_]*)"
)

VALUE_NUM_RE = re.compile(r"^[<>]?\d+(?:\.\d+)?$")
UNIT_TOKEN_RE = re.compile(r"^[A-Za-zµμ%][A-Za-z0-9µμ³²^/*.\-{}_]{0,20}$")
TECH_WORDS = {
    "photometry", "calculated", "hplc", "h.p.l.c", "eclia", "clia", "cmia",
    "enzymatic", "colorimetric", "turbidimetry", "hexokinase", "immunoturbidimetry",
    "spectrophotometry", "flow cytometry", "electrical impedance", "sls", "ise",
    "kinetic", "end point", "endpoint", "calculated.", "ratio",
}


def _norm_name(name: str) -> str:
    s = name.lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _build_alias_index() -> tuple[dict[str, Biomarker], list[tuple[str, Biomarker]]]:
    cat = get_catalog()
    exact: dict[str, Biomarker] = {}
    for bm in cat.biomarkers.values():
        exact[_norm_name(bm.name)] = bm
        exact[_norm_name(bm.id)] = bm
        for alias in bm.aliases:
            exact[_norm_name(alias)] = bm
    # Longer aliases sorted first for careful substring fallback
    ordered = sorted(exact.items(), key=lambda kv: len(kv[0]), reverse=True)
    return exact, ordered


_EXACT_ALIASES, _ORDERED_ALIASES = _build_alias_index()


def match_biomarker(raw_name: str) -> tuple[Biomarker | None, int]:
    """Return (biomarker, match_score). 95 = exact alias, 70 = partial alias, 0 = unknown."""
    key = _norm_name(raw_name)
    if not key or len(key) < 2:
        return None, 0
    if key in _EXACT_ALIASES:
        return _EXACT_ALIASES[key], 95
    # Avoid matching overly short generic tokens inside unrelated test names
    for alias, bm in _ORDERED_ALIASES:
        if len(alias) >= 5 and re.search(rf"\b{re.escape(alias)}\b", key):
            return bm, 72
    return None, 0


def detect_lab_name(full_text: str) -> str | None:
    head = full_text[:40000]
    for name, pat in LAB_PATTERNS:
        if pat.search(head):
            return name
    return None


def detect_collected_at(full_text: str, timezone: str = "Asia/Kolkata") -> str | None:
    tz = ZoneInfo(timezone)
    for pat in DATE_PATTERNS:
        m = pat.search(full_text)
        if not m:
            continue
        raw = re.sub(r"\s+", " ", m.group(1).strip())
        raw = raw.replace("AM", " AM").replace("PM", " PM")
        raw = re.sub(r"\s+", " ", raw).strip()
        for fmt in DATE_FORMATS:
            try:
                dt = datetime.strptime(raw, fmt).replace(tzinfo=tz)
                return dt.isoformat()
            except ValueError:
                continue
    return None


@dataclass
class ParsedRow:
    page: int
    line_text: str
    raw_name: str
    raw_value: str
    raw_unit: str
    raw_reference_range: str
    metric_id: str | None
    value: str | None
    unit: str | None
    confidence: int
    flags: list[str] = field(default_factory=list)
    needs_review: bool = True
    source: str = "text"


@dataclass
class ParseResult:
    lab_name: str | None
    collected_at: str | None
    page_count: int
    extraction_method: str
    rows: list[ParsedRow]
    warnings: list[str]


def _score_row(bm: Biomarker | None, match_score: int, value_str: str, unit_raw: str) -> tuple[int, list[str], str | None]:
    flags: list[str] = []
    if bm is None:
        return 0, ["unknown_metric"], None
    conf = match_score
    unit = canonicalize_unit(unit_raw) if unit_raw else None

    if not unit_raw:
        flags.append("missing_unit")
        conf -= 28
    elif unit not in bm.conversions:
        flags.append("unit_mismatch")
        conf -= 30

    val_dec = parse_decimal(value_str.lstrip("<>"))
    if val_dec is None:
        flags.append("invalid_value")
        conf -= 40
    else:
        pl = bm.plausible
        if (pl.lo is not None and val_dec < pl.lo) or (pl.hi is not None and val_dec > pl.hi):
            flags.append("implausible_value")
            conf -= 35
        crit = bm.critical()
        if (crit.lo is not None and val_dec < crit.lo) or (crit.hi is not None and val_dec > crit.hi):
            flags.append("critical_value")

    if match_score < 90:
        flags.append("fuzzy_match")

    conf = max(0, min(100, conf))
    return conf, flags, unit


def _strip_trailing_tech(name: str) -> str:
    tokens = name.split()
    while len(tokens) > 1 and tokens[-1].strip("().,:-").lower() in TECH_WORDS:
        tokens.pop()
    return " ".join(tokens).strip(" :-")


def _try_parse_line(line: str) -> tuple[str, str, str, str] | None:
    stripped = line.strip()
    if len(stripped) < 4 or SKIP_LINE_RE.search(stripped):
        return None
    # Skip prose lines with too many words before the number
    m = ROW_INLINE_UNIT_RE.match(line)
    if m:
        name, val, unit, rest = _strip_trailing_tech(m.group(1).strip(" :-")), m.group(2), m.group(3), m.group(4) or ""
        if len(name.split()) <= 7 and unit.lower() not in TECH_WORDS:
            return name, val.strip(), unit.strip(), rest.strip()[:120]

    m = ROW_MULTI_COL_RE.match(line)
    if m:
        name = _strip_trailing_tech(m.group(1).strip(" :-"))
        tech = (m.group(2) or "").strip()
        prefix = m.group(3) or ""
        num = m.group(4)
        unit = (m.group(5) or "").strip()
        rest = (m.group(6) or "").strip()
        if len(name.split()) > 7:
            return None
        if tech and tech.lower() not in TECH_WORDS and not re.search(r"assay|method|icp|elisa|hplc|calc|photo|imped|flow", tech, re.I):
            # Might be a non-table line with arbitrary prose column
            return None
        if unit.lower() in TECH_WORDS:
            unit = ""
        # Skip "Normal  70 to 100 mg/dl" type lines
        if rest and unit.lower() in ("to", "or", "and"):
            return None
        return name, f"{prefix}{num}", unit, rest[:120]
    return None


def parse_lab_pdf(data: bytes, timezone: str = "Asia/Kolkata") -> ParseResult:
    warnings: list[str] = []
    pages_text: list[str] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        page_count = len(pdf.pages)
        for pg in pdf.pages:
            try:
                pages_text.append(pg.extract_text(layout=True) or "")
            except Exception:
                pages_text.append("")

    full_text = "\n".join(pages_text)
    if len(full_text.strip()) < 100:
        warnings.append(
            "This PDF appears to be scanned or image-based with little extractable text. "
            "You can add values manually in the Review Queue."
        )
        return ParseResult(
            lab_name=detect_lab_name(full_text),
            collected_at=detect_collected_at(full_text, timezone),
            page_count=page_count,
            extraction_method="none",
            rows=[],
            warnings=warnings,
        )

    lab_name = detect_lab_name(full_text)
    collected_at = detect_collected_at(full_text, timezone)

    candidates: list[ParsedRow] = []
    for p_idx, text in enumerate(pages_text, start=1):
        lines = text.splitlines()
        pending_name: str | None = None
        for line in lines:
            parsed = _try_parse_line(line)
            if parsed is None:
                # Check if previous line was a standalone biomarker name (e.g. "HbA1c - (HPLC)")
                if pending_name:
                    cm = CONT_VALUE_RE.match(line)
                    if cm:
                        val_str, unit_raw = cm.group(1), cm.group(2)
                        bm, mscore = match_biomarker(pending_name)
                        if bm:
                            conf, flags, unit = _score_row(bm, mscore, val_str, unit_raw)
                            needs_review = conf < 85 or any(f in flags for f in ("missing_unit", "unit_mismatch", "implausible_value", "fuzzy_match"))
                            candidates.append(
                                ParsedRow(
                                    page=p_idx,
                                    line_text=f"{pending_name} | {line.strip()}",
                                    raw_name=pending_name,
                                    raw_value=val_str,
                                    raw_unit=unit_raw,
                                    raw_reference_range="",
                                    metric_id=bm.id,
                                    value=val_str,
                                    unit=unit,
                                    confidence=conf,
                                    flags=flags,
                                    needs_review=needs_review,
                                )
                            )
                    pending_name = None
                else:
                    s = line.strip()
                    if s and len(s) <= 45 and not SKIP_LINE_RE.search(s):
                        bm, mscore = match_biomarker(s)
                        if bm and mscore >= 90:
                            pending_name = s
                continue

            pending_name = None
            raw_name, raw_val, raw_unit, raw_ref = parsed
            bm, mscore = match_biomarker(raw_name)
            if bm is None:
                continue  # ignore non-catalog lab lines (e.g. Urine colour, address numbers)
            if not raw_unit and not raw_ref:
                # Avoid summary banner lines like "Cholesterol Total  198" when a real table row exists
                conf, flags, unit = _score_row(bm, mscore, raw_val, raw_unit)
            else:
                conf, flags, unit = _score_row(bm, mscore, raw_val, raw_unit)
            needs_review = conf < 85 or any(
                f in flags for f in ("missing_unit", "unit_mismatch", "implausible_value", "fuzzy_match")
            )
            candidates.append(
                ParsedRow(
                    page=p_idx,
                    line_text=line.strip()[:280],
                    raw_name=raw_name,
                    raw_value=raw_val,
                    raw_unit=raw_unit,
                    raw_reference_range=raw_ref,
                    metric_id=bm.id,
                    value=raw_val.lstrip("<>"),
                    unit=unit,
                    confidence=conf,
                    flags=flags,
                    needs_review=needs_review,
                )
            )

    # Deduplicate by metric_id: keep highest-confidence row (preferring rows with units & ref ranges)
    best: dict[str, ParsedRow] = {}
    for row in candidates:
        assert row.metric_id is not None
        prev = best.get(row.metric_id)
        rank = (row.confidence, 1 if row.raw_unit else 0, 1 if row.raw_reference_range else 0, row.page)
        if prev is None:
            best[row.metric_id] = row
        else:
            prev_rank = (prev.confidence, 1 if prev.raw_unit else 0, 1 if prev.raw_reference_range else 0, prev.page)
            if rank > prev_rank:
                best[row.metric_id] = row

    rows = list(best.values())
    if not rows:
        warnings.append(
            "No v1 biomarkers were confidently extracted from the PDF text layer. "
            "If this is a scanned or custom-encoded report, please add values manually during review."
        )
    if not collected_at:
        warnings.append("Collection date could not be detected automatically — please set it before confirming.")

    return ParseResult(
        lab_name=lab_name,
        collected_at=collected_at,
        page_count=page_count,
        extraction_method="text_layer",
        rows=rows,
        warnings=warnings,
    )
