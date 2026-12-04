#!/usr/bin/env bash
#
# tests/test_image_identity_paths.sh -- the image must be able to write what the
# API writes while it is imported
#
# WHY THIS EXISTS
# The 2026-12-03 release published an image whose API never started:
#
#   PermissionError: [Errno 13] Permission denied: '/home/codx-junior/api-logs'
#     api/codx/junior/api_logs/storage.py:179  os.makedirs(self.base_path)
#     api/codx/junior/app.py:152               _api_logs_instance = ApiLogs(...)
#
# uvicorn already ran as CODX_UID 1000 while /home/codx-junior was root-owned, so
# the makedirs raised, the process exited 1 before listening, nginx answered 502
# and the release workflow spent its whole five minute window before reporting
# "build, smoke test and publish: /api/health never answered".
#
# The same release also made every start ~4 minutes slower: the start-up
# ownership pass chowned ~/.cache recursively, and on overlayfs every chown of a
# Chromium file is a copy-up.
#
# Booting the 5 GB image is not something this suite can do (no Docker here,
# minutes of pull), so the CONTRACT is checked against the two files that define
# it -- the ones that drifted apart in the first place:
#
#   demo/Dockerfile    owns the paths the API writes, at build time, with the
#                      identity the API runs as; browsers live outside $HOME
#   demo/entrypoint.sh creates and claims the same paths on every start, so an
#                      existing deployment repairs itself instead of crashing
#
# The release smoke test shape is pinned too: bounded requests, the container
# state check and the supervisor logs are what turn a one line traceback into a
# diagnosis instead of five silent minutes.
#
#   bash tests/test_image_identity_paths.sh
#
# Output is TAP-like ("ok N - label", "not ok N - label"); the exit code is 0
# only when every check passes. Every input can be overridden so the harness can
# be run against another tree (see the variables below).
#
set -uo pipefail

ROOT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." >/dev/null 2>&1 && pwd -P)
DOCKERFILE="${IMAGE_DOCKERFILE:-$ROOT_DIR/demo/Dockerfile}"
ENTRYPOINT="${IMAGE_ENTRYPOINT:-$ROOT_DIR/demo/entrypoint.sh}"
GLOBALS="${IMAGE_GLOBALS:-$ROOT_DIR/../api/codx/junior/globals.py}"
WORKFLOW="${RELEASE_WORKFLOW:-$ROOT_DIR/../.github/workflows/release.yml}"

# The HOME-rooted data roots the API creates at import time (codx.junior.globals).
HOME_ROOTS=("api-logs" "calendar" "companies")

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

n=0
bad=0
ok()     { n=$((n + 1)); printf 'ok %d - %s\n' "$n" "$1"; }
not_ok() { n=$((n + 1)); bad=$((bad + 1)); printf 'not ok %d - %s\n' "$n" "$1"; }

need_file() {
  if [ -f "$1" ]; then return 0; fi
  printf 'not ok %d - missing input: %s\n' "$((n + 1))" "$1"
  printf '1..%d\n# 1 of %d checks FAILED (missing input)\n' "$((n + 1))" "$((n + 1))"
  exit 1
}

need_file "$DOCKERFILE"
need_file "$ENTRYPOINT"
need_file "$GLOBALS"
need_file "$WORKFLOW"

# --- 1. the API really writes those paths inside $HOME ------------------------
for root_name in "${HOME_ROOTS[@]}"; do
  if grep -q "\"/home/codx-junior/${root_name}\"" "$GLOBALS"; then
    ok "globals.py defaults a data root to ~/${root_name}"
  else
    not_ok "globals.py no longer defaults ~/${root_name}: update HOME_ROOTS"
  fi
done

# --- 2. the image creates them owned by the runtime identity -------------------
# One "install -d -o <uid> -g <gid> ..." list owns every writable root; the paths
# are read from that list, not from a comment.
INSTALL_LIST=$(sed -n '/install -d -o /,/;[[:space:]]*$/p' "$DOCKERFILE")
for root_name in "${HOME_ROOTS[@]}"; do
  if printf '%s' "$INSTALL_LIST" | grep -q "/home/codx-junior/${root_name}\( \|$\)"; then
    ok "Dockerfile creates ~/${root_name} owned by \${CODX_UID}:\${CODX_GID}"
  else
    not_ok "Dockerfile does not create ~/${root_name} with the identity (PermissionError at import)"
  fi
