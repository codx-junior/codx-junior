import os
import logging
import socketio
import functools
import asyncio

from concurrent.futures import ThreadPoolExecutor

from codx.junior.sio.session_channel import SessionChannel
from codx.junior.sio.git_operations import (
    GIT_OPERATION_REQUEST_EVENT,
    GIT_OPERATION_RESPONSE_EVENT,
    build_response as build_git_operation_response,
    run_git_operation,
)
from codx.junior.engine import CODXJuniorSession
from codx.junior.engine.git_conflicts import GitConflictEngine

from codx.junior.context import (
    AICodeGenerator
)

from codx.junior.sio.model import (
    SioMessage,
    SioChatMessage,
    SioFileReadMessage,
    SioFileDiffMessage
)

from codx.junior.security.user_management import get_authenticated_user_from_token

CODX_JUNIOR_API_BACKGROUND = os.environ.get("CODX_JUNIOR_API_BACKGROUND")

USERS = {}

logger = logging.getLogger(__name__)

# Meet events a client may relay to the other participants. Only the knock /
# approval handshake is peer-to-peer; every other lifecycle change goes through
# the meets REST API (which is the authoritative source for all clients).
MEET_RELAY_TYPES = frozenset({"join-request", "join-approved", "join-rejected"})

#Socket io (sio) create a Socket.IO server
sio = socketio.AsyncServer(cors_allowed_origins='*', async_mode='asgi')

# Every Socket.IO handler runs in this pool (a chat turn holds its worker for the
# WHOLE turn, minutes at a time). The old 10-thread pool queued the 11th message
# behind ten running conversations, which the user experiences as "sending a
# message does nothing". Keep it overridable for small containers.
SIO_POOL_SIZE = max(1, int(os.environ.get("CODX_JUNIOR_SIO_POOL_SIZE", "32") or 32))
SIO_POOL = ThreadPoolExecutor(max_workers=SIO_POOL_SIZE, thread_name_prefix="sio")

# Response events emitted when a long-running file operation (read / diff) finishes.
# Results are delivered as an event (correlated by request_id) because long
# operations run in the SIO_POOL and must not block the request path.
SIO_FILE_READ_RESPONSE_EVENT = "codx-junior-file-read-response"
SIO_FILE_DIFF_RESPONSE_EVENT = "codx-junior-file-diff-response"

# Message returned by the deprecated task-creation SIO events.
SUBTASKS_DEPRECATED_MESSAGE = (
    "Sub-task generation is deprecated and has been removed. Tasks are created "
    "explicitly, with all their information, through the 'create_task' or "
    "'project_manager' (action='create_task') tools or through "
    "POST /api/chats/tasks."
)

def sio_api_endpoint(func):
    """
    Decorator to process sio API requests OFF the uvicorn event loop.

    Everything a handler needs for a project is expensive and synchronous:
    resolving the token, reading ``project.json`` and building the
    ``CODXJuniorSession`` (EventManager + every engine). Doing that in the
    wrapper blocked the event loop on EVERY socket message — the composer felt
    laggy because the chat event queued behind that work, and every other HTTP
    request of the process with it.

    The handler (and the session it needs) now run in ``SIO_POOL``:
    * an async handler runs its own loop in the worker thread (it performs
      blocking file/DB work, so it must never run on the ASGI loop),
    * a sync handler is awaited through ``run_in_executor`` instead of
      ``submit(...).result``, which blocked the loop for the whole turn.
    """
    @functools.wraps(func)
    async def wrapper(sid: str, data: dict):
        logger.info(f"SIO REquest {sid} {data}")

        def build_session():
            """Resolve the user and build the project session (worker thread)."""
            base_data = SioMessage(**data)
            channel = SessionChannel(sio=sio, sid=sid)
            user = get_authenticated_user_from_token(USERS[sid]["user"]["token"])
            return (
                CODXJuniorSession(
                    channel=channel,
                    user=user,
                    codx_path=base_data.codx_path,
                )
                if base_data.codx_path
                else None  # Global requests
            )

        try:
            if asyncio.iscoroutinefunction(func):
                def worker():
                    try:
                        return asyncio.run(func(sid, data, build_session()))
                    except Exception:
                        logger.exception("Error processing async sio message")
                    return None

                return SIO_POOL.submit(worker)

            def sync_worker():
                return func(sid, data, build_session())

            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(SIO_POOL, sync_worker)
        except Exception:
            logger.exception("Error processing sio message")
        return None
    return wrapper

async def sio_send_event(event, data):
    return await sio.emit(event, data)

