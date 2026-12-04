import asyncio
import faulthandler
import logging
import os
import shutil
import threading
import time
import traceback
import uuid

import socketio
from flask import jsonify

from concurrent.futures import ThreadPoolExecutor

faulthandler.enable()

from codx.junior.sio.sio import sio
from codx.junior.sio.session_channel import SessionChannel

from codx.junior.profiling.profiler import profile_function

# Dynamic router loading
from codx.junior.api import discover_routers

from codx.junior.security.user_management import (
    get_authenticated_user,
    get_optional_authenticated_user,
)
from codx.junior.security.workspace_api import (
    resolve_workspace_codx_path,
    workspace_api_capabilities,
)

from codx.junior.chat.chat_export import ExportedDocument

from codx.junior.globals import LOGS_FOLDER, API_LOGS_DATA_PATH

from codx.junior.api_logs import ApiLogs


CODX_JUNIOR_API_BACKGROUND = os.environ.get("CODX_JUNIOR_API_BACKGROUND")

logger = logging.getLogger(__name__)

def disable_logs(logs):
  for logger_id in logs:
      logging.getLogger(logger_id).setLevel(logging.WARNING)

def enable_logs(logs):
  for logger_id in logs:
      logging.getLogger(logger_id).setLevel(logging.DEBUG)

disable_logs([
    'httpx',
    'httpcore.http11',
    'httpcore.connection',
    'openai._base_client',
    'watchfiles.main',
    'asyncio',
    'codx.junior.project_watcher',
    'selenium.webdriver.common.selenium_manager'
])

from fastapi import FastAPI, HTTPException, Request, status, Response, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from starlette.status import HTTP_504_GATEWAY_TIMEOUT
from starlette.datastructures import MutableHeaders

from contextlib import asynccontextmanager

from codx.junior.db import (
    Chat
)
from codx.junior.model.model import (
    KnowledgeReloadPath,
    KnowledgeSearch,
    KnowledgeDeleteSources,
    Profile,
    Document,
    GlobalSettings,
    Screen,
    CodxUser,
    AIModel
)

from codx.junior.settings import (
  CODXJuniorSettings
)
from codx.junior.global_settings import (
  read_global_settings,
  validate_signing_secret_at_startup,
)

from codx.junior.engine import (
    CODXJuniorSession
)

from codx.junior.project.project_discover import (
    find_all_projects,
    find_all_user_projects,  
    is_project_visible
)

from codx.junior.project.project_manager import (
    create_project,
)
from codx.junior.utils.utils import (
    exec_command,
)

from codx.junior.background import start_background_services, stop_background_services

# Collection events keep every client list in sync. `api_save_settings` uses
# these names: without this import they raised NameError AFTER the settings
# were written, so every save answered 500 ("Error saving project settings").
from codx.junior.events.collection_events import (
    ACTION_UPSERTED,
    COLLECTION_PROJECTS,
    emit_collection_event,
)


CODX_JUNIOR_STATIC_FOLDER=os.environ.get("CODX_JUNIOR_STATIC_FOLDER")
os.makedirs(f"{CODX_JUNIOR_STATIC_FOLDER}/uploads", exist_ok=True)

GLOBAL_REQUEST_TIMEOUT_SECONDS=30
# Browser lifecycle calls may need to pull the Chromium image and wait for the
# container to expose both VNC and CDP. Give them a longer budget than a normal
# API request so the first session does not fail with a 504.
BROWSER_REQUEST_TIMEOUT_SECONDS = int(os.environ.get("CODX_BROWSER_REQUEST_TIMEOUT_SECONDS", "600"))
BROWSER_LIFECYCLE_PREFIX = "/api/browsers"
# Computer sessions also start containers/VMs: give create/restart/delete the
# longer budget instead of the 30 s global API timeout.
COMPUTER_LIFECYCLE_PREFIX = "/api/computers"
#: Delegated-agent LLM gateway (see api/ai_gateway.py).
LLM_GATEWAY_PREFIX = "/api/ai/llm"
#: PAT-authenticated public API (api/chatGPTLikeApi.py). A chat turn is an LLM
#: request plus tools; the 30 s global budget is too short for a support
#: assistant answering a real question.
PUBLIC_API_PREFIX = "/api/v1/"
PUBLIC_API_REQUEST_TIMEOUT_SECONDS = int(
    os.environ.get("CODX_PUBLIC_API_REQUEST_TIMEOUT_SECONDS", "600")
)

# ── API performance logging ────────────────────────────────────────────────────
# Records every HTTP call's duration/status into the API logs storage so that
# performance issues can be inspected through the /api/api-logs endpoints.

_api_logs_instance = ApiLogs(logs_path=API_LOGS_DATA_PATH)
API_LOGS_ENABLED = os.environ.get("CODX_JUNIOR_API_LOGS_ENABLED", "1").lower() in ["1", "true"]

_API_LOG_SKIP_PREFIXES = ("/api/static", "/api/socket.io")
_API_LOG_SKIP_PATHS = ("/api/health",)


