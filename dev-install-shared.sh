#!/usr/bin/env bash
# =============================================================================
# dev-install-shared.sh — a codx-junior DEV instance running THIS checkout
#
# The checkout is a shared folder (other processes write it), the UI is the
# Vite dev server (HMR), and the API is restarted on demand instead of on every
# file write (see dev/README.md).
#
#   ./dev-install-shared.sh --provider deepseek --key sk-xxxxxxxx
#   ./dev-install-shared.sh --coworking
#   ./dev-install-shared.sh --status | --logs | --down | --purge
#
# It creates, from scratch:
#   image  codxjuniorai/codx-junior:dev   built from this checkout, once
#   stack  codx-junior-dev                dev/docker-compose.dev-shared.yaml
#   state  <checkout>/../codx-junior-dev  settings, analytics, logs (host paths)
#   scratch <checkout>/../codx-junior-dev/tmp + /cache
#          TMPDIR and the pip/npm/uv/XDG caches of the container live here, so
#          nothing the stack writes ends up inside the shared checkout
#
# Options (environment equivalent in parentheses):
#   --source PATH      checkout to mount          (default: this script's dir)
#   --home PATH        instance state on the host (CODX_DEV_HOME, default <source>/../codx-junior-dev)
#   --projects PATH    host projects folder       (CODX_DEV_PROJECTS, default /home/shared)
#   --port N           web UI port on the host    (CODX_DEV_PORT, 19981)
#   --api-port N       API port on the host       (CODX_DEV_API_PORT, 19980)
#   --bind ADDR        host bind address          (CODX_DEV_BIND, 127.0.0.1)
#   --provider NAME    openai|deepseek|gemini|openrouter|mistral|groq|custom
#   --key KEY          provider API key
#   --key-file PATH    read the key from a file
#   --url URL          OpenAI-compatible endpoint (provider custom)
#   --model ID         override the preset model
#   --admin-user USER  first account           (CODX_JUNIOR_ADMIN_USER, admin)
#   --admin-password PW its password           (generated and stored when omitted)
#   --admin-email MAIL optional e-mail
#   --coworking        mount the Docker socket (workspaces, browser/computer)
#   --build            rebuild the dev image from the checkout
#   --sync-deps        pip install -e api inside the container (after a pyproject change)
#   --no-wait          do not wait for the API health check
#   --status           show the stack and the supervisor programs
#   --logs             follow the supervisor log files (api, web, ...)
#   --down             stop the stack, keep the state
#   --purge            stop the stack and delete the state (asks, or --yes)
#   --yes              do not ask for the --purge confirmation
#   --rebuild-all      stop, migrate ownership to the identity, rebuild the image
#                      and recreate the container (an instance from before the
#                      1000:1000 change needs this once)
#   --clean-scratch    report the build/test scratch left in the checkout (tmp/,
#                      .tmp/, __pycache__, .pytest_cache ...) and move it to a
#                      sibling folder outside the repo (--yes to apply)
#   -h, --help         this help
#
# One action migrates an instance that predates the 1000:1000 identity:
#
#   ./dev-install-shared.sh --rebuild-all
#
# It stops the stack, hands the state, the projects tree and the mounted checkout
# to the stack identity (CODX_UID/CODX_GID, else 1000:1000), rebuilds the dev
# image so the current entrypoint is baked in and recreates the container. A
# plain re-run does the image part by itself: an image whose baked entrypoint
# predates the identity change is never reused.
#
# Requirements: docker + compose v2, network access on the first build
# (the dev image is built FROM codxjuniorai/codx-junior:latest and runs npm ci).
# The source path must be the path the Docker DAEMON sees, not a client-side
# mount: the bind mount is resolved by the daemon.
# =============================================================================
set -euo pipefail
umask 022

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
DEV_DIR="${ROOT}/dev"
IMAGE_DEFAULT="codxjuniorai/codx-junior:dev"
CONTAINER_DEFAULT="codx-junior-dev"

SOURCE=""
DEV_HOME=""
PROJECTS=""
PORT=""
API_PORT=""
BIND=""
PROVIDER=""
API_KEY=""
KEY_FILE=""
API_URL=""
MODEL=""
ADMIN_USER=""
ADMIN_PASS=""
ADMIN_EMAIL=""
COWORKING=""
DO_BUILD=0
DO_SYNC=0
DO_WAIT=1
ACTION="install"
ASSUME_YES=0