def _sio_file_response(request_id: str = None, path: str = None,
                       result: dict = None, error: str = None) -> dict:
    """
    Build the payload of the file read / diff response events.

    File requests must *always* end with a response event: the handler runs in
    ``SIO_POOL``, so the Socket.IO acknowledgement is not used and clients wait
    for the response event (correlated by ``request_id``). A payload that cannot
    be processed must therefore answer with ``error`` instead of returning
    silently.

    Args:
        request_id: Id of the request being answered (echoed back).
        path: File path of the request.
        result: Operation result (read/diff) when it succeeded.
        error: Error message when it failed.

    Returns:
        Dict with ``request_id`` and ``path``, plus either ``result`` or ``error``.
    """
    response = {
        "request_id": request_id,
        "path": path,
    }
    if error:
        response["error"] = error
    else:
        response["result"] = result
    return response

@sio.on("error")
async def error():
    logger.error(f"Socket error")

@sio.on("connect")
async def connect(sid, env):
    logger.info("New Client Connected to This id :"+" "+str(sid))

@sio.on("disconnect")
async def disconnect(sid):
    logger.info("Client Disconnected: "+" "+str(sid))
    # Only a socket that logged in changes the online list. Sockets that never
    # sent `codx-junior-login` (the background worker sockets, health probes,
    # connections dropped mid-handshake) reconnect constantly and every
    # announcement is broadcast to every client: announcing them flooded the
    # browsers with identical `codx-junior-online-users` events.
    if USERS.pop(sid, None):
        send_online_users(sid)

# Signature of the last broadcast list; an unchanged list is never re-sent.
_online_users_signature = None

def get_online_users():
    """Online users, one entry per logged user (several tabs = one entry)."""
    users = {}
    for io_sid, session in list(USERS.items()):
        user = session.get("user") or {}
        username = user.get("username")
        if not username or username in users:
            continue
        users[username] = {
          "username": username,
          "avatar": user.get("avatar"),
          "sid": io_sid
        }
    return list(users.values())

def send_online_users(sid=None, force=False):
    """
    Broadcast the online user list to every client.

    A reconnect (socket dropped and logged in again, the background worker
    reconnecting) does not change the human list, so the event is only emitted
    when the list really changes. Previously every connect/disconnect produced
    a broadcast and the (broken) filter always sent an empty list.
    """
    global _online_users_signature
    online_users = get_online_users()
    signature = tuple((user["username"], user["avatar"] or "") for user in online_users)
    if not force and signature == _online_users_signature:
        return
    _online_users_signature = signature
    channel = SessionChannel(sio=sio, sid=sid)
    channel.send_event('codx-junior-online-users', { "users": online_users })

@sio.on("codx-junior-ping")
async def io_ping(sid, data: dict = None):
    return True


@sio.on("codx-junior-ui-action-result")
def io_ui_action_result(sid, data: dict = None):
    """Frontend automation feedback: what the browser did with a ``ui_action``.

    The ``ui_action`` tool only publishes an intent (``codx-junior-ui-action``);
    the client that shows the conversation applies it and answers here with the
    outcome and the ``data-ui`` anchors of the screen the action landed on.
    ``tools/ui_feedback.py`` keeps the report in memory (bounded, never on disk)
    and the ``ui_state`` tool reads it back, so the assistant can verify or
    retry an action instead of guessing.

    Imported lazily: ``codx.junior.tools`` pulls the engine in and this module is
    imported by it.
    """
    from codx.junior.tools.ui_feedback import record_ui_action_result

    try:
        report = record_ui_action_result(data or {})
    except Exception as ex:  # noqa: BLE001 - feedback must never break the socket
        logger.warning("ui-action-result: could not record the report: %s", ex)
        return {"ok": False, "error": str(ex)}
    return {"ok": True, "action": report.get("action"), "target": report.get("target")}


@sio.on("background-event")
async def on_background_event(sid, data: dict):
    # logger.info(f"***************** On event bacground: {data}")
    event = data["event"]
    if event == "hello":
        return f"Hi! Is back: {CODX_JUNIOR_API_BACKGROUND}"
    await sio_send_event(data["event"], data["data"])

@sio.on("codx-junior-login")
def io_login(sid, data: dict):
    USERS[sid] = data
    # A client that just joined must receive the list even when it did not
    # change it (a second tab of an already online user).
    send_online_users(sid, force=True)