def record_api_call(request: Request, duration_seconds: float, status_code: int, response=None, error=None, response_size: int = None) -> None:
    """
    Persist a single API call performance event.

    Best-effort: this never raises, so recording failures cannot break a request.
    Recording is skipped for static/socket.io/health paths and can be disabled
    entirely via the ``CODX_JUNIOR_API_LOGS_ENABLED`` env var.

    Args:
        request:          The incoming starlette request.
        duration_seconds: Wall-clock seconds taken to process the request.
        status_code:      Response status code.
        response:         The outgoing response (for size header), when available.
        error:            Error message if the request failed.
    """
    if not API_LOGS_ENABLED:
        return
    try:
        path = request.url.path
        if path in _API_LOG_SKIP_PATHS or path.startswith(_API_LOG_SKIP_PREFIXES):
            return

        route = request.scope.get("route")
        route_path = getattr(route, "path", None) or path
        endpoint_name = getattr(route, "name", "") or ""

        session = getattr(request.state, "codx_junior_session", None)
        username = ""
        project_name = ""
        project_id = ""
        if session is not None:
            try:
                username = session.user.username if session.user else ""
            except Exception:
                username = ""
            try:
                project_name = session.settings.project_name or ""
                project_id = session.settings.project_id or ""
            except Exception:
                project_name = ""
                project_id = ""

        if response_size is None:
            response_size = 0
            if response is not None:
                try:
                    response_size = int(response.headers.get("content-length", 0) or 0)
                except (ValueError, AttributeError):
                    response_size = 0

        _api_logs_instance.record(
            path=route_path,
            method=request.method,
            status_code=status_code,
            duration_seconds=duration_seconds,
            endpoint=endpoint_name,
            request_id=request.headers.get("x-request-id"),
            username=username,
            project_name=project_name,
            project_id=project_id,
            session_id=request.headers.get("x-sid"),
            client_ip=request.client.host if request.client else "",
            query_string=str(request.url.query or ""),
            response_size_bytes=response_size,
            error=error,
        )
    except Exception as ex:
        logger.error("record_api_call failed: %s", ex)


app = FastAPI(
    title="codx-junior API",
    description="API for codx-junior",
    version="1.0",
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
    redoc_url="/api/redoc"
)

sio_asgi_app = socketio.ASGIApp(sio, app, socketio_path="/api/socket.io")
app.mount("/api/socket.io", sio_asgi_app)

# Dynamically load and register all routers
def load_routers():
    """Load all discovered routers and register them with the FastAPI app."""
    routers = discover_routers()
    for router_config in routers:
        try:
            app.include_router(
                router_config['router'],
                prefix=router_config['prefix']
            )
            logger.info(f"Registered router from {router_config['module']}")
        except Exception as e:
            logger.error(f"Failed to register router {router_config['module']}: {e}")

load_routers()

# The log explorer (``/api/logs/explorer/*``, see ``api/log_explorer.py``) is one of
# the dynamically discovered routers. Verify it right after registration: a renamed
# or broken module would otherwise only surface as a 404 in the client.
if not any(str(getattr(route, "path", "")).startswith("/api/logs/explorer") for route in app.routes):
    logger.error("Log explorer router not registered: /api/logs/explorer/* is missing")

APP_STOP_EVENT = asyncio.Event()
    
@app.on_event("startup")
async def startup_event():
    # Security gate: tokens used to be signed with the 17-byte constant
    # "codx-junior-rules", shipped in the source tree and therefore shared by
    # every installation. Replace it (and refuse to start when the
    # replacement cannot be persisted) before serving a single request.
    try:
        validate_signing_secret_at_startup()
    except RuntimeError:
        logger.exception(
            "JWT signing secret validation failed: refusing to start"
        )
        raise
    start_background_services(APP_STOP_EVENT)
    # Resume chat turns interrupted by a previous shutdown/crash. Runs in the
    # API process too (not only in the background one): the per-turn flock
    # guarantees a single owner across processes.
    try:
        from codx.junior.chat.turn_recovery import start_turn_recovery

        start_turn_recovery(stop_event=APP_STOP_EVENT)
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the chat turn recovery worker: %s", ex)
    # Harness watchdog: monitors the orchestration worker heartbeat from the
    # API process and restarts the background process when it stalls with
    # active runs. Never started inside the background process itself.
    try:
        from codx.junior.harness.watchdog import start_harness_watchdog

        start_harness_watchdog(stop_event=APP_STOP_EVENT)
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the harness watchdog: %s", ex)
    # Zero-touch AI configuration: when the container is created with provider
    # environment variables (CODX_JUNIOR_AI_PROVIDER / CODX_JUNIOR_AI_API_KEY,
    # see codx/junior/bootstrap.py) create the provider and its models so a demo
    # installation is usable without opening the settings page. Idempotent: it
    # does nothing once a provider has been configured.
    try:
        from codx.junior.bootstrap import bootstrap_ai_from_env

        bootstrap_ai_from_env()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to run the AI bootstrap: %s", ex)
    # First-boot admin: an unattended install passes CODX_JUNIOR_ADMIN_USER /
    # CODX_JUNIOR_ADMIN_PASSWORD and the customer gets a usable login instead of
    # a blank form. Opt-in, once, never logged
    # (see codx/junior/security/admin_bootstrap.py).
    try:
        from codx.junior.security.admin_bootstrap import bootstrap_admin_from_env

        bootstrap_admin_from_env()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to provision the first admin: %s", ex)
    # The project is the root of the product: its content container (teams,
    # missions, spaces, journal) lives in <project>/.codx/company and is created
    # lazily by the project context on first use. Nothing installation-wide is
    # provisioned at boot any more — a single document mirroring every project
    # made a request for one project able to enumerate the others.
    # Event-loop lag sampler backing /api/health: the cheapest way to notice
    # that a synchronous call has crept back onto the event loop.
    asyncio.create_task(_event_loop_lag_monitor())
    logger.info("FASTAPI startup")


