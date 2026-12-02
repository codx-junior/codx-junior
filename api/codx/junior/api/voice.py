"""HTTP API of the voice conversation mode.

Routes (all prefixed with ``/api/voice``)::

    GET    /capabilities            server speech backends available
    GET    /sessions                recent calls (filter by status/chat)
    POST   /sessions                start / continue / resume a call
    GET    /sessions/{id}           session + current chat
    POST   /sessions/{id}/switch    move the call to another chat
    POST   /sessions/{id}/end       end the call
    POST   /sessions/{id}/turns     record the messages of a completed turn
    POST   /sessions/{id}/reply     fluent conversation: one short, interruptible answer
    POST   /sessions/{id}/interrupt mark a partial answer the user talked over
    GET    /notifications           feedback the assistant still owes the user
    GET    /notifications/pending   the same queue, one row per task (UI chips)
    POST   /sessions/{id}/notifications tell it inside an open call
    POST   /transcribe              audio clip -> text (faster-whisper, optional)
    POST   /speech                  text -> audio (TTS provider, optional)

The conversation itself is not an API concern: the client posts the spoken
message with the normal ``POST /api/chats/message`` endpoint and the fluent
answer is stored/streamed as a normal chat message (``message-event``).
``/reply`` only generates the fast, profile-aware voice turn; it never creates a
separate transcript. The optional speech backends are separate routes.

The router is auto-discovered by ``codx.junior.api.discover_routers``.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from codx.junior.api import get_current_session
from codx.junior.voice.conversation import (
    ConversationService,
    conversation_capabilities,
)
from codx.junior.voice.model import (
    SpeechRequest,
    VoiceConversationRequest,
    VoiceInterruptRequest,
    VoiceLanguageRequest,
    VoiceLatencyReport,
    VoiceSessionCreateRequest,
    VoiceSessionEndRequest,
    VoiceSessionSwitchRequest,
    VoiceTurnRecord,
)
from codx.junior.voice.service import VoiceConversationService
from codx.junior.voice.speech import (
    MAX_AUDIO_BYTES,
    SpeechSynthesizer,
    SpeechToText,
    SpeechUnavailable,
    capabilities,
)
from codx.junior.voice.latency import VoiceLatencyStore, latency_capabilities
from codx.junior.voice.realtime import realtime_capabilities
from codx.junior.voice.store import VoiceSessionNotFound
from codx.junior.voice.vad import (
    VoiceActivityDetector,
    decode_audio,
    server_vad_enabled,
    vad_capabilities,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/voice", tags=["voice"])


# ---------------------------------------------------------------------------
# Dependencies (overridable in tests)
# ---------------------------------------------------------------------------


def get_speech_to_text() -> SpeechToText:
    """Return the server transcription backend."""
    return SpeechToText()


def get_synthesizer() -> SpeechSynthesizer:
    """Return the server synthesis backend."""
    return SpeechSynthesizer()


def get_voice_service(request: Request) -> VoiceConversationService:
    """Build the voice service for the request's project session."""
    return VoiceConversationService(get_current_session(request))


def get_conversation_service(request: Request) -> ConversationService:
    """Build the fluent conversation service for the request's session."""
    return ConversationService(get_current_session(request))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _service_error(ex: Exception) -> HTTPException:
    """Translate a domain error into the right HTTP response."""
    if isinstance(ex, VoiceSessionNotFound):
        return HTTPException(status_code=404, detail=f"Voice session not found: {ex}")
    if isinstance(ex, SpeechUnavailable):
        return HTTPException(
            status_code=503,
            detail={
                "error": str(ex),
                "capability": ex.capability,
                "reason": ex.reason,
            },
        )
    message = str(ex) or ex.__class__.__name__
    if "already running" in message.lower():
        return HTTPException(status_code=409, detail=message)
    status_code = 404 if "not found" in message.lower() else 400
    return HTTPException(status_code=status_code, detail=message)


# ---------------------------------------------------------------------------
# Capabilities
# ---------------------------------------------------------------------------