log()  { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m==>\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

# shellcheck source=scripts/identity.sh
source "${ROOT}/scripts/identity.sh"

usage() {
    awk 'NR == 1 { next } /^#/ { sub(/^# ?/, ""); print; next } { exit }' "${BASH_SOURCE[0]}"
}

need() {
    [[ $# -ge 2 && -n "${2:-}" ]] || die "option $1 needs a value (see --help)"
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --source)         need "$@"; SOURCE="$2"; shift 2 ;;
        --home)           need "$@"; DEV_HOME="$2"; shift 2 ;;
        --projects)       need "$@"; PROJECTS="$2"; shift 2 ;;
        --port)           need "$@"; PORT="$2"; shift 2 ;;
        --api-port)       need "$@"; API_PORT="$2"; shift 2 ;;
        --bind)           need "$@"; BIND="$2"; shift 2 ;;
        --provider|-p)    need "$@"; PROVIDER="$2"; shift 2 ;;
        --key|-k)         need "$@"; API_KEY="$2"; shift 2 ;;
        --key-file)       need "$@"; KEY_FILE="$2"; shift 2 ;;
        --url|-u)         need "$@"; API_URL="$2"; shift 2 ;;
        --model|-m)       need "$@"; MODEL="$2"; shift 2 ;;
        --admin-user)     need "$@"; ADMIN_USER="$2"; shift 2 ;;
        --admin-password) need "$@"; ADMIN_PASS="$2"; shift 2 ;;
        --admin-email)    need "$@"; ADMIN_EMAIL="$2"; shift 2 ;;
        --coworking)      COWORKING=1; shift ;;
        --no-coworking)   COWORKING=0; shift ;;
        --build)          DO_BUILD=1; shift ;;
        --sync-deps)      DO_SYNC=1; shift ;;
        --no-wait)        DO_WAIT=0; shift ;;
        --status)         ACTION=status; shift ;;
        --logs)           ACTION=logs; shift ;;
        --down)           ACTION=down; shift ;;
        --purge)          ACTION=purge; shift ;;
        --rebuild-all)    ACTION=rebuild; shift ;;
        --clean-scratch)  ACTION=scratch; shift ;;
        --yes|-y)         ASSUME_YES=1; shift ;;
        -h|--help)        usage; exit 0 ;;
        *)                usage >&2; die "unknown option: $1" ;;
    esac
done

SOURCE="${SOURCE:-$ROOT}"
[[ -d "$SOURCE" ]] || die "source folder does not exist: $SOURCE"
SOURCE="$(cd "$SOURCE" && pwd -P)"
for f in client/vite.config.ts scripts/run_api.sh set_env.sh supervisor.conf \
         codx-junior-installer/demo/Dockerfile.dev; do
    [[ -e "$SOURCE/$f" ]] || die "not a codx-junior checkout (missing $f): $SOURCE"
done

# --- clean-scratch: a checkout-only action -----------------------------------
# Handled before the docker preflight and before the instance folder is touched:
# cleaning a checkout needs neither a running stack nor an instance.env, and it
# must not create one just to report a few megabytes of __pycache__.
# The checkout is bind-mounted, so tmp/, .tmp/, __pycache__ or a coredump
# dropped by a test stay in the repo forever. They are gitignored, but they
# still bloat git clients and editors. Report first; move with --yes.
if [[ "$ACTION" == "scratch" ]]; then
    SCRATCH_ARGS=(--root "$SOURCE" --dest "$(dirname "$SOURCE")/codx-junior-scratch")
    if [[ "$ASSUME_YES" == "1" ]]; then
        SCRATCH_ARGS+=(--apply)
    else
        SCRATCH_ARGS+=(--dry-run)
    fi
    exec bash "${ROOT}/scripts/clean_scratch.sh" "${SCRATCH_ARGS[@]}"
fi

# --- preflight ---------------------------------------------------------------
command -v docker >/dev/null 2>&1 || die "docker is not installed"
docker info >/dev/null 2>&1 || die "the docker daemon is not running"
docker compose version >/dev/null 2>&1 || die "the docker compose v2 plugin is required"

