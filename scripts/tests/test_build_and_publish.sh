#!/usr/bin/env bash
# =============================================================================
# tests/test_build_and_publish.sh — CLI tests for scripts/build_and_publish.sh
#
# No Docker daemon, no network and no real credential:
#   * a `docker` function on PATH records every invocation and consumes the
#     token from `docker login`'s stdin;
#   * every test uses its own --env-file in a throw-away directory;
#   * the token is a distinctive sentinel and must never appear in the output
#     or in the recorded commands.
#
# Run:
#   bash scripts/tests/test_build_and_publish.sh
#
# Output is TAP-like: `ok N - case` / `not ok N - case`.
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPTS_DIR="$(cd "${HERE}/.." && pwd)"
ROOT="$(cd "${SCRIPTS_DIR}/.." && pwd)"
SCRIPT="${SCRIPTS_DIR}/build_and_publish.sh"

TMP="$(mktemp -d "${TMPDIR:-/tmp}/cj-publish-tests.XXXXXX")"
cleanup() { rm -rf "${TMP}"; }
trap cleanup EXIT

CHECKED=0
FAILED=0
pass() { printf 'ok %d - %s\n' "${CHECKED}" "$1"; }
fail() {
    FAILED=$((FAILED + 1))
    printf 'not ok %d - %s\n' "${CHECKED}" "$1"
    [[ $# -gt 1 && -n "$2" ]] && printf '       %s\n' "$2"
}

OUT="${TMP}/out"
ERR="${TMP}/err"
RC=0
run() {
    set +e
    "$@" >"${OUT}" 2>"${ERR}"
    RC=$?
    set -e
}
out_has() { grep -qF -- "$1" "${OUT}"; }
err_has() { grep -qF -- "$1" "${ERR}"; }
both_has() { grep -qF -- "$1" "${OUT}" "${ERR}"; }

# --- stub docker -------------------------------------------------------------
mkdir -p "${TMP}/bin" "${TMP}/docker-config"
cat >"${TMP}/bin/docker" <<'STUB'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"${STUB_LOG}"
case "${1:-}" in
    buildx) exit 0 ;;          # `docker buildx version` / `buildx build`
    login)  cat >/dev/null; exit 0 ;;
    *)      exit 0 ;;
esac
STUB
chmod +x "${TMP}/bin/docker"
export STUB_LOG="${TMP}/docker.log"
: >"${STUB_LOG}"
export PATH="${TMP}/bin:${PATH}"
export DOCKER_CONFIG="${TMP}/docker-config"

# Keep the host environment from leaking real credentials into the tests.
BASE_ENV=(env -u DOCKERHUB_LOGIN -u DOCKERHUB_TOKEN -u DOCKERHUB_USER -u DOCKERHUB_USERNAME
          -u DOCKERHUB_ENV_FILE -u CODX_DOCKERHUB_ENV)

TOKEN="dckr_pat_THIS_MUST_NEVER_LEAK_$$"
write_env() {
    local file="$1" login="$2" token="$3"
    {
        [[ -n "${login}" ]] && printf 'DOCKERHUB_LOGIN=%s\n' "${login}"
        [[ -n "${token}" ]] && printf 'DOCKERHUB_TOKEN=%s\n' "${token}"
    } >"${file}"
    chmod 600 "${file}"
}

ENV_OK="${TMP}/env.ok"
write_env "${ENV_OK}" "codxjuniorai" "${TOKEN}"

# --- 1. dry run does not need a token or docker -------------------------------
: >"${STUB_LOG}"
run "${BASE_ENV[@]}" bash "${SCRIPT}" --dry-run --env-file "${TMP}/missing.env"
CHECKED=$((CHECKED + 1))
if [[ ${RC} -eq 1 ]] && both_has "env file not found"; then
    pass "--env-file with a missing file fails clearly"
else
    fail "--env-file with a missing file fails clearly" "rc=${RC}"
fi

ENV_NO_TOKEN="${TMP}/env.notoken"
write_env "${ENV_NO_TOKEN}" "codxjuniorai" ""
run "${BASE_ENV[@]}" bash "${SCRIPT}" --dry-run --env-file "${ENV_NO_TOKEN}" --app-only
CHECKED=$((CHECKED + 1))
if [[ ${RC} -eq 0 ]] && both_has "dry-run: no DOCKERHUB_TOKEN"; then
    pass "dry run works without a token"
else
    fail "dry run works without a token" "rc=${RC} $(tail -n1 "${ERR}")"
fi

# --- 2. credentials are read from the env file and never printed -------------
run "${BASE_ENV[@]}" bash "${SCRIPT}" --dry-run --env-file "${ENV_OK}" --app-only
CHECKED=$((CHECKED + 1))
if [[ ${RC} -eq 0 ]] && out_has "logging in to docker.io as codxjuniorai"; then
    pass "reads DOCKERHUB_LOGIN from the env file"
else
    fail "reads DOCKERHUB_LOGIN from the env file" "rc=${RC}"
fi
CHECKED=$((CHECKED + 1))
if ! both_has "${TOKEN}"; then
    pass "the token is never printed"
else
    fail "the token is never printed"
fi

# --- 3. real (stubbed) build: app + DIND in one run --------------------------
: >"${STUB_LOG}"
run "${BASE_ENV[@]}" bash "${SCRIPT}" --env-file "${ENV_OK}" --tag testtag --tag latest
CHECKED=$((CHECKED + 1))
if [[ ${RC} -eq 0 ]]; then
    pass "app + DIND publish exits 0 with stubbed docker"
else
    fail "app + DIND publish exits 0 with stubbed docker" "rc=${RC} $(tail -n2 "${ERR}")"