@sio.on("codx-junior-meet")
async def io_meet_event(sid, data: dict = None):
    """
    Relay a meet lifecycle event sent by a participant.

    The meet REST API emits the authoritative lifecycle events (initiated,
    joined, left, ended, browser-session); this relay carries the *peer to peer*
    handshake the API does not model as a resource: the "knock" (join-request)
    and its answer (join-approved / join-rejected). Without it a participant
    joining by code waited forever for an approval that never left its browser.

    Only those handshake types are relayed: lifecycle/state changes must go
    through the REST API so a client cannot fake a ``joined``/``browser-session``
    event for everyone.

    The sender's socket id is stamped as `fromSid` so the receiver can tell two
    devices of the same account apart.
    """
    payload = dict(data or {})
    if payload.get("type") not in MEET_RELAY_TYPES:
        logger.warning("Ignoring unknown meet event '%s'", payload.get("type"))
        return
    payload.setdefault("fromSid", sid)
    logger.info(
        "Meet event '%s' from %s (meet %s)",
        payload.get("type"),
        payload.get("from"),
        payload.get("meetId"),
    )
    await sio_send_event("codx-junior-meet", payload)

@sio.on("codx-junior-chat")
@sio_api_endpoint
async def io_chat(sid, data: dict, codxjunior_session: CODXJuniorSession):
    data = SioChatMessage(**data)
    logger.info(f"codx-junior-chat {data.chat.name} {codxjunior_session.settings.project_name}")
    existing = codxjunior_session.get_chat_manager().find_by_id(data.chat.id)
    if getattr(existing, "harness", None) or getattr(existing, "external_source", None):
        session_id = (
            getattr(existing, "harness_task_id", None)
            or getattr(existing, "external_id", None)
        )
        codxjunior_session.event_manager.chat_event(
            chat=existing,
            message=(
                "This task is executed by an external harness. Continue it "
                "through the task harness prompt endpoint for session "
                f"{session_id}."
            ),
        )
        return
    # A message sent to a meeting chat is NOT a normal chat turn: it belongs to
    # the meeting transcript and the profiles of the meeting answer it (one
    # speaker at a time, with human barge-in). Routing it here keeps the normal
    # chat composer working inside the meeting panel without starting a second
    # assistant that would talk over the meeting.
    if str(getattr(existing, "mode", "") or "").lower() == "meet":
        try:
            from codx.junior.meets.service import MeetingService

            chat = codxjunior_session.get_chat_manager().find_by_id(data.chat.id)
            message = chat.messages[-1] if chat and chat.messages else None
            if message is not None and getattr(message, "role", "") == "user":
                await MeetingService(codxjunior_session).handle_chat_message(
                    chat, message
                )
                return
        except Exception as ex:  # noqa: BLE001 - fall back to the normal turn
            logger.warning("Meeting chat message could not be routed: %s", ex)
    # A channel is a GROUP conversation: a long request would block every member
    # of the channel behind this turn. When the request is long it is delegated
    # to a background task and the channel only receives an indicator message
    # (job id + status, updated in place). Short requests keep being answered
    # in line. See ``codx.junior.channels.jobs``.
    if str(getattr(existing, "mode", "") or "").lower() == "channel":
        try:
            from codx.junior.channels.jobs import ChannelJobManager

            prompt = ""
            if existing is not None and existing.messages:
                last = existing.messages[-1]
                if str(getattr(last, "role", "") or "") == "user":
                    prompt = str(getattr(last, "content", "") or "")
            if prompt.strip():
                job_manager = ChannelJobManager(
                    codxjunior_session.get_chat_manager(),
                    settings=codxjunior_session.settings,
                )
                mode, job = job_manager.submit(
                    existing,
                    prompt,
                    user=getattr(codxjunior_session.user, "username", None),
                )
                if mode == "background" and job is not None:
                    logger.info(
                        "channel '%s': request delegated to background job %s",
                        data.chat.id, job.id,
                    )
                    return
        except Exception as ex:  # noqa: BLE001 - never break the channel turn
            logger.warning("channel background delegation skipped: %s", ex)
    codxjunior_session.event_manager.chat_event(chat=data.chat, message="Chatting with project...")
    await codxjunior_session.chat_with_project(chat_id=data.chat.id, owner_project_id=data.chat.owner_project_id)

@sio.on("codx-junior-chat-search")
@sio_api_endpoint
async def io_chat_search(sid, msg_data: dict, codxjunior_session: CODXJuniorSession):
    data = SioChatMessage(**msg_data)
    logger.info(f"codx-junior-chat-search {data.chat.name} {codxjunior_session.settings.project_name}")
    codxjunior_session.event_manager.chat_event(chat=data.chat, message="Chat search...")
    chat_id = data.chat.id
    query = msg_data["query"]
    await codxjunior_session.chat_search(chat_id=chat_id, query=query)

