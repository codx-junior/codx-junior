#!/usr/bin/env bash
# =============================================================================
# codx-junior — build and publish the Docker images
#
# One command builds the two images the installer pulls and pushes them to
# Docker Hub:
#
#   * app   codxjuniorai/codx-junior:<tag>        codx-junior-installer/demo/Dockerfile
#   * dind  codxjuniorai/codx-junior:dind         codx-junior-installer/dind/Dockerfile
#   * dev   codxjuniorai/codx-junior:dev          codx-junior-installer/demo/Dockerfile.dev
#           (opt-in with --dev; it extends the app image built above)
#
# Credentials come from an env file, never from the command line:
#
#   codx-junior-installer/.env
#     DOCKERHUB_LOGIN=codxjuniorai
#     DOCKERHUB_TOKEN=dckr_pat_...
#
# The file is gitignored. `--env-file PATH` (or DOCKERHUB_ENV_FILE) overrides it;
# the repository root `.env` is used as a fallback. Environment variables that
# are already exported take precedence over the file, so CI can keep using
# secrets.
#
# Examples:
#   ./scripts/build_and_publish.sh                     # app:latest + dind
#   ./scripts/build_and_publish.sh --dry-run           # print everything, no token
#   ./scripts/build_and_publish.sh --no-push           # local build only
#   ./scripts/build_and_publish.sh --tag v0.0.2 --tag latest
#   ./scripts/build_and_publish.sh --dev --platforms linux/amd64,linux/arm64
#   ./scripts/build_and_publish.sh --app-only --no-push --smoke-test
#
# The token is fed to `docker login --password-stdin` and is never echoed, never
# written to a file and never placed on a command line.
#
# Exit codes: 0 success, 1 failure, 2 usage error.
# =============================================================================
set -Eeuo pipefail
umask 022

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd -P)"
ROOT="$(cd -- "${SCRIPT_DIR}/.." >/dev/null 2>&1 && pwd -P)"
cd "${ROOT}"

APP_DOCKERFILE="codx-junior-installer/demo/Dockerfile"
DIND_DOCKERFILE="codx-junior-installer/dind/Dockerfile"
DEV_DOCKERFILE="codx-junior-installer/demo/Dockerfile.dev"
APP_CONTEXT="."
DIND_CONTEXT="codx-junior-installer"
DEV_CONTEXT="."

APP_DESCRIPTION="the application image the installer pulls"
DIND_DESCRIPTION="the Docker-in-Docker wrapper"
DEV_DESCRIPTION="the Vite development image (opt-in)"

C_RESET=$'\033[0m'
C_GREEN=$'\033[1;32m'
C_YELLOW=$'\033[1;33m'
C_RED=$'\033[1;31m'

log()  { printf '%s==>%s %s\n' "${C_GREEN}" "${C_RESET}" "$*"; }
warn() { printf '%s==>%s %s\n' "${C_YELLOW}" "${C_RESET}" "$*" >&2; }
die()  { printf '%sERROR:%s %s\n' "${C_RED}" "${C_RESET}" "$*" >&2; exit 1; }
usage_error() { die "$* (try --help)"; }

usage() {
    cat <<'USAGE'
Build and publish the codx-junior images to Docker Hub.

Usage:
  ./scripts/build_and_publish.sh [options]

Images:
  app    codxjuniorai/codx-junior:<tag>       (default: latest)
  dind   codxjuniorai/codx-junior:dind        (built with the app by default)
  dev    codxjuniorai/codx-junior:dev         (--dev; built from the app image)

Selection:
  (default)          app + dind
  --app-only         only the application image
  --dind-only        only the DIND wrapper
  --dev              app + dind + the development image
  --all              alias of --dev

Tags and platforms:
  --tag TAG          tag for the app image; repeatable (default: latest).
                     Passing any --tag replaces the default tag list.
  --dind-tag TAG     DIND tag (default: dind)
  --dev-tag TAG      development tag (default: dev)
  --platforms LIST   buildx platforms (default: the host platform).
                     Use linux/amd64,linux/arm64 for a multi-arch release.

Publishing:
  --no-push          build locally (--load), do not push or log in
  --no-cache         pass --no-cache to the build
  --pull             always pull the base images
  --smoke-test       run the app image and wait for GET /api/health
  --dry-run          print the docker commands; never call docker
  --env-file PATH    read credentials/settings from PATH
  -h, --help         show this help
Credential file (first match):
  $DOCKERHUB_ENV_FILE / $CODX_DOCKERHUB_ENV
  codx-junior-installer/.env
  .env

The file may contain:
  DOCKERHUB_LOGIN       Docker Hub user/organisation (required to push)
  DOCKERHUB_TOKEN       access token (required to push; never printed)
  DOCKERHUB_NAMESPACE   image namespace      (default: codxjuniorai)
  DOCKERHUB_REGISTRY    registry host        (default: docker.io)
  IMAGE_NAME            repository name      (default: codx-junior)
  IMAGE_TAGS            comma separated app tags
  PLATFORMS             buildx platforms

Environment overrides (same names) win over the env file. Build provenance is
read from git and passed to the app image as CODX_JUNIOR_BUILD_VERSION,
CODX_JUNIOR_BUILD_REF and CODX_JUNIOR_BUILD_COMMIT; set those variables to
override it.
USAGE
}

