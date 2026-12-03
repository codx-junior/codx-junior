#!/usr/bin/env bash
# =============================================================================
# dev/e2e-space.sh — build, seed and run the co-working space in one command
#
#   ./dev/e2e-space.sh up        # build the SPA if needed, start, seed, wait
#   ./dev/e2e-space.sh status    # state + health + the projects it sees
#   ./dev/e2e-space.sh logs      # follow the space's own logs
#   ./dev/e2e-space.sh down      # stop it (keeps projects/settings/state)
#   ./dev/e2e-space.sh reset     # stop and DELETE its state (needs --yes)
#
# Reproducible from a clean checkout: everything is derived from the checkout,
# the environment and `dev/e2e-space.env` (gitignored, see the .example).
#
# Path-agnostic on purpose. Two things make that work:
#   * the bind mount needs the HOST path of the checkout, which is not $PWD when
#     this script runs inside a container — it is detected from the docker mount
#     that contains this checkout (and can always be forced with
#     CODX_E2E_SOURCE);
#   * every state check and write goes THROUGH the running container, where the
#     mounts are always at their documented paths.
#
# Credentials are never written by this script. The initial admin password is
# read from CODX_E2E_ADMIN_PASSWORD (env var or the env file) and only matters
# on the FIRST boot of a fresh state — the bootstrap never touches an existing
# account (see api/codx/junior/security/admin_bootstrap.py).
# =============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="$REPO_ROOT/dev/docker-compose.e2e-space.yaml"
CONTAINER="${CODX_E2E_CONTAINER:-codx-junior-e2e}"
# Inside the container the layout is fixed by the compose file.
C_PROJECTS="/home/codx-junior/projects/e2e"
C_STATE="/home/codx-junior/.codx-junior"
C_CHECKOUT="/home/codx-junior/codx-junior"

log()  { printf '\033[1m▸\033[0m %s\n' "$*"; }
ok()   { printf '\033[32m✔\033[0m %s\n' "$*"; }
warn() { printf '\033[33m!\033[0m %s\n' "$*"; }
die()  { printf '\033[31m✖\033[0m %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'MSG'
dev/e2e-space.sh — the co-working space for end-to-end testing

  up        build the SPA if needed, start the space, seed the two fixtures,
            wait until it is healthy and print how to connect
  status    container state, health and the projects it sees
  logs      follow the space's logs
  down      stop the space (projects, settings and state are kept)
  reset     stop the space and DELETE its state (requires --yes)

Environment (all optional except the admin password of a fresh space):
  CODX_E2E_STATE            host folder for projects/settings/logs
  CODX_E2E_SOURCE           HOST path of the checkout  (auto-detected)
  CODX_E2E_ADMIN_USER       initial admin              (default: admin)
  CODX_E2E_ADMIN_PASSWORD   initial admin password     (first boot only)
  CODX_E2E_ADMIN_EMAIL      initial admin email
  CODX_E2E_HOST             Traefik hostname           (default: e2e.codx-junior.ai)
  CODX_JUNIOR_VAULT_KEY     reuse an existing provider config
  CODX_E2E_REBUILD_SPA=1    force a rebuild of client/dist

  Values can live in dev/e2e-space.env (gitignored):
    cp dev/e2e-space.env.example dev/e2e-space.env
MSG
}

# --- env ---------------------------------------------------------------------
ENV_FILE="${CODX_E2E_ENV_FILE:-$REPO_ROOT/dev/e2e-space.env}"
if [ -f "$ENV_FILE" ]; then
  # shellcheck disable=SC1090
  set -a; . "$ENV_FILE"; set +a
fi

: "${CODX_E2E_STATE:=/data/e2e-space}"
: "${CODX_E2E_ADMIN_USER:=admin}"
: "${CODX_E2E_ADMIN_EMAIL:=e2e@codx-junior.ai}"
: "${CODX_E2E_HOST:=e2e.codx-junior.ai}"
export CODX_E2E_STATE CODX_E2E_ADMIN_USER CODX_E2E_ADMIN_EMAIL CODX_E2E_HOST

