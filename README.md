# YouthCraft Health Platform — Milestone 1

A unified health data platform featuring user accounts, encrypted Indian lab PDF ingestion with a side-by-side Review Queue, manual entry, immutable observations with full provenance, and a **formally verified Lean 4 Youth Score engine**.

> For architecture rationale, local-first trade-offs, and AI handoff notes, see [DECISIONS.md](DECISIONS.md).

---

## Architecture Overview

| Layer | Directory | Tech |
| --- | --- | --- |
| **Verified Domain Core** | `core-lean/` | Lean 4 (`v4.37.1`, no Mathlib) compiled to native binary `youthcraft-core`. Machine-checked proofs for scoring eligibility, unit safety, critical-value escalation, and missing-value handling. |
| **Backend API** | `backend/` | FastAPI, SQLAlchemy 2.0, Pydantic v2, SQLite (WAL mode; swappable to Postgres via `YC_DATABASE_URL`), AES-256-GCM encrypted local blob store, DB-backed async job worker, `pdfplumber` Indian lab PDF parser. |
| **Shared Client Core** | `packages/core/` | Shared TypeScript types and API client (`@youthcraft/core`) ready for reuse in React Native (Milestone 4). |
| **Web Frontend** | `apps/web/` | React + TypeScript + Vite + Tailwind CSS + TanStack Query. |

---

## Prerequisites

- **Python 3.12+** (already configured at `backend/.venv/`)
- **Node.js 18+** and **npm**
- **Lean 4 (`elan` / `lake`)** — installed at `~/.elan/bin` (optional to run the app; if the binary is absent, the backend falls back to `python-reference` and clearly labels the badge in the UI).

---

## Quick Start (Host on Your Laptop)

### 1. Build the Lean 4 Verified Core (one-time)

```bash
export PATH="$HOME/.elan/bin:$PATH"
cd core-lean
lake build
lake build YouthCraft   # verifies all formal proofs in YouthCraft/Theorems.lean
cd ..
```

### 2. Start the Backend API (Terminal 1)

```bash
cd backend
source .venv/bin/activate
# First time only (if setting up on a fresh machine):
# python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt

uvicorn app.main:app --reload --port 8000
```

- API base: `http://127.0.0.1:8000`
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`
- Health check: `http://127.0.0.1:8000/healthz` (shows `"lean_core_available": true`)

On startup, the backend automatically creates the SQLite database in `backend/data/youthcraft.db`, seeds two demo personas (no real PHI), and starts the in-process background worker for async PDF parsing.

### 3. Start the Web Frontend (Terminal 2)

```bash
# From the repository root
npm install   # first time only
npm run dev
```

Open **`http://localhost:5173`** in your browser. Vite proxies `/api` and `/healthz` directly to `http://127.0.0.1:8000`.

---

## How to Test Milestone 1

1. **Instant Demo Personas**
   - On the sign-in screen, click **Arjun Mehta (Demo)** to see a 12-lab Youth Score with optimal/borderline insights, domain sub-scores, and full provenance.
   - Sign out (`Account` → `Sign Out`) and click **Ananya Rao (Demo)** to verify the **Critical Lab Value Safety Banner** (Hemoglobin `< 6.0 g/dL` and Potassium `> 6.5 mmol/L`).
2. **Create Your Own Account**
   - Switch to **Create Account**, provide email, password, biological sex, DOB, and accept the required health data processing consent.
3. **Upload a Real Indian Lab PDF (Side-by-Side Review Queue)**
   - Go to **Upload Report** and upload any PDF from your local `References/Annual Health Checkup-...` folder (e.g., Thyrocare, Healthians, Tata 1mg, or Agilus/SRL).
   - Watch the job poll asynchronously, then review the extracted rows side-by-side against the embedded original PDF.
   - Low-confidence / missing-unit rows are highlighted in amber. You can edit values/units, skip rows, or add missed rows before clicking **Confirm & Generate Score**.
   - Re-uploading the exact same PDF verifies **SHA-256 duplicate detection**.
   - Uploading a scanned/garbled PDF (such as `Tata_Medical_Report.pdf`) shows a clear warning and lets you enter rows manually while viewing the PDF.
4. **Manual Entry & Unit Conversion**
   - Go to **Manual Entry**, select **Fasting Glucose**, enter `5.0` with unit `mmol/L`, and save. It normalizes deterministically to `90.08 mg/dL`.
5. **Immutable Observation Corrections**
   - On the **Dashboard**, click **Correct** on any biomarker card to append a new revision (`v2`) with a reason without mutating history.

---

## Running Automated Verification

```bash
# 1. Lean 4 vs Python reference parity (6 edge cases + 500 randomized requests)
backend/.venv/bin/python core-lean/scripts/parity_check.py

# 2. Backend end-to-end tests (auth, consent, personas, unit conversion, PDF upload/confirm, Lean 4 scoring)
cd backend && PYTHONPATH=. .venv/bin/pytest -q && cd ..

# 3. Frontend typecheck & production build
npm run build
```

---

## Optional Environment Variables (`backend/.env`)

All variables are prefixed with `YC_`:

| Variable | Default | Description |
| --- | --- | --- |
| `YC_DATABASE_URL` | SQLite in `backend/data/` | Set to `postgresql+psycopg://...` to use Postgres |
| `YC_SCORING_ENGINE` | `auto` | `auto` (Lean if built, else Python), `lean`, or `python` |
| `YC_GOOGLE_CLIENT_ID` | *(empty)* | Enables Google OAuth ID-token sign-in |
| `YC_GEMINI_API_KEY` | *(empty)* | Optional zero-data-retention LLM fallback for scanned PDFs |
| `YC_MAX_UPLOAD_MB` | `20` | Maximum PDF upload size |
| `YC_RUN_WORKER_IN_PROCESS` | `true` | Set `false` to run `python -m app.worker` separately |
