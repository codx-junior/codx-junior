#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://127.0.0.1:4173}"
ROUTES=(
  "/"
  "/portfolio"
  "/delivery"
  "/governance"
  "/operations"
  "/studio"
  "/meetings"
)

failures=0

check() {
  local path="$1"
  local expected="${2:-200}"
  local code
  code="$(curl -sS -o /dev/null -w '%{http_code}' "${BASE_URL}${path}" || true)"
  if [[ "${code}" != "${expected}" ]]; then
    echo "FAIL ${path} -> ${code} (expected ${expected})"
    failures=$((failures + 1))
  else
    echo "OK   ${path} -> ${code}"
  fi
}

echo "Smoke testing ${BASE_URL}"
check "/healthz"
for route in "${ROUTES[@]}"; do
  check "${route}"
done

if [[ "${failures}" -gt 0 ]]; then
  echo
  echo "${failures} check(s) failed."
  exit 1
fi

echo
echo "All HTTP smoke checks passed."
echo "For the interactive checks, walk the checklist in README.md."
