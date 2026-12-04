#!/bin/bash
# =============================================================================
# codx-junior — container entrypoint
#
# Keeps the boot dead simple and idempotent:
#   1. create the folders the API expects (they may be bind mounts)
#   2. warn loudly about the settings that would leave a half working app
#   3. own those folders with the ONE host identity (uid, gid)
#   4. drop root and hand over to supervisord (api + worker + nginx)
#
# Step 3 and 4 are the fix for the identity mess: the API used to run as root,
# so every file it created (settings, analytics, project checkouts) belonged to
# root and every coworking space had to chown in between — 17 minutes per start
# for /app/vscodium-web. Now the API is the same user as the host folders and
# the spaces, so the numbers line up and nothing re-owns anything.
#
# The identity is resolved by scripts/identity.sh (the same rule as
# api/codx/junior/computer/identity.py): CODX_UID/CODX_GID, else 1000:1000, the
# identity every image of the stack is built for (LinuxServer PUID/PGID,
# Kasmweb kasm-user, vscode/dev, DSH harness). The host folders are handed to
# it here instead of inheriting their owner; group 0 is never used.
#
# Escape hatch: the API does NOT run as root. It keeps ONE escalated command
# (`sudo -n chown`, granted in /etc/sudoers.d/codx-junior) so a drifted ownership
# can be repaired at any time, and this script claims the data folders on every
# start: each one that is not already the identity is changed recursively to it.
#
# Nothing is installed here. Anything that needs installing must happen at
# build time or it belongs to the full deployment.
# =============================================================================
set -e

export CODX_SUPERVISOR_LOG_FOLDER="${CODX_SUPERVISOR_LOG_FOLDER:-/var/log/codx-junior-supervisor}"
export CODX_JUNIOR_PROJECTS_PATH="${CODX_JUNIOR_PROJECTS_PATH:-/home/codx-junior-projects}"
export CODX_JUNIOR_CONFIG_FOLDER="${CODX_JUNIOR_CONFIG_FOLDER:-/home/codx-junior/.codx-junior}"
export CODX_JUNIOR_API_ANALYTICS_DATA_PATH="${CODX_JUNIOR_API_ANALYTICS_DATA_PATH:-/home/codx-junior/analytics}"
export CODX_JUNIOR_STATIC_FOLDER="${CODX_JUNIOR_STATIC_FOLDER:-/home/codx-junior/static}"
export CODX_JUNIOR_PATH="${CODX_JUNIOR_PATH:-/home/codx-junior/codx-junior}"

# The runtime folder holds nginx's pid and temp paths: it must be writable by
# the identity, so it cannot live in /run (tmpfs, root owned).
export CODX_JUNIOR_RUN_FOLDER="${CODX_JUNIOR_RUN_FOLDER:-/tmp/codx-junior}"

# Folders the image ships root-owned but the API writes into at runtime. Without
# them in the ownership list the API silently loses its bytecode cache and the
# workspace runtime folder stops being writable the moment root is dropped.
export CODX_JUNIOR_RUNTIME_PATH="${CODX_JUNIOR_RUNTIME_PATH:-/home/codx-junior/.codx-junior-runtime}"
export PYTHONPYCACHEPREFIX="${PYTHONPYCACHEPREFIX:-/home/codx-junior/.pycache}"

# shellcheck source=scripts/identity.sh
source "${CODX_JUNIOR_PATH}/scripts/identity.sh"

mkdir -p \
    "${CODX_SUPERVISOR_LOG_FOLDER}" \
    "${CODX_JUNIOR_PROJECTS_PATH}" \
    "${CODX_JUNIOR_CONFIG_FOLDER}" \
    "${CODX_JUNIOR_API_ANALYTICS_DATA_PATH}/chats" \
    "${CODX_JUNIOR_STATIC_FOLDER}/uploads" \
    "${CODX_JUNIOR_RUN_FOLDER}" \
    "${CODX_JUNIOR_RUNTIME_PATH}" "${PYTHONPYCACHEPREFIX}" \
    "${HOME}/.config" "${HOME}/.cache" "${HOME}/.local" \
    "${CODX_JUNIOR_API_LOGS_DATA_PATH:-${HOME}/api-logs}" \
    "${CODX_JUNIOR_CALENDAR_PATH:-${HOME}/calendar}" \
    "${CODX_JUNIOR_COMPANIES_PATH:-${HOME}/companies}" \
    || echo "WARNING: some data folders could not be created (owned by root? run scripts/fix_permissions.sh --apply)." >&2