DEV_HOME="${DEV_HOME:-${CODX_DEV_HOME:-$(dirname "$SOURCE")/codx-junior-dev}}"
ENV_FILE="$DEV_HOME/instance.env"

# --status/--logs/--down/--purge operate on an instance that already exists:
# do not create folders (or a default env file) for them. --clean-scratch was
# handled above: it does not touch the instance at all.
if [[ "$ACTION" != "install" && ! -f "$ENV_FILE" ]]; then
    die "no dev instance found (missing ${ENV_FILE}); run ./dev-install-shared.sh first"
fi

mkdir -p "$DEV_HOME"
DEV_HOME="$(cd "$DEV_HOME" && pwd -P)"
ENV_FILE="$DEV_HOME/instance.env"
CONTAINER="${CODX_DEV_CONTAINER:-$CONTAINER_DEFAULT}"
IMAGE="${CODX_DEV_IMAGE:-$IMAGE_DEFAULT}"

# nothing may resolve to the source or to a filesystem root
case "$DEV_HOME" in
    /|/home|/root|"$SOURCE") die "refusing to use $DEV_HOME as the instance folder" ;;
esac

# --- settings file -----------------------------------------------------------
[[ -f "$ENV_FILE" ]] || { : > "$ENV_FILE"; log "Created ${ENV_FILE}"; }
chmod 600 "$ENV_FILE" 2>/dev/null || true

env_get() {
    # env_set() escapes `$` for compose; undo it so a second run does not
    # double-escape a key that contains `$`.
    local value
    value="$(grep -E "^$1=" "$ENV_FILE" 2>/dev/null | tail -n 1 | cut -d= -f2- || true)"
    printf '%s' "${value//\$\$/\$}"
}

# Compose interpolates `$` inside env-file values: store the escaped form.
env_set() {
    local key="$1" value="$2"
    value="${value//\$/\$\$}"
    if grep -Eq "^#?[[:space:]]*${key}=" "$ENV_FILE"; then
        awk -v k="$key" -v v="$value" '
            $0 ~ "^#?[[:space:]]*" k "=" && !done { print k "=" v; done=1; next }
            { print }
        ' "$ENV_FILE" > "${ENV_FILE}.tmp"
        mv "${ENV_FILE}.tmp" "$ENV_FILE"
    else
        printf '%s=%s\n' "$key" "$value" >> "$ENV_FILE"
    fi
}

# base64url random value. `keep` preserves the padding: the Fernet vault key
# must be the canonical 44-char url-safe base64 of 32 bytes.
rand_b64() {
    local bytes="$1" keep="${2:-}" value=""
    if command -v openssl >/dev/null 2>&1; then
        value="$(openssl rand -base64 "${bytes}" 2>/dev/null | tr -d '\n')"
    fi
    if [[ -z "$value" ]]; then
        value="$(head -c "${bytes}" /dev/urandom | base64 | tr -d '\n')"
    fi
    [[ -n "$value" ]] || die "cannot generate a random value"
    value="${value//+/-}"
    value="${value//\//_}"
    [[ "$keep" == "keep" ]] || value="${value//=/}"
    printf '%s' "$value"
}
rand_key()  { rand_b64 32 keep; }
rand_pass() { rand_b64 9; }

# Paths, resolved once and persisted: --down/--status later reuse them.
PROJECTS="${PROJECTS:-$(env_get CODX_DEV_PROJECTS)}"
if [[ -z "$PROJECTS" ]]; then
    if [[ -d /home/shared ]]; then PROJECTS=/home/shared
    else PROJECTS="$(dirname "$SOURCE")/projects"; fi
fi
mkdir -p "$PROJECTS"
PROJECTS="$(cd "$PROJECTS" && pwd -P)"

PORT="${PORT:-$(env_get CODX_DEV_PORT)}";           PORT="${PORT:-19981}"
API_PORT="${API_PORT:-$(env_get CODX_DEV_API_PORT)}"; API_PORT="${API_PORT:-19980}"
BIND="${BIND:-$(env_get CODX_DEV_BIND)}";           BIND="${BIND:-127.0.0.1}"
COWORKING="${COWORKING:-$(env_get CODX_DEV_COWORKING)}"; COWORKING="${COWORKING:-0}"
[[ "$PORT" =~ ^[0-9]+$ && "$API_PORT" =~ ^[0-9]+$ ]] \
    || die "ports must be numeric (--port ${PORT}, --api-port ${API_PORT})"

