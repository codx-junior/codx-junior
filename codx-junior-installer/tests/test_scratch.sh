#!/usr/bin/env bash
# =============================================================================
# tests/test_scratch.sh -- the SCRATCH gate
#
# WHY THIS EXISTS
#   The dev checkout is bind-mounted into the container and edited on the host,
#   so any temp file, bytecode cache or test cache written "next to the code"
#   stays in the repo. It is gitignored, so `git status` stays clean and the
#   folder grows silently (2 GB on the instance this was written for). Two
#   things have to hold:
#
#     * the stack must WRITE scratch outside the mount (compose env + mounts);
#     * what is already there must be movable out in one command, without ever
#       touching dependencies (`node_modules`), the test venv (`api/.venv`) or
#       `.codx` runtime state.
#
#   Cases 1-6 run scripts/clean_scratch.sh against a fixture tree, so they need
#   no docker and no network. Cases 7-9 read the compose file and drive the
#   installers' argument handling. Case 10 is the end-to-end proof: the real
#   checkout is scanned read-only (it never writes).
#
# Run from anywhere:
#   bash codx-junior-installer/tests/test_scratch.sh
#
# Output is TAP-like: `ok N - case` / `not ok N - case`.
# =============================================================================
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
INSTALLER="$(cd "${HERE}/.." && pwd -P)"
PLATFORM="$(cd "${INSTALLER}/.." && pwd -P)"

CLEAN="${PLATFORM}/scripts/clean_scratch.sh"
COMPOSE_FILE="${PLATFORM}/dev/docker-compose.dev-shared.yaml"
SHARED_INSTALLER="${PLATFORM}/dev-install-shared.sh"
MAIN_INSTALLER="${INSTALLER}/install.sh"