if command -v docker >/dev/null 2>&1; then
    echo "Docker CLI: $(docker --version)"
else
    echo "WARNING: Docker CLI not found in PATH; container shells and stacks will fail." >&2
fi

cat <<BANNER
=============================================================================
 codx-junior  -  http://localhost:${CODX_JUNIOR_WEB_PORT:-19981}
-----------------------------------------------------------------------------
 projects : ${CODX_JUNIOR_PROJECTS_PATH}
 settings : ${CODX_JUNIOR_CONFIG_FOLDER}
 ai       : provider=${CODX_JUNIOR_AI_PROVIDER:-auto} model=${CODX_JUNIOR_AI_MODEL:-preset}
=============================================================================
BANNER

if [ -z "${CODX_JUNIOR_AI_PROVIDER}${CODX_JUNIOR_AI_API_KEY}${OPENAI_API_KEY}${DEEPSEEK_API_KEY}${GEMINI_API_KEY}" ]; then
    echo "WARNING: no AI provider configured. The UI will load but chats cannot"
    echo "         run until you set CODX_JUNIOR_AI_PROVIDER and"
    echo "         CODX_JUNIOR_AI_API_KEY (see codx-junior-installer/README.md) and restart."
fi

# -----------------------------------------------------------------------------
# Identity: who owns the data, and who the API runs as
#
# The start script ALWAYS takes ownership of the data folders: every folder that
# is not already the identity is changed (recursively) to it. Root does that
# directly; a container started with --user escalates through the single sudo
# rule written below. Nothing else ever runs as root.
# -----------------------------------------------------------------------------
read -r RUN_UID RUN_GID < <(codx_identity_resolve \
    "${CODX_JUNIOR_PROJECTS_PATH}" "${CODX_JUNIOR_CONFIG_FOLDER}")

# Only the writable trees, never the image: /app, the venv and the sources stay
# root-owned and read-only, which is also the privilege boundary we want.
CLAIM_PATHS=(
    "${CODX_JUNIOR_PROJECTS_PATH}"
    "${CODX_JUNIOR_CONFIG_FOLDER}"
    "${CODX_JUNIOR_API_ANALYTICS_DATA_PATH}"
    # HOME-rooted data roots the API writes (codx.junior.globals): created here
    # so a container whose image predates them still boots, and claimed so a
    # root-era folder is repaired instead of crashing the API at import time.
    "${CODX_JUNIOR_API_LOGS_DATA_PATH:-${HOME}/api-logs}"
    "${CODX_JUNIOR_CALENDAR_PATH:-${HOME}/calendar}"
    "${CODX_JUNIOR_COMPANIES_PATH:-${HOME}/companies}"
    "${CODX_JUNIOR_STATIC_FOLDER}"
    "${CODX_SUPERVISOR_LOG_FOLDER}"
    "${CODX_JUNIOR_RUN_FOLDER}"
    "${CODX_JUNIOR_RUNTIME_PATH}"
    "${PYTHONPYCACHEPREFIX}"
    "${HOME}/.config" "${HOME}/.cache" "${HOME}/.local"
)

# A DEV stack mounts the checkout from the host (Dockerfile.dev and both dev
# overlays set CODX_JUNIOR_DEV=1) and the API writes into it at runtime: the
# control plane lives in <checkout>/.codx, Vite writes
# client/node_modules/.vite and `Reload all` runs git pull. Without this the API
# drops to an identity that cannot write the checkout it is serving, which is the
# first thing that breaks when a dev instance moves to 1000:1000.
# The mount test keeps the full deployment intact: there the sources are baked in
# the image, root-owned and read-only, and must never be re-owned.
if [ "${CODX_JUNIOR_DEV:-0}" = "1" ] && codx_identity_is_mount "${CODX_JUNIOR_PATH}"; then
    CLAIM_PATHS+=("${CODX_JUNIOR_PATH}")
    echo "Dev source: ${CODX_JUNIOR_PATH} is a bind mount (claimed by the identity)"
