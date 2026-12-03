#!/bin/bash
# =============================================================================
# codx-junior — the ONE (uid, gid) identity of a host
#
# Every layer that touches a file must agree on the same pair of numbers:
#
#   * the API container (what user supervisord/uvicorn runs as),
#   * the coworking spaces (PUID/PGID, --user),
#   * the warm image derivative (ownership baked into the layer),
#   * the project and settings folders bind mounted from the host.
#
# When two layers disagree, someone has to chown in between, and a chown over
# an image tree is measured in minutes (17 min for /app/vscodium-web here).
#
# Resolution order (identical on the host and inside the container):
#
#   1. CODX_UID / CODX_GID           explicit identity (operator pin)
#   2. 1000:1000                     THE identity of the stack: the LinuxServer
#                                    templates (PUID/PGID), Kasmweb
#                                    (kasm-user), the vscode/dev containers and
#                                    the DSH harness are all built for it
#
# The owner of the host folders is deliberately NOT consulted: when it differs
# (1001 on this host) the folders are MIGRATED to 1000:1000 instead of dragging
# every container along (fix_permissions.sh, codx_identity_fix). One chown once
# beats a mismatch on every start.
#
# The start script CLAIMS the data folders (codx_identity_claim): every folder
# that is not already the identity is changed recursively to it. The API does
# not need to run as root for that — it needs the ABILITY to repair an ownership
# that drifted later (a restore, a new bind mount, a root-era file), so the
# image grants exactly one escalated command, `sudo -n chown`
# (codx_identity_sudoers), and nothing else.
#
# Group 0 is NEVER used: a container in the root group can write files it has
# no business writing. /app is never re-owned here either — that is the image's
# build, not a start-up cost.
#
# Consumers: codx-junior-installer/demo/entrypoint.sh (container),
#            scripts/fix_permissions.sh (migration), api/codx/junior/computer/
#            identity.py (the same rule in Python, for the space containers).
#
# The resolved identity is also registered in /etc/passwd/group when the image
# does not know it (codx_identity_ensure_passwd): a numeric drop to an unknown
# uid works, but `id`, `whoami`, git and ssh then report UNKNOWN.
# =============================================================================

# Defaults, overridable so a test can pin them.
codx_identity_default_uid() { printf '%s' "${CODX_DEFAULT_UID:-1000}"; }
codx_identity_default_gid() { printf '%s' "${CODX_DEFAULT_GID:-1000}"; }

# codx_identity_safe_gid GID -> GID, never 0 and never empty
codx_identity_safe_gid() {
    local gid="${1:-}"
    if [[ ! "${gid}" =~ ^[0-9]+$ ]] || [[ "${gid}" == "0" ]]; then
        codx_identity_default_gid
    else
        printf '%s' "${gid}"
    fi
}

# codx_identity_is_root -> true when the caller can chown without help
codx_identity_is_root() {
    [[ "$(id -u 2>/dev/null || echo 1)" == "0" ]]
}

# codx_identity_is_mount PATH -> true when PATH is a mount point
#
# The difference between a full deployment and a DEV stack: in dev the checkout
# (and the data folders) are BIND MOUNTS of the host tree, which the API writes
# at runtime; in a full deployment the sources are baked into the image and must
# stay root-owned. Only a mount is claimed as the source.
codx_identity_is_mount() {
    local path="${1:-}"
    [[ -n "${path}" && -d "${path}" ]] || return 1
    # /proc/self/mountinfo: field 5 is the mount point, space-escaped as \040.
    awk -v want="${path}" '
        { mp = $5; gsub(/\\040/, " ", mp)
          if (mp == want) { found = 1; exit } }
        END { exit (found ? 0 : 1) }
    ' /proc/self/mountinfo 2>/dev/null
}

# codx_identity_sudo -> the command prefix that runs a chown as root
#
# The API does NOT run as root. It needs to be ABLE to repair an ownership that
# drifted (a folder restored from a backup, a bind mount created by root, a
# space that wrote as root), so the image grants one command — chown, NOPASSWD —
# and this function returns the prefix that uses it. Empty when we are root.
codx_identity_sudo() {
    codx_identity_is_root && return 0
    if command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then
        printf 'sudo -n'
        return 0
    fi
    return 1
}

# codx_identity_owner PATH... -> "uid gid" of the first path not owned by root
#
# Diagnostics only (what the recursive chown will change): the identity is the
# stack standard, never the folder owner.
codx_identity_owner() {
    local path uid gid
    for path in "$@"; do
        [[ -n "${path}" && -e "${path}" ]] || continue
        uid="$(stat -c '%u' "${path}" 2>/dev/null || true)"
        gid="$(stat -c '%g' "${path}" 2>/dev/null || true)"
        [[ -n "${uid}" && "${uid}" =~ ^[0-9]+$ && "${uid}" != "0" ]] || continue
        printf '%s %s\n' "${uid}" "$(codx_identity_safe_gid "${gid}")"
        return 0
    done
    return 1
}

