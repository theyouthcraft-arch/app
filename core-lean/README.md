# `youthcraft-core` — Formally Verified Lean 4 Scoring Core

This directory contains the Lean 4 (`v4.37.1`, core stdlib only) functional core for the YouthCraft Health Platform.

## Verified Clinical Invariants (`YouthCraft/Theorems.lean`)

All proofs are machine-checked without `sorry`, `axiom`, or `native_decide`:

- `score_inputs_approved` — Unapproved observations (`review_status != approved`) can never enter the Youth Score.
- `diagnostic_only_never_scored` — `diagnostic_only` biomarkers never contribute to the score.
- `expired_excluded` — Every scored observation has a valid timestamp within future tolerance and is not expired.
- `unit_safety` — Every scored observation resolved to a known metric with a convertible unit (`ConvertibleUnit`).
- `critical_always_flagged` — Any resolved observation crossing a critical threshold emits a safety flag regardless of review status or timestamp.
- `critical_scores_zero` — Critical values always classify as `critical` and score `0` points.
- `missing_not_imputed` — Domains with no data return `none` (never imputed as zero); an empty domain list yields `youthScore = none`.

## Build

```bash
cd core-lean
lake build
```

Output binary: `core-lean/.lake/build/bin/youthcraft-core`.

## Parity Check against Python Reference

```bash
backend/.venv/bin/python core-lean/scripts/parity_check.py
```
