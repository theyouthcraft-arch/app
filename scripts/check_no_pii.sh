#!/usr/bin/env bash
# Generic PII / PHI / secrets guardrail for git commits and pushes.
# Usage:
#   bash scripts/check_no_pii.sh           # scans all tracked + staged files
#   bash scripts/check_no_pii.sh --staged  # scans staged files only (for pre-commit)

set -euo pipefail

MODE="${1:-all}"
FAIL=0

if [[ "$MODE" == "--staged" ]]; then
  FILES=$(git diff --cached --name-only --diff-filter=ACM)
else
  FILES=$(git ls-files)
fi

if [[ -z "$FILES" ]]; then
  exit 0
fi

# 1. Block forbidden paths and sensitive file types.
FORBIDDEN_RE='^(References/|backend/data/)|(^|/)\.env(\.[^e]|$)|\.(pdf|db|db-shm|db-wal|db-journal|enc|pem|key|p12|pfx)$|(^|/)(jwt\.secret|storage\.key)$'
BAD_PATHS=$(printf '%s\n' "$FILES" | grep -E "$FORBIDDEN_RE" || true)
if [[ -n "$BAD_PATHS" ]]; then
  echo "ERROR: Forbidden file path(s) detected (PII/PHI/local data/secrets):" >&2
  printf '  %s\n' $BAD_PATHS >&2
  FAIL=1
fi

# 2. Scan text content of files for common secret & personal identifier patterns.
# Uses only generic regexes so this script itself contains no real PII.
SECRET_RE='BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY|AIza[0-9A-Za-z_-]{35}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{36}|AKIA[0-9A-Z]{16}'
EMAIL_RE='[A-Za-z0-9._%+-]+@(gmail|yahoo|outlook|hotmail|icloud|protonmail)\.com'
PHONE_RE='\+91[ -]?[6-9][0-9]{9}'
PAN_RE='\b[A-Z]{5}[0-9]{4}[A-Z]\b'

while IFS= read -r f; do
  [[ -z "$f" || ! -f "$f" ]] && continue
  # Skip self and lockfiles to avoid regex self-matches / huge noise.
  [[ "$f" == "scripts/check_no_pii.sh" || "$f" == "package-lock.json" ]] && continue

  if grep -nE "$SECRET_RE" "$f" >/dev/null 2>&1; then
    echo "ERROR: Potential secret/API key in $f" >&2
    grep -nE "$SECRET_RE" "$f" | sed 's/^/  /' >&2
    FAIL=1
  fi
  if grep -niE "$EMAIL_RE" "$f" >/dev/null 2>&1; then
    echo "ERROR: Personal email address in $f" >&2
    grep -niE "$EMAIL_RE" "$f" | sed 's/^/  /' >&2
    FAIL=1
  fi
  if grep -nE "$PHONE_RE" "$f" >/dev/null 2>&1; then
    echo "ERROR: Indian mobile number pattern in $f" >&2
    grep -nE "$PHONE_RE" "$f" | sed 's/^/  /' >&2
    FAIL=1
  fi
  if grep -nE "$PAN_RE" "$f" >/dev/null 2>&1; then
    echo "ERROR: PAN-like identifier pattern in $f" >&2
    grep -nE "$PAN_RE" "$f" | sed 's/^/  /' >&2
    FAIL=1
  fi
done <<< "$FILES"

if [[ "$FAIL" -ne 0 ]]; then
  echo "FAIL: PII/secret check blocked. Remove sensitive files/data before committing or pushing." >&2
  exit 1
fi

echo "PASS: No forbidden paths, secrets, or personal identifier patterns found."