# codx_identity_resolve PATH... -> "uid gid"
codx_identity_resolve() {
    local uid="${CODX_UID:-}" gid="${CODX_GID:-}" pair
    if [[ "${uid}" =~ ^[0-9]+$ ]]; then
        printf '%s %s\n' "${uid}" "$(codx_identity_safe_gid "${gid}")"
        return 0
    fi
    # No pin: the stack standard. 1000:1000 is what every image we run is built
    # for, so a host whose folders belong to another uid is migrated to it
    # (codx_identity_fix) rather than starting containers on a private number.
    printf '%s %s\n' "$(codx_identity_default_uid)" "$(codx_identity_safe_gid "${gid}")"
}

# codx_identity_ensure_passwd UID GID [NAME] -> prints the user name of UID
#
# setpriv drops to NUMBERS, but a container whose /etc/passwd does not know them
# runs as `uid=1001(UNKNOWN)`: `id`, `whoami`, git and every ssh call then behave
# oddly, and $USER is empty. The image creates the user for its BUILD-TIME id;
# when the runtime resolves a different owner (a host whose folders belong to
# another uid) the entry has to be added here, as root, before the drop.
#
# Idempotent, best effort: missing tooling or a read-only /etc is not fatal.
codx_identity_ensure_passwd() {
    local uid="${1:-}" gid="${2:-}" name="${3:-codx-junior}"
    [[ "${uid}" =~ ^[0-9]+$ && "${gid}" =~ ^[0-9]+$ ]] || return 1
    command -v getent >/dev/null 2>&1 || return 0
    if ! getent group "${gid}" >/dev/null 2>&1; then
        if command -v groupadd >/dev/null 2>&1; then
            groupadd --gid "${gid}" "${name}" 2>/dev/null || true
        fi
    fi
    if getent passwd "${uid}" >/dev/null 2>&1; then
        getent passwd "${uid}" | cut -d: -f1
        return 0
    fi
    # The name may already belong to another uid: the image creates it for its
    # build-time CODX_UID, so a runtime identity needs a name of its own.
    if getent passwd "${name}" >/dev/null 2>&1; then
        name="codx-${uid}"
    fi
    if command -v useradd >/dev/null 2>&1; then
        useradd --uid "${uid}" --gid "${gid}" \
                --home-dir "${HOME:-/home/codx-junior}" \
                --shell /bin/bash --no-create-home "${name}" 2>/dev/null || true
    fi
    printf '%s\n' "${name}"
}

# codx_identity_fix PATH... -> one "<state> <uid>:<gid> <path>" line per path
#
# States: ok (already the identity), chown (applied), dry (would be applied),
#         missing (path does not exist).
#
# The recursive chown only runs when the TOP-LEVEL owner differs, so a correct
# host pays one stat() per path and repeated boots cost nothing. Set
# CODX_FIX_APPLY=1 to write; the default is a dry run.
codx_identity_fix() {
    local apply="${CODX_FIX_APPLY:-0}" uid gid path current
    read -r uid gid < <(codx_identity_resolve "$@")
    for path in "$@"; do
        [[ -n "${path}" ]] || continue
        if [[ ! -e "${path}" ]]; then
            printf 'missing %s:%s %s\n' "${uid}" "${gid}" "${path}"
            continue
        fi
        current="$(stat -c '%u:%g' "${path}" 2>/dev/null || true)"
        if [[ "${current}" == "${uid}:${gid}" ]]; then
            printf 'ok %s:%s %s\n' "${uid}" "${gid}" "${path}"
            continue
        fi
        if [[ "${apply}" != "1" ]]; then
            printf 'dry %s:%s %s (now %s)\n' "${uid}" "${gid}" "${path}" "${current}"
            continue
        fi
        # -h: never follow a symlink out of the tree, --preserve-root: refuse '/'
        if chown -Rh --preserve-root "${uid}:${gid}" "${path}" 2>/dev/null; then
            printf 'chown %s:%s %s (was %s)\n' "${uid}" "${gid}" "${path}" "${current}"
        else
            printf 'failed %s:%s %s (was %s)\n' "${uid}" "${gid}" "${path}" "${current}"
        fi
    done
}

# codx_identity_stray_owner PATH UID GID -> first entry not owned by the identity
#
# The top-level check alone is not enough: a deployment that ran as root for a
# while has the root folders already re-owned and still carries root-owned
# project folders underneath. The depth is bounded (2) so the check costs one
# directory listing per project instead of walking every node_modules.
codx_identity_stray_owner() {
    local path="${1:-}" uid="${2:-}" gid="${3:-}"
    [[ -d "${path}" ]] || return 1
    find "${path}" -maxdepth 2 \( ! -uid "${uid}" -o ! -gid "${gid}" \) \
        -print -quit 2>/dev/null
}

