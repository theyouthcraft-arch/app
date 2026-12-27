---
description: Strict privacy and PII/PHI protection rules for the YouthCraft repository. Always follow before writing, staging, committing, or pushing any file.
---

# No PII / PHI in Repository

This repository may have local personal health reports inside `References/` and runtime user data inside `backend/data/`. **Never** commit, stage, copy into code/tests/fixtures/docs, or push any personal information (PII), protected health information (PHI), or secrets to GitHub.

## Mandatory Rules

1. **Never stage or commit forbidden paths or files:**
   - `References/` (contains personal lab PDFs and reference docs)
   - `backend/data/` (local SQLite DB, encrypted blobs, `jwt.secret`, `storage.key`)
   - Any `*.pdf`, `*.db`, `*.db-*`, `*.enc`, `*.pem`, `*.key`, or `.env` file (except `.env.example` with placeholder values)
2. **Never copy real data from sample PDFs into tracked files:**
   - Do **not** put real names, emails, phone numbers, home addresses, dates of birth, patient IDs, lab visit IDs, barcode IDs, PAN/Aadhaar numbers, or verbatim personal test reports into code, tests, seed data, fixtures, comments, commit messages, or docs.
   - Do **not** put real personal names or emails even inside guardrail scripts or deny-lists committed to git.
   - When tests reference local sample PDFs under `References/`, load them dynamically and skip gracefully if absent (so CI works without PHI).
3. **Never commit secrets or tokens:**
   - No API keys, OAuth client secrets, JWT secrets, encryption keys, database credentials, or session tokens.
4. **Always run the safety check before committing or pushing:**
   ```bash
   bash scripts/check_no_pii.sh
   ```
   Also inspect `git status` and `git diff --cached --stat` before every `git commit`. Never run `git add -f` on ignored paths, and never push to a remote unless the user explicitly asks.
5. **If PII/PHI is ever accidentally staged or committed:**
   - Stop immediately and alert the user.
   - Do not push. Advise removing it from history before pushing (or rotating any leaked secrets).
