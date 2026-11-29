#!/bin/bash
# =============================================================================
# codx-junior — DIND entrypoint
#
#   1. start the nested dockerd;
#   2. wait for it;
#   3. run the SAME installer with --container, so the inner stack is defined by
#      the same runtime compose files as a host install;
#   4. keep the wrapper alive (a failure must leave the container inspectable
#      instead of exiting and losing the nested state).
#
# No Coolify, no workspaces, no local model sidecars: none of them are part
# of the product runtime.
# =============================================================================
set -uo pipefail

MODE="${CODX_MODE:-server}"
DOMAIN="${CODX_JUNIOR_DOMAIN:-localhost}"

log()  { printf '[dind] %s\n' "$*"; }
warn() { printf '[dind] WARNING: %s\n' "$*" >&2; }

mkdir -p /data/config /data/projects /data/settings /data/analytics /data/traefik /var/log

log "Starting the nested Docker daemon"
rm -f /var/run/docker.pid /var/run/docker/containerd/containerd.pid 2>/dev/null || true
dockerd-entrypoint.sh dockerd >/var/log/dockerd.log 2>&1 &
DOCKERD_PID=$!

log "Waiting for the nested daemon"
for _ in $(seq 1 120); do
    if docker info >/dev/null 2>&1; then
        break
    fi
    tail -n 1 /var/log/dockerd.log 2>/dev/null || true
    sleep 1
done
if ! docker info >/dev/null 2>&1; then
    warn "the nested daemon did not start; see /var/log/dockerd.log"
    tail -n 40 /var/log/dockerd.log || true
    # Stay alive: the operator can docker exec into the container.
    while true; do sleep 60; done
fi
log "Nested daemon is ready"

ARGS=(
    --container
    --mode "${MODE}"
    --traefik "${CODX_TRAEFIK_MODE:-master}"
    --home /data
    --data-dir /data
    --projects /data/projects
    --env-file /data/config/codx-junior.env
    --instance codx-junior
    --coworking
    --skip-tls-wait
)
[[ -n "${DOMAIN}" ]] && ARGS+=(--domain "${DOMAIN}")
[[ -n "${CODX_ACME_EMAIL:-}" ]] && ARGS+=(--acme-email "${CODX_ACME_EMAIL}")
[[ -n "${CODX_TRUSTED_PROXIES:-}" ]] && ARGS+=(--trusted-proxy "${CODX_TRUSTED_PROXIES}")
[[ "${CODX_ACME_CA:-prod}" == "staging" ]] && ARGS+=(--acme-ca staging)
[[ "${CODX_NO_PULL:-0}" == "1" ]] && ARGS+=(--no-pull)

export CODX_JUNIOR_DEBUG="${CODX_JUNIOR_DEBUG:-1}"

# Development option: the host mounted this checkout at /data/dev/source (see
# dind/docker-compose.dev.yaml or the generated wrapper compose). Build the dev
# image inside the nested daemon, then let the inner installer mount the checkout
# with the Vite dev server. The nested Traefik routing is unchanged, so the dev
# instance keeps its domain/TLS deployment.
if [[ "${CODX_JUNIOR_DEV:-0}" == "1" ]]; then
    DEV_SRC="${CODX_DEV_SOURCE:-/data/dev/source}"
    if [[ -f "${DEV_SRC}/codx-junior-installer/demo/Dockerfile.dev" ]]; then
        # install.sh prefers CODX_JUNIOR_SOURCE; the wrapper env file carries the
        # HOST path, which does not exist inside the container.
        export CODX_SOURCE_DIR="${DEV_SRC}"
        export CODX_JUNIOR_SOURCE="${DEV_SRC}"
        DEV_IMAGE="${CODX_JUNIOR_IMAGE:-codxjuniorai/codx-junior:dev}"
        if [[ "${CODX_DEV_REBUILD:-0}" == "1" ]] || ! docker image inspect "${DEV_IMAGE}" >/dev/null 2>&1; then
            log "dev: building ${DEV_IMAGE} from ${DEV_SRC} (first run: pulls the base, runs npm ci; minutes)"
            docker build -f "${DEV_SRC}/codx-junior-installer/demo/Dockerfile.dev" \
                -t "${DEV_IMAGE}" "${DEV_SRC}" \
                || warn "dev: the image build failed; the inner installer will retry it during 'up'"
        fi
        ARGS+=(--dev)
    else
        warn "CODX_JUNIOR_DEV=1 but no checkout at ${DEV_SRC}; using the packaged app"
    fi
fi

INNER_LOG=/var/log/inner-install.log
log "Installing the inner codx-junior (mode: ${MODE})"
if ! /opt/codx-junior/install.sh "${ARGS[@]}" 2>&1 | tee "${INNER_LOG}"; then
    warn "the inner installation failed; the container stays up for inspection"
    warn "  inner installer log: ${INNER_LOG}"
    warn "  docker logs:"
    tail -n 80 "${INNER_LOG}" || true
    warn "  nested containers:"
    docker ps -a || true
    warn "  nested daemon log:"
    tail -n 40 /var/log/dockerd.log || true
fi

log "Inner stack started. Open the wrapper logs for the nested daemon."
# Keep PID 1 alive and report the inner state periodically without spamming.
while true; do
    if ! docker info >/dev/null 2>&1; then
        warn "the nested daemon is down"
        tail -n 20 /var/log/dockerd.log || true
    fi
    sleep 30
done