@app.on_event("shutdown")
async def shutdown_event():
    logger.info("FASTAPI shutdown")
    APP_STOP_EVENT.set()
    try:
        from codx.junior.chat.turn_recovery import stop_turn_recovery

        stop_turn_recovery()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to stop the chat turn recovery worker: %s", ex)
    try:
        from codx.junior.harness.watchdog import stop_harness_watchdog

        stop_harness_watchdog()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to stop the harness watchdog: %s", ex)
    await stop_background_services()
    
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
	exc_str = f'{exc}'.replace('\n', ' ').replace('   ', ' ')
	logger.error(f"%s: %s", request, exc_str)
	content = {'status_code': 10422, 'message': exc_str, 'data': None}
	return JSONResponse(content=content, status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)

@app.on_event("startup")
def startup_event():
    logger.info("Creating FASTAPI (BACKGROUND: %s): %s", CODX_JUNIOR_API_BACKGROUND, app.__dict__)

@app.exception_handler(Exception)
async def my_exception_handler(request: Request, ex: Exception):
    # SECURITY: this handler used to return ``traceback.format_exception(ex)``
    # as the response body, disclosing internal paths, module names and library
    # versions to every unauthenticated caller on every 500. The traceback is
    # logged server-side; the client only receives a correlation id.
    error_id = uuid.uuid4().hex[:12]
    logger.error(
        "Unhandled error %s on %s %s: %s",
        error_id,
        request.method,
        request.url,
        ex,
        exc_info=ex,
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "error_id": error_id,
        },
    )

# ``CODXJuniorSession`` used to re-read ``.codx/project.json`` on EVERY request
# (the middleware builds one session per request). Parsed settings are cached per
# codx_path and invalidated by the file mtime, so a settings save is picked up
# immediately without paying a disk read on the hot path.
_SESSION_SETTINGS_CACHE = {}
_SESSION_SETTINGS_LOCK = threading.Lock()


def _load_cached_settings(codx_path: str):
    """Return ``CODXJuniorSettings`` for *codx_path*, cached by project.json mtime."""
    project_file = os.path.join(codx_path, "project.json")
    try:
        mtime = os.path.getmtime(project_file)
    except OSError:
        return None

    cached = _SESSION_SETTINGS_CACHE.get(codx_path)
    if cached and cached[0] == mtime:
        return cached[1]

    settings = CODXJuniorSettings.from_project_file(project_file)
    with _SESSION_SETTINGS_LOCK:
        _SESSION_SETTINGS_CACHE[codx_path] = (mtime, settings)
    return settings


def get_codx_junior_session(request, codx_path):
    """
    Build the request-scoped session for an already validated ``codx_path``.

    The user is resolved **optionally** here: this function runs in the
    middleware, before the endpoint dependency, and an anonymous request must
    still reach the endpoint so it can be answered with a proper ``401``
    instead of failing while building a session. Endpoints that require a
    credential depend on ``get_authenticated_user``.
    """
    user = get_optional_authenticated_user(request=request)
    sid = request.headers.get("x-sid")
    channel = SessionChannel(sid=sid, sio=sio)
    settings = _load_cached_settings(codx_path) if codx_path else None
    if settings is not None:
        return CODXJuniorSession(settings=settings,
                                  codx_path=codx_path,
                                  channel=channel,
                                  user=user)
    return CODXJuniorSession(codx_path=codx_path, 
                              channel=channel,
                              user=user)

def _attach_session(request: Request, scope) -> None:
    """
    Build the request-scoped ``CODXJuniorSession``.

    ``codx_path`` accepts the project folder as well as its ``.codx`` folder
    (see ``security.workspace_api.resolve_codx_path``). When the parameter is
    absent the workspace's default project is used, so a machine client that
    only knows the instance URL can act on a fresh workspace.

    A failure here never breaks the request, it only leaves
    ``request.state.codx_junior_session`` unset. When the caller DID provide a
    path that is not a project, the actionable 4xx payload is stored on
    ``request.state.codx_path_error`` so the endpoint answers ``422`` instead of
    the ``500`` a missing session used to produce.
    """
    codx_path = request.query_params.get("codx_path")
    codx_path = request.headers.get("x-codx-path", codx_path)
    state = scope.setdefault("state", {})
    if not codx_path:
        # No project requested: no session is built on the hot path (a health
        # probe must not pay for one). ``require_project_session`` resolves the
        # default project when a write endpoint actually needs it.
        return

    resolved, error = resolve_workspace_codx_path(codx_path, allow_scan=False)
    if resolved is None:
        # Store the actionable reason so the endpoint answers this with a 4xx
        # instead of the 500 a missing session used to produce.
        if error:
            state["codx_path_error"] = error
        return
    try:
        session = get_codx_junior_session(request, resolved)
        state["codx_junior_session"] = session
        state["codx_path"] = resolved
        session.update_last_access_time()
    except Exception as ex:
        logger.error("Error loading settings %s: %s\n%s", resolved, ex, request.url)


