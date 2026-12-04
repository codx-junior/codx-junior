# syntax=docker/dockerfile:1
# =============================================================================
# codx-junior — COMPLETE application image (single container)
#
# One image, no slim variant. It contains everything the product can use:
#
#   client    -> compiled in a `node` builder stage (never shipped)
#   api       -> FastAPI + background worker + embedded LanceDB
#   tools     -> pandoc, TeX Live, tesseract, ffmpeg, Playwright/Chromium
#   docker    -> Docker CLI + compose/buildx plugins (stacks, builds, shells)
#   embeddings-> torch (CPU) + sentence-transformers
#   web       -> nginx serving the compiled SPA and proxying /api
#   process   -> supervisord (api + background worker + nginx)
#
# Build context is the REPOSITORY ROOT:
#   docker build -f codx-junior-installer/demo/Dockerfile .
#
# The image is large (TeX Live, torch and Chromium). That is intentional: no
# feature may fail because the released image is a "slim" build.
# =============================================================================

ARG NODE_VERSION=22

# -----------------------------------------------------------------------------
# 1. Web client (Node only lives in this stage)
# -----------------------------------------------------------------------------
FROM node:${NODE_VERSION}-bookworm-slim AS client-deps

WORKDIR /build/client
COPY client/package.json client/package-lock.json ./
RUN npm ci --no-audit --no-fund --prefer-offline

FROM client-deps AS client

COPY client ./
# `build-only` builds the SPA into `dist.stage` and publishes it to `dist`
# (see client/scripts/publish-dist.sh). `npm run build` would also run
# `vue-tsc`, which is a type check: slow and useless in a release image.
RUN npm run build-only

# -----------------------------------------------------------------------------
# 2. Runtime
# -----------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

# CODX_BROWSER_USE_PYTHON: browser-use runs in its own venv (it pins
# pydantic/pydantic-ai/mcp) and must never constrain the API dependencies; see
# codx.junior.browser.use_agent and api/scripts/browser_use_worker.py.
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    LANG=C.UTF-8 \
    HOME=/home/codx-junior \
    CODX_JUNIOR_PATH=/home/codx-junior/codx-junior \
    CODX_JUNIOR_PROJECTS_PATH=/home/codx-junior-projects \
    CODX_JUNIOR_CONFIG_FOLDER=/home/codx-junior/.codx-junior \
    CODX_JUNIOR_API_VENV=/home/codx-junior/.venv \
    CODX_BROWSER_USE_PYTHON=/opt/browser-use/bin/python \
    CODX_JUNIOR_API_ANALYTICS_DATA_PATH=/home/codx-junior/analytics \
    CODX_JUNIOR_AI_RAW_LOG_PATH=/home/codx-junior/analytics/chats \
    CODX_JUNIOR_STATIC_FOLDER=/home/codx-junior/static \
    CODX_SUPERVISOR_LOG_FOLDER=/var/log/codx-junior-supervisor \
    CODX_JUNIOR_SKIP_INSTALL=1 \
    CODX_JUNIOR_APPS=api

# Chromium (Playwright and browser-use) installs OUTSIDE HOME on purpose.
# `~/.cache/ms-playwright` is ~700 MB, and the start-up ownership pass
# (codx-junior-installer/demo/entrypoint.sh -> codx_identity_claim) chowns the
# folders that are not already the identity: on overlayfs every chown of a
# lower-layer file is a copy-up, measured at ~4 minutes per container start.
# /opt is root-owned and read-only, which is what a baked binary should be.
# api/codx/junior/browser/browser.py honours the variable at runtime too.
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright

# Runtime tools used by document conversion, OCR, audio and browser rendering.
# TeX Live is intentionally the full metapackage: xelatex alone is not enough
# for every template the document converter accepts.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        ffmpeg \
        fonts-dejavu \
        git \
        lmodern \
        nginx \
        pandoc \
        procps \
        sudo \
        supervisor \
        tesseract-ocr \
        texlive \
        texlive-latex-extra \
        texlive-xetex \
        tini \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /home/codx-junior-projects /home/codx-junior/.codx-junior \
               /home/codx-junior/analytics /home/codx-junior/static \
               ${CODX_SUPERVISOR_LOG_FOLDER}

