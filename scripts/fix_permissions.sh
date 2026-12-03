#!/bin/bash
# =============================================================================
# codx-junior — align the ownership of the data folders with the identity
#
# Run this ONCE before switching a deployment to the non-root identity, and
# again any time the identity changes (a new CODX_UID/CODX_GID, a project folder
# restored from a backup owned by another user). It is idempotent: a path that
# already belongs to the identity costs one stat() and prints `ok`.
#
# It works both on the host (host paths) and inside the API container (the bind
# mounted paths, which are the same files).
#
#   bash scripts/fix_permissions.sh                  # dry run, default paths
#   bash scripts/fix_permissions.sh --apply          # do it
#   bash scripts/fix_permissions.sh --apply /data/projects /data/codx-junior
#   CODX_UID=1001 CODX_GID=1000 bash scripts/fix_permissions.sh --apply
#
# Nothing else is touched: no image tree, no venv, no /app.
#
# Not root? `--apply` escalates through `sudo -n chown` (the single rule the
# container image installs), so the API never needs to run as root to repair
# permissions.
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/identity.sh
source "${HERE}/identity.sh"

APPLY=0
PATHS=()

usage() {
    sed -n '2,22p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    exit "${1:-0}"
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --apply|-a) APPLY=1 ;;
        --dry-run|-n) APPLY=0 ;;
        --uid) CODX_UID="$2"; shift ;;
        --gid) CODX_GID="$2"; shift ;;
        -h|--help) usage 0 ;;
        --*) echo "unknown option: $1" >&2; usage 2 ;;
        *) PATHS+=("$1") ;;
    esac
    shift
done

if (( ${#PATHS[@]} == 0 )); then
    PATHS=(
        "${CODX_JUNIOR_PROJECTS_PATH:-/home/codx-junior-projects}"
        "${CODX_JUNIOR_CONFIG_FOLDER:-/home/codx-junior/.codx-junior}"
        "${CODX_JUNIOR_API_ANALYTICS_DATA_PATH:-/home/codx-junior/analytics}"
        "${CODX_JUNIOR_STATIC_FOLDER:-/home/codx-junior/static}"
        "${CODX_SUPERVISOR_LOG_FOLDER:-/var/log/codx-junior-supervisor}"
    )
fi

read -r identity_uid identity_gid < <(codx_identity_resolve "${PATHS[@]}")
echo "codx-junior identity: ${identity_uid}:${identity_gid}"
echo "mode: $([[ "${APPLY}" == "1" ]] && echo apply || echo "dry run (use --apply)")"

if [[ "${APPLY}" == "1" ]]; then
    # codx_identity_claim escalates through the single sudo rule when we are not
    # root: the same ownership pass the container start script runs.
    codx_identity_claim "${PATHS[@]}" || true
else
    CODX_FIX_APPLY=0 codx_identity_fix "${PATHS[@]}"
fi

# The docker socket is not ours to chown: report the group the identity needs
# so `docker ps` keeps working once the API stops running as root.
socket="${DOCKER_HOST:-unix:///var/run/docker.sock}"
socket="${socket#unix://}"
if [[ -S "${socket}" ]]; then
    socket_gid="$(stat -c '%g' "${socket}" 2>/dev/null || echo '?')"
    echo "docker socket: ${socket} group=${socket_gid}"
    if [[ "${socket_gid}" == "0" ]]; then
        echo "  WARNING: the socket belongs to group 0; the identity cannot use it."
        echo "           Set CODX_DOCKER_SOCKET_GID, or fix the socket group on the host;"
        echo "           the escalated sudo covers chown only, not group membership."
    elif [[ "${socket_gid}" != "${identity_gid}" ]]; then
        echo "  the entrypoint adds the identity to gid ${socket_gid} for the socket"
    fi
fi

if [[ "${APPLY}" != "1" ]]; then
    echo
    echo "Nothing changed. Re-run with --apply to write the ownership."
fi