is_true() {
    case "${1,,}" in
        true|1|yes|y|on) return 0 ;;
        *) return 1 ;;
    esac
}

# ---------------------------------------------------------------------------
# 1. Locate and read the credentials file
# ---------------------------------------------------------------------------
# Pre-scan only for --env-file: the file has to be read before the remaining
# options (and their environment defaults) are resolved.
ENV_FILE_ARG=""
args=("$@")
for ((i = 0; i < ${#args[@]}; i++)); do
    case "${args[$i]}" in
        --env-file)     [[ $((i + 1)) -lt ${#args[@]} ]] && ENV_FILE_ARG="${args[$((i + 1))]}" ;;
        --env-file=*)   ENV_FILE_ARG="${args[$i]#*=}" ;;
        -h|--help)      usage; exit 0 ;;
    esac
done

ENV_FILE=""
if [[ -n "${ENV_FILE_ARG}" ]]; then
    ENV_FILE="${ENV_FILE_ARG}"
elif [[ -n "${DOCKERHUB_ENV_FILE:-}" ]]; then
    ENV_FILE="${DOCKERHUB_ENV_FILE}"
elif [[ -n "${CODX_DOCKERHUB_ENV:-}" ]]; then
    ENV_FILE="${CODX_DOCKERHUB_ENV}"
elif [[ -f "${ROOT}/codx-junior-installer/.env" ]]; then
    ENV_FILE="${ROOT}/codx-junior-installer/.env"
elif [[ -f "${ROOT}/.env" ]]; then
    ENV_FILE="${ROOT}/.env"
fi

# Read KEY=VALUE lines as data. Do NOT `source` the file: a credentials file is
# not a shell program, and sourcing it would execute anything it contains.
load_env_file() {
    local file="$1" line key value
    while IFS= read -r line || [[ -n "${line}" ]]; do
        line="${line%$'\r'}"
        [[ "${line}" =~ ^[[:space:]]*# ]] && continue
        [[ "${line}" =~ ^[[:space:]]*$ ]] && continue
        if [[ "${line}" =~ ^[[:space:]]*export[[:space:]]+(.*)$ ]]; then
            line="${BASH_REMATCH[1]}"
        fi
        [[ "${line}" == *=* ]] || continue
        key="${line%%=*}"
        key="${key//[[:space:]]/}"
        value="${line#*=}"
        [[ "${key}" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
        # Strip one pair of surrounding quotes, as compose/env files allow.
        if [[ "${value}" == \"*\" && "${#value}" -ge 2 ]]; then
            value="${value:1:${#value}-2}"
        elif [[ "${value}" == \'*\' && "${#value}" -ge 2 ]]; then
            value="${value:1:${#value}-2}"
        fi
        # The process environment always wins over the file (CI secrets).
        if [[ -z "${!key:-}" ]]; then
            printf -v "${key}" '%s' "${value}"
            export "${key?}"
        fi
    done < "${file}"
}

if [[ -n "${ENV_FILE}" ]]; then
    [[ -f "${ENV_FILE}" ]] || die "env file not found: ${ENV_FILE}"
    [[ -r "${ENV_FILE}" ]] || die "env file is not readable: ${ENV_FILE}"
    _mode="$(stat -c '%a' "${ENV_FILE}" 2>/dev/null || true)"
    if [[ -n "${_mode}" && "${_mode: -1}" =~ [4-7] ]]; then
        warn "${ENV_FILE} is world-readable; run: chmod 600 ${ENV_FILE}"
    fi
    unset _mode
    load_env_file "${ENV_FILE}"
fi

# ---------------------------------------------------------------------------
# 2. Options (CLI overrides the env file) and defaults
# ---------------------------------------------------------------------------
# Credentials. DOCKERHUB_LOGIN is the documented name; the older
# DOCKERHUB_USER / DOCKERHUB_USERNAME names keep existing CI snippets working.
LOGIN="${DOCKERHUB_LOGIN:-${DOCKERHUB_USER:-${DOCKERHUB_USERNAME:-}}}"
TOKEN="${DOCKERHUB_TOKEN:-}"
LOGIN="$(printf '%s' "${LOGIN}" | tr -d '[:space:]')"
TOKEN="$(printf '%s' "${TOKEN}" | tr -d '[:space:]')"

REGISTRY="${DOCKERHUB_REGISTRY:-docker.io}"
NAMESPACE="${DOCKERHUB_NAMESPACE:-codxjuniorai}"
REPO="${IMAGE_NAME:-codx-junior}"

host_platform() {
    case "$(uname -m)" in
        aarch64|arm64) printf 'linux/arm64' ;;
        armv7l|armhf)  printf 'linux/arm/v7' ;;
        *)             printf 'linux/amd64' ;;
    esac
}
PLATFORMS="${PLATFORMS:-$(host_platform)}"

PUSH=1
DRY_RUN=0
NO_CACHE=0
PULL=0
SMOKE_TEST=0
BUILD_APP=1
BUILD_DIND=1
BUILD_DEV=0
DIND_TAG="${DIND_TAG:-dind}"
DEV_TAG="${DEV_TAG:-dev}"

declare -a CLI_TAGS=()
CLI_TAGS_SEEN=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --app-only)   BUILD_APP=1; BUILD_DIND=0; BUILD_DEV=0; shift ;;
        --dind-only)  BUILD_APP=0; BUILD_DIND=1; BUILD_DEV=0; shift ;;
        --dev|--all)  BUILD_APP=1; BUILD_DIND=1; BUILD_DEV=1; shift ;;
        --tag)        [[ $# -ge 2 && -n "$2" ]] || usage_error "--tag needs a value"
                      [[ "${CLI_TAGS_SEEN}" == "1" ]] || CLI_TAGS=()
                      CLI_TAGS_SEEN=1; CLI_TAGS+=("$2"); shift 2 ;;
        --tag=*)      [[ "${CLI_TAGS_SEEN}" == "1" ]] || CLI_TAGS=()
                      CLI_TAGS_SEEN=1; CLI_TAGS+=("${1#*=}"); shift ;;
        --dind-tag)   [[ $# -ge 2 && -n "$2" ]] || usage_error "--dind-tag needs a value"
                      DIND_TAG="$2"; shift 2 ;;
        --dind-tag=*) DIND_TAG="${1#*=}"; shift ;;
        --dev-tag)    [[ $# -ge 2 && -n "$2" ]] || usage_error "--dev-tag needs a value"
                      DEV_TAG="$2"; shift 2 ;;
        --dev-tag=*)  DEV_TAG="${1#*=}"; shift ;;
        --platforms)  [[ $# -ge 2 && -n "$2" ]] || usage_error "--platforms needs a value"
                      PLATFORMS="$2"; shift 2 ;;
        --platforms=*) PLATFORMS="${1#*=}"; shift ;;
        --no-push)    PUSH=0; shift ;;
        --no-cache)   NO_CACHE=1; shift ;;
        --pull)       PULL=1; shift ;;
        --smoke-test) SMOKE_TEST=1; shift ;;
        --dry-run)    DRY_RUN=1; shift ;;
        --env-file)   [[ $# -ge 2 && -n "$2" ]] || usage_error "--env-file needs a value"
                      ENV_FILE="$2"; shift 2 ;;
        --env-file=*) ENV_FILE="${1#*=}"; shift ;;
        -h|--help)    usage; exit 0 ;;
        *)            usage_error "unknown argument: $1" ;;
    esac
