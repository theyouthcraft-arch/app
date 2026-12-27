# YouthCraft Health Platform — AI Decision & Handoff Log

> **Purpose:** Keep this file updated after major milestones so any AI model resuming work (including after quota/rate-limit switches) immediately understands the architecture, conventions, what is done, and what remains.

**Last updated:** 2026-12-27 (Milestone 1 in progress)  
**Active RFC:** `References/YouthCraft Health Platform RFC.pdf` (gitignored — contains personal health PDFs / PHI, never commit `References/`).

---

## Key Architectural Decisions

1. **Monorepo layout (local-first, zero-Docker default)**
   - `core-lean/` — Formally verified Lean 4 (`v4.37.1`, core stdlib only, no Mathlib) scoring & UCUM unit conversion core compiled to native binary `core-lean/.lake/build/bin/youthcraft-core`.
   - `backend/` — FastAPI + SQLAlchemy 2.0 + Pydantic v2 + SQLite (default local DB, `YC_DATABASE_URL` accepts Postgres). Uses a Python venv at `backend/.venv/`.
   - `packages/core/` — Shared TypeScript types / API client (for React Web now and React Native/Expo in Milestone 4).
   - `apps/web/` — React 19 + TypeScript + Vite + Tailwind CSS + TanStack Query (uses npm workspaces since `pnpm` is not installed on this machine).
   - Note: `docker`, `psql`, `redis-server`, `tesseract` are **not** installed locally. We therefore provide local-first equivalents behind clean boundaries:
     - **SQLite (WAL mode)** instead of PostgreSQL (swappable via `YC_DATABASE_URL`).
     - **Encrypted local blob store** (AES-256-GCM using `cryptography`) instead of S3+KMS.
     - **Durable DB-backed `jobs` table + in-process background worker** (with optional separate `python -m app.worker` process) instead of Celery+Redis.
     - **Text-layer PDF extraction (`pdfplumber`)** with Indian lab alias dictionary + optional Gemini zero-data-retention multimodal LLM fallback (only when `YC_GEMINI_API_KEY` is set and user consents). Note: most sample PDFs in `References/` have clean text layers (`pdftotext`/`pdfplumber`); `Tata_Medical_Report.pdf` is partially garbled/image-based and tests the low-confidence / warning / review queue path.

2. **Integer micro-units scoring contract**
   - All numeric values sent to the scoring engine are integers in *micro-units* (`value * 10^6`). Conversion factors are `(mantissa, exponent)` so `canonical = value * mantissa / 10^exponent`.
   - Timestamps are Unix seconds (int) with a 1-day future tolerance (`FUTURE_TOLERANCE = 86400`) for timezone skew.
   - Rounding is half-away-from-zero (`roundDiv`).
   - `backend/app/catalog/biomarkers.json` is the **single source of truth** for the v1 activated subset (~40 Indian preventive lab biomarkers), aliases, canonical UCUM units, conversions, optimal/reference/critical/plausible ranges, validity days, weights, `diagnostic_only`, and insight copy.
   - `backend/app/scoring/reference.py` is the Python reference mirror of `core-lean/YouthCraft/*.lean`. Both must produce identical JSON semantics (differing only in `"engine": "lean4"` vs `"python-reference"`).
   - When the Lean binary is built, `YC_SCORING_ENGINE=auto` selects it; otherwise it falls back to `python-reference` and labels responses clearly.

3. **Immutable Observations & Provenance (RFC §1.2)**
   - `observations` rows are **never mutated in place**. Approvals, edits, and retractions append a new revision with `supersedes_id` pointing to the prior row.
   - Raw PDFs are stored encrypted on disk with SHA-256 deduplication per user (`uq_lab_reports_user_sha256`).
   - Every observation carries `raw_payload_reference`, raw `value` + `unit_source`, normalized `value_normalized` + `unit_normalized`, ISO 8601 `effective_start_datetime` with offset, `timezone`, `status`, `quality_flags`, and `review_status`.

