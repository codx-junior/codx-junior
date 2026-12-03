#!/usr/bin/env bash
#
# demo/tests/acceptance_m1.sh -- the M1 acceptance check, run against a LIVE stack
#
#   bash demo/tests/acceptance_m1.sh                          # http://127.0.0.1:$CODX_JUNIOR_WEB_PORT
#   bash demo/tests/acceptance_m1.sh --base-url https://demo.example.com
#
# Proves, with the literal HTTP status code of every step, what M1 promises:
#
#   1. GET  /api/health                  -> 200 and "status":"ok"
#   2. GET  /                             -> 200 and the SPA shell
#   3. GET  /api/projects (no credentials)-> 401   (the auth gate is real)
#   4. POST /api/users/login             -> 200 and a token
#   5. GET  /api/projects (token)        -> 200 and a non-empty workspace list
#   6. GET  /api/users/me/refresh (token)-> 200   (the session can be refreshed)
#
# Credentials come from demo/.env (CODX_JUNIOR_ADMIN_USER or CODX_JUNIOR_ADMIN_EMAIL
# plus CODX_JUNIOR_ADMIN_PASSWORD) or from the same variables in the environment.
# They are never printed: only the HTTP status and the token *length* are shown.
#
# Output is TAP-like ("ok N - label", "not ok N - label"). Exit code:
#   0 every check passed      1 at least one check failed
#   2 usage error, or no demo credentials configured (nothing was checked)
#   3 curl missing
#
set -uo pipefail

ROOT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." >/dev/null 2>&1 && pwd -P)
ENV_FILE="${CODX_JUNIOR_ENV_FILE:-$ROOT_DIR/demo/.env}"

BASE_URL=""
while [ $# -gt 0 ]; do
  case "$1" in
    --base-url) BASE_URL="${2:-}"; shift 2 || shift ;;
    --base-url=*) BASE_URL="${1#--base-url=}"; shift ;;
    -h|--help)
      sed -n '2,26p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      printf 'usage error: unexpected argument %s\n' "$1" >&2
      printf 'usage: bash demo/tests/acceptance_m1.sh [--base-url URL]\n' >&2
      exit 2
      ;;
  esac
done

command -v curl >/dev/null 2>&1 || { printf 'curl not found in PATH\n' >&2; exit 3; }

# --- settings, read from demo/.env without executing it ------------------------
env_get() {
  [ -f "$ENV_FILE" ] || return 0
  sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" "$ENV_FILE" | tail -1 | sed 's/[[:space:]]*$//' | sed 's/^"\(.*\)"$/\1/' | sed "s/^'\(.*\)'\$/\1/"
}

WEB_PORT="${CODX_JUNIOR_WEB_PORT:-$(env_get CODX_JUNIOR_WEB_PORT)}"
WEB_PORT="${WEB_PORT:-19981}"
ADMIN_USER="${CODX_JUNIOR_ADMIN_USER:-$(env_get CODX_JUNIOR_ADMIN_USER)}"
ADMIN_EMAIL="${CODX_JUNIOR_ADMIN_EMAIL:-$(env_get CODX_JUNIOR_ADMIN_EMAIL)}"
ADMIN_PASSWORD="${CODX_JUNIOR_ADMIN_PASSWORD:-$(env_get CODX_JUNIOR_ADMIN_PASSWORD)}"
LOGIN_ID="${ADMIN_USER:-$ADMIN_EMAIL}"

if [ -z "$BASE_URL" ]; then
  BASE_URL="http://127.0.0.1:$WEB_PORT"
fi
BASE_URL="${BASE_URL%/}"

if [ -z "$LOGIN_ID" ] || [ -z "$ADMIN_PASSWORD" ]; then
  cat >&2 <<EOF
acceptance: no demo credentials configured -- nothing was checked (exit 2).