compose() { docker compose -f "$COMPOSE_FILE" "$@"; }

uuid() {
  if command -v uuidgen >/dev/null 2>&1; then
    uuidgen | tr 'A-Z' 'a-z'
  elif command -v python3 >/dev/null 2>&1; then
    python3 -c 'import uuid;print(uuid.uuid4())'
  else
    od -An -N16 -tx1 /dev/urandom | tr -d ' \n' \
      | sed 's/\(........\)\(....\)\(....\)\(....\)\(............\)/\1-\2-\3-\4-\5/'
  fi
}

# --- host path of the checkout ----------------------------------------------
# Docker resolves a bind-mount Source on the HOST. When this script runs inside
# a container, $REPO_ROOT is a container path and mounting it silently produces
# an empty checkout (the API then dies with exit 127 in a restart loop). Ask
# docker for the mount whose destination contains this checkout and reuse its
# source. Matching is path-boundary aware: `/home/x` must not match `/home/xy`.
detect_host_source() {
  local path="$1" candidate candidates
  # Candidates: every mount whose destination contains this checkout, longest
  # destination first, translated to the host path it maps to. The space's own
  # mounts are excluded: they are what we are computing, so they are circular.
  candidates="$(docker ps -q 2>/dev/null | while read -r id; do
                  [ "$(docker inspect -f '{{.Name}}' "$id" 2>/dev/null)" = "/$CONTAINER" ] && continue
                  docker inspect "$id" --format '{{range .Mounts}}{{.Source}}|{{.Destination}}{{"\n"}}{{end}}' 2>/dev/null
                done | awk -F'|' -v p="$path" '
                    $2 == "" { next }
                    (p == $2 || index(p, $2 "/") == 1) {
                      print length($2) "\t" $1 substr(p, length($2) + 1)
                    }
                  ' | sort -rn | cut -f2- | awk '!seen[$0]++')"
  # A host path is only real if docker can see the checkout through it: the only
  # reliable test is to mount the candidate and look. A leftover empty folder
  # with the same name (very easy to create by accident) fails here.
  while IFS= read -r candidate; do
    [ -n "$candidate" ] || continue
    if host_has_checkout "$candidate"; then printf '%s\n' "$candidate"; return 0; fi
  done <<< "$candidates"
  printf '%s\n' "$path"
}

host_has_checkout() {
  docker run --rm --entrypoint sh \
    -v "$1:/checkout:ro" \
    "${CODX_E2E_IMAGE:-codxjuniorai/codx-junior:dev}" \
    -c 'test -d /checkout/api' >/dev/null 2>&1
}

resolve_source() {
  if [ -n "${CODX_E2E_SOURCE:-}" ]; then
    export CODX_E2E_SOURCE
    return 0
  fi
  CODX_E2E_SOURCE="$(detect_host_source "$REPO_ROOT")"
  export CODX_E2E_SOURCE
  if [ "$CODX_E2E_SOURCE" = "$REPO_ROOT" ]; then
    ok "checkout mounted from $CODX_E2E_SOURCE"
  else
    ok "checkout host path: $CODX_E2E_SOURCE (detected; override with CODX_E2E_SOURCE)"
  fi
}

require_docker() {
  command -v docker >/dev/null 2>&1 || die "docker is not installed"
  docker info >/dev/null 2>&1 || die "the docker daemon is not reachable"
  docker network inspect codx-junior-internal >/dev/null 2>&1 \
    || die "the 'codx-junior-internal' network is missing — start the main stack first"
}