4. **Lean 4 Core Proofs (no `sorry`, no `axiom`, no `native_decide`)**
   - `ConvertibleUnit m u : Prop` enforces type-safe conversions.
   - Scoring pipeline is expressed as `filter` / `filterMap` / `map` chains so theorems prove properties directly against the functions invoked by `Main.lean`:
     - `score_inputs_approved`
     - `diagnostic_only_never_scored`
     - `expired_excluded`
     - `unit_safety` / `normalize_none_iff`
     - `critical_always_flagged` (regardless of review status!)
     - `critical_scores_zero`
     - `missing_not_imputed`
     - `at_most_one_per_metric`

5. **Security & Auth**
   - Email + password (Argon2id via `argon2-cffi`) with JWT access tokens + rotating refresh sessions (stored hashed).
   - Optional Google OAuth ID-token sign-in when `YC_GOOGLE_CLIENT_ID` is set.
   - Append-only `consent_records` table tracking explicit user consent (and optional LLM fallback consent).
   - Seed personas marked `is_seed_persona = true` so reviewers can explore the dashboard immediately without uploading PDFs.

6. **Git conventions**
   - Atomic commits on `main` capturing each logical piece of work.
   - `References/`, `backend/data/`, `backend/.venv/`, `node_modules/`, `core-lean/.lake/` are all gitignored.

---

## Machine Environment Notes
- OS: Linux (Pop!_OS 24.04, x86_64)
- Python: `3.12.3` (`backend/.venv` already populated with FastAPI, SQLAlchemy, Alembic, Pydantic v2, PyJWT, argon2-cffi, cryptography, pdfplumber, httpx, google-auth, pytest, hypothesis)
- Node: `v18.19.1`, npm: `9.2.0` (`pnpm` is missing)
- Lean: `4.37.1` installed via elan at `~/.elan/bin` (`lean`, `lake`)

---

## Current Status & Handoff Checklist

- [x] **Repo & git init**, `.gitignore`, `backend/requirements*.txt`, `backend/.venv/` (commit `dbdd141`)
- [x] **Biomarker catalog & Python reference scoring engine** (`backend/app/catalog/`, `backend/app/scoring/reference.py`)
- [x] **Backend config, DB & SQLAlchemy models** (`backend/app/config.py`, `backend/app/db.py`, `backend/app/models.py`)
- [ ] **Lean 4 verified core** (`core-lean/` — `Types.lean`, `Units.lean`, `Scoring.lean` exist; finish `Json.lean`, `Theorems.lean`, `Main.lean`, `fixtures/`, `scripts/parity_check.py`, build & verify parity)
- [ ] **Backend services & API**:
  - `security.py` (Argon2id, JWT, refresh sessions, encrypted blob storage)
  - `scoring/engine.py` (Lean subprocess runner + fallback + audit `ScoreRun`)
  - `parser/` (Indian lab PDF text extractor, alias matcher, unit/date/lab detector, optional LLM fallback)
  - `worker.py` (durable DB job queue runner)
  - `schemas.py`, `seed.py`, `routers/` (auth, profile/consent, catalog, lab_reports, observations, score, connections stub), `main.py`
- [ ] **Frontend (`packages/core` + `apps/web`)**:
  - Auth & onboarding (signup/login + consent + baseline profile + demo persona sign-in)
  - PDF upload + live polling status
  - Side-by-side Review Queue (Figure 1 of RFC) with inline PDF preview & confidence highlights
  - Manual entry form (`POST /api/v1/observations`)
  - Youth Score & Byomap-style insights Dashboard (Figure 2 of RFC) with domain breakdown, provenance drawer, critical safety banners, and observation correction modal
- [ ] **Verification**: pytest suite, Lean proof build, parity check (fixtures + 500 random), end-to-end parsing of real sample PDFs in `References/`
- [ ] **README.md**: clear instructions to host and test locally on a laptop