done

# HOME itself is handed over: a root-owned HOME cannot create a NEW data root, so
# the next globals.py addition would crash the API exactly the same way.
if grep -qE '^[^#]*chown "\$\{CODX_UID\}:\$\{CODX_GID\}" /home/codx-junior( *$| *;| *\\)' "$DOCKERFILE"; then
  ok "Dockerfile hands HOME to the identity"
else
  not_ok "Dockerfile never chowns /home/codx-junior: a new HOME data root cannot be created"
fi

# ...but not recursively: the sources and the venv must stay root-owned/read-only.
if grep -qE '^[^#]*chown -R[^|]*/home/codx-junior( |$)' "$DOCKERFILE"; then
  not_ok "Dockerfile re-owns the whole /home/codx-junior tree (sources and venv must stay read-only)"
else
  ok "Dockerfile keeps the sources and the venv root-owned"
fi

# --- 3. browsers outside $HOME (the overlayfs copy-up) ------------------------
if grep -qE '^ENV PLAYWRIGHT_BROWSERS_PATH=/opt/' "$DOCKERFILE"; then
  ok "Dockerfile installs the Playwright browsers outside \$HOME"
else
  not_ok "PLAYWRIGHT_BROWSERS_PATH is not set: ~/.cache/ms-playwright is re-chowned on every start (~4 min)"
fi

env_line=$(grep -nE '^ENV PLAYWRIGHT_BROWSERS_PATH=' "$DOCKERFILE" | head -1 | cut -d: -f1)
install_line=$(grep -n 'playwright install' "$DOCKERFILE" | head -1 | cut -d: -f1)
if [ -n "$env_line" ] && [ -n "$install_line" ] && [ "$env_line" -lt "$install_line" ]; then
  ok "the browsers path is declared before 'playwright install' ($env_line < $install_line)"
else
  not_ok "PLAYWRIGHT_BROWSERS_PATH must be declared before the install (line $env_line, install $install_line)"
fi

# --- 4. the entrypoint creates and claims them (self-healing starts) ----------
MKDIR_BLOCK=$(sed -n '/^mkdir -p /,/|| echo/p' "$ENTRYPOINT")
CLAIM_BLOCK=$(sed -n '/^CLAIM_PATHS=(/,/^)/p' "$ENTRYPOINT")
for root_name in "${HOME_ROOTS[@]}"; do
  if printf '%s' "$MKDIR_BLOCK" | grep -q "/${root_name}"; then
    ok "entrypoint creates ~/${root_name} when the image predates it"
  else
    not_ok "entrypoint does not create ~/${root_name}"
  fi
  if printf '%s' "$CLAIM_BLOCK" | grep -q "/${root_name}"; then
    ok "entrypoint claims ~/${root_name} (a root-era folder is repaired)"
  else
    not_ok "entrypoint does not claim ~/${root_name}"
  fi
done

# --- 5. the release smoke test cannot hide the next failure -------------------
if grep -q -- '--max-time' "$WORKFLOW"; then
  ok "release smoke test bounds every request (--max-time)"
else
  not_ok "release smoke test curls without --max-time: an accepted-but-silent port hangs the job"
fi

if grep -q 'State.Running' "$WORKFLOW"; then
  ok "release smoke test fails as soon as the container exits"
else
  not_ok "release smoke test waits the whole window on a container that already exited"
fi

if grep -q 'codx-junior-supervisor/\${log}.log' "$WORKFLOW"; then
  ok "release smoke test dumps the supervisor logs (where the API traceback is)"
else
  not_ok "release smoke test dumps only 'docker logs': the API traceback lives in api.log"
fi

printf '1..%d\n' "$n"
if [ "$bad" -eq 0 ]; then
  printf '# all %d checks passed\n' "$n"
  exit 0
fi
printf '# %d of %d checks FAILED\n' "$bad" "$n"
exit 1