@sio.on("codx-junior-subtasks")
@sio_api_endpoint
async def io_chat_subtasks(sid, data: dict, codxjunior_session: CODXJuniorSession):
    """
    DEPRECATED event — used to split a chat into sub-tasks with the AI.

    It no longer creates anything: it answers with a deprecation payload so
    older clients surface a clear message instead of failing silently.
    """
    logger.warning(
        "SIO 'codx-junior-subtasks' is deprecated: %s", SUBTASKS_DEPRECATED_MESSAGE
    )
    return {"error": SUBTASKS_DEPRECATED_MESSAGE, "deprecated": True}

@sio.on("codx-junior-improve")
@sio_api_endpoint
async def io_run_improve(sid, data: dict, codxjunior_session: CODXJuniorSession):
    data = SioChatMessage(**data)
    await codxjunior_session.improve_existing_code(chat=data.chat)

@sio.on("codx-junior-generate-tasks")
@sio_api_endpoint
async def io_create_chat_tasks(sid, data: dict, codxjunior_session: CODXJuniorSession):
    """
    DEPRECATED event — used to generate tasks from a chat with the AI.

    It no longer creates anything: it answers with a deprecation payload so
    older clients surface a clear message instead of failing silently.
    """
    logger.warning(
        "SIO 'codx-junior-generate-tasks' is deprecated: %s", SUBTASKS_DEPRECATED_MESSAGE
    )
    return {"error": SUBTASKS_DEPRECATED_MESSAGE, "deprecated": True}

@sio.on("codx-junior-improve-patch")
@sio_api_endpoint
async def sio_run_improve_patch(sid, data: dict, codxjunior_session: CODXJuniorSession):
    code_generator = AICodeGenerator(**data["code_generator"])
    data = SioChatMessage(**data)
    info, error = await codxjunior_session.improve_existing_code_patch(
                            chat=data.chat,
                            code_generator=code_generator)
    return {
        "info": info, 
        "error": error
    }

@sio.on("codx-junior-generate-code")
@sio_api_endpoint
async def sio_run_generate_code(sid, data: dict, codxjunior_session: CODXJuniorSession):
    code_block_info = data["code_block_info"]
    data = SioChatMessage(**data)
    await codxjunior_session.generate_code(
                            chat=data.chat,
                            code_block_info=code_block_info)

@sio.on("codx-junior-file-read")
@sio_api_endpoint
async def sio_file_read(sid: str, data: dict, codxjunior_session: CODXJuniorSession):
    """
    Read a project file through Socket.IO instead of the blocking
    ``GET /files/read`` HTTP endpoint.

    Large files or files on slow disks can block an HTTP worker; this event runs
    the read in the shared ``SIO_POOL`` and reports the result asynchronously,
    keeping the HTTP API responsive.

    Request payload (``data``):
        - codx_path (str): Project path used to build the session (required).
        - request_id (str): Optional id echoed back to correlate the response.
        - path (str): File path to read (relative to the project or absolute).

    Response (emitted on ``codx-junior-file-read-response``):
        - Success: { request_id, path, result: { content, is_binary, ... } }
        - Failure: { request_id, path, error: "<message>" }

        A response is **always** emitted, even when the payload cannot be parsed,
        because clients wait for it (the acknowledgement is not used). The same
        payload is returned for acknowledgement-based clients.
    """
    data = data if isinstance(data, dict) else {}
    channel = SessionChannel(sio=sio, sid=sid)
    request_id = data.get("request_id")
    path = data.get("path")

    try:
        message = SioFileReadMessage(**data)
        if not message.path:
            response = _sio_file_response(request_id, path,
                                          error="Missing 'path' parameter")
        elif not codxjunior_session:
            response = _sio_file_response(request_id, path,
                                          error="codx_path is required to read project files")
        else:
            result = codxjunior_session.get_file_engine().read_file(path=message.path)
            response = _sio_file_response(message.request_id, message.path, result=result)
    except Exception as ex:
        logger.exception("Error reading file over SIO: %s", path)
        response = _sio_file_response(request_id, path, error=str(ex))

    channel.send_event(SIO_FILE_READ_RESPONSE_EVENT, response)
    return response