# Settings: flags win, then the stored values, then defaults.
PROVIDER="${PROVIDER:-$(env_get CODX_JUNIOR_AI_PROVIDER)}"; PROVIDER="${PROVIDER:-deepseek}"
if [[ -n "$KEY_FILE" ]]; then
    [[ -r "$KEY_FILE" ]] || die "cannot read --key-file: $KEY_FILE"
    API_KEY="$(head -n 1 "$KEY_FILE" | tr -d '[:space:]')"
fi
[[ -n "$API_KEY" ]] || API_KEY="$(env_get CODX_JUNIOR_AI_API_KEY)"
API_URL="${API_URL:-$(env_get CODX_JUNIOR_AI_API_URL)}"
MODEL="${MODEL:-$(env_get CODX_JUNIOR_AI_MODEL)}"
ADMIN_USER="${ADMIN_USER:-$(env_get CODX_JUNIOR_ADMIN_USER)}"; ADMIN_USER="${ADMIN_USER:-admin}"
ADMIN_PASS="${ADMIN_PASS:-$(env_get CODX_JUNIOR_ADMIN_PASSWORD)}"
ADMIN_EMAIL="${ADMIN_EMAIL:-$(env_get CODX_JUNIOR_ADMIN_EMAIL)}"
VAULT_KEY="$(env_get CODX_JUNIOR_VAULT_KEY)"
[[ -n "$VAULT_KEY" ]] || VAULT_KEY="$(rand_key)"
if [[ -z "$ADMIN_PASS" ]]; then
    ADMIN_PASS="$(rand_pass)"
    ADMIN_GENERATED=1
else
    ADMIN_GENERATED=0
fi

env_set CODX_DEV_SOURCE "$SOURCE"
env_set CODX_DEV_PROJECTS "$PROJECTS"
env_set CODX_DEV_SETTINGS "$DEV_HOME/settings"
env_set CODX_DEV_ANALYTICS "$DEV_HOME/analytics"
env_set CODX_DEV_API_LOGS "$DEV_HOME/api-logs"
env_set CODX_DEV_CALENDAR "$DEV_HOME/calendar"
env_set CODX_DEV_COMPANIES "$DEV_HOME/companies"
env_set CODX_DEV_STATIC "$DEV_HOME/static"
env_set CODX_DEV_SUPERVISOR_LOGS "$DEV_HOME/logs/supervisor"
env_set CODX_DEV_API_FILE_LOGS "$DEV_HOME/logs/api"
env_set CODX_DEV_SUPERVISORD_CONF "$DEV_DIR/supervisord.dev-shared.conf"
env_set CODX_DEV_TMP "$DEV_HOME/tmp"
env_set CODX_DEV_CACHE "$DEV_HOME/cache"
env_set CODX_DEV_PORT "$PORT"
env_set CODX_DEV_API_PORT "$API_PORT"
env_set CODX_DEV_BIND "$BIND"
env_set CODX_DEV_IMAGE "$IMAGE"
env_set CODX_DEV_CONTAINER "$CONTAINER"
env_set CODX_DEV_COWORKING "$COWORKING"
env_set CODX_JUNIOR_AI_PROVIDER "$PROVIDER"
env_set CODX_JUNIOR_AI_API_KEY "$API_KEY"
env_set CODX_JUNIOR_AI_API_URL "$API_URL"
env_set CODX_JUNIOR_AI_MODEL "$MODEL"
env_set CODX_JUNIOR_VAULT_KEY "$VAULT_KEY"
env_set CODX_JUNIOR_ADMIN_USER "$ADMIN_USER"
env_set CODX_JUNIOR_ADMIN_PASSWORD "$ADMIN_PASS"
env_set CODX_JUNIOR_ADMIN_EMAIL "$ADMIN_EMAIL"

mkdir -p \
    "$DEV_HOME/settings" "$DEV_HOME/analytics/chats" "$DEV_HOME/api-logs" \
    "$DEV_HOME/calendar" "$DEV_HOME/companies" "$DEV_HOME/static/uploads" \
    "$DEV_HOME/logs/supervisor" "$DEV_HOME/logs/api" \
    "$DEV_HOME/tmp" "$DEV_HOME/cache"

