#!/usr/bin/env bash
# =============================================================================
# tests/test_identity_migration.sh -- the 1000:1000 identity gate
#
# WHY THIS EXISTS
#   A dev instance that predates the non-root change looks perfectly healthy and
#   still runs supervisord as root. Nothing in the stack complains: `docker
#   restart`, `compose down && up` and `--build` all start "fine". The reason is
#   the dev image: Dockerfile.dev COPYs demo/entrypoint.sh at BUILD time, so the
#   container re-runs whatever entrypoint was baked in months ago. Two more
#   pieces have to line up for the migration to hold:
#
#     * the host folders (state, projects, the bind-mounted checkout) must belong
#       to the identity, or the API drops to a user that cannot write .codx;
#     * the checkout must be CLAIMED, which only makes sense when it is a bind
#       mount (a full deployment bakes it root-owned and read-only).
#
#   Cases 1-11 are pure shell (or a stub docker) and always run. Cases 9-10
#   drive a real container and only run with --with-docker (they need the dev
#   image, ~40s).
#
# Run from anywhere:
#   bash codx-junior-installer/tests/test_identity_migration.sh
#   bash codx-junior-installer/tests/test_identity_migration.sh --with-docker
#
# Output is TAP-like: `ok N - case` / `not ok N - case`.
# =============================================================================
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALLER="$(cd "${HERE}/.." && pwd)"
PLATFORM="$(cd "${INSTALLER}/.." && pwd)"

IDENTITY="${PLATFORM}/scripts/identity.sh"
FIX_PERMS="${PLATFORM}/scripts/fix_permissions.sh"
SHARED_INSTALLER="${PLATFORM}/dev-install-shared.sh"
DEMO_INSTALLER="${PLATFORM}/dev-install.sh"
ENTRYPOINT="${INSTALLER}/demo/entrypoint.sh"
DEV_IMAGE="${CODX_DEV_IMAGE:-codxjuniorai/codx-junior:dev}"

WITH_DOCKER=0
for arg in "$@"; do
    case "${arg}" in
        --with-docker) WITH_DOCKER=1 ;;
        -h|--help) sed -n '2,31p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) printf 'test_identity_migration.sh: unknown option: %s\n' "${arg}" >&2; exit 2 ;;
    esac
done

TMP="$(mktemp -d "${TMPDIR:-/tmp}/cj-identity.XXXXXX")" || exit 1
CONTAINER="cj-identity-test-$$"
FILLER="cj-identity-fill-$$"
PROBE_VOL="cj-identity-probe-$$"
cleanup() {
    docker rm -f "${CONTAINER}" "${FILLER}" >/dev/null 2>&1 || true
    docker volume rm -f "${PROBE_VOL}" >/dev/null 2>&1 || true
    rm -rf "${TMP}"
}
trap cleanup EXIT