# --- state -------------------------------------------------------------------
# "Provisioned" = the installation already has users. Checked inside the
# container so it is true no matter where this script is run from.
provisioned() {
  if docker inspect "$CONTAINER" >/dev/null 2>&1 \
     && docker exec "$CONTAINER" test -f "$C_STATE/settings/users.json" >/dev/null 2>&1; then
    return 0
  fi
  [ -f "$CODX_E2E_STATE/settings/settings/users.json" ] && return 0
  [ -f "$CODX_E2E_STATE/settings/settings.json" ] && return 0
  return 1
}

ensure_password() {
  if [ -n "${CODX_E2E_ADMIN_PASSWORD:-}" ]; then
    export CODX_E2E_ADMIN_PASSWORD
    return 0
  fi
  if provisioned; then
    # The bootstrap only acts when BOTH a user and a secret are provided and it
    # never touches an existing account, so an empty value is the safe rebuild
    # path: no placeholder credential is ever created.
    warn "admin already provisioned — CODX_E2E_ADMIN_PASSWORD is not needed on this boot"
    return 0
  fi
  cat >&2 <<'MSG'
✖ CODX_E2E_ADMIN_PASSWORD is required for a fresh space.

  Either export it, or copy the template once and fill it in:

    cp dev/e2e-space.env.example dev/e2e-space.env   # gitignored
    ${EDITOR:-vi} dev/e2e-space.env

  The value creates the first admin on boot and is never used again.
MSG
  exit 1
}

ensure_spa() {
  if [ -f "$REPO_ROOT/client/dist/index.html" ] && [ "${CODX_E2E_REBUILD_SPA:-0}" != "1" ]; then
    ok "SPA already built (client/dist) — CODX_E2E_REBUILD_SPA=1 forces a rebuild"
    return 0
  fi
  command -v npm >/dev/null 2>&1 || die "npm is required to build client/dist"
  log "building the SPA from this checkout…"
  ( cd "$REPO_ROOT/client" && npm run build-only )
}

# Two unrelated projects, so project isolation is clickable: from e2e-alpha,
# e2e-beta must be invisible.
seed_fixture() {
  # `local a=1 b=$a` expands every word BEFORE assigning, so under `set -u` the
  # self-reference is unbound: build the paths in separate statements.
  local name="$1" dir marker payload
  dir="$C_PROJECTS/$name"
  marker="$dir/.codx/project.json"
  if docker exec "$CONTAINER" test -f "$marker" >/dev/null 2>&1; then
    ok "project $name already present"
    return 1
  fi
  payload="$(cat <<JSON
{
  "project_id": "$(uuid)",
  "project_name": "$name",
  "project_path": "$dir",
  "abs_project_path": "$dir",
  "search_related_projects": false,
  "watching": false,
  "project_wiki": false,
  "task_workspace_isolation": true
}
JSON
)"
  docker exec "$CONTAINER" sh -c "mkdir -p '$dir/.codx'"
  printf '%s\n' "$payload" | docker exec -i "$CONTAINER" sh -c "cat > '$marker'"
  ok "seeded project $name"
  return 0
}

# A wrong CODX_E2E_SOURCE mounts an empty folder and the API dies with exit 127
# in a restart loop. Fail here, with the fix, instead of waiting 4 minutes.
verify_source() {
  local tries=8
  while [ "$tries" -gt 0 ]; do
    docker exec "$CONTAINER" test -d "$C_CHECKOUT/api" >/dev/null 2>&1 && return 0
    sleep 2; tries=$((tries - 1))
  done
  docker logs --tail 3 "$CONTAINER" >&2 2>/dev/null || true
  die "the checkout is not visible inside the space.

  CODX_E2E_SOURCE=$CODX_E2E_SOURCE is not a path docker can bind mount.
  A docker HOST wants the checkout path; from inside a container it must be that
  container's HOST source. Retry with the right one:

    CODX_E2E_SOURCE=<host path of this checkout> $0 up"
}