CHECKED=0
FAILED=0
pass() { CHECKED=$((CHECKED + 1)); printf 'ok %d - %s\n' "${CHECKED}" "$1"; }
fail() {
    CHECKED=$((CHECKED + 1))
    FAILED=$((FAILED + 1))
    printf 'not ok %d - %s\n' "${CHECKED}" "$1"
    if [[ $# -gt 1 && -n "$2" ]]; then printf '       %s\n' "$2"; fi
}

TMP="$(mktemp -d "${TMPDIR:-/tmp}/cj-scratch.XXXXXX")" || exit 1
trap 'rm -rf "${TMP}"' EXIT

# --- fixture ------------------------------------------------------------------
# A miniature checkout: every kind of scratch, plus the three things the script
# must NEVER move.
FIX="${TMP}/repo"
mkdir -p \
    "${FIX}/tmp/deep" "${FIX}/.tmp" "${FIX}/.pytest_cache" \
    "${FIX}/pytest-of-abc" "${FIX}/api/__pycache__" "${FIX}/api/.pytest_cache" \
    "${FIX}/api/.venv/bin" "${FIX}/client/node_modules/pkg" \
    "${FIX}/.codx/tmp" "${FIX}/src"
printf 'junk' > "${FIX}/tmp/deep/a.bin"
printf 'junk' > "${FIX}/.tmp/probe.json"
printf 'junk' > "${FIX}/.coverage"
printf 'junk' > "${FIX}/core"
printf 'pyc'  > "${FIX}/api/__pycache__/m.cpython-311.pyc"
printf 'venv' > "${FIX}/api/.venv/bin/python"
printf 'dep'  > "${FIX}/client/node_modules/pkg/index.js"
printf 'state'> "${FIX}/.codx/tmp/keep"
printf 'src'  > "${FIX}/src/app.py"
OUT="${TMP}/outside"

# --- 1. syntax ----------------------------------------------------------------
if bash -n "${CLEAN}" 2>"${TMP}/syntax.err"; then
    pass "scripts/clean_scratch.sh parses"
else
    fail "scripts/clean_scratch.sh parses" "$(head -1 "${TMP}/syntax.err")"
fi

# --- 2. dry run reports and changes nothing -----------------------------------
if bash "${CLEAN}" --root "${FIX}" --dest "${OUT}" >"${TMP}/dry.out" 2>&1 \
   && [[ -d "${FIX}/tmp" && -f "${FIX}/.coverage" ]]; then
    pass "a dry run reports without touching the tree"
else
    fail "a dry run reports without touching the tree" "$(tail -2 "${TMP}/dry.out" | tr '\n' ' ')"
fi

if grep -q 'report only' "${TMP}/dry.out" && grep -q 'Re-run with --apply' "${TMP}/dry.out"; then
    pass "the dry run says how to apply it"
else
    fail "the dry run says how to apply it" "$(tail -2 "${TMP}/dry.out" | tr '\n' ' ')"
fi

# --- 3. apply moves the scratch out -------------------------------------------
bash "${CLEAN}" --root "${FIX}" --dest "${OUT}" --apply >"${TMP}/apply.out" 2>&1
MOVED_OK=1
for gone in tmp .tmp .pytest_cache pytest-of-abc api/__pycache__ api/.pytest_cache .coverage core; do
    [[ -e "${FIX}/${gone}" ]] && { MOVED_OK=0; printf '       still there: %s\n' "${gone}"; }
done
if [[ "${MOVED_OK}" == "1" ]]; then
    pass "--apply moves every scratch entry out of the checkout"
else
    fail "--apply moves every scratch entry out of the checkout" "$(tail -2 "${TMP}/apply.out" | tr '\n' ' ')"
fi

# --- 4. the dependencies and the state survive --------------------------------
if [[ -f "${FIX}/api/.venv/bin/python" && -f "${FIX}/client/node_modules/pkg/index.js" \
      && -f "${FIX}/.codx/tmp/keep" && -f "${FIX}/src/app.py" ]]; then
    pass "api/.venv, node_modules, .codx state and sources are untouched"
else
    fail "api/.venv, node_modules, .codx state and sources are untouched" "the script removed a protected path"
fi

# --- 5. the bytes are outside the checkout ------------------------------------
if find "${OUT}" -name 'a.bin' -o -name 'probe.json' -o -name 'm.cpython-311.pyc' | grep -q .; then
    pass "the moved files are readable outside the checkout"
else
    fail "the moved files are readable outside the checkout" "no file found under ${OUT}"
fi

# --- 6. idempotent + refuses a destination inside the root --------------------
if bash "${CLEAN}" --root "${FIX}" --dest "${OUT}" --apply 2>&1 | grep -q 'nothing to clean'; then
    pass "a second --apply finds nothing to do"
else
    fail "a second --apply finds nothing to do" "the script reported work on a clean tree"
fi

# `|| true`: the guard is supposed to exit 2, and pipefail above would
# otherwise turn that exit code into a test failure even when it fired.
GUARD_DEST="$(bash "${CLEAN}" --root "${FIX}" --dest "${FIX}/nested" 2>&1 || true)"
if grep -q 'must be OUTSIDE' <<<"${GUARD_DEST}"; then
    pass "--dest inside the checkout is refused"
else
    fail "--dest inside the checkout is refused" "the guard did not fire"
fi

# --- 7. delete mode -----------------------------------------------------------
FIX2="${TMP}/repo2"
mkdir -p "${FIX2}/tmp/a" "${FIX2}/src"
printf 'junk' > "${FIX2}/tmp/a/x"
printf 'src'  > "${FIX2}/src/keep.py"
bash "${CLEAN}" --root "${FIX2}" --dest "${TMP}/outside2" --apply --delete >"${TMP}/del.out" 2>&1
if [[ ! -e "${FIX2}/tmp" && -f "${FIX2}/src/keep.py" ]]; then
    pass "--apply --delete removes the scratch and keeps the sources"
else
    fail "--apply --delete removes the scratch and keeps the sources" "$(tail -1 "${TMP}/del.out")"
fi

# --- 8. the stack writes scratch outside the mount ----------------------------
MISSING=""
for var in TMPDIR XDG_CACHE_HOME PIP_CACHE_DIR UV_CACHE_DIR NPM_CONFIG_CACHE PYTHONPYCACHEPREFIX; do
    grep -q "^ *${var}:" "${COMPOSE_FILE}" || MISSING+=" ${var}"
done
for mount in '/home/codx-junior/tmp' '/home/codx-junior/.cache'; do
    grep -q "CODX_DEV_.*:${mount}\$" "${COMPOSE_FILE}" || MISSING+=" mount${mount}"
done
if [[ -z "${MISSING}" ]]; then
    pass "the dev compose points TMPDIR and every package cache outside the mount"
else
    fail "the dev compose points TMPDIR and every package cache outside the mount" "missing:${MISSING}"
fi

if grep -q 'CODX_DEV_TMP "$DEV_HOME/tmp"' "${SHARED_INSTALLER}" \
   && grep -q 'CODX_DEV_CACHE "$DEV_HOME/cache"' "${SHARED_INSTALLER}" \
   && grep -q -- '--clean-scratch)  ACTION=scratch' "${SHARED_INSTALLER}"; then
    pass "dev-install-shared.sh creates the scratch dirs and exposes --clean-scratch"
else
    fail "dev-install-shared.sh creates the scratch dirs and exposes --clean-scratch" "the env_set/mkdir/action wiring is incomplete"
fi

# --rebuild-all must not recreate the stack with a path the daemon cannot see
# (the failure mode of running it from inside the dev container).
if grep -q 'the daemon resolves the bind path' "${SHARED_INSTALLER}"; then
    pass "dev-install-shared.sh refuses a bind source the daemon cannot resolve"
else
    fail "dev-install-shared.sh refuses a bind source the daemon cannot resolve" "the daemon-path guard is missing"
fi

# The action must run on a bare checkout: no instance.env, no docker daemon.
FIX3="${TMP}/checkout"
mkdir -p "${FIX3}/client" "${FIX3}/scripts" "${FIX3}/codx-junior-installer/demo" \
         "${FIX3}/tmp" "${FIX3}/api/__pycache__"
: > "${FIX3}/client/vite.config.ts"
: > "${FIX3}/scripts/run_api.sh"
: > "${FIX3}/set_env.sh"
: > "${FIX3}/supervisor.conf"
: > "${FIX3}/codx-junior-installer/demo/Dockerfile.dev"
printf 'junk' > "${FIX3}/tmp/x"
printf 'pyc'  > "${FIX3}/api/__pycache__/m.pyc"
SCRATCH_OUT="$(bash "${SHARED_INSTALLER}" --source "${FIX3}" --clean-scratch --yes 2>&1 || true)"
if [[ ! -e "${FIX3}/tmp" && ! -e "${FIX3}/api/__pycache__" ]] \
   && grep -q 'now outside the checkout' <<<"${SCRATCH_OUT}"; then
    pass "dev-install-shared.sh --clean-scratch --yes works on a bare checkout"
else
    fail "dev-install-shared.sh --clean-scratch --yes works on a bare checkout" "$(tail -1 <<<"${SCRATCH_OUT}")"
fi

# --- 9. install.sh accepts --rebuild-all --------------------------------------
GUARD="$(CODX_JUNIOR_DEV=0 bash "${MAIN_INSTALLER}" --rebuild-all \
            --home "${TMP}/home" --data-dir "${TMP}/data" 2>&1 | grep -v setlocale || true)"
if grep -q 'rebuilds a DEV instance' <<<"${GUARD}"; then
    pass "install.sh --rebuild-all without --dev is refused with the reason"
else
    fail "install.sh --rebuild-all without --dev is refused with the reason" "$(tail -1 <<<"${GUARD}")"
fi

FORWARD="$(CODX_JUNIOR_DEV=0 CODX_JUNIOR_SOURCE="${PLATFORM}" bash "${MAIN_INSTALLER}" \
            --dev --rebuild-all --dry-run --no-ai --no-coworking --traefik none \
            --home "${TMP}/home" --data-dir "${TMP}/data" 2>&1 | grep -v setlocale || true)"
if grep -q 'dev-install-shared.sh .*--rebuild-all' <<<"${FORWARD}"; then
    pass "install.sh --dev --rebuild-all forwards the flag to dev-install-shared.sh"
else
    fail "install.sh --dev --rebuild-all forwards the flag to dev-install-shared.sh" "$(grep -m1 'would run\|ERROR' <<<"${FORWARD}" || true)"
fi

# --- 10. the real checkout is scannable ---------------------------------------
# Read-only: the point is that the tool runs on the actual repo without a
# special case, not that the repo is currently dirty.
if bash "${CLEAN}" --root "${PLATFORM}" >"${TMP}/real.out" 2>&1; then
    pass "the tool runs on the real checkout ($(grep -c '^  ' "${TMP}/real.out") scratch entries)"
else
    fail "the tool runs on the real checkout" "$(tail -1 "${TMP}/real.out")"
fi

printf '\n# checked %d, failed %d\n' "${CHECKED}" "${FAILED}"
if [[ "${FAILED}" -eq 0 ]]; then
    printf '# SCRATCH gate: PASS\n'
    exit 0
fi
printf '# SCRATCH gate: FAIL\n'
exit 1