done

# App tags: CLI --tag wins over IMAGE_TAGS from the env file, which wins over
# the default. An explicit version tag is never silently accompanied by latest.
declare -a TAGS=()
if [[ "${CLI_TAGS_SEEN}" == "1" ]]; then
    TAGS=("${CLI_TAGS[@]}")
elif [[ -n "${IMAGE_TAGS:-}" ]]; then
    IFS=',' read -r -a _env_tags <<< "${IMAGE_TAGS}"
    for _tag in "${_env_tags[@]}"; do
        _tag="${_tag//[[:space:]]/}"
        [[ -n "${_tag}" ]] && TAGS+=("${_tag}")
    done
    unset _env_tags _tag
fi
[[ ${#TAGS[@]} -gt 0 ]] || TAGS=("latest")

# A `--tag vX.Y.Z` is a release tag: the image provenance and the tag must
# agree, exactly like the release workflow. Without one, a main build reports
# 0.0.0-main.<commit>.
RELEASE_TAG=""
for _tag in "${TAGS[@]}"; do
    if [[ "${_tag}" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        RELEASE_TAG="${_tag}"
        break
    fi
done
unset _tag

# Validate tags before building anything (Docker only rejects them later).
validate_tag() {
    [[ "$1" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$ ]] \
        || die "invalid image tag: '$1'"
}
for _tag in "${TAGS[@]}"; do validate_tag "${_tag}"; done
validate_tag "${DIND_TAG}"
validate_tag "${DEV_TAG}"
unset _tag

[[ -n "${PLATFORMS}" ]] || die "PLATFORMS is empty"
if [[ "${NAMESPACE}/${REPO}" =~ [A-Z] ]]; then
    die "Docker Hub namespaces/repositories must be lowercase: ${NAMESPACE}/${REPO}"
fi
if [[ "${PUSH}" == "0" && "${PLATFORMS}" == *,* ]]; then
    die "--no-push cannot load a multi-platform build; pass one --platforms value"
fi

APP_REFS=()
for _tag in "${TAGS[@]}"; do
    APP_REFS+=("${REGISTRY}/${NAMESPACE}/${REPO}:${_tag}")
done
unset _tag
APP_BASE_REF="${APP_REFS[0]}"
DIND_REF="${REGISTRY}/${NAMESPACE}/${REPO}:${DIND_TAG}"
DEV_REF="${REGISTRY}/${NAMESPACE}/${REPO}:${DEV_TAG}"

# ---------------------------------------------------------------------------
# 3. Provenance (what /api/health reports)
# ---------------------------------------------------------------------------
PROVENANCE=()
if [[ "${BUILD_APP}" == "1" ]]; then
    if git -C "${ROOT}" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        COMMIT="${CODX_JUNIOR_BUILD_COMMIT:-$(git -C "${ROOT}" rev-parse --short=12 HEAD)}"
        EXACT_TAG="$(git -C "${ROOT}" describe --tags --exact-match HEAD 2>/dev/null || true)"
        if [[ -n "${RELEASE_TAG}" ]]; then
            REF="${CODX_JUNIOR_BUILD_REF:-${RELEASE_TAG}}"
            VERSION="${CODX_JUNIOR_BUILD_VERSION:-${RELEASE_TAG#v}}"
        elif [[ -n "${EXACT_TAG}" && "${EXACT_TAG}" == v* ]]; then
            REF="${CODX_JUNIOR_BUILD_REF:-${EXACT_TAG}}"
            VERSION="${CODX_JUNIOR_BUILD_VERSION:-${EXACT_TAG#v}}"
        else
            BRANCH="$(git -C "${ROOT}" rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
            [[ -n "${BRANCH}" && "${BRANCH}" != "HEAD" ]] || BRANCH="main"
            REF="${CODX_JUNIOR_BUILD_REF:-${BRANCH//\//-}}"
            VERSION="${CODX_JUNIOR_BUILD_VERSION:-0.0.0-${REF}.${COMMIT}}"
        fi
    else
        COMMIT="${CODX_JUNIOR_BUILD_COMMIT:-unknown}"
        REF="${CODX_JUNIOR_BUILD_REF:-unknown}"
        VERSION="${CODX_JUNIOR_BUILD_VERSION:-unknown}"
    fi
    PROVENANCE=(
        --build-arg "CODX_JUNIOR_BUILD_VERSION=${VERSION}"
        --build-arg "CODX_JUNIOR_BUILD_REF=${REF}"
        --build-arg "CODX_JUNIOR_BUILD_COMMIT=${COMMIT}"
    )
else
    COMMIT=""; REF=""; VERSION=""
fi

# Extra build arguments from the env file (space separated KEY=VALUE pairs).
APP_EXTRA_ARGS=()
if [[ -n "${BUILD_ARGS:-}" ]]; then
    read -r -a APP_EXTRA_ARGS <<< "${BUILD_ARGS}"
fi

# ---------------------------------------------------------------------------
# 4. Helpers
# ---------------------------------------------------------------------------
# Print the command with shell quoting; never print a secret (there is none in
# these arrays: the token only travels through docker login's stdin).
run() {
    if [[ "${DRY_RUN}" == "1" ]]; then
        printf '  (dry-run)'
        printf ' %q' "$@"
        printf '\n'
        return 0
    fi
    "$@"
}

has_stored_credentials() {
    local cfg="${DOCKER_CONFIG:-${HOME}/.docker}/config.json"
    [[ -f "${cfg}" ]] || return 1
    grep -q '"auths"' "${cfg}"
}

login() {
    if [[ "${PUSH}" == "0" ]]; then
        log "build only (--no-push): skipping docker login"
        return 0
    fi
    if [[ -n "${TOKEN}" ]]; then
        [[ -n "${LOGIN}" ]] || die "DOCKERHUB_TOKEN is set but DOCKERHUB_LOGIN is empty"
        log "logging in to ${REGISTRY} as ${LOGIN}"
        if [[ "${DRY_RUN}" == "1" ]]; then
            printf '  (dry-run) docker login --username %q --password-stdin %q\n' \
                "${LOGIN}" "${REGISTRY}"
        else
            # The token is only on stdin: not in argv, not in the process list.
            printf '%s' "${TOKEN}" | \
                docker login --username "${LOGIN}" --password-stdin "${REGISTRY}" >/dev/null \
                || die "docker login failed for ${LOGIN} on ${REGISTRY}"
        fi
        # The builds authenticate through the Docker credential store; drop the
        # token from this shell's environment so child processes cannot see it.
        unset DOCKERHUB_TOKEN TOKEN
    elif [[ "${DRY_RUN}" == "1" ]]; then
        warn "dry-run: no DOCKERHUB_TOKEN; docker login skipped"
    elif has_stored_credentials; then
        warn "no DOCKERHUB_TOKEN: using the existing docker credential store"
    else
        die "no Docker Hub credentials. Set DOCKERHUB_LOGIN and DOCKERHUB_TOKEN in ${ENV_FILE:-an env file}, or pass --no-push."
    fi
}

build_one() {
    local label="$1" dockerfile="$2" context="$3"
    shift 3

    # Refs come first, then "--", then extra build arguments. Several refs in
    # one build are what makes "v0.0.2,latest" a single multi-tag push.
    local -a refs=()
    while [[ $# -gt 0 && "$1" != "--" ]]; do
        refs+=("$1")
        shift
    done
    [[ ${#refs[@]} -gt 0 ]] || die "${label}: no image reference"
    [[ "${1:-}" == "--" ]] && shift
    local -a extra_args=("$@")

    [[ -f "${dockerfile}" ]] || die "${label} Dockerfile not found: ${dockerfile}"
    [[ -d "${context}" ]] || die "${label} build context not found: ${context}"

    local -a cmd=(
        docker buildx build
        --file "${dockerfile}"
        --platform "${PLATFORMS}"
    )
    local ref
    for ref in "${refs[@]}"; do
        cmd+=(--tag "${ref}")
    done
    if [[ "${NO_CACHE}" == "1" ]]; then cmd+=(--no-cache); fi
    if [[ "${PULL}" == "1" ]]; then cmd+=(--pull); fi
    if [[ "${PUSH}" == "1" ]]; then
        cmd+=(--push)
    else
        cmd+=(--load)
    fi
    if [[ ${#extra_args[@]} -gt 0 ]]; then
        cmd+=("${extra_args[@]}")
    fi
    cmd+=("${context}")

    log "building ${label}: ${refs[*]} (${PLATFORMS})"
    run "${cmd[@]}"
}

smoke_test_app() {
    [[ "${SMOKE_TEST}" == "1" ]] || return 0
    [[ "${BUILD_APP}" == "1" ]] || return 0
    if [[ "${DRY_RUN}" == "1" ]]; then
        log "dry-run: smoke test skipped"
        return 0
    fi

    # Probe INSIDE the container, through nginx on 19981. Publishing a host
    # port would fail on hosts where 19981 is taken, and is unreachable from a
    # sandboxed/remote Docker client even when the image is healthy.
    local name="codx-junior-publish-smoke-$$"
    local url="http://127.0.0.1:19981/api/health"
    local body=""
    local ok=0

    log "smoke testing ${APP_BASE_REF} (inside the container)"
    docker rm -f "${name}" >/dev/null 2>&1 || true
    if ! docker run -d --name "${name}" "${APP_BASE_REF}" >/dev/null; then
        die "could not start ${APP_BASE_REF} for the smoke test"
    fi
    SMOKE_CONTAINER="${name}"
    for _ in $(seq 1 60); do
        if body="$(docker exec "${name}" curl -fsS --max-time 5 "${url}" 2>/dev/null)"; then
            ok=1
            break
        fi
        # A crash-looping container will never answer; fail now instead of
        # waiting the full two minutes.
        [[ "$(docker inspect -f '{{.State.Running}}' "${name}" 2>/dev/null || true)" == "true" ]] || break
        sleep 2
    done
    if [[ "${ok}" != "1" ]]; then
        warn "smoke test failed; last container logs:"
        docker logs "${name}" 2>&1 | tail -40 || true
        docker exec "${name}" sh -c 'tail -40 /var/log/codx-junior-supervisor/api.log' 2>/dev/null || true
        die "GET ${url} never answered inside ${name}"
    fi
    docker rm -f "${name}" >/dev/null 2>&1 || true
    SMOKE_CONTAINER=""
    log "smoke test OK: ${body}"
}

# A failed or interrupted smoke test must not leave a container running.
SMOKE_CONTAINER=""
cleanup() {
    if [[ -n "${SMOKE_CONTAINER}" ]]; then
        docker rm -f "${SMOKE_CONTAINER}" >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT

# ---------------------------------------------------------------------------
# 5. Build and push
# ---------------------------------------------------------------------------
if [[ "${DRY_RUN}" != "1" ]]; then
    command -v docker >/dev/null 2>&1 || die "docker is not installed or not in PATH"
    if [[ "${PUSH}" == "1" || "${BUILD_APP}" == "1" || "${BUILD_DIND}" == "1" || "${BUILD_DEV}" == "1" ]]; then
        docker buildx version >/dev/null 2>&1 \
            || die "docker buildx is required (install the buildx plugin)"
    fi
fi

log "repository : ${REGISTRY}/${NAMESPACE}/${REPO}"
log "env file   : ${ENV_FILE:-<none>}"
log "platforms  : ${PLATFORMS}"
log "push       : $([[ "${PUSH}" == "1" ]] && echo yes || echo no)"
if [[ "${BUILD_APP}" == "1" ]]; then
    log "app        : ${APP_REFS[*]} (${VERSION:-unknown}, ${COMMIT:-unknown})"
fi
[[ "${BUILD_DIND}" == "1" ]] && log "dind       : ${DIND_REF}"
[[ "${BUILD_DEV}" == "1" ]] && log "dev        : ${DEV_REF} (base ${APP_BASE_REF})"

login

if [[ "${BUILD_APP}" == "1" ]]; then
    build_one "app" "${APP_DOCKERFILE}" "${APP_CONTEXT}" "${APP_REFS[@]}" -- \
        "${PROVENANCE[@]}" "${APP_EXTRA_ARGS[@]}"
fi

if [[ "${BUILD_DIND}" == "1" ]]; then
    build_one "dind" "${DIND_DOCKERFILE}" "${DIND_CONTEXT}" "${DIND_REF}" --
fi

if [[ "${BUILD_DEV}" == "1" ]]; then
    DEV_EXTRA=(--build-arg "CODX_JUNIOR_BASE_IMAGE=${APP_BASE_REF}")
    if [[ "${PUSH}" == "1" ]]; then
        DEV_EXTRA+=(--pull)
    fi
    build_one "dev" "${DEV_DOCKERFILE}" "${DEV_CONTEXT}" "${DEV_REF}" -- "${DEV_EXTRA[@]}"
fi

smoke_test_app

# ---------------------------------------------------------------------------
# 6. Summary
# ---------------------------------------------------------------------------
log "done"
if [[ "${BUILD_APP}" == "1" ]]; then
    for _ref in "${APP_REFS[@]}"; do printf '  app  %s\n' "${_ref}"; done
fi
[[ "${BUILD_DIND}" == "1" ]] && printf '  dind %s\n' "${DIND_REF}"
[[ "${BUILD_DEV}" == "1" ]] && printf '  dev  %s\n' "${DEV_REF}"
printf '  tags https://hub.docker.com/r/%s/%s/tags\n' "${NAMESPACE}" "${REPO}"