@router.get("/capabilities")
def voice_capabilities(
    stt: SpeechToText = Depends(get_speech_to_text),
    synthesizer: SpeechSynthesizer = Depends(get_synthesizer),
):
    """Report whether the server can transcribe/synthesize speech.

    The client uses this to decide between its browser engines and the server
    backends; browser support is detected in the browser and is not reported
    here. ``conversation`` describes the fluent voice turn (streaming and
    interruption are always available; the language list is informational).
    """
    result = capabilities(speech_to_text=stt, synthesizer=synthesizer)
    result["conversation"] = conversation_capabilities()
    result["vad"] = vad_capabilities()
    result["latency"] = latency_capabilities()
    # The OpenAI Realtime adapter: an external engine can attach to this
    # deployment instead of reimplementing the assistant.
    result["realtime"] = realtime_capabilities()
    return result


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


@router.get("/sessions")
def list_voice_sessions(
    status: Optional[str] = None,
    chat_id: Optional[str] = None,
    limit: int = 20,
    service: VoiceConversationService = Depends(get_voice_service),
):
    """List recent voice sessions, most recently updated first."""
    sessions = service.list_sessions(status=status, chat_id=chat_id, limit=limit)
    return {"sessions": sessions, "count": len(sessions)}


@router.get("/notifications")
def list_voice_notifications(
    include_delivered: bool = False,
    limit: int = 50,
    service: VoiceConversationService = Depends(get_voice_service),
):
    """Feedback the assistant still owes the user.

    A task created during a call runs in the background, so its result must be
    delivered later. ``include_delivered=true`` also returns the ones the user
    already received (``read_by`` filled), which is what closes the loop.
    """
    notifications = service.list_notifications(
        include_delivered=include_delivered, limit=limit
    )
    return {"notifications": notifications, "count": len(notifications)}


@router.get("/notifications/pending")
def pending_voice_feedback(
    limit: int = 50,
    service: VoiceConversationService = Depends(get_voice_service),
):
    """Pending feedback grouped by the task chat it talks about.

    The tasks screen marks the cards whose result the assistant still owes the
    user: the same queue ``/notifications`` announces, reduced to the identity
    of each task so a chip can be rendered without the spoken copy.
    """
    return service.pending_feedback(limit=limit)


@router.post("/sessions/{session_id}/notifications")
def announce_voice_notifications(
    session_id: str,
    service: VoiceConversationService = Depends(get_voice_service),
):
    """Tell the pending feedback inside an open call.

    The announcement is persisted as an assistant message (so it stays in the
    transcript and its ``read_by`` marks it as received) and returned as
    ``notice`` for the client to speak.
    """
    try:
        return service.announce_session_notifications(session_id)
    except HTTPException:
        raise
    except Exception as ex:  # noqa: BLE001 - translated for the caller
        logger.warning("Could not announce voice notifications: %s", ex)
        raise _service_error(ex)


@router.post("/sessions")
def create_voice_session(
    payload: VoiceSessionCreateRequest,
    service: VoiceConversationService = Depends(get_voice_service),
):
    """Start a call, continue the active call of a chat or resume a session."""
    try:
        response, _session, _created = service.start_session(payload)
        return response
    except HTTPException:
        raise
    except Exception as ex:  # noqa: BLE001 - translated for the caller
        logger.warning("Could not start voice session: %s", ex)
        raise _service_error(ex)


@router.get("/sessions/{session_id}")
def get_voice_session(
    session_id: str,
    service: VoiceConversationService = Depends(get_voice_service),
):
    """Return one session plus its current chat."""
    try:
        return service.get_session(session_id)
    except Exception as ex:  # noqa: BLE001
        raise _service_error(ex)


@router.post("/sessions/{session_id}/switch")
def switch_voice_session(
    session_id: str,
    payload: VoiceSessionSwitchRequest,
    service: VoiceConversationService = Depends(get_voice_service),
):
    """Move an active call to ``payload.chat_id`` and tell both chats."""
    try:
        return service.switch_session(session_id, payload)
    except Exception as ex:  # noqa: BLE001
        logger.warning("Could not switch voice session '%s': %s", session_id, ex)
        raise _service_error(ex)