# codx_identity_claim PATH... -> the ownership pass the start script runs
#
# Takes ownership of the data folders: each one that is not already the identity
# is changed RECURSIVELY to it, and a tree whose top level looks right but holds
# a stray owner is repaired too. Root does it directly; a container started with
# --user escalates through the single sudo rule instead of staying broken.
#
# Prints the same "<state> <uid>:<gid> <path>" report as codx_identity_fix
# (states: ok, deep, chown, failed) plus `escalate sudo -n` when delegated.
codx_identity_claim() {
    local uid gid path current prefix deep
    read -r uid gid < <(codx_identity_resolve "$@")
    if ! prefix="$(codx_identity_sudo)"; then
        echo "WARNING: cannot repair ownership as uid $(id -u 2>/dev/null): no root and no NOPASSWD sudo." >&2
        echo "         Run scripts/fix_permissions.sh --apply on the host." >&2
        CODX_FIX_APPLY=0 codx_identity_fix "$@"
        return 1
    fi
    for path in "$@"; do
        [[ -n "${path}" && -e "${path}" ]] || continue
        current="$(stat -c '%u:%g' "${path}" 2>/dev/null || true)"
        if [[ "${current}" == "${uid}:${gid}" ]]; then
            deep="$(codx_identity_stray_owner "${path}" "${uid}" "${gid}" || true)"
            if [[ -z "${deep}" ]]; then
                printf 'ok %s:%s %s\n' "${uid}" "${gid}" "${path}"
                continue
            fi
            printf 'deep %s:%s %s (found %s)\n' "${uid}" "${gid}" "${path}" "${deep}"
        fi
        # shellcheck disable=SC2086  # the prefix is a command, not a word
        if ${prefix} chown -Rh --preserve-root "${uid}:${gid}" "${path}" 2>/dev/null; then
            printf 'chown %s:%s %s (was %s)\n' "${uid}" "${gid}" "${path}" "${current}"
            if [[ -n "${prefix}" ]]; then
                printf 'escalate %s\n' "${prefix}"
            fi
        else
            printf 'failed %s:%s %s (was %s)\n' "${uid}" "${gid}" "${path}" "${current}"
        fi
    done
}

# codx_identity_image_has_entrypoint IMAGE -> true when IMAGE bakes the current
#
# The dev image COPYs codx-junior-installer/demo/entrypoint.sh at build time, so
# an image built before the non-root identity change carries the ROOT-era script
# forever: recreating the container re-runs that old script and supervisord keeps
# running as root. Reusing such an image is the one thing a rebuild must prevent,
# and this is how the installers notice.
codx_identity_image_has_entrypoint() {
    local image="${1:-}"
    [[ -n "${image}" ]] || return 1
    command -v docker >/dev/null 2>&1 || return 0   # cannot check: assume ok
    docker image inspect "${image}" >/dev/null 2>&1 || return 1
    docker run --rm --entrypoint /bin/sh "${image}" -c \
        'grep -q codx_identity_resolve /usr/local/bin/codx-junior-entrypoint.sh' \
        >/dev/null 2>&1
}

# codx_identity_container_uid CONTAINER -> uid of the running supervisord
#
# `docker exec` enters as the container user (root), so it cannot answer what the
# entrypoint dropped to. The live process table can: supervisord is the process
# the entrypoint execs after the drop.
codx_identity_container_uid() {
    local container="${1:-}" user uid
    [[ -n "${container}" ]] || return 1
    command -v docker >/dev/null 2>&1 || return 1
    user="$(docker top "${container}" -o user,comm 2>/dev/null \
        | awk '$2 == "supervisord" { print $1; exit }')"
    [[ -n "${user}" ]] || return 1
    uid="$(docker exec "${container}" id -u "${user}" 2>/dev/null || true)"
    [[ "${uid}" =~ ^[0-9]+$ ]] || return 1
    printf '%s' "${uid}"
}

# codx_identity_sudoers USER -> the sudoers fragment for the runtime identity
#
# Deliberately NOT `ALL=(root) ALL`: the identity must be able to repair
# ownership and nothing else. chown cannot be used to execute code as root, so
# the escalation surface stays a single syscall; the convenience wrapper
# (/usr/local/bin/codx-fix-permissions) runs the same migration an operator runs
# by hand.
codx_identity_sudoers() {
    local user="${1:-codx-junior}"
    cat <<SUDOERS
# Managed by codx-junior (codx-junior-installer/demo/entrypoint.sh).
# The API does not run as root: it may only repair the ownership of the data
# folders, which is what a restore, a new bind mount or a root-era file needs.
Defaults:${user} !requiretty
Defaults:${user} secure_path="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
${user} ALL=(root) NOPASSWD: /usr/bin/chown, /bin/chown, /usr/local/bin/codx-fix-permissions
SUDOERS
}
