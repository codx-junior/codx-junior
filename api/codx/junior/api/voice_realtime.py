"""OpenAI Realtime WebSocket endpoint (``/v1/realtime``).

Two routes, one purpose: let any realtime client use this deployment as its
voice engine, without a shim.

    POST /api/v1/realtime/session   authenticated: returns a single-use ticket
    GET  /api/v1/realtime/config    what the endpoint speaks (discovery)
    WS   /api/v1/realtime?ticket=…  the protocol itself

Security: a WebSocket cannot carry an ``Authorization`` header from a browser,
and putting the long-lived JWT in the query string would leak it into logs and
history. The ticket is the pattern this codebase already uses for container
shells (``api/infra.py``): a short-lived, single-use value bound to the user, the
project and the voice session, consumed *before* the handshake is accepted, so an
invalid ticket never reaches the assistant code.

The protocol engine lives in :mod:`codx.junior.voice.realtime` and is transport
agnostic; this module only owns the socket, the locking of concurrent sends and
the translation of domain errors.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from typing import Any, Callable, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from codx.junior.api.voice import get_voice_service
from codx.junior.voice.model import VoiceSessionCreateRequest
from codx.junior.voice.realtime import (
    RealtimeEngine,
    build_engine,
    realtime_capabilities,
    realtime_enabled,
    realtime_tickets,
)
from codx.junior.voice.service import VoiceConversationService
from codx.junior.voice.store import VoiceSessionNotFound

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["voice-realtime"])

SendFn = Callable[[Dict[str, Any]], Any]
EngineFactory = Callable[..., RealtimeEngine]


class RealtimeSessionRequest(BaseModel):
    """Body of ``POST /api/v1/realtime/session``.

    Either continue an active call (``voice_session_id``) or open one in a chat
    (``chat_id``); the ticket is bound to whichever results.
    """

    voice_session_id: str = Field(
        default="", description="Existing voice session to attach the socket to"
    )
    chat_id: str = Field(
        default="", description="Chat to start a new voice session on"
    )
    language: str = Field(default="en-US", description="Preferred speech language")
    profile: str = Field(
        default="", description="Profile that answers; empty uses the chat profiles"
    )


# ---------------------------------------------------------------------------
# Dependencies (overridable in tests)
# ---------------------------------------------------------------------------


def get_project_scope(request: Request) -> Dict[str, str]:
    """Return ``{"codx_path", "username"}`` of the request's project session.

    A ticket names the project it belongs to, so the WebSocket does not need the
    project in its own URL and cannot be pointed at another one.

    An unauthenticated call is answered with ``401``: the request state carries
    the session, and letting the missing attribute escape would turn a plain
    "log in first" into a 500 for every external engine that probes the route
    before configuring its credentials.
    """
    session = getattr(request.state, "codx_junior_session", None)
    if session is None:
        raise HTTPException(
            status_code=401,
            detail="authentication required to open a realtime voice session",
        )
    codx_path = str(getattr(session, "codx_path", "") or "")
    if not codx_path:
        raise HTTPException(
            status_code=422,
            detail="the request has no project scope: send the x-codx-path header",
        )
    user = getattr(session, "user", None)
    return {
        "codx_path": codx_path,
        "username": str(getattr(user, "username", "") or ""),
    }


def open_project_session(codx_path: str):
    """Build the ``CODXJuniorSession`` a ticket points at.

    The settings loader is imported lazily: ``codx.junior.app`` imports the
    routers at start-up, so a module level import here would be circular.
    """
    from codx.junior.app import _load_cached_settings
    from codx.junior.engine import CODXJuniorSession

    settings = _load_cached_settings(codx_path)
    if settings is None:
        raise RuntimeError(f"the project '{codx_path}' has no readable project.json")
    return CODXJuniorSession(settings=settings, codx_path=codx_path)


def default_engine_factory(
    *, codx_path: str, send: SendFn, session_id: str
) -> RealtimeEngine:
    """Turn a consumed ticket into a protocol engine."""
    session = open_project_session(codx_path)
    return build_engine(session, send=send, session_id=session_id)


def get_engine_factory() -> EngineFactory:
    """Dependency: the callable that builds the engine for a ticket."""
    return default_engine_factory


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/realtime/config")
def realtime_config():
    """Describe the realtime endpoint (events, formats, defaults)."""
    return realtime_capabilities()


@router.post("/realtime/session")
def create_realtime_session(
    payload: RealtimeSessionRequest,
    scope: Dict[str, str] = Depends(get_project_scope),
    service: VoiceConversationService = Depends(get_voice_service),
):
    """Issue a single-use ticket for ``WS /api/v1/realtime``.

    The browser (or any engine) posts here with its normal credentials, then
    opens ``websocket_path`` immediately: the ticket is single use and expires in
    ``expires_in`` seconds.
    """
    if not realtime_enabled():
        raise HTTPException(
            status_code=503,
            detail="the realtime voice endpoint is disabled by CODX_JUNIOR_VOICE_REALTIME",
        )
    session_id = (payload.voice_session_id or "").strip()
    try:
        if session_id:
            # Validates the session (404 when unknown) without touching the chat.
            service.get_session_chat(session_id)
        else:
            if not payload.chat_id:
                raise HTTPException(
                    status_code=422,
                    detail="chat_id or voice_session_id is required",
                )
            _response, voice_session, _created = service.start_session(
                VoiceSessionCreateRequest(
                    chat_id=payload.chat_id,
                    language=payload.language or "en-US",
                    profile=payload.profile,
                    # A realtime client speaks the greeting itself; a notice
                    # message in the transcript would only confuse it.
                    announce=False,
                )
            )
            session_id = voice_session.session_id
        ticket = realtime_tickets.issue(
            username=scope.get("username") or "",
            codx_path=scope.get("codx_path") or "",
            session_id=session_id,
        )
    except HTTPException:
        raise
    except VoiceSessionNotFound as ex:
        raise HTTPException(status_code=404, detail=f"Voice session not found: {ex}")
    except ValueError as ex:
        raise HTTPException(status_code=422, detail=str(ex))
    except Exception as ex:  # noqa: BLE001
        logger.exception("Could not issue a realtime voice ticket")
        raise HTTPException(status_code=500, detail=f"realtime ticket failed: {ex}")

    ticket_query = f"?ticket={ticket.value}"
    logger.info(
        "Realtime voice ticket issued: user=%s project=%s session=%s",
        scope.get("username") or "-",
        scope.get("codx_path") or "-",
        session_id,
    )
    return {
        "ticket": ticket.value,
        "websocket_path": f"/api/v1/realtime{ticket_query}",
        "expires_in": realtime_tickets.ttl,
        "session_id": session_id,
        "protocol": "openai-realtime",
        "config": realtime_capabilities(),
    }


@router.websocket("/realtime")
async def realtime_websocket(
    websocket: WebSocket,
    ticket: str = Query("", description="Single-use ticket from POST /api/v1/realtime/session"),
    factory: EngineFactory = Depends(get_engine_factory),
) -> None:
    """Speak the OpenAI Realtime protocol over one WebSocket.

    The ticket is consumed before the handshake is accepted, so an invalid,
    expired or replayed ticket never reaches the assistant code. Every outbound
    frame goes through one lock: the turn task and the receiver both write to the
    same socket.
    """
    data = realtime_tickets.consume(ticket)
    if data is None:
        # Close before accept: no unauthenticated WebSocket is ever upgraded.
        await websocket.close(code=4401, reason="Invalid or expired realtime ticket")
        return

    await websocket.accept()
    lock = asyncio.Lock()

    async def send(event: Dict[str, Any]) -> None:
        async with lock:
            await websocket.send_json(event)

    engine: Optional[RealtimeEngine] = None
    try:
        engine = factory(
            codx_path=data.codx_path, send=send, session_id=data.session_id
        )
    except Exception as ex:  # noqa: BLE001
        logger.warning("Realtime engine could not start: %s", ex)
        with contextlib.suppress(Exception):
            await send(
                {
                    "type": "error",
                    "error": {
                        "type": "server_error",
                        "code": "session_unavailable",
                        "message": str(ex) or "the project session is unavailable",
                    },
                }
            )
        with contextlib.suppress(Exception):
            await websocket.close(code=1011)
        return

    try:
        await engine.start()
        while True:
            raw = await websocket.receive_text()
            try:
                event = json.loads(raw)
            except json.JSONDecodeError:
                await engine.error(
                    "every frame must be a JSON object", code="invalid_json"
                )
                continue
            if not isinstance(event, dict):
                await engine.error(
                    "every frame must be a JSON object", code="invalid_json"
                )
                continue
            await engine.handle(event)
            if engine.closed:
                break
    except WebSocketDisconnect:
        logger.debug("Realtime client disconnected (session=%s)", data.session_id)
    except Exception as ex:  # noqa: BLE001
        logger.warning("Realtime socket failed: %s", ex)
        with contextlib.suppress(Exception):
            await engine.error(str(ex), code="socket_error", type_="server_error")
    finally:
        with contextlib.suppress(Exception):
            await engine.close()
        with contextlib.suppress(Exception):
            await websocket.close()