@router.post("/sessions/{session_id}/language")
def set_voice_language(
    session_id: str,
    payload: VoiceLanguageRequest,
    service: VoiceConversationService = Depends(get_voice_service),
):
    """Change the speech language of a call (used by the in-call switch)."""
    try:
        return service.set_language(session_id, payload)
    except Exception as ex:  # noqa: BLE001
        raise _service_error(ex)


@router.post("/sessions/{session_id}/end")
def end_voice_session(
    session_id: str,
    payload: Optional[VoiceSessionEndRequest] = None,
    service: VoiceConversationService = Depends(get_voice_service),
):
    """End a call (idempotent)."""
    try:
        return service.end_session(session_id, payload or VoiceSessionEndRequest())
    except Exception as ex:  # noqa: BLE001
        raise _service_error(ex)


@router.post("/sessions/{session_id}/turns")
def record_voice_turn(
    session_id: str,
    payload: VoiceTurnRecord,
    service: VoiceConversationService = Depends(get_voice_service),
):
    """Register the chat messages that belong to one completed speech turn."""
    try:
        return service.record_turn(session_id, payload)
    except Exception as ex:  # noqa: BLE001
        raise _service_error(ex)


# ---------------------------------------------------------------------------
# Fluent conversation turn
# ---------------------------------------------------------------------------


@router.post("/sessions/{session_id}/reply")
async def voice_conversation_reply(
    session_id: str,
    payload: VoiceConversationRequest,
    service: ConversationService = Depends(get_conversation_service),
):
    """Generate one short, spoken and interruptible answer.

    The answer is persisted and streamed through ``message-event`` while it is
    generated; the HTTP response carries the final message (or the interrupted
    prefix). The client starts listening to the stream immediately and calls
    ``/interrupt`` when the user talks over the assistant.
    """
    try:
        return await service.reply(session_id, payload)
    except HTTPException:
        raise
    except Exception as ex:  # noqa: BLE001
        logger.warning("Could not run the voice conversation turn: %s", ex)
        raise _service_error(ex)


@router.post("/sessions/{session_id}/interrupt")
def interrupt_voice_conversation(
    session_id: str,
    payload: Optional[VoiceInterruptRequest] = None,
    service: ConversationService = Depends(get_conversation_service),
):
    """Stop the live answer and mark the partial message as interrupted.

    This is the server half of barge-in: the client stops its player
    immediately, then reports how much it actually said. The marker is what the
    next turn uses to "rethink" instead of repeating the interrupted answer.
    """
    try:
        return service.interrupt(session_id, payload or VoiceInterruptRequest())
    except HTTPException:
        raise
    except Exception as ex:  # noqa: BLE001
        logger.warning("Could not interrupt the voice conversation: %s", ex)
        raise _service_error(ex)


# ---------------------------------------------------------------------------
# Optional server speech backends
# ---------------------------------------------------------------------------


@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(..., description="Recorded utterance"),
    language: Optional[str] = Form(default=None),
    stt: SpeechToText = Depends(get_speech_to_text),
):
    """Transcribe one recorded utterance with the optional local backend."""
    # Read in bounded chunks: an unexpected huge body must not be buffered.
    chunks = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"audio is too large (max {MAX_AUDIO_BYTES // (1024 * 1024)} MB)",
            )
        chunks.append(chunk)
    content = b"".join(chunks)
    try:
        result = await run_in_threadpool(
            stt.transcribe,
            content,
            file.filename,
            file.content_type,
            language,
        )
        return result
    except SpeechUnavailable as ex:
        raise _service_error(ex)
    except ValueError as ex:
        raise HTTPException(status_code=422, detail=str(ex))
    except Exception as ex:  # noqa: BLE001
        logger.exception("Unexpected transcription failure")
        raise HTTPException(status_code=500, detail=f"transcription failed: {ex}")