# Docker CLI + the two plugins the product shells out to. The API does NOT run
# a daemon: it talks to the host socket (or a --dind daemon) through the CLI.
#
#   docker exec -it   container web shell (api/codx/junior/infra/shell.py)
#   docker compose    stack up/stop/logs (api/codx/junior/infra/compose.py)
#   docker build      project Dockerfiles (api/codx/junior/infra/dockerfiles.py)
#
# Interactive exec is a hijacked, bidirectional stream that httpx cannot drive,
# so those features REQUIRE this binary in the image. A missing CLI is not a
# degraded mode: the Infrastructure panel, stacks and builds all fail. Keep the
# install and the final `--version` assertions in one layer so a silent package
# rename cannot ship an image without it.
#
# The plugins come from Docker's repository (Debian's `docker.io` has neither
# `docker compose ls --format json` nor buildx). VERSION_CODENAME keeps the
# suite aligned with the base image when python:3.11-slim moves to a new Debian.
RUN install -m 0755 -d /etc/apt/keyrings \
    && curl -fsSL https://download.docker.com/linux/debian/gpg \
        -o /etc/apt/keyrings/docker.asc \
    && chmod a+r /etc/apt/keyrings/docker.asc \
    && . /etc/os-release \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian ${VERSION_CODENAME} stable" \
        > /etc/apt/sources.list.d/docker.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        docker-ce-cli \
        docker-buildx-plugin \
        docker-compose-plugin \
    && rm -rf /var/lib/apt/lists/* \
    && docker --version \
    && docker compose version \
    && docker buildx version

WORKDIR ${CODX_JUNIOR_PATH}

COPY api ./api
COPY scripts ./scripts
COPY codx-junior ./codx-junior
COPY set_env.sh .
COPY supervisor.conf .

# Venv and all optional runtime features are baked at build time: restarting the
# container must not install anything (see CODX_JUNIOR_SKIP_INSTALL in
# scripts/run_api.sh). Torch is installed from the CPU index first so pip does
# not pull the CUDA build; the `local-models` extra then sees the requirement
# satisfied.
RUN python -m venv "${CODX_JUNIOR_API_VENV}" \
    && "${CODX_JUNIOR_API_VENV}/bin/pip" install --upgrade pip \
    && "${CODX_JUNIOR_API_VENV}/bin/pip" install \
        --index-url https://download.pytorch.org/whl/cpu torch \
    && "${CODX_JUNIOR_API_VENV}/bin/pip" install "./api[local-models,browser,voice]" \
    && "${CODX_JUNIOR_API_VENV}/bin/python" -m playwright install --with-deps chromium \
    && python -m venv /opt/browser-use \
    && /opt/browser-use/bin/pip install --upgrade pip \
    && /opt/browser-use/bin/pip install "browser-use==1.0.8"

# -----------------------------------------------------------------------------
# The identity the container signs in with
#
# ONE (uid, gid) for the API, the coworking spaces and the host project folders
# (see scripts/identity.sh). The image itself stays root-owned and read-only:
# writable folders are created here already owned by the identity, and the
# entrypoint reconciles the bind mounts and then drops root with setpriv.
#
# Declared AFTER the venv on purpose: changing CODX_UID must not re-download
# torch, TeX Live and Chromium.
#
#   docker build --build-arg CODX_UID=1001 --build-arg CODX_GID=1000 ...
# -----------------------------------------------------------------------------
ARG CODX_UID=1000
ARG CODX_GID=1000
# Deliberately NOT exported as ENV: an ENV is an explicit pin in the resolver
# (scripts/identity.sh, step 1), so baking the build default 1000 here would
# shadow the owner of the host folders (1001 on the deployment this was measured
# on) and put the API back on a different identity than the spaces and the
# files. The entrypoint resolves at runtime; `docker run -e CODX_UID=...
# -e CODX_GID=...` (and the installer's compose env) still pins it explicitly.
#
# HOME is handed to the identity, non-recursively: the API creates HOME-rooted
# data roots while it is being imported (api/codx/junior/globals.py:
# API_LOGS_DATA_PATH=~/api-logs, CODX_JUNIOR_CALENDAR_PATH=~/calendar,
# CODX_JUNIOR_COMPANIES_PATH=~/companies). A root-owned HOME turns the first
# os.makedirs into PermissionError, uvicorn exits 1 before it can listen and the
# release smoke test reports "/api/health never answered" (2026-12-03 release).
# The three roots are also created here so the contract is visible, not implicit.
# The sources and the venv underneath keep their root ownership: they are never
# re-owned, and they stay read-only for the runtime identity.

RUN set -eux; \
    if ! getent group "${CODX_GID}" >/dev/null; then \
        groupadd --gid "${CODX_GID}" codx-junior; \
    fi; \
    if ! getent passwd "${CODX_UID}" >/dev/null; then \
        useradd --uid "${CODX_UID}" --gid "${CODX_GID}" \
                --home-dir /home/codx-junior --shell /bin/bash \
                --no-create-home codx-junior; \
    fi; \
    install -d -o "${CODX_UID}" -g "${CODX_GID}" \
        /home/codx-junior/.config /home/codx-junior/.cache /home/codx-junior/.local \
        /home/codx-junior/.pycache /home/codx-junior/.codx-junior-runtime \
        /home/codx-junior/api-logs /home/codx-junior/calendar \
        /home/codx-junior/companies \
        /tmp/codx-junior; \
    chown "${CODX_UID}:${CODX_GID}" /home/codx-junior; \
    chown "${CODX_UID}:${CODX_GID}" \
        "${CODX_JUNIOR_PROJECTS_PATH}" \
        "${CODX_JUNIOR_CONFIG_FOLDER}" \
        "${CODX_JUNIOR_API_ANALYTICS_DATA_PATH}" \
        "${CODX_JUNIOR_STATIC_FOLDER}" \
        "${CODX_SUPERVISOR_LOG_FOLDER}"; \
    setpriv --version | head -1