fi
CHECKED=$((CHECKED + 1))
if grep -qF "login --username codxjuniorai --password-stdin docker.io" "${STUB_LOG}"; then
    pass "logs in with --password-stdin"
else
    fail "logs in with --password-stdin" "$(grep -F login "${STUB_LOG}" || true)"
fi
CHECKED=$((CHECKED + 1))
if ! grep -qF "${TOKEN}" "${STUB_LOG}"; then
    pass "the token is not on any docker command line"
else
    fail "the token is not on any docker command line"
fi
CHECKED=$((CHECKED + 1))
if grep -qF "buildx build --file codx-junior-installer/demo/Dockerfile" "${STUB_LOG}" \
   && grep -qF -- "--tag docker.io/codxjuniorai/codx-junior:testtag" "${STUB_LOG}" \
   && grep -qF -- "--tag docker.io/codxjuniorai/codx-junior:latest" "${STUB_LOG}"; then
    pass "the app image is built with every requested tag"
else
    fail "the app image is built with every requested tag" "$(cat "${STUB_LOG}")"
fi
CHECKED=$((CHECKED + 1))
if grep -qF "buildx build --file codx-junior-installer/dind/Dockerfile" "${STUB_LOG}" \
   && grep -qF -- "--tag docker.io/codxjuniorai/codx-junior:dind" "${STUB_LOG}" \
   && grep -qF "codx-junior-installer" "${STUB_LOG}"; then
    pass "the DIND image is built separately"
else
    fail "the DIND image is built separately" "$(cat "${STUB_LOG}")"
fi
CHECKED=$((CHECKED + 1))
if grep -qF -- "--build-arg CODX_JUNIOR_BUILD_COMMIT=" "${STUB_LOG}" \
   && grep -qF -- "--build-arg CODX_JUNIOR_BUILD_VERSION=" "${STUB_LOG}"; then
    pass "the app build carries provenance"
else
    fail "the app build carries provenance" "$(cat "${STUB_LOG}")"
fi

# --- 3b. the smoke test probes inside the container --------------------------
: >"${STUB_LOG}"
run "${BASE_ENV[@]}" bash "${SCRIPT}" --env-file "${ENV_OK}" --app-only --no-push --smoke-test
CHECKED=$((CHECKED + 1))
if [[ ${RC} -eq 0 ]] \
   && grep -qF "run -d --name codx-junior-publish-smoke-" "${STUB_LOG}" \
   && grep -qF "exec codx-junior-publish-smoke-" "${STUB_LOG}" \
   && grep -qF "http://127.0.0.1:19981/api/health" "${STUB_LOG}" \
   && ! grep -qF -- "-p 127.0.0.1" "${STUB_LOG}"; then
    pass "--smoke-test probes inside the container, not a published host port"
else
    fail "--smoke-test probes inside the container, not a published host port" \
        "rc=${RC} $(cat "${STUB_LOG}")"
fi

# --- 4. release tag drives provenance ----------------------------------------
: >"${STUB_LOG}"
run "${BASE_ENV[@]}" bash "${SCRIPT}" --env-file "${ENV_OK}" --app-only --tag v9.9.9
CHECKED=$((CHECKED + 1))
if [[ ${RC} -eq 0 ]] \
   && grep -qF -- "--tag docker.io/codxjuniorai/codx-junior:v9.9.9" "${STUB_LOG}" \
   && grep -qF -- "--build-arg CODX_JUNIOR_BUILD_VERSION=9.9.9" "${STUB_LOG}" \
   && grep -qF -- "--build-arg CODX_JUNIOR_BUILD_REF=v9.9.9" "${STUB_LOG}"; then
    pass "a vX.Y.Z tag becomes the image provenance"
else
    fail "a vX.Y.Z tag becomes the image provenance" "$(cat "${STUB_LOG}")"
fi

# --- 5. --no-push builds locally and never logs in ---------------------------
: >"${STUB_LOG}"
run "${BASE_ENV[@]}" bash "${SCRIPT}" --env-file "${ENV_OK}" --no-push --app-only
CHECKED=$((CHECKED + 1))
if [[ ${RC} -eq 0 ]] \
   && grep -qF -- "--load" "${STUB_LOG}" \
   && ! grep -qF -- "--push" "${STUB_LOG}" \
   && ! grep -qF "login " "${STUB_LOG}"; then
    pass "--no-push uses --load and skips login"
else
    fail "--no-push uses --load and skips login" "$(cat "${STUB_LOG}")"
fi

# --- 6. push without credentials fails before any build ----------------------
: >"${STUB_LOG}"
run "${BASE_ENV[@]}" bash "${SCRIPT}" --env-file "${ENV_NO_TOKEN}" --app-only
CHECKED=$((CHECKED + 1))
if [[ ${RC} -eq 1 ]] && both_has "no Docker Hub credentials" \
   && ! grep -qF "buildx build" "${STUB_LOG}" && ! grep -qF "login " "${STUB_LOG}"; then
    pass "push without credentials fails before building"
else
    fail "push without credentials fails before building" "rc=${RC} log=$(cat "${STUB_LOG}")"
fi

# --- 7. --no-push refuses a multi-platform build -----------------------------
run "${BASE_ENV[@]}" bash "${SCRIPT}" --env-file "${ENV_OK}" --no-push \
    --platforms linux/amd64,linux/arm64
CHECKED=$((CHECKED + 1))
if [[ ${RC} -eq 1 ]] && both_has "cannot load a multi-platform build"; then
    pass "--no-push rejects multi-platform builds"
else
    fail "--no-push rejects multi-platform builds" "rc=${RC}"
fi

printf '\n%d checks, %d failed\n' "${CHECKED}" "${FAILED}"
[[ "${FAILED}" -eq 0 ]]