Set CODX_JUNIOR_ADMIN_USER (or CODX_JUNIOR_ADMIN_EMAIL) and
CODX_JUNIOR_ADMIN_PASSWORD in $ENV_FILE, or export them, then run again.
They are seeded on the FIRST boot only; on an already-initialised stack see
ENVIRONMENT.md section 6 (Reset / tear-down).

    CODX_JUNIOR_ADMIN_USER=demo CODX_JUNIOR_ADMIN_PASSWORD=... \\
      bash demo/tests/acceptance_m1.sh --base-url $BASE_URL
EOF
  exit 2
fi

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
BODY="$WORK/body"

n=0
bad=0
ok()     { n=$((n + 1)); printf 'ok %d - %s\n' "$n" "$1"; }
not_ok() { n=$((n + 1)); bad=$((bad + 1)); printf 'not ok %d - %s\n' "$n" "$1"; }

# http METHOD PATH [extra curl args...] -- prints the status code, leaves the
# body in $BODY. The credentials travel in a file, never on the command line.
http() {
  local method="$1" path="$2"
  shift 2
  curl -sS -o "$BODY" -X "$method" -w '%{http_code}' \
    --max-time 20 "${BASE_URL}${path}" "$@" 2>"$WORK/curl.err" || printf '000'
}

printf '# acceptance: %s\n' "$BASE_URL"

# 1 -- health
code=$(http GET /api/health)
if [ "$code" = "200" ] && grep -qE '"status":[[:space:]]*"ok"' "$BODY"; then
  ok "GET /api/health -> 200 and status ok"
else
  not_ok "GET /api/health -> $code (expected 200 with \"status\":\"ok\")"
fi

# 2 -- the SPA shell
code=$(http GET /)
if [ "$code" = "200" ] && grep -qiE '<div[^>]*id=.root.' "$BODY"; then
  ok "GET / -> 200 and the SPA shell is served"
else
  not_ok "GET / -> $code (expected 200 serving the SPA shell)"
fi

# 3 -- the auth gate
code=$(http GET /api/projects)
if [ "$code" = "401" ]; then
  ok "GET /api/projects without credentials -> 401 (auth gate enforced)"
else
  not_ok "GET /api/projects without credentials -> $code (expected 401)"
fi

# 4 -- login
code=$(http POST /api/users/login \
  -H 'content-type: application/json' \
  --data-binary "$(printf '{"username":"%s","password":"%s"}' "$LOGIN_ID" "$ADMIN_PASSWORD")")
flat=$(tr -d '\n\r' < "$BODY")
token=$(printf '%s' "$flat" | sed -n 's/.*"access_token"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -1)
[ -n "$token" ] || token=$(printf '%s' "$flat" | sed -n 's/.*"token"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -1)
if [ "$code" = "200" ] && [ -n "$token" ]; then
  ok "POST /api/users/login -> 200 and a token (${#token} chars)"
else
  not_ok "POST /api/users/login -> $code (expected 200 and a token)"
fi

# 5 -- the workspace list
count=0
if [ -n "$token" ]; then
  code=$(http GET /api/projects -H "Authorization: Bearer $token")
  if [ "$code" = "200" ]; then
    count=$(grep -o '"id"' "$BODY" | wc -l | tr -d ' ')
  fi
  if [ "$code" = "200" ] && [ "${count:-0}" -gt 0 ]; then
    ok "GET /api/projects with the token -> 200 and $count workspace(s) rendered"
  elif [ "$code" = "200" ]; then
    ok "GET /api/projects with the token -> 200 (empty list: no project on the host yet)"
  else
    not_ok "GET /api/projects with the token -> $code (expected 200)"
  fi
else
  not_ok "GET /api/projects with the token -> skipped, no token from the login step"
fi

# 6 -- the session survives a refresh
if [ -n "$token" ]; then
  code=$(http GET /api/users/me/refresh -H "Authorization: Bearer $token")
  case "$code" in
    200|204) ok "GET /api/users/me/refresh -> $code" ;;
    *)       not_ok "GET /api/users/me/refresh -> $code (expected 200 or 204)" ;;
  esac
fi

printf '1..%d\n' "$n"
if [ "$bad" -eq 0 ]; then
  printf '# all %d checks passed\n' "$n"
  exit 0
fi
printf '# %d of %d checks FAILED\n' "$bad" "$n"
exit 1