# The API never runs as root. It needs to be ABLE to repair an ownership that
# drifted, so the runtime identity gets exactly one escalated command: chown,
# NOPASSWD (the fragment itself is written by the entrypoint from
# scripts/identity.sh, so the user name always matches the resolved identity).
# codx-fix-permissions is the same migration an operator runs by hand.
RUN set -eux; \
    install -d -m 755 /usr/local/bin; \
    printf '%s\n' \
        '#!/bin/bash' \
        '# codx-junior: repaint the data folders with the stack identity.' \
        'exec bash "${CODX_JUNIOR_PATH:-/home/codx-junior/codx-junior}/scripts/fix_permissions.sh" --apply "$@"' \
        > /usr/local/bin/codx-fix-permissions; \
    chmod 755 /usr/local/bin/codx-fix-permissions; \
    install -d -m 750 /etc/sudoers.d; \
    sudo --version | head -1; \
    command -v visudo

# -----------------------------------------------------------------------------
# Build provenance, declared LAST on purpose. Declared before the apt-get and
# venv layers these three ARGs would invalidate them on every tag: a release
# rebuild would re-download the whole product to change one string.
#
# `GET /api/health` reports them so an unattended install can assert WHICH build
# answered instead of "something returned HTML" (api/codx/junior/version.py).
# `.github/workflows/release.yml` passes the git tag; a local build leaves them
# `unknown`.
# -----------------------------------------------------------------------------
ARG CODX_JUNIOR_BUILD_VERSION=unknown
ARG CODX_JUNIOR_BUILD_REF=unknown
ARG CODX_JUNIOR_BUILD_COMMIT=unknown
ENV CODX_JUNIOR_BUILD_VERSION=${CODX_JUNIOR_BUILD_VERSION} \
    CODX_JUNIOR_BUILD_REF=${CODX_JUNIOR_BUILD_REF} \
    CODX_JUNIOR_BUILD_COMMIT=${CODX_JUNIOR_BUILD_COMMIT}

# Also written to disk: the env above only survives while the container keeps
# its build-time environment, the file survives `docker commit`/re-tagging.
RUN mkdir -p /etc/codx-junior \
    && printf '{"version":"%s","ref":"%s","commit":"%s"}\n' \
        "${CODX_JUNIOR_BUILD_VERSION}" "${CODX_JUNIOR_BUILD_REF}" "${CODX_JUNIOR_BUILD_COMMIT}" \
        > /etc/codx-junior/build-info.json

# Web client + web server + process manager
COPY --from=client /build/client/dist /usr/share/codx-junior/client
COPY codx-junior-installer/demo/nginx.conf /etc/nginx/nginx.conf
COPY codx-junior-installer/demo/supervisord.conf /etc/supervisord.conf
COPY codx-junior-installer/demo/entrypoint.sh /usr/local/bin/codx-junior-entrypoint.sh
RUN chmod +x /usr/local/bin/codx-junior-entrypoint.sh

# 19981: web UI (nginx) — the only published port
# 19980: API (internal, proxied by nginx)
EXPOSE 19981

HEALTHCHECK --interval=10s --timeout=5s --start-period=45s --retries=20 \
    CMD curl -fsS http://127.0.0.1:19980/api/health || exit 1

# The entrypoint starts as root ONLY to reconcile the ownership of the bind
# mounted folders (a non-root process cannot chown a host folder) and to join
# the host's docker socket group. It then drops every privilege with setpriv and
# supervisord/uvicorn/nginx run as CODX_UID:CODX_GID — the same identity the
# coworking spaces and the host folders use, so nothing re-owns anything at
# start (the 17 minute `lsiown -R /app` no longer has a reason to exist).
#
# The API does NOT run as root: supervisord/uvicorn/nginx run as CODX_UID:CODX_GID,
# the same identity the coworking spaces and the host folders use. The entrypoint
# only starts as root long enough to claim the bind mounted folders (recursively,
# when they are not already that identity) and to join the host docker socket
# group; it then drops every privilege with setpriv. The 17 minute
# `lsiown -R /app` no longer has a reason to exist.
#
# Repairing ownership LATER does not need root: /etc/sudoers.d/codx-junior grants
# `sudo -n chown` (written by the entrypoint from scripts/identity.sh) and
# /usr/local/bin/codx-fix-permissions wraps the same migration.
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/codx-junior-entrypoint.sh"]