CHECKED=0
FAILED=0
SKIPPED=0
pass() { CHECKED=$((CHECKED + 1)); printf 'ok %d - %s\n' "${CHECKED}" "$1"; }
fail() {
    CHECKED=$((CHECKED + 1))
    FAILED=$((FAILED + 1))
    printf 'not ok %d - %s\n' "${CHECKED}" "$1"
    if [[ $# -gt 1 && -n "$2" ]]; then printf '       %s\n' "$2"; fi
}
skip() {
    CHECKED=$((CHECKED + 1))
    SKIPPED=$((SKIPPED + 1))
    printf 'ok %d - %s # SKIP %s\n' "${CHECKED}" "$1" "${2:-not available}"
}

# shellcheck source=../../scripts/identity.sh
source "${IDENTITY}"

# --- 1. the identity resolution ---------------------------------------------
# The identity is the stack standard, never the owner of the host folders: that
# is what forces one migration instead of a permanent mismatch.
unset CODX_UID CODX_GID CODX_DEFAULT_UID CODX_DEFAULT_GID
RESOLVED="$(codx_identity_resolve)"
if [[ "${RESOLVED}" == "1000 1000" ]]; then
    pass "no pin resolves to the stack standard 1000:1000"
else
    fail "no pin resolves to the stack standard 1000:1000" "got '${RESOLVED}'"
fi

RESOLVED="$(CODX_UID=1001 CODX_GID=1000 codx_identity_resolve)"
if [[ "${RESOLVED}" == "1001 1000" ]]; then
    pass "CODX_UID/CODX_GID pin the identity"
else
    fail "CODX_UID/CODX_GID pin the identity" "got '${RESOLVED}'"
fi

RESOLVED="$(CODX_UID=1000 CODX_GID=0 codx_identity_resolve)"
if [[ "${RESOLVED}" == "1000 1000" ]]; then
    pass "group 0 is never used"
else
    fail "group 0 is never used" "got '${RESOLVED}'"
fi

# --- 2. a mount is not a folder ---------------------------------------------
# The source claim must fire on the bind-mounted checkout and never on a folder
# that merely lives in the image. Instead of assuming a host layout, the real
# mount table is read and one of its mount points is tested.
REAL_MOUNT=""
while IFS= read -r candidate; do
    [[ -d "${candidate}" ]] || continue
    REAL_MOUNT="${candidate}"
    break
done < <(awk '{ mp = $5; gsub(/\\040/, " ", mp); print mp }' /proc/self/mountinfo 2>/dev/null)

if [[ -z "${REAL_MOUNT}" ]]; then
    skip "codx_identity_is_mount detects a real mount point" "no mount table to read"
elif codx_identity_is_mount "${REAL_MOUNT}"; then
    pass "codx_identity_is_mount detects a real mount point (${REAL_MOUNT})"
else
    fail "codx_identity_is_mount detects a real mount point" "missed ${REAL_MOUNT}"
fi

mkdir -p "${TMP}/not-a-mount"
if codx_identity_is_mount "${TMP}/not-a-mount"; then
    fail "codx_identity_is_mount rejects a plain folder" "${TMP}/not-a-mount"
else
    pass "codx_identity_is_mount rejects a plain folder"
fi

# --- 3. the ownership migration actually writes -----------------------------
# The whole point of --rebuild-all: a tree left by another uid ends up at
# 1000:1000. This runs the same script the installers call.
mkdir -p "${TMP}/tree/project/.codx"
printf 'task\n' >"${TMP}/tree/project/.codx/card.json"
if [[ "$(id -u)" == "0" ]]; then
    chown -R 4242:4242 "${TMP}/tree"
    bash "${FIX_PERMS}" --apply "${TMP}/tree" >"${TMP}/fix.log" 2>&1
    RC=$?
    OWNER_DIR="$(stat -c '%u:%g' "${TMP}/tree/project")"
    OWNER_NESTED="$(stat -c '%u:%g' "${TMP}/tree/project/.codx/card.json")"
    if [[ ${RC} -eq 0 && "${OWNER_DIR}" == "1000:1000" && "${OWNER_NESTED}" == "1000:1000" ]]; then
        pass "fix_permissions --apply migrates a tree (and its nested files) to 1000:1000"
    else
        fail "fix_permissions --apply migrates a tree (and its nested files) to 1000:1000" \
            "rc=${RC} dir=${OWNER_DIR} file=${OWNER_NESTED} $(sed -n '1p' "${TMP}/fix.log")"
    fi
else
    skip "fix_permissions --apply migrates a tree to 1000:1000" "needs root to chown another uid"
fi

# --- 4. the entrypoint claims the source, but only when it is mounted -------
if grep -q 'codx_identity_is_mount "${CODX_JUNIOR_PATH}"' "${ENTRYPOINT}" &&
    grep -q 'CLAIM_PATHS+=("${CODX_JUNIOR_PATH}")' "${ENTRYPOINT}" &&
    grep -q 'CODX_JUNIOR_DEV:-0' "${ENTRYPOINT}"; then
    pass "entrypoint claims the checkout only for a dev bind mount"
else
    fail "entrypoint claims the checkout only for a dev bind mount" \
        "the CODX_JUNIOR_PATH claim in demo/entrypoint.sh lost its dev/mount guard"
fi

# --- 5. both dev installers refuse a root-era image -------------------------
# The failure this ticket is about: `docker compose up` reuses the image, and the
# image keeps the old entrypoint. The installer, not the operator, must notice.
for script in "${SHARED_INSTALLER}" "${DEMO_INSTALLER}"; do
    name="$(basename "${script}")"
    if grep -q 'codx_identity_image_has_entrypoint' "${script}"; then
        pass "${name} rebuilds an image whose entrypoint predates the identity"
    else
        fail "${name} rebuilds an image whose entrypoint predates the identity" \
            "it reuses any existing image, which keeps running as root"
    fi
done

# --- 6. --rebuild-all is documented and parsed ------------------------------
for script in "${SHARED_INSTALLER}" "${DEMO_INSTALLER}"; do
    name="$(basename "${script}")"
    HELP="$(bash "${script}" --help 2>&1 || true)"
    if printf '%s' "${HELP}" | grep -q -- '--rebuild-all'; then
        pass "${name} --help documents --rebuild-all"
    else
        fail "${name} --help documents --rebuild-all"
    fi
    if grep -q -- '--rebuild-all)' "${script}"; then
        pass "${name} parses --rebuild-all"
    else
        fail "${name} parses --rebuild-all"
    fi
done

# --- 7. the DIND dev image is rebuilt when its entrypoint is stale ---------
# Third dev path, and the one that survived the first fix: the nested stack is
# built by dind/entrypoint.sh inside the wrapper. It used to build the dev image
# only when the image was MISSING, so a root-era image was reused forever and no
# host-side gate could ever help.
DIND_ENTRYPOINT="${INSTALLER}/dind/entrypoint.sh"
if grep -q 'dev_image_stale' "${DIND_ENTRYPOINT}" && grep -q 'elif dev_image_stale' "${DIND_ENTRYPOINT}"; then
    pass "dind/entrypoint.sh rebuilds a dev image whose baked entrypoint is stale"
else
    fail "dind/entrypoint.sh rebuilds a dev image whose baked entrypoint is stale" \
        "it only builds when the image is missing: the nested stack keeps the root-era entrypoint"
fi

# --- 8. that predicate, executed (stub docker, no daemon) -------------------
# The predicate is extracted from the script (it must stay a top-level function)
# and run against a stub `docker` whose image store is a folder.
STUB="${TMP}/stub"
STORE="${TMP}/store"
mkdir -p "${STUB}/bin" "${STORE}" "${TMP}/devsrc/codx-junior-installer/demo"
cp "${ENTRYPOINT}" "${TMP}/devsrc/codx-junior-installer/demo/entrypoint.sh"
cat >"${STUB}/bin/docker" <<'STUBEOF'
#!/usr/bin/env bash
# docker stub for dev_image_stale: the image store is a folder, no daemon.
store="${STUB_STORE:?STUB_STORE is required}"
case "${1:-}" in
    image)
        [[ "${2:-}" == "inspect" ]] || exit 1
        [[ -f "${store}/$(basename "${3:-}").missing" ]] && exit 1
        exit 0 ;;
    create) [[ -f "${store}/baked" ]] || exit 1; printf 'stub-cid\n' ;;
    cp)     [[ -f "${store}/baked" ]] || exit 1; cp "${store}/baked" "${3:-/dev/null}" ;;
    rm)     exit 0 ;;
    *)      exit 0 ;;
