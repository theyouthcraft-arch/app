"""Unit string normalization from noisy Indian lab PDF text to canonical UCUM codes."""

from __future__ import annotations

import re

UNIT_ALIASES: dict[str, str] = {
    "mg/dl": "mg/dL",
    "mg/100ml": "mg/dL",
    "mg%": "mg/dL",
    "gm/dl": "g/dL",
    "g/dl": "g/dL",
    "g/l": "g/L",
    "gm/l": "g/L",
    "mg/l": "mg/L",
    "ug/dl": "ug/dL",
    "µg/dl": "ug/dL",
    "μg/dl": "ug/dL",
    "mcg/dl": "ug/dL",
    "ug/l": "ug/L",
    "µg/l": "ug/L",
    "μg/l": "ug/L",
    "ng/dl": "ng/dL",
    "ng/ml": "ng/mL",
    "pg/ml": "pg/mL",
    "mmol/l": "mmol/L",
    "umol/l": "umol/L",
    "µmol/l": "umol/L",
    "μmol/l": "umol/L",
    "nmol/l": "nmol/L",
    "pmol/l": "pmol/L",
    "meq/l": "meq/L",
    "u/l": "U/L",
    "iu/l": "U/L",
    "uiu/ml": "u[IU]/mL",
    "µiu/ml": "u[IU]/mL",
    "μiu/ml": "u[IU]/mL",
    "miu/ml": "u[IU]/mL",
    "mu/l": "m[IU]/L",
    "miu/l": "m[IU]/L",
    "%": "%",
    "fl": "fL",
    "mm/hr": "mm/h",
    "mm/h": "mm/h",
    "mm/1sthr": "mm/h",
    "mm/1sthour": "mm/h",
    "x10³/µl": "10*3/uL",
    "x10³/μl": "10*3/uL",
    "x10^3/µl": "10*3/uL",
    "x10^3/ul": "10*3/uL",
    "10^3/ul": "10*3/uL",
    "10*3/ul": "10*3/uL",
    "thou/mm3": "10*3/uL",
    "thou/ul": "10*3/uL",
    "thousand/ul": "10*3/uL",
    "10^9/l": "10*9/L",
    "10*9/l": "10*9/L",
    "/ul": "/uL",
    "/cumm": "/uL",
    "cells/cumm": "/uL",
    "x10^6/µl": "10*6/uL",
    "x10^6/μl": "10*6/uL",
    "x10^6/ul": "10*6/uL",
    "10^6/ul": "10*6/uL",
    "10*6/ul": "10*6/uL",
    "mill/mm3": "10*6/uL",
    "million/ul": "10*6/uL",
    "mil/ul": "10*6/uL",
    "10^12/l": "10*12/L",
    "10*12/l": "10*12/L",
    "lakhs/cumm": "10*5/uL",
    "lakh/cumm": "10*5/uL",
    "lakhs/ul": "10*5/uL",
    "ml/min/1.73": "mL/min/{1.73_m2}",
    "ml/min/1.73m2": "mL/min/{1.73_m2}",
    "ml/min/1.73m²": "mL/min/{1.73_m2}",
    "ml/min/{1.73_m2}": "mL/min/{1.73_m2}",
}


def canonicalize_unit(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = re.sub(r"\s+", "", raw.strip()).lower()
    cleaned = cleaned.replace("μ", "µ").replace("³", "^3").replace("²", "^2")
    cleaned = cleaned.replace("×", "x")
    # Try exact normalized lookup
    if cleaned in UNIT_ALIASES:
        return UNIT_ALIASES[cleaned]
    cleaned_ascii = cleaned.replace("µ", "u")
    if cleaned_ascii in UNIT_ALIASES:
        return UNIT_ALIASES[cleaned_ascii]
    # Preserve raw unit if it matches a canonical key ignoring case
    for k, v in UNIT_ALIASES.items():
        if k.replace("µ", "u").replace("³", "^3").replace("²", "^2") == cleaned_ascii:
            return v
    return raw.strip()
