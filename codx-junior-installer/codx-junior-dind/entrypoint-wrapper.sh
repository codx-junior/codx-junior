#!/bin/bash
# -----------------------------------------------------------------------------
# DIND entrypoint for the legacy `codxjunior/codx-junior:dind` instance.
#
# Differences from the original wrapper kept in git (fa5c71de^):
#   * stale daemon runtime state from a hard-killed previous run is removed
#     before starting dockerd, so containerd does not spend its 15s startup
#     budget recovering dead task shims;
#   * the container stays up even when the nested daemon or the (removed)
#     legacy compose project is not available, so it can be inspected and its
#     data backed up. The old tail of `docker-compose logs` pointed at
#     codx-junior-installer/codx-junior, which no longer exists in the
#     platform checkout and killed PID 1 via `set -e`.
#
# Nested data (containers/, image/, volumes/, overlay2/) is never touched.
# -----------------------------------------------------------------------------
set -uo pipefail

log() { printf '[init] %s\n' "$*"; }

# 1. Clean stale daemon runtime state only (safe: all nested processes die with
#    the container, so any leftover task/shim state belongs to a dead run).
log "Cleaning stale Docker runtime state"
rm -f /var/run/docker.pid || true
rm -f /var/run/docker/containerd/containerd.pid || true
rm -rf /var/run/docker/containerd/daemon || true
rm -rf /var/lib/docker/containerd/daemon/io.containerd.runtime.v2.task/moby/* 2>/dev/null || true

# 2. Start the nested Docker daemon in the background.
log "Starting Docker daemon"
dockerd-entrypoint.sh dockerd >/var/log/dockerd.log 2>&1 &

# 3. Wait for Docker to be ready.
log "Waiting for Docker daemon to start..."
for _ in $(seq 1 120); do
    if docker info >/dev/null 2>&1; then
        log "Docker daemon is up and running."
        break
    fi
    tail -n 1 /var/log/dockerd.log 2>/dev/null || true
    sleep 1
done

if ! docker info >/dev/null 2>&1; then
    log "ERROR: the nested Docker daemon did not start; see /var/log/dockerd.log"
    tail -n 40 /var/log/dockerd.log 2>/dev/null || true
    log "Container stays up for inspection."
    exec tail -n +1 -f /var/log/dockerd.log
fi

# 4. Execute custom scripts from /custom-cont-init.d
if [ -d "/custom-cont-init.d" ]; then
    log "Running custom initialization scripts..."
    for f in $(ls /custom-cont-init.d/ | sort); do
        case "$f" in
            *.sh) log "executing /custom-cont-init.d/$f"; . "/custom-cont-init.d/$f" ;;
            *)    log "ignoring /custom-cont-init.d/$f" ;;
        esac
    done
fi

# 5. Keep the container alive for inspection/backup.
log "Custom initialization complete. Tailing daemon logs..."
exec tail -n +1 -f /var/log/dockerd.log
