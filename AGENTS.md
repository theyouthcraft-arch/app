# YouthCraft — Agent Guidelines

Read [DECISIONS.md](DECISIONS.md) before making architectural changes, and follow [.agents/rules/no-pii.md](.agents/rules/no-pii.md) strictly on every change.

## Core Rules

1. **No PII / PHI / Secrets in Git (Strict):**
   - Never stage, commit, quote into code/tests/docs/commit messages, or push anything from `References/`, `backend/data/`, `.env`, `*.pdf`, `*.db`, `*.enc`, or any real person's name, email, phone, address, patient ID, or credentials.
   - Run `bash scripts/check_no_pii.sh` before committing or pushing.
   - Never run `git push` unless explicitly requested by the user.
2. **No Internal Engine Terms in UI:**
   - Never mention **Lean / Lean 4**, **Python Reference**, or **UCUM** in user-facing UI strings (`apps/web/src/`). Those are internal implementation and verification details only.
3. **Brand Reference:**
   - Follow the YouthCraft design system from https://theyouthcraft-arch.github.io/yc/ (cream `#fbfaf5`, ink `#17332d`, green `#176b55`, mint `#e8f5ee`, lime `#d9f36a`, tagline *"Craft a Younger You. Gain Life Days."*).
4. **AI Handoff:**
   - Update [DECISIONS.md](DECISIONS.md) when making significant architectural decisions or completing a milestone so future models can resume cleanly.
5. **Verification:**
   - Backend: `cd backend && PYTHONPATH=. .venv/bin/pytest -q`
   - Frontend: `npm run build`
   - Scoring core (when modifying `core-lean/` or `backend/app/scoring/`): `lake build YouthCraft` and `backend/.venv/bin/python core-lean/scripts/parity_check.py`