wait_healthy() {
  local tries="${1:-120}" status
  log "waiting for $CONTAINER to become healthy…"
  while [ "$tries" -gt 0 ]; do
    status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$CONTAINER" 2>/dev/null || echo missing)"
    [ "$status" = "healthy" ] && { ok "$CONTAINER is healthy"; return 0; }
    [ "$status" = "missing" ] && die "$CONTAINER did not start — run: $0 logs"
    sleep 2; tries=$((tries - 1))
  done
  die "$CONTAINER never became healthy — run: $0 logs"
}

info() {
  local pw="${CODX_E2E_ADMIN_PASSWORD:-(unchanged — the value you set on the first boot)}"
  cat <<MSG

  ── co-working space ────────────────────────────────────────────────────────
  URL (docker network)              http://$CONTAINER:19981
  URL (bundled proxy)               http://$CODX_E2E_HOST
  login                             $CODX_E2E_ADMIN_USER
  password                          $pw
  email                             $CODX_E2E_ADMIN_EMAIL

  projects                          e2e-alpha, e2e-beta   (unrelated on purpose)
  state (host)                      $CODX_E2E_STATE
  checkout (host)                   $CODX_E2E_SOURCE
  SPA served from                   $CODX_E2E_SOURCE/client/dist

  AI provider                       a fresh space starts with none: add the key
                                    once in Global settings → AI models, or export
                                    CODX_JUNIOR_VAULT_KEY before 'up' to reuse an
                                    existing settings folder.
  ────────────────────────────────────────────────────────────────────────────

MSG
}

# --- actions -----------------------------------------------------------------
cmd_up() {
  require_docker
  resolve_source
  ensure_password
  ensure_spa
  log "starting the space…"
  compose up -d --remove-orphans --force-recreate
  verify_source
  wait_healthy
  local seeded=1
  seed_fixture e2e-alpha && seeded=0
  seed_fixture e2e-beta && seeded=0
  if [ "$seeded" = "0" ]; then
    # A project seeded after the first boot would only appear on the next
    # discovery cycle; restarting makes a fresh space deterministic.
    log "restarting so discovery sees the seeded projects on first boot…"
    docker restart "$CONTAINER" >/dev/null
    wait_healthy
  fi
  info
}

cmd_status() {
  docker ps --filter "name=$CONTAINER" --format '{{.Names}}  {{.Status}}  {{.Image}}' || true
  docker inspect "$CONTAINER" >/dev/null 2>&1 || { warn "the space does not exist — run: $0 up"; return 0; }
  echo "  projects:"
  docker exec "$CONTAINER" sh -c "ls '$C_PROJECTS' 2>/dev/null" | sed 's/^/    /' || true
  docker exec "$CONTAINER" sh -c \
    "curl -fsS -o /dev/null -w '  api health: %{http_code}\n' http://127.0.0.1:19981/api/health" 2>/dev/null \
    || warn "the API does not answer yet — run: $0 logs"
}

cmd_down() {
  require_docker
  compose down --remove-orphans
  ok "space stopped (projects, settings and state kept)"
}

cmd_logs() { compose logs -f --tail=120; }

cmd_reset() {
  [ "${1:-}" = "--yes" ] || die "reset deletes the space's state — re-run with: $0 reset --yes"
  require_docker
  compose down --remove-orphans || true
  if [ -d "$CODX_E2E_STATE" ]; then
    rm -rf "$CODX_E2E_STATE"
    ok "state deleted — '$0 up' creates a fresh space (admin password required again)"
  else
    warn "$CODX_E2E_STATE is not visible from here: delete it on the docker host to start clean"
  fi
}

case "${1:-up}" in
  up)     shift || true; cmd_up "$@" ;;
  status) shift || true; cmd_status "$@" ;;
  down)   shift || true; cmd_down "$@" ;;
  logs)   shift || true; cmd_logs "$@" ;;
  reset)  shift || true; cmd_reset "$@" ;;
  -h|--help|help) usage ;;
  *) die "unknown action '$1' — try: $0 --help" ;;
esac
