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

6. **UI Branding & Product Reference**
   - Reference site: **https://theyouthcraft-arch.github.io/yc/** (*"Craft a Younger You. Gain Life Days."*)
   - Brand tokens: cream `#fbfaf5`, ink `#17332d`, muted `#5b706a`, green `#176b55` / dark `#104c3e`, mint `#e8f5ee`, lime `#d9f36a`, border `#dce8e1`, forest gradient score card `linear-gradient(140deg,#174f40,#1e8063)`.
   - **Strict UI Rule:** Never mention **Lean / Lean 4**, **Python Reference**, or internal verification/engine implementation details anywhere in the user-facing UI. Those are strictly for internal development, testing, and audit APIs.

7. **Git conventions**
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
- [x] **Biomarker catalog & Python reference scoring engine** (`backend/app/catalog/`, `backend/app/scoring/reference.py`) (commit `16e8dab`)
- [x] **Backend config, DB & SQLAlchemy models** (`backend/app/config.py`, `backend/app/db.py`, `backend/app/models.py`) (commit `58d1cf3`)
- [x] **Lean 4 verified core** (`core-lean/` — all proofs compile with zero `sorry`/`axiom`/`native_decide`; 6 deterministic + 500 random parity checks pass) (commit `296d86c`)
- [x] **Backend services & API**: `security.py`, `schemas.py`, `scoring/engine.py`, `seed.py`, `parser/`, `worker.py`, `routers/`, `main.py`, `tests/test_api.py` (6/6 pytest passing against Lean 4 binary) (commits `11400de`, `7128c4a`, `f197406`)
- [x] **Frontend (`packages/core` + `apps/web`)**: Auth/consent/demo personas, Dashboard (RFC Fig 2) with critical banners, provenance modal & immutable correction, Upload & side-by-side Review Queue (RFC Fig 1), Manual Entry, Account/Profile/Consent. Built cleanly via `npm run build`.
- [x] **README.md**: clear instructions to host and test locally on a laptop.

### Notable Bugs Caught & Fixed During M1
- **JWT expiry timezone bug:** `datetime.utcnow()` (naive) `.timestamp()` used local IST (+05:30) so tokens expired immediately. Fixed in `backend/app/security.py` to use `datetime.now(UTC)`.
- **Thyrocare technology column leak:** Trailing `PHOTOMETRY`/`CALCULATED` lowered match confidence from 95 → 72. Fixed with `_strip_trailing_tech()` in `backend/app/parser/lab_pdf.py` and widened lab-name detection to 40k chars (catching Tata 1mg Smart Reports).

### Next Steps (Milestone 2)
- Android companion sync app built in `apps/mobile/` (React Native/Expo dev build, Tier 1+2 Health Connect metrics gracefully gated, Scorecard + Mission auto-fill, Settings + view/edit synced data on both mobile and web, APK-first via EAS Build). See [docs/plans/android-sync-plan.md](docs/plans/android-sync-plan.md).
- Next: generate first APK via `cd apps/mobile && eas build -p android --profile preview` (note: local JDK/Android SDK not installed on this laptop), add Android WorkManager background sync & `getChangesToken` incremental deltas, and add source precedence rules when both phone and watch report overlapping metrics.
- Cloud wearable OAuth2 adapters (`POST /api/v1/connections/{provider}/authorize`, `/sync`, `DELETE /connections/{id}` — currently returning `501` stubs in `backend/app/routers/core.py`).
- Metric-level source precedence rules in `core-lean/`.
- Expand from Phase 0 (12 Quick Screen questions, 51 missions) to full 200-question baseline when the full question bank JSON is added.

### Reference Website Feature Parity (Added after M1)
- Integrated Phase 0 **Quick Screen** (`backend/app/catalog/quick_screen.json`, 12 questions across 5 categories, Life-days loss & reclaimable estimates, scientific DOI links, `I'm in!` commitments).
- Integrated **Missions** (`backend/app/catalog/missions.json`, 51 action steps across Daily/Weekly/Monthly/Quarterly/Event-based rhythms, 232 feedback messages, check-ins, `Excellent`/`Good`/`Needs action`/`Logged` ratings, progress bars toward Done & Dusted).
- Integrated **Done & Dusted** (Claimed Life-days + Not relevant + one-tap restore) and unified **Scorecard** (`Potential loss`, `Still to claim`, `Claimed Life-days`, `Life-years gained = Claimed / 365.25`) alongside the Blood Report Youth Score.
- Backend API: `/api/v1/journey/*` (`backend/app/routers/journey.py`) backed by `QuickScreenAnswer`, `MissionCheckin`, and `MissionState` tables.