@router.post("/speech")
def speak_text(
    payload: SpeechRequest,
    synthesizer: SpeechSynthesizer = Depends(get_synthesizer),
):
    """Synthesize ``payload.text`` and stream the audio back.

    Answers 503 with a machine-readable reason when no TTS provider is
    configured: the client then falls back to the browser voice instead of
    failing the call.
    """
    try:
        result = synthesizer.synthesize(
            text=payload.text,
            provider=payload.provider,
            voice_id=payload.voice_id,
            language=payload.language,
            speed=payload.speed,
            style=payload.style,
        )
    except SpeechUnavailable as ex:
        raise _service_error(ex)
    except ValueError as ex:
        raise HTTPException(status_code=422, detail=str(ex))
    except Exception as ex:  # noqa: BLE001
        logger.exception("Unexpected synthesis failure")
        raise HTTPException(status_code=500, detail=f"synthesis failed: {ex}")
    headers = {
        "Cache-Control": "no-store",
        "X-Voice-Provider": str(result.get("provider") or ""),
        "X-Voice-Model": str(result.get("model") or ""),
    }
    return Response(
        content=result["content"],
        media_type=result.get("mime") or "audio/mpeg",
        headers=headers,
    )


# ---------------------------------------------------------------------------
# Server VAD, turn metrics and client playback timing
# ---------------------------------------------------------------------------


def get_latency_store(request: Request) -> VoiceLatencyStore:
    """Return the project's turn-latency log."""
    session = get_current_session(request)
    return VoiceLatencyStore.for_settings(getattr(session, "settings", None))


@router.get("/metrics")
def voice_turn_metrics(
    limit: int = 200,
    store: VoiceLatencyStore = Depends(get_latency_store),
):
    """Aggregate the measured latency of the last voice turns (p50/p95)."""
    return store.summarize(limit=max(1, min(2000, int(limit))))


@router.post("/vad")
async def analyze_voice_activity(
    file: UploadFile = File(..., description="PCM 16-bit or WAV utterance"),
    aggressiveness: int = Form(default=2),
    sample_rate: Optional[int] = Form(default=None),
):
    """Detect the speech segments of a clip and how much silence it carries.

    This is the server half of turn detection: the client can stream a clip and
    let the server decide where the words are, instead of guessing from a level
    meter. Compressed containers are rejected with a clear message - send PCM
    16-bit or a WAV payload.
    """
    if not server_vad_enabled():
        raise HTTPException(
            status_code=503,
            detail={"error": "server VAD is disabled", "capability": "vad"},
        )
    chunks = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"audio is too large (max {MAX_AUDIO_BYTES // (1024 * 1024)} MB)",
            )
        chunks.append(chunk)
    try:
        samples, rate = decode_audio(
            b"".join(chunks),
            sample_rate=sample_rate,
            content_type=file.content_type,
            filename=file.filename,
        )
    except ValueError as ex:
        raise HTTPException(status_code=422, detail=str(ex))
    engine = VoiceActivityDetector(
        sample_rate=rate, aggressiveness=max(0, min(3, int(aggressiveness or 0)))
    )
    segments = engine.detect(samples)
    trimmed, _ = engine.trim(samples)
    return {
        "has_speech": bool(segments),
        "backend": "energy",
        "sample_rate": rate,
        "duration_ms": int(round(len(samples) * 1000 / rate)),
        "speech_ms": sum(segment["duration_ms"] for segment in segments),
        "trimmed_ms": int(round(len(trimmed) * 1000 / rate)),
        "segments": segments,
    }


@router.post("/sessions/{session_id}/latency")
def record_client_latency(
    session_id: str,
    payload: VoiceLatencyReport,
    store: VoiceLatencyStore = Depends(get_latency_store),
):
    """Store what only the browser can measure (time to the first heard audio)."""
    report = payload.model_dump(mode="json")
    report.update({"source": "client", "session_id": session_id})
    return {"recorded": True, "report": store.record(report)}