def require_project_session(request: Request):
    """
    Return the request's ``CODXJuniorSession`` or raise an actionable 422.

    This is the write path used by ``POST /api/chats/tasks``: a client that only
    holds a bearer token and the instance URL must not need to know the
    workspace layout. When ``codx_path`` was absent the default project is
    resolved (allowing a project-discovery scan, because this is a request and
    not a health probe) and its session is attached for the rest of the
    request.

    Raises:
        HTTPException: 422 with ``{"code", "message"}`` when no project can be
            resolved (``codx_path_required``) or the provided path is not a
            project (``codx_path_not_found``).
    """
    from fastapi import HTTPException

    session = getattr(request.state, "codx_junior_session", None)
    if session is not None:
        return session

    error = getattr(request.state, "codx_path_error", None)
    provided = request.query_params.get("codx_path") or request.headers.get(
        "x-codx-path"
    )
    # Retry with a discovery scan: the middleware stays fast, but a write
    # endpoint may legitimately need the scan to resolve the default project
    # (or a projects-root value) on a cold process.
    resolved, retry_error = resolve_workspace_codx_path(
        provided or None, allow_scan=True
    )
    if resolved is not None:
        session = get_codx_junior_session(request, resolved)
        request.state.codx_junior_session = session
        request.state.codx_path = resolved
        return session
    error = error or retry_error

    if not error:
        from codx.junior.security.workspace_api import CODEX_PATH_REQUIRED_ERROR

        error = dict(CODEX_PATH_REQUIRED_ERROR)
    raise HTTPException(status_code=422, detail=error)


# Paths whose performance is either noise (the log reader itself, static assets,
# the Socket.IO polling transport) or a health probe.
NO_API_LOG_PATHS = ("/api/health",)
NO_API_LOG_PREFIXES = ("/api/static", "/api/socket.io")