esac
STUBEOF
chmod +x "${STUB}/bin/docker"
eval "$(sed -n '/^dev_image_stale() {/,/^}/p' "${DIND_ENTRYPOINT}")"

if ! declare -F dev_image_stale >/dev/null; then
    fail "dev_image_stale() can be extracted from dind/entrypoint.sh" \
        "the function is missing or no longer declared at column 0"
else
    pass "dev_image_stale() can be extracted from dind/entrypoint.sh"
fi

run_stale() { PATH="${STUB}/bin:${PATH}" STUB_STORE="${STORE}" dev_image_stale "$@"; }

: >"${STORE}/codx-junior:dev.missing"
if run_stale 'codx-junior:dev' "${TMP}/devsrc"; then
    pass "a missing dev image is stale"
else
    fail "a missing dev image is stale" "an absent image must be built"
fi
rm -f "${STORE}/codx-junior:dev.missing"

cp "${ENTRYPOINT}" "${STORE}/baked"
if run_stale 'codx-junior:dev' "${TMP}/devsrc"; then
    fail "an image built from this checkout is reused" "identical entrypoints were reported stale"
else
    pass "an image built from this checkout is reused"
fi

printf '# stale-era entrypoint\n' >>"${STORE}/baked"
if run_stale 'codx-junior:dev' "${TMP}/devsrc"; then
    pass "an image whose baked entrypoint predates the checkout is stale"