compose() {
    local files=(-f "${DEV_DIR}/docker-compose.dev-shared.yaml")
    [[ "$COWORKING" == "1" ]] && files+=(-f "${DEV_DIR}/docker-compose.coworking.yaml")
    docker compose --env-file "$ENV_FILE" "${files[@]}" "$@"
}

# --- identity -----------------------------------------------------------------
# The ONE pair of numbers the stack is built for (scripts/identity.sh): CODX_UID
# / CODX_GID when the operator pins them, else 1000:1000. Every folder this
# script hands to the container and every process inside it has to use it.
read -r IDENTITY_UID IDENTITY_GID < <(codx_identity_resolve)

wait_healthy() {
    local status="starting" f
    log "Waiting for the API (first boot imports the checkout and bootstraps)"
    for _ in $(seq 1 150); do
        status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$CONTAINER" 2>/dev/null || echo missing)"
        [[ "$status" == "healthy" ]] && break
        case "$status" in
            unhealthy|exited|missing) break ;;
        esac
        sleep 2
    done
    if [[ "$status" != "healthy" ]]; then
        docker logs --tail 40 "$CONTAINER" 2>&1 || true
        for f in supervisord api api-background web; do
            [[ -f "$DEV_HOME/logs/supervisor/${f}.log" ]] || continue
            echo "--- ${f}.log (tail) ---"
            tail -n 40 "$DEV_HOME/logs/supervisor/${f}.log" || true
        done
        die "the API did not become healthy (${status}). Logs above; see dev/README.md (missing Python deps?)."
    fi
}

# The entrypoint starts as root, claims the folders and execs supervisord as the
# identity. `docker exec` enters as root and would answer the wrong question, so
# the proof is the live process table (codx_identity_container_uid).
verify_identity() {
    local uid
    uid="$(codx_identity_container_uid "$CONTAINER" || true)"
    if [[ -z "$uid" ]]; then
        warn "could not read the identity of the running supervisor (still starting?)"
        return 1
    fi
    if [[ "$uid" != "$IDENTITY_UID" ]]; then
        warn "supervisord runs as uid ${uid}, expected ${IDENTITY_UID}:${IDENTITY_GID}"
        warn "this image does not bake the entrypoint of this checkout: $0 --rebuild-all"
        return 1
    fi
    log "Identity ok: supervisord runs as ${IDENTITY_UID}:${IDENTITY_GID}"
}