@sio.on("codx-junior-file-diff")
@sio_api_endpoint
async def sio_file_diff(sid: str, data: dict, codxjunior_session: CODXJuniorSession):
    """
    Compute a file diff through Socket.IO instead of the blocking
    ``POST /files/diff`` HTTP endpoint.

    The provided content is streamed to ``git diff``; for large files this can
    block an HTTP worker, so this event runs it in the shared ``SIO_POOL`` and
    reports the result asynchronously.

    Request payload (``data``):
        - codx_path (str): Project path used to build the session (required).
        - request_id (str): Optional id echoed back to correlate the response.
        - path (str): File path to diff (relative to the project or absolute).
        - content (str): New content to diff the file against (``null`` = empty).
        - from_branch (str | null): Optional, reserved for branch comparisons.
        - to_branch (str | null): Optional, reserved for branch comparisons.

        The branch fields are nullable: clients sending ``from_branch: null`` /
        ``to_branch: null`` must be accepted.

    Response (emitted on ``codx-junior-file-diff-response``):
        - Success: { request_id, path, result: { diff, stats, ... } }
        - Failure: { request_id, path, error: "<message>" }

        A response is **always** emitted, even when the payload cannot be parsed,
        because clients wait for it (the acknowledgement is not used).
    """
    data = data if isinstance(data, dict) else {}
    channel = SessionChannel(sio=sio, sid=sid)
    request_id = data.get("request_id")
    path = data.get("path")

    try:
        message = SioFileDiffMessage(**data)
        if not message.path:
            response = _sio_file_response(request_id, path,
                                          error="Missing 'path' parameter")
        elif not codxjunior_session:
            response = _sio_file_response(request_id, path,
                                          error="codx_path is required to diff project files")
        elif message.content is None and "content" not in data:
            response = _sio_file_response(message.request_id, message.path,
                                          error="Missing 'content' parameter")
        else:
            result = codxjunior_session.get_file_engine().diff_file(
                path=message.path,
                content=message.content or "",
                from_branch=message.from_branch,
                to_branch=message.to_branch,
            )
            response = _sio_file_response(message.request_id, message.path, result=result)
    except Exception as ex:
        logger.exception("Error diffing file over SIO: %s", path)
        response = _sio_file_response(request_id, path, error=str(ex))

    channel.send_event(SIO_FILE_DIFF_RESPONSE_EVENT, response)
    return response


@sio.on(GIT_OPERATION_REQUEST_EVENT)
@sio_api_endpoint
async def sio_git_operation(sid: str, data: dict, codxjunior_session: CODXJuniorSession):
    """
    Run a long git operation over Socket.IO instead of its REST endpoint.

    A remote sync (fetch / pull / push), a commit, a merge, a rebase, a branch
    change or the AI commit-message generation easily outlives the HTTP hops in
    front of the API (browser, Traefik, the polling transport). Answering the
    REST call only after the work was done made the Git view report a timeout
    for operations that had actually succeeded.

    The handler runs the operation in ``SIO_POOL`` (off the ASGI event loop) and
    reports the result as an **event**, so nothing waits on an HTTP connection.
    The REST endpoints stay untouched and are still the fallback.

    Request payload (``data``):
        - codx_path (str): Project path used to build the session (required).
        - request_id (str): Optional id echoed back to correlate the response.
        - operation (str): One of ``git_operations.supported_operations()``.
        - params (dict): Operation parameters, same names as the REST payload.

    Response (emitted on ``codx-junior-git-operation-response``):
        - Success: ``{ request_id, operation, ok: true, result: {...} }``
        - Failure: ``{ request_id, operation, ok: false, error: "...",
          detail: "..." }``; a remote operation rejected for its credentials
          carries the machine readable ``requires_credentials`` detail, so the
          client opens the credential dialog exactly as with the REST 400.

        A response is **always** emitted: the client waits for the event, so a
        payload that cannot be processed answers with ``ok=false`` instead of
        staying silent.
    """
    data = data if isinstance(data, dict) else {}
    channel = SessionChannel(sio=sio, sid=sid)
    request_id = data.get("request_id")
    operation = data.get("operation")
    params = data.get("params") if isinstance(data.get("params"), dict) else {}

    try:
        engine = (
            GitConflictEngine(session=codxjunior_session)
            if codxjunior_session
            else None
        )
        response = await run_git_operation(
            engine, operation, request_id=request_id, params=params
        )
    except Exception as ex:
        logger.exception("Error running git operation over SIO: %s", operation)
        response = build_git_operation_response(request_id, operation, error=str(ex))

    channel.send_event(GIT_OPERATION_RESPONSE_EVENT, response)
    return {"accepted": True, "request_id": request_id, "ok": response.get("ok")}