else
    fail "an image whose baked entrypoint predates the checkout is stale" \
        "a root-era image would be reused and the instance would start as root"
fi

# --- 9-10. a real container (opt-in) ----------------------------------------
# The proof that a REBUILD is enough: the CURRENT entrypoint, executed on the
# PUBLISHED base image, resolves the identity, drops root and claims a mounted
# checkout. The image's own baked entrypoint is deliberately not used - that is
# the stale one this ticket is about.
#
# A named volume plays the part of the host checkout: a bind mount from this
# shell is resolved by the DAEMON, whose filesystem tree may be a different one
# (DIND), and the probe must not depend on that.
if [[ "${WITH_DOCKER}" -ne 1 ]]; then
    skip "the current entrypoint drops root on the published dev image" "--with-docker not requested"
    skip "a mounted dev source is claimed by the identity" "--with-docker not requested"
elif ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
    skip "the current entrypoint drops root on the published dev image" "docker is not available"
    skip "a mounted dev source is claimed by the identity" "docker is not available"
elif ! docker image inspect "${DEV_IMAGE}" >/dev/null 2>&1; then
    skip "the current entrypoint drops root on the published dev image" "${DEV_IMAGE} is not built"
    skip "a mounted dev source is claimed by the identity" "${DEV_IMAGE} is not built"
else
    # 1. fill the volume with a minimal checkout: the entrypoint sources
    #    <checkout>/scripts/identity.sh and reads nothing else from the tree.
    docker volume create "${PROBE_VOL}" >/dev/null 2>&1
    docker run -d --name "${FILLER}" --no-healthcheck --entrypoint /bin/sh \
        -v "${PROBE_VOL}:/probe" "${DEV_IMAGE}" -c 'sleep 180' >/dev/null 2>&1
    docker exec "${FILLER}" mkdir -p /probe/scripts >/dev/null 2>&1
    docker cp "${IDENTITY}" "${FILLER}:/probe/scripts/identity.sh" >/dev/null 2>&1
    docker cp "${ENTRYPOINT}" "${FILLER}:/probe/entrypoint.sh" >/dev/null 2>&1
    docker exec "${FILLER}" chmod +x /probe/entrypoint.sh >/dev/null 2>&1
    docker rm -f "${FILLER}" >/dev/null 2>&1

    # 2. start it with the CURRENT entrypoint, not the baked one.
    docker run -d --name "${CONTAINER}" --no-healthcheck \
        --entrypoint /bin/bash \
        -e CODX_JUNIOR_DEV=1 \
        -e HOME=/tmp/probe-home \
        -v "${PROBE_VOL}:/home/codx-junior/codx-junior" \
        "${DEV_IMAGE}" \
        /home/codx-junior/codx-junior/entrypoint.sh >/dev/null 2>&1

    REACHED=1
    for _ in $(seq 1 60); do
        docker logs "${CONTAINER}" 2>&1 | grep -q 'Dropping to' && { REACHED=0; break; }
        docker inspect -f '{{.State.Running}}' "${CONTAINER}" 2>/dev/null \
            | grep -q true || break
        sleep 1
    done
    LOG="$(docker logs "${CONTAINER}" 2>&1 || true)"

    if [[ ${REACHED} -eq 0 ]] && printf '%s' "${LOG}" | grep -q 'Dropping to 1000:1000'; then
        pass "the current entrypoint drops root on the published dev image"
    else
        fail "the current entrypoint drops root on the published dev image" \
            "$(printf '%s' "${LOG}" | grep -E 'Identity:|Dropping|ERROR|No such' | tail -n1)"
    fi

    OWNER="$(docker exec "${CONTAINER}" stat -c '%u:%g' \
        /home/codx-junior/codx-junior 2>/dev/null || echo '?')"
    if [[ "${OWNER}" == "1000:1000" ]]; then
        pass "a mounted dev source is claimed by the identity"
    else
        fail "a mounted dev source is claimed by the identity" \
            "the mounted checkout is ${OWNER}: the API cannot write .codx in it"
    fi
fi

printf '# checked %d, failed %d, skipped %d\n' "${CHECKED}" "${FAILED}" "${SKIPPED}"
if [[ "${FAILED}" -gt 0 ]]; then
    printf '# IDENTITY gate: FAIL\n'
    exit 1
fi
printf '# IDENTITY gate: PASS\n'