# --- lifecycle actions -------------------------------------------------------
if [[ "$ACTION" == "logs" ]]; then
    # supervisord redirects every program to a file; `docker logs` only has the
    # entrypoint banner. Follow the files (they are on the host too).
    logs=(
        "$DEV_HOME/logs/supervisor/supervisord.log"
        "$DEV_HOME/logs/supervisor/api.log"
        "$DEV_HOME/logs/supervisor/api-background.log"
        "$DEV_HOME/logs/supervisor/web.log"
    )
    existing=()
    for f in "${logs[@]}"; do [[ -f "$f" ]] && existing+=("$f"); done
    if [[ ${#existing[@]} -eq 0 ]]; then
        die "no logs yet under $DEV_HOME/logs/supervisor (has the stack started?)"
    fi
    tail -n 30 -F "${existing[@]}"
    exit 0
fi
if [[ "$ACTION" == "status" ]]; then
    compose ps
    echo
    echo "identity: ${IDENTITY_UID}:${IDENTITY_GID}  (the stack standard; set CODX_UID/CODX_GID to pin another)"
    RUNNING_UID="$(codx_identity_container_uid "$CONTAINER" || true)"
    if [[ -n "$RUNNING_UID" ]]; then
        if [[ "$RUNNING_UID" == "$IDENTITY_UID" ]]; then
            echo "running : uid ${RUNNING_UID} (ok)"
        else
            echo "running : uid ${RUNNING_UID} (MISMATCH: re-create it with --rebuild-all)"
        fi
    fi
    echo
    docker exec "$CONTAINER" supervisorctl status 2>/dev/null \
        || warn "the container is not running (or has no supervisor)"
    exit 0
fi
if [[ "$ACTION" == "purge" ]]; then
    if [[ "$ASSUME_YES" != "1" ]]; then
        if [[ -t 0 ]]; then
            printf 'Stop the stack and delete %s (settings, analytics, logs)? [y/N] ' "$DEV_HOME"
            read -r answer || answer=""
            [[ "${answer,,}" == "y" || "${answer,,}" == "yes" ]] || die "aborted"
        else
            die "--purge needs --yes when stdin is not a terminal"
        fi
    fi
    case "$DEV_HOME" in
        /|/home|/root|"$SOURCE") die "refusing to delete $DEV_HOME" ;;
    esac
    log "Stopping the dev stack"
    compose down --remove-orphans || true
    log "Deleting $DEV_HOME"
    if [[ "$(id -u)" -eq 0 ]]; then
        rm -rf -- "$DEV_HOME"
    else
        # The container runs as root, so its files in the state folder are
        # root-owned: a plain rm stops at the first one.
        sudo rm -rf -- "$DEV_HOME" || die "could not delete ${DEV_HOME}"
    fi
    log "Purged."
    exit 0
fi
if [[ "$ACTION" == "down" ]]; then
    log "Stopping the dev stack (state is kept)"
    compose down --remove-orphans || true
    log "Stopped. State: $DEV_HOME"
    exit 0
fi

# --- rebuild-all: migrate an instance from before the 1000:1000 identity -----
if [[ "$ACTION" == "rebuild" ]]; then
    log "Rebuilding the dev stack for identity ${IDENTITY_UID}:${IDENTITY_GID}"

    # The bind mount is resolved by the DAEMON, so the source has to be a path
    # the daemon knows. The usual mistake is running this from inside the dev
    # container: there ${SOURCE} is /home/codx-junior/codx-junior, a path the
    # daemon does not have, and the recreated stack would mount nothing.
    MOUNTED="$(docker inspect "$CONTAINER" \
        --format '{{range .Mounts}}{{if eq .Destination "/home/codx-junior/codx-junior"}}{{.Source}}{{end}}{{end}}' \
        2>/dev/null || true)"
    if [[ -n "$MOUNTED" && "$MOUNTED" != "$SOURCE" ]]; then
        here_id="$(stat -c '%d:%i' "$SOURCE" 2>/dev/null || true)"
        there_id="$(stat -c '%d:%i' "$MOUNTED" 2>/dev/null || true)"
        if [[ -z "$here_id" || -z "$there_id" || "$here_id" != "$there_id" ]]; then
            warn "the running container mounts ${MOUNTED}, not ${SOURCE}"
            die "the daemon resolves the bind path: run this on the Docker host with --source ${MOUNTED}"
        fi
        warn "${SOURCE} and ${MOUNTED} are the same folder; using ${MOUNTED} for the bind mount"
        SOURCE="$MOUNTED"
        env_set CODX_DEV_SOURCE "$SOURCE"
    fi

    log "1/5 stopping the stack"
    compose down --remove-orphans || true

    log "2/5 migrating the ownership of the state, the projects and the checkout"
    # Idempotent: a path that already belongs to the identity costs one stat().
    # The checkout is included because it is bind-mounted and writable at runtime
    # (.codx, client/node_modules/.vite, `git pull` from the dev menu).
    bash "${ROOT}/scripts/fix_permissions.sh" --apply "$DEV_HOME" "$PROJECTS" "$SOURCE" \
        || warn "some paths could not be migrated; see the report above"

    log "3/5 rebuilding $IMAGE (bakes this checkout's entrypoint, the one that drops root)"
    docker build -f "$SOURCE/codx-junior-installer/demo/Dockerfile.dev" -t "$IMAGE" "$SOURCE" \
        || die "the image build failed; the previous image is still there"

    log "4/5 recreating the container"
    compose up -d --force-recreate --remove-orphans

    log "5/5 verifying the identity"
    wait_healthy
    verify_identity \
        || die "the stack answers but NOT as ${IDENTITY_UID}:${IDENTITY_GID}; see the warnings above"

    cat <<DONE

=============================================================================
 codx-junior dev migrated to ${IDENTITY_UID}:${IDENTITY_GID}

   Web UI   http://${BIND}:${PORT}
   Source   ${SOURCE}
            owned by ${IDENTITY_UID}:${IDENTITY_GID} (bind-mounted, writable)
   Projects ${PROJECTS}
   State    ${DEV_HOME}
   Status   ${ROOT}/dev-install-shared.sh --status
=============================================================================
DONE
    exit 0
fi

# --- image: build once, rebuild on demand -----------------------------------
# Reusing the image is the point of the cache, with one exception that is not
# optional: Dockerfile.dev COPYs the entrypoint at build time, so an image built
# before the 1000:1000 change carries the ROOT-era script forever. Recreating the
# container would re-run that script and supervisord would keep running as root.
if [[ "$DO_BUILD" -eq 1 ]] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    log "Building $IMAGE from $SOURCE (first run: pulls the base image and runs npm ci, minutes)"
    docker build -f "$SOURCE/codx-junior-installer/demo/Dockerfile.dev" -t "$IMAGE" "$SOURCE"
elif ! codx_identity_image_has_entrypoint "$IMAGE"; then
    warn "$IMAGE predates the ${IDENTITY_UID}:${IDENTITY_GID} identity (its entrypoint runs as root)"
    log "Rebuilding $IMAGE once so the entrypoint of this checkout is baked in"
    docker build -f "$SOURCE/codx-junior-installer/demo/Dockerfile.dev" -t "$IMAGE" "$SOURCE"
else
    log "Using the existing image $IMAGE (use --build to rebuild it)"
fi

# --- start -------------------------------------------------------------------
log "Starting codx-junior dev"
compose up -d --remove-orphans

if [[ "$DO_WAIT" -eq 1 ]]; then
    wait_healthy
    verify_identity \
        || warn "the API answers but not as ${IDENTITY_UID}:${IDENTITY_GID}; re-create it with $0 --rebuild-all"
fi

# Apply the provider/idempotent bootstrap once the API answers.
docker exec "$CONTAINER" curl -fsS -X POST http://127.0.0.1:19980/api/bootstrap/apply >/dev/null 2>&1 \
    || warn "could not apply the provider automatically (configure it in the UI)"

if [[ "$DO_SYNC" -eq 1 ]]; then
    warn "Syncing Python dependencies from api/pyproject.toml (network; lost when the container is recreated)"
    docker exec "$CONTAINER" bash -lc \
        'cd /home/codx-junior/codx-junior/api && /home/codx-junior/.venv/bin/pip install -e .'
    docker exec "$CONTAINER" supervisorctl restart api api-background
fi

# --- summary -----------------------------------------------------------------
ADMIN_PASS_NOTE="  (stored in ${ENV_FILE})"
[[ "$ADMIN_GENERATED" == "1" ]] && ADMIN_PASS_NOTE="  (generated, stored in ${ENV_FILE})"
[[ -n "$API_KEY" ]] || warn "no provider API key: the UI loads, chat needs a key in $ENV_FILE"

cat <<DONE

=============================================================================
 codx-junior dev is running

   Web UI   http://${BIND}:${PORT}
   API      http://${BIND}:${API_PORT}/api/health
   Login    ${ADMIN_USER} / ${ADMIN_PASS}${ADMIN_PASS_NOTE}

   Source   ${SOURCE}
            -> /home/codx-junior/codx-junior   (live, edit it in place)
   Projects ${PROJECTS}
            -> /home/codx-junior-projects
   State    ${DEV_HOME}
            settings, analytics, api-logs, calendar, companies, static, logs
   Scratch  ${DEV_HOME}/tmp + ${DEV_HOME}/cache
            TMPDIR and the pip/npm/uv caches: outside the mounted checkout
            audit: ${ROOT}/dev-install-shared.sh --clean-scratch
   Identity ${IDENTITY_UID}:${IDENTITY_GID}
            the container does not run as root (CODX_UID/CODX_GID else 1000:1000)

   UI      edit client/src/**  -> Vite HMR, no restart
   API     ${ROOT}/dev/restart-api.sh          (api only)
           ${ROOT}/dev/restart-api.sh all      (api + background worker)
   Logs    ${DEV_HOME}/logs/supervisor/{api,api-background,web,supervisord}.log
   Status  ${ROOT}/dev-install-shared.sh --status
   Stop    ${ROOT}/dev-install-shared.sh --down
=============================================================================
DONE