fi

if [ "$(id -u)" = "0" ]; then
    RUN_USER="$(codx_identity_ensure_passwd "${RUN_UID}" "${RUN_GID}" || true)"
    if [ -n "${RUN_USER}" ]; then
        # setpriv changes the numbers, not $USER: git, ssh and `whoami` would
        # still see root or an empty value.
        export USER="${RUN_USER}" LOGNAME="${RUN_USER}"
    fi
    echo "Identity: ${RUN_UID}:${RUN_GID} ${RUN_USER:-(unnamed)} (stack standard)"

    # Being able to repair ownership is not the same as being root: grant ONE
    # command (chown, NOPASSWD) to the identity that will run the API, and drop
    # every privilege afterwards. Validated by visudo before it is used.
    if [ -n "${RUN_USER}" ] && [ -d /etc/sudoers.d ]; then
        if codx_identity_sudoers "${RUN_USER}" > /etc/sudoers.d/codx-junior 2>/dev/null; then
            chmod 440 /etc/sudoers.d/codx-junior
            if command -v visudo >/dev/null 2>&1 &&
               ! visudo -cf /etc/sudoers.d/codx-junior >/dev/null 2>&1; then
                echo "WARNING: sudoers fragment rejected; sudo chown repair disabled." >&2
                rm -f /etc/sudoers.d/codx-junior
            fi
        fi
    fi
else
    # Started with --user: there is no drop to do, but the folders are claimed.
    echo "Identity: $(id -u):$(id -g) (started non-root, no privilege drop)"
fi

# The ownership pass: recursive when a folder is not already the identity, plus
# a bounded deep check for a stray root-owned project inside a correct root.
# A correct tree costs one stat() per path and one listing per project.
codx_identity_claim "${CLAIM_PATHS[@]}" || true

# The docker socket is the one thing we cannot own: its group comes from the
# host. Join it as a supplementary group so `docker ps`, stacks and container
# shells keep working without root.
SOCKET="${DOCKER_HOST:-unix:///var/run/docker.sock}"
SOCKET="${SOCKET#unix://}"
SOCKET_GID="${CODX_DOCKER_SOCKET_GID:-}"
if [ -z "${SOCKET_GID}" ] && [ -S "${SOCKET}" ]; then
    SOCKET_GID="$(stat -c '%g' "${SOCKET}" 2>/dev/null || true)"
fi
EXTRA_GROUPS="${RUN_GID}"
if [ -n "${SOCKET_GID}" ] && [ "${SOCKET_GID}" != "0" ]; then
    EXTRA_GROUPS="${EXTRA_GROUPS},${SOCKET_GID}"
    echo "Docker socket: ${SOCKET} group=${SOCKET_GID} (joined)"
elif [ -S "${SOCKET}" ]; then
    echo "WARNING: ${SOCKET} belongs to group 0; the identity cannot use it." >&2
    echo "         Set CODX_DOCKER_SOCKET_GID (or fix the socket group on the host)." >&2
    echo "         The escalated sudo here only covers chown, not group membership." >&2
fi

if [ "$(id -u)" != "0" ]; then
    exec /usr/bin/supervisord -c /etc/supervisord.conf
fi

if ! command -v setpriv >/dev/null 2>&1; then
    echo "WARNING: setpriv not available; supervisord keeps running as root." >&2
    exec /usr/bin/supervisord -c /etc/supervisord.conf
fi

echo "Dropping to ${RUN_UID}:${RUN_GID} (supplementary groups ${EXTRA_GROUPS})"
exec setpriv \
    --reuid "${RUN_UID}" \
    --regid "${RUN_GID}" \
    --groups "${EXTRA_GROUPS}" \
    --inh-caps=-all \
    -- /usr/bin/supervisord -c /etc/supervisord.conf