class ApiRequestMiddleware:
    """
    Session resolution, timeout, timing and API-call logging in ONE ASGI layer.

    It replaces three stacked ``BaseHTTPMiddleware`` classes. Each of those adds
    an anyio task and a memory-object stream per request and rebuilds the
    request/response stream, which breaks cancellation and corrupted the
    Engine.IO polling transport (``KeyError: 'REQUEST_METHOD'``). A raw ASGI
    middleware keeps the body untouched and adds zero task hops.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start_time = time.time()
        path = scope.get("path") or ""
        request = Request(scope, receive)

        timeout = GLOBAL_REQUEST_TIMEOUT_SECONDS
        if path.startswith((BROWSER_LIFECYCLE_PREFIX, COMPUTER_LIFECYCLE_PREFIX)):
            timeout = BROWSER_REQUEST_TIMEOUT_SECONDS
        elif path.startswith(LLM_GATEWAY_PREFIX):
            # Browser-use model calls go through here; a big context may take
            # longer than the global 30 s budget (the upstream has its own
            # timeout, CODX_LLM_GATEWAY_TIMEOUT_SECONDS).
            timeout = BROWSER_REQUEST_TIMEOUT_SECONDS
        elif path.startswith(PUBLIC_API_PREFIX):
            timeout = PUBLIC_API_REQUEST_TIMEOUT_SECONDS

        _attach_session(request, scope)

        status_code = 500
        response_size = 0
        response_started = False
        error_message = None

        async def send_wrapper(message):
            nonlocal status_code, response_started, response_size
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Process-Time"] = str(time.time() - start_time)
                try:
                    response_size = int(headers.get("content-length", 0) or 0)
                except (TypeError, ValueError):
                    response_size = 0
            await send(message)

        try:
            await asyncio.wait_for(
                self.app(scope, receive, send_wrapper),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            process_time = time.time() - start_time
            error_message = "Request processing time exceeded limit"
            status_code = HTTP_504_GATEWAY_TIMEOUT
            logger.error("HTTP timeout after %.1fs: %s", process_time, request.url)
            if not response_started:
                await JSONResponse(
                    {"detail": "Request processing time exceeded limit",
                     "processing_time": process_time},
                    status_code=HTTP_504_GATEWAY_TIMEOUT,
                )(scope, receive, send)
        except Exception as ex:
            error_message = str(ex) or ex.__class__.__name__
            raise
        finally:
            process_time = time.time() - start_time
            logger.info("Request %s - %d ms", request.url, process_time * 1000)
            if path not in NO_API_LOG_PATHS and not path.startswith(NO_API_LOG_PREFIXES):
                # ``record_api_call`` only enqueues: the write happens off the
                # event loop, so it can never stall other clients again.
                record_api_call(
                    request=request,
                    duration_seconds=process_time,
                    status_code=status_code,
                    error=error_message,
                    response_size=response_size,
                )


app.add_middleware(ApiRequestMiddleware)


class SelectiveGZipMiddleware:
    """GZip JSON responses, except the transports that must stay untouched.

    Task cards and chat payloads are JSON with a lot of repetition: a 6 MB
    conversation compresses to a few hundred KB, which is the difference
    between "the chat list is slow" and an instant render on a remote client.

    Socket.IO and the static assets are skipped: the Engine.IO polling
    transport has its own framing/encoding and compressing it buys nothing
    while risking a broken handshake.
    """

    SKIP_PREFIXES = ("/api/socket.io", "/api/static")

    def __init__(self, app):
        self.app = app
        from starlette.middleware.gzip import GZipMiddleware

        self._gzip = GZipMiddleware(app, minimum_size=1024)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not str(scope.get("path") or "").startswith(
            self.SKIP_PREFIXES
        ):
            await self._gzip(scope, receive, send)
            return
        await self.app(scope, receive, send)


# Added last so it wraps the request middleware: the response the client
# receives is the compressed one.
app.add_middleware(SelectiveGZipMiddleware)


# ── Health ────────────────────────────────────────────────────────────────────
# Event-loop lag is the signal that matters for this API: when a synchronous
# call sneaks back into the loop, lag jumps and this probe shows it.
_LAG_SAMPLE_INTERVAL = 0.5
_EVENT_LOOP_LAG = {"last_ms": 0.0, "max_ms": 0.0}
_APP_STARTED_AT = time.time()


async def _event_loop_lag_monitor():  # pragma: no cover - background sampler
    while not APP_STOP_EVENT.is_set():
        started = time.perf_counter()
        try:
            await asyncio.sleep(_LAG_SAMPLE_INTERVAL)
        except asyncio.CancelledError:
            return
        lag_ms = max(
            0.0,
            (time.perf_counter() - started - _LAG_SAMPLE_INTERVAL) * 1000,
        )
        _EVENT_LOOP_LAG["last_ms"] = round(lag_ms, 1)
        if lag_ms > _EVENT_LOOP_LAG["max_ms"]:
            _EVENT_LOOP_LAG["max_ms"] = round(lag_ms, 1)


@app.get("/api/health")
def api_health_check():
    """
    Liveness plus the runtime signals that actually explain a slow API.

    This endpoint used to answer ``"ok"`` while the event loop was blocked for
    ten seconds at a time, which made it useless as a probe.

    It is also the documented readiness probe of a deployment: ``version``,
    ``ref`` and ``commit`` say *which* build answered, so an unattended install
    can assert the ref it asked for instead of "something returned HTML". The
    shape is stable and the endpoint is unauthenticated on purpose (see
    codx-junior-installer/cloud/DEPLOYMENT-CONTRACT.md).

    ``workspace_api`` publishes the machine-client contract (auth headers,
    scoped-token support, task endpoint and the default ``codx_path``), so a
    hosted pipeline can detect an older image instead of guessing. It is
    versioned and additive.
    """
    from codx.junior.api_logs.storage import queue_stats
    from codx.junior.project.project_discover import get_all_projects_snapshot
    from codx.junior.version import build_info

    snapshot = get_all_projects_snapshot()
    return {
        "status": "ok",
        # Baked into the image at build time, overridable from the environment
        # (api/codx/junior/version.py).
        **build_info(),
        "uptime_seconds": round(time.time() - _APP_STARTED_AT, 1),
        "event_loop_lag_ms": dict(_EVENT_LOOP_LAG),
        "projects_cached": len(snapshot) if snapshot is not None else None,
        "api_log_pipeline": queue_stats(),
        # Machine-client contract (see security/workspace_api.py). Additive and
        # versioned: an older image that predates it simply omits the block.
        "workspace_api": workspace_api_capabilities(),
    }

@app.post("/api/run/improve")
async def api_run_improve(chat: Chat, request: Request):
    codx_junior_session = request.state.codx_junior_session
    await codx_junior_session.improve_existing_code(chat=chat)
    await codx_junior_session.save_chat(chat)
    return chat

@app.post("/api/run/improve/patch")
async def api_run_improve_patch(data: dict, request: Request):
    codx_junior_session = request.state.codx_junior_session
    return await codx_junior_session.generate_full_file_content(file_path=data["file_path"], partial_content=data["partial_content"])

@app.get("/api/run/changes/summary")
def api_changes_summary(request: Request):
    codx_junior_session = request.state.codx_junior_session
    refresh = request.query_params.get("refresh")
    return codx_junior_session.build_code_changes_summary(force=refresh == "true")

@app.get("/api/test/sio")
def test_sio(request: Request):
    codx_junior_session = request.state.codx_junior_session
    message = request.query_params.get("message") or "sio_test"
    return codx_junior_session.send_event(message=message)

@app.get("/api/settings")
def api_settings_check(request: Request):
    logger.info("/api/settings")
    session = getattr(request.state, "codx_junior_session", None)
    if session is None:
        # A project-less request used to raise AttributeError -> 500 (often
        # with the literal ``codx_path=undefined``). The setup wizard and the
        # first render legitimately ask before a project exists: answer with an
        # actionable 4xx instead of crashing.
        detail = getattr(request.state, "codx_path_error", None) or (
            "No project selected. Add or choose a project before reading its settings."
        )
        raise HTTPException(status_code=422, detail=detail)
    session.check_project()
    return session.settings

@app.put("/api/settings")
async def api_save_settings(request: Request):
    from pydantic import ValidationError

    raw_settings = await request.json()
    try:
        settings = CODXJuniorSettings.from_json(raw_settings).save_project()
    except ValidationError as ex:
        # A rejected payload is a client error. Report the offending field(s)
        # instead of the bare 500 a raw pydantic error used to produce, which
        # the UI could only show as "Request failed with status code 500".
        details = "; ".join(
            f"{'.'.join(str(part) for part in error.get('loc', ()))}: {error.get('msg')}"
            for error in ex.errors()
        )
        logger.warning("Rejected project settings payload: %s", details)
        raise HTTPException(
            status_code=422, detail=f"Invalid project settings: {details}"
        ) from ex
    except (KeyError, TypeError, AttributeError) as ex:
        # Malformed payload (a list where a string is expected, a missing
        # field, an unreadable project.json): still a client error.
        logger.warning("Rejected project settings payload: %s", ex)
        raise HTTPException(
            status_code=422, detail=f"Invalid project settings: {ex}"
        ) from ex
    # Linked projects are resolved once and cached by the atlas: a settings
    # save may add/remove a link, so drop that cache before the next tool call.
    try:
        from codx.junior.atlas.related import clear_cache as clear_related_cache

        clear_related_cache()
    except Exception as ex:  # never break a settings save because of the cache
        logger.warning("Cannot clear the atlas related-projects cache: %s", ex)
    # Discovery walks the filesystem: never run it inline on the event loop,
    # one blocked loop freezes every other client of the platform.
    try:
        await asyncio.to_thread(find_all_projects)
    except Exception as ex:  # the settings are already persisted
        logger.warning("Cannot refresh the project catalogue after a settings save: %s", ex)
    # The saved settings ARE the catalogue item of the project (name, icon,
    # repo…): announce it so every client refreshes its project list. This
    # endpoint runs without a project session, so the event is built from the
    # saved settings. Best effort: the settings are already persisted.
    try:
        emit_collection_event(
            COLLECTION_PROJECTS,
            ACTION_UPSERTED,
            {
                "project_id": settings.project_id,
                "project_name": settings.project_name,
            },
            settings=settings,
            source="api_save_settings",
        )
    except Exception as ex:  # the settings are already persisted
        logger.warning("Cannot announce the saved project settings: %s", ex)
    # Keep the Traefik project-rules snapshot in sync immediately; otherwise the
    # HTTP provider would only see the new rules after the next discovery scan.
    try:
        from codx.junior.traefik.project_cache import update_project_rules
        update_project_rules(settings)
    except Exception as ex:  # never break a settings save because of the cache
        logger.warning("Cannot update Traefik project-rules cache: %s", ex)
    # Read the settings back through the session so the client gets the exact
    # view it will render. The write already succeeded: a failure here (a
    # project-less request, a knowledge loader that cannot start) must never
    # answer 500 to a save that is on disk, or the UI shows "could not be
    # displayed" and the user believes the change was lost.
    try:
        return api_settings_check(request)
    except HTTPException:
        return settings
    except Exception as ex:
        logger.warning("Settings saved but the read-back failed: %s", ex)
        return settings

@app.get("/api/profiles")
def api_list_profile(request: Request):
    codx_junior_session = request.state.codx_junior_session
    return codx_junior_session.list_profiles()

@app.get("/api/profiles/tools")
def api_list_profile_tools(request: Request):
    """
    Return every tool a profile can grant.

    The static registry is merged with the project's discovered MCP tools
    (``mcp_<server>_<tool>``) so the profile editor can grant a CRM/helpdesk
    capability exactly like a built-in tool. Callables are stripped because the
    client only needs the schema, scope and tags.
    """
    from codx.junior.tools import TOOLS

    entries = [
        {key: value for key, value in tool.items() if key != "tool_call"}
        for tool in TOOLS
    ]
    try:
        session = getattr(request.state, "codx_junior_session", None)
        settings = getattr(session, "settings", None)
        if settings is not None:
            from codx.junior.mcp.registry import McpRegistry

            entries.extend(
                {
                    "tool_json": entry["tool_json"],
                    "settings": entry["settings"],
                    "tags": entry["tags"],
                }
                for entry in McpRegistry.tool_entries(settings)
            )
    except Exception as ex:  # a broken MCP server must not break the profile UI
        logger.warning("Cannot list project MCP tools: %s", ex)
    return entries

@app.post("/api/profiles")
async def api_create_profile(profile: Profile, request: Request):
    codx_junior_session = request.state.codx_junior_session
    # A guardian is a profile, but it is also a quality gate: editing one (or
    # adopting a profile as one) requires the same rights as profile learning.
    # Without this guard the team view would be a permission bypass around the
    # /api/quality/guardians endpoints.
    if profile.guardian is not None or (profile.category or "").lower() == "guardian":
        from codx.junior.security.user_management import UserSecurityManager

        user = getattr(codx_junior_session, "user", None)
        if not user or not UserSecurityManager().can_manage_profile_knowledge(
            user=user, settings=codx_junior_session.settings
        ):
            raise HTTPException(
                status_code=403,
                detail=(
                    "Only a project admin, a project knowledge admin or a "
                    "codx-junior admin can edit a quality guardian."
                ),
            )
    return await codx_junior_session.save_profile(profile=profile)
    
@app.get("/api/profiles/{profile_name}")
def api_read_profile(profile_name, request: Request):
    codx_junior_session = request.state.codx_junior_session
    return codx_junior_session.read_profile(profile_name)

@app.delete("/api/profiles/{profile_name}")
def api_delete_profile(profile_name, request: Request):
    codx_junior_session = request.state.codx_junior_session
    codx_junior_session.delete_profile(profile_name)
    return

@app.get("/api/project/watch")
def api_project_watch(request: Request):
    codx_junior_session = request.state.codx_junior_session
    codx_junior_session.watch_project(True)
    find_all_projects()
    return { "OK": 1 }

@app.get("/api/projects")
def api_find_all_projects(request: Request, user: CodxUser = Depends(get_authenticated_user)):
    visible = [p for p in list(find_all_user_projects(user)) if is_project_visible(p)]
    # PROJECT ISOLATION: a request that carries a project context (``codx_path``)
    # only gets that project, its descendants and the projects linked to it. The
    # whole instance is the catalogue ONLY for a project-less request
    # (bootstrap / project picker) or when the caller asks for ``?scope=all``.
    session = getattr(request.state, "codx_junior_session", None)
    active_settings = getattr(session, "settings", None)
    scope_param = str(request.query_params.get("scope") or "").strip().lower()
    scope_project_ids = []
    projects = visible
    if active_settings is not None:
        scope_project_ids = active_settings.get_isolation_project_ids()
        if scope_param != "all":
            from codx.junior.project.project_discover import scope_to_isolation_scope

            projects = scope_to_isolation_scope(active_settings, visible)
    workspaces = read_global_settings().workspaces

    user_role = user.role

    def user_has_workspace_access(workspace) -> bool:
        """
        Check if the user has access to the workspace.
        - Admins always have access.
        - If workspace.user_ids is empty, all users have access.
        - Otherwise, only users whose username is in user_ids have access.
        """
        if user_role == "admin":
            return True
        if not workspace.user_ids:
            return True
        return user and user.username in workspace.user_ids

    user_workspaces = [w for w in workspaces \
        if user_has_workspace_access(w) and \
        ("*" in w.project_ids or next((p for p in projects if p.project_id in w.project_ids), None))] 

    if user_role != "admin":
        for workspace in user_workspaces:
            workspace.apps = [app for app in workspace.apps if not app.roles or user_role in app.roles]

    return {
        "projects": projects,
        "workspaces": user_workspaces,
        "scope_project_id": getattr(active_settings, "project_id", None),
        "scope_project_ids": scope_project_ids,
    }

@app.get("/api/projects/metrics")
async def api_chat_metrics(request: Request):
    codx_junior_session = request.state.codx_junior_session
    return codx_junior_session.project_metrics()

@app.get("/api/projects/readme")
def api_project_readme(request: Request):
    codx_junior_session = request.state.codx_junior_session
    document = codx_junior_session.get_readme()
    return Response(content=document or "> Not found", media_type="text/html")

@app.get("/api/projects/ai/models")
def api_project_ai_models(request: Request):
    codx_junior_session = request.state.codx_junior_session
    return codx_junior_session.settings.get_project_ai_models()

@app.post("/api/projects/ai/models/reload")
def api_project_ai_models_reload(request: Request, model: AIModel):
    from fastapi import HTTPException
    raise HTTPException(
        status_code=410,
        detail=(
            "Local model management was removed. Configure an OpenAI-compatible "
            "provider instead; run a local server (for example Ollama) in a "
            "coworking desktop if you need one."
        ),
    )

@app.post("/api/projects")
def api_project_create(request: Request, user: CodxUser = Depends(get_authenticated_user)):
    project_path = request.query_params.get("project_path")
    try:
        return CODXJuniorSettings.from_project_file(f"${project_path}/.codx/project.json")
    except Exception:
        return create_project(project_path=project_path, user=user)

@app.delete("/api/projects")
async def api_project_delete(request: Request):
    """
    Remove a project from the platform.

    The control plane of the project (chats, boards, profiles, knowledge and
    its ``project.json``) is deleted, the project leaves the discovery cache so
    ``GET /api/projects`` stops listing it, and every client is notified. The
    code of the project is left untouched on disk.

    Returns:
        `{ok, project_id, project_name, codx_path}` of the removed project.

    Raises:
        HTTPException: 422 when the request does not resolve a project or the
            project has no safe control plane folder to delete.
    """
    session = getattr(request.state, "codx_junior_session", None)
    if session is None:
        detail = getattr(request.state, "codx_path_error", None) or (
            "No project selected. Choose the project to delete first."
        )
        raise HTTPException(status_code=422, detail=detail)
    try:
        # Removing a knowledge index is disk work: never do it on the loop.
        result = await asyncio.to_thread(session.delete_project)
    except ValueError as ex:
        logger.warning("Project delete refused: %s", ex)
        raise HTTPException(status_code=422, detail=str(ex)) from ex
    # The request-settings cache would keep serving the deleted project.
    codx_path = (result or {}).get("codx_path")
    if codx_path:
        with _SESSION_SETTINGS_LOCK:
            _SESSION_SETTINGS_CACHE.pop(codx_path, None)
    return result

@app.get("/api/project/unwatch")
def api_project_unwatch(request: Request):
    codx_junior_session = request.state.codx_junior_session
    codx_junior_session.watch_project(False)
    find_all_projects()
    return { "OK": 1 }

@app.get("/api/code-server/file/open")
def api_file_open(request: Request):
    file_name = request.query_params.get("file_name")
    codx_junior_session = request.state.codx_junior_session
    return codx_junior_session.coder_open_file(file_name=file_name)

@app.post("/api/files/diff")
async def api_get_file_diff(request: Request):
    codx_junior_session = request.state.codx_junior_session
    data = await request.json()
    return codx_junior_session.diff_file(
        path=data["path"],
        content=data["content"],
        from_branch=data.get("from_branch"),
        to_branch=data.get("to_branch")
    )

@app.post("/api/files/diff/comments")
async def api_get_file_diff_comments(request: Request):
    codx_junior_session = request.state.codx_junior_session
    data = await request.json()
    return codx_junior_session.diff_file_comments(path=data["path"], content=data["content"], comments=data["comments"])

@app.post("/api/files/write")
async def api_post_file(doc: Document, request: Request):
    codx_junior_session = request.state.codx_junior_session
    file_path = request.query_params.get("path")
    try:
        return await codx_junior_session.write_project_file(file_path=file_path, content=doc.page_content, process=False)
    except Exception as ex:
        logger.error("Error writing file: %s: %s", file_path, str(ex))

@app.get("/api/files/reset")
async def api_reset_file(request: Request):
    codx_junior_session = request.state.codx_junior_session
    file_path = request.query_params.get("path")
    return await codx_junior_session.reset_project_file(file_path=file_path)

@app.get("/api/files/find")
def api_find_files(request: Request):
    codx_junior_session = request.state.codx_junior_session
    search = request.query_params.get("search")
    return codx_junior_session.search_files(search=search)

@app.get("/api/apps")
def api_apps_list(request: Request):
    codx_junior_session = request.state.codx_junior_session
    return codx_junior_session.get_project_apps()

@app.get("/api/apps/run")
def api_apps_run(request: Request):
    codx_junior_session = request.state.codx_junior_session
    app_name = request.query_params.get("app")
    return codx_junior_session.run_app(app_name=app_name)
    
@app.post("/api/run/script")
def run_script(data: dict, request: Request):
    codx_junior_session = request.state.codx_junior_session
    std, _ = exec_command(data["script"], cwd=codx_junior_session.settings.abs_project_path)
    return std

@app.get("/api/system/logs")
def api_logs_list():
    stdout, _ = exec_command("sudo docker ps --format {{.Names}}")
    containers = [f"🐋:{log}" for log in [log.strip().replace(".log", "") for log in stdout.split("\n")] if log]
   
    stdout, _ = exec_command(f"ls {LOGS_FOLDER}")
    files = [f"🗃️:{log}" for log in [log.strip().replace(".log", "") for log in stdout.split("\n")] if log]
   
    return sorted(containers + files)

@app.get("/api/system/logs/{log_name}")
def api_logs_tail(log_name: str, request: Request):
    log_size = request.query_params.get("log_size")
    if not str(log_size).isnumeric():
        log_size = 100

    if "🐋" in log_name:
        stdout, err_logs = exec_command(f"sudo docker logs -n {log_size} {log_name.split(':')[1]}")
        if err_logs:
            logger.error("Error reading logs %s: %s", log_name, err_logs)
        return stdout.split("\n")
    else:   
        log_name = log_name.split(":")[-1]
        log_file = f"{LOGS_FOLDER}/{log_name}.log"
        cmd = f"tail -n {log_size} {log_file}"
        try:
            logs, err_logs = exec_command(cmd)
            if err_logs:
                logger.error("Error reading logs %s: %s", log_name, err_logs)

            def is_valid_log(line: str) -> bool:
                """Filter out log lines related to the logs endpoint itself."""
                return "/api/system/logs" not in line

            return [line for line in logs.split("\n") if is_valid_log(line)]
        except OSError as ex:
            logger.exception("Error reading logs: %s", ex)

@app.post("/api/screen")
def api_screen_set(screen: Screen):
    CODX_JUNIOR_DISPLAY = os.environ["CODX_JUNIOR_DISPLAY"]
    return exec_command(f"xrandr -s {screen.resolution}", env={"DISPLAY": CODX_JUNIOR_DISPLAY})

@app.get("/api/screen")
def api_screen_get():
    screen = Screen()
    try:
        CODX_JUNIOR_DISPLAY = os.environ["CODX_JUNIOR_DISPLAY"]
        res, _ = exec_command(f"xrandr --current", env={"DISPLAY": CODX_JUNIOR_DISPLAY})
        # Screen 0: minimum 32 x 32, current 1920 x 1080, maximum 32768 x 32768
        lines = res.split("\n")
        screen_line = [l for l in lines if l.startswith("Screen ")][0]
        screen.resolution = screen_line.split("current ")[1].split(",")[0].replace(" ", "")
    except (IndexError, KeyError) as ex:
        logger.error("Error extracting screen resolutions %s", ex)
    return screen

@app.post("/api/restart")
def api_restart():
    logger.info("****************** API RESTARTING... bye *******************")
    exec_command("sudo kill 7")

@app.post("/api/shutdown")
def api_shutdown():
    """API endpoint to shut down the server."""
    logger.info("Received request to shut down the server. Terminating...")
    os._exit(0)
    
logger.info("API Static folder: %s", CODX_JUNIOR_STATIC_FOLDER)
logger.info("API Uploads folder: %s", os.path.join(CODX_JUNIOR_STATIC_FOLDER, "uploads"))

app.mount("/api/static", StaticFiles(directory=CODX_JUNIOR_STATIC_FOLDER, html=True), name="static")

# Made with ❤️ by codx-junior