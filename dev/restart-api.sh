#!/usr/bin/env bash
# =============================================================================
# restart-api.sh — restart the codx-junior API without touching the Vite client
#
#   ./dev/restart-api.sh                  # API only (endpoints, services, models)
#   ./dev/restart-api.sh all              # API + background worker (shared code,
#                                         #   tools, harness, orchestration)
#   ./dev/restart-api.sh background       # worker only
#   ./dev/restart-api.sh all --delay 120  # detach, restart after 2 minutes
#
# Why supervisorctl and not `docker restart`: the container also runs the Vite
# dev server. `docker restart` kills it and the browser reconnects to a cold dev
# server (~10-60 s). `supervisorctl restart api` restarts only uvicorn: the HMR
# socket stays up and the page is never reloaded.
#
# `--delay` is for a restart triggered from inside a running codx-junior turn:
# the API process owns the turn, so an immediate restart kills the turn (and the
# tool call that asked for it). With --delay the command returns at once and the
# restart happens later, when the turn is done.
#
# Environment: CJ_CONTAINER (default codx-junior-dev), CJ_DELAY (default 0).
# =============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTAINER="${CJ_CONTAINER:-codx-junior-dev}"
TARGET="api"
DELAY="${CJ_DELAY:-0}"
# Same default state folder as dev-install-shared.sh.
LOG_DIR="${CODX_DEV_HOME:-$(dirname "$ROOT")/codx-junior-dev}/logs"

usage() {
    sed -n '3,24p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        api|all|background) TARGET="$1"; shift ;;
        --container|-c) CONTAINER="${2:?--container needs a name}"; shift 2 ;;
        --delay|-d)     DELAY="${2:?--delay needs seconds}"; shift 2 ;;
        -h|--help)      usage; exit 0 ;;
        *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
    esac
done

case "${TARGET}" in
    api)        PROGRAMS="api" ;;
    background) PROGRAMS="api-background" ;;
    all)        PROGRAMS="api api-background" ;;
esac

if [[ "$(docker inspect -f '{{.State.Running}}' "${CONTAINER}" 2>/dev/null || echo missing)" != "true" ]]; then
    echo "ERROR: container '${CONTAINER}' is not running. Set CJ_CONTAINER." >&2
    exit 1
fi

restart_now() {
    echo "==> supervisorctl restart ${PROGRAMS}  (in ${CONTAINER})"
    docker exec "${CONTAINER}" supervisorctl restart ${PROGRAMS}
    docker exec "${CONTAINER}" supervisorctl status ${PROGRAMS}
    echo
    echo "==> follow the API log:"
    echo "    docker exec ${CONTAINER} tail -n 80 -f /var/log/codx-junior-supervisor/api.log"
}

if [[ "${DELAY}" -le 0 ]]; then
    restart_now
    exit 0
fi

# Detached: the caller (possibly a turn running inside the API) returns now.
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/$(basename "${BASH_SOURCE[0]}")"
mkdir -p "${LOG_DIR}" 2>/dev/null || LOG_DIR="${TMPDIR:-/tmp}"
LOG="${LOG_DIR}/restart-${CONTAINER}.log"
echo "==> restart of '${PROGRAMS}' in ${CONTAINER} scheduled in ${DELAY}s (log: ${LOG})"
nohup bash -c "sleep ${DELAY}; exec bash '${SELF}' --container '${CONTAINER}' ${TARGET}" \
    >>"${LOG}" 2>&1 &
disown 2>/dev/null || true
