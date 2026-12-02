"""OpenAI compatible speech endpoints.

Every speech pipeline in the ecosystem (including ``huggingface/speech-to-speech``
and any client built against the OpenAI SDK) speaks the same two routes::

    POST /v1/audio/transcriptions    multipart audio + model/language -> {"text": ...}
    POST /v1/audio/speech            {"input": "..."} -> audio bytes

Until now codx-junior only exposed its own ``/api/voice/transcribe`` and
``/api/voice/speech``, which meant an external engine could not be pointed at
this deployment without a shim. These routes are that adapter: they are thin,
they reuse the exact same backends (``SpeechToText`` / ``SpeechSynthesizer``, so
capabilities, provider selection and 503 semantics are identical) and they add
one thing of their own: when the server VAD is enabled, the uploaded clip is
trimmed of leading/trailing silence before transcription, which makes whisper
both faster and more accurate.

Base URL for an external client: ``http://<host>/api/v1`` (routers are mounted
under ``/api``), so ``OPENAI_BASE_URL=http://<host>/api/v1`` and
``--stt openai --tts openai`` work as-is.
"""

from __future__ import annotations

import base64
import hmac
import logging
import os
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from codx.junior.api.voice import get_speech_to_text, get_synthesizer
from codx.junior.security.pat import (
    SCOPE_CHAT,
    extract_pat_token,
    get_pat_principal,
)
from codx.junior.voice.speech import (
    MAX_AUDIO_BYTES,
    SpeechSynthesizer,
    SpeechToText,
    SpeechUnavailable,
)
from codx.junior.voice.vad import (
    VoiceActivityDetector,
    decode_audio,
    encode_wav,
    server_vad_enabled,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/audio", tags=["voice-openai"])

#: ``response_format`` -> (mime type, file extension).
AUDIO_FORMATS = {
    "mp3": ("audio/mpeg", "mp3"),
    "opus": ("audio/ogg", "opus"),
    "aac": ("audio/aac", "aac"),
    "flac": ("audio/flac", "flac"),
    "wav": ("audio/wav", "wav"),
    "pcm": ("audio/pcm", "pcm"),
}


class OpenAISpeechRequest(BaseModel):
    """Body of ``POST /v1/audio/speech`` (the OpenAI shape)."""

    model: str = Field(default="tts-1", description="Accepted for compatibility")
    input: str = Field(min_length=1, max_length=4096, description="Text to speak")
    voice: str = Field(default="", description="Provider voice id")
    response_format: str = Field(default="mp3", description="mp3|opus|aac|flac|wav|pcm")
    speed: float = Field(default=1.0, ge=0.25, le=4.0)
    language: Optional[str] = Field(default=None, description="Language hint")


#: Shared key for machine clients (``speech_to_speech``, an OpenAI SDK, a
#: gateway). Empty means "not configured": the routes stay as open as the rest
#: of ``/api`` and the deployment's proxy middleware is the gate.
VOICE_API_KEY_ENV = "CODX_JUNIOR_VOICE_API_KEY"

#: Authentication modes reported by ``GET /v1/audio/models``.
AUTH_OPEN = "open"
AUTH_API_KEY = "api_key"
AUTH_PAT = "pat"


def voice_api_key() -> str:
    """Return the configured shared speech key, or ``""`` when unset."""
    return (os.environ.get(VOICE_API_KEY_ENV) or "").strip()


def speech_auth_mode() -> str:
    """Return the mode ``/v1/audio/*`` enforces on this deployment."""
    return AUTH_API_KEY if voice_api_key() else AUTH_OPEN


def _auth_error(message: str, code: str) -> HTTPException:
    """Build a ``401`` in the OpenAI error envelope."""
    return HTTPException(
        status_code=401,
        detail={
            "error": {
                "message": message,
                "type": "invalid_request_error",
                "param": None,
                "code": code,
            }
        },
    )


def _provided_token(request: Request) -> str:
    """Return the bearer (or ``x-api-key``) value the caller sent, or ``""``."""
    value = str(request.headers.get("authorization") or "").strip()
    if value.lower().startswith("bearer "):
        return value[7:].strip()
    if value:
        return value
    return str(request.headers.get("x-api-key") or "").strip()


def require_speech_auth(request: Request) -> str:
    """Authorize an OpenAI-compatible speech call.

    Resolution order, so both kinds of machine client work without a shim:

    1. a personal access token (``cxj_pat_...``) in ``Authorization`` or
       ``x-api-key`` is validated by the platform itself (scope ``chat:write``);
    2. a configured shared key (:data:`VOICE_API_KEY_ENV`) is compared in
       constant time;
    3. nothing configured: the routes stay open and the mode is reported as
       ``open``, so an operator can see that the proxy is the only gate.

    Returns:
        The mode used for the call (``pat``, ``api_key`` or ``open``).

    Raises:
        HTTPException: 401 when a credential is required and missing or wrong,
            and whatever ``get_pat_principal`` raises for an invalid token.
    """
    if extract_pat_token(request):
        try:
            get_pat_principal(request, required_scopes=[SCOPE_CHAT])
        except HTTPException as ex:
            detail = ex.detail if isinstance(ex.detail, dict) else {}
            raise _auth_error(
                str(detail.get("message") or ex.detail or "Invalid token."),
                str(detail.get("code") or "invalid_credentials"),
            )
        return AUTH_PAT

    expected = voice_api_key()
    if not expected:
        return AUTH_OPEN
    provided = _provided_token(request)
    if not provided or not hmac.compare_digest(provided, expected):
        raise _auth_error(
            "A speech API key is required: send 'Authorization: Bearer <key>' "
            f"or 'x-api-key: <key>' (configured via {VOICE_API_KEY_ENV}).",
            "invalid_api_key",
        )
    return AUTH_API_KEY


def _speech_error(ex: Exception) -> HTTPException:
    """Mirror the OpenAI error envelope so SDK clients show a useful message."""
    if isinstance(ex, SpeechUnavailable):
        return HTTPException(
            status_code=503,
            detail={
                "error": {
                    "message": str(ex),
                    "type": "service_unavailable",
                    "code": ex.capability,
                }
            },
        )
    if isinstance(ex, ValueError):
        return HTTPException(
            status_code=422,
            detail={"error": {"message": str(ex), "type": "invalid_request_error"}},
        )
    logger.exception("OpenAI compatible speech endpoint failed")
    return HTTPException(
        status_code=500,
        detail={"error": {"message": str(ex), "type": "server_error"}},
    )


def trim_for_transcription(
    content: bytes,
    filename: Optional[str],
    content_type: Optional[str],
) -> bytes:
    """Return the clip without leading/trailing silence when that is possible.

    Compressed containers (webm/opus/mp3) cannot be decoded by the dependency
    free decoder, so they are passed through untouched: this optimisation must
    never reject an upload that whisper itself could read.
    """
    if not server_vad_enabled():
        return content
    try:
        samples, sample_rate = decode_audio(
            content, content_type=content_type, filename=filename
        )
    except ValueError:
        return content
    engine = VoiceActivityDetector(sample_rate=sample_rate)
    trimmed, segments = engine.trim(samples)
    if not segments or not trimmed:
        return content
    logger.info(
        "Server VAD trimmed %.0f ms to %.0f ms before transcription",
        len(samples) * 1000 / sample_rate,
        len(trimmed) * 1000 / sample_rate,
    )
    return encode_wav(trimmed, sample_rate)


@router.post("/transcriptions")
async def openai_transcriptions(
    file: UploadFile = File(..., description="Audio file"),
    model: str = Form(default="whisper-1", description="Accepted for compatibility"),
    language: Optional[str] = Form(default=None),
    response_format: str = Form(default="json", description="json|text|verbose_json"),
    stt: SpeechToText = Depends(get_speech_to_text),
    auth: str = Depends(require_speech_auth),
):
    """Transcribe a clip with the configured server backend."""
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
                detail={
                    "error": {
                        "message": (
                            "audio is too large "
                            f"(max {MAX_AUDIO_BYTES // (1024 * 1024)} MB)"
                        ),
                        "type": "invalid_request_error",
                    }
                },
            )
        chunks.append(chunk)
    content = trim_for_transcription(
        b"".join(chunks), file.filename, file.content_type
    )
    if not content:
        return PlainTextResponse("", status_code=200)
    try:
        result = await run_in_threadpool(
            stt.transcribe, content, file.filename, file.content_type, language
        )
    except Exception as ex:  # noqa: BLE001 - translated below
        raise _speech_error(ex)
    text = str(result.get("text") or "")
    if response_format == "text":
        return PlainTextResponse(text)
    payload = {"text": text}
    if response_format == "verbose_json":
        payload.update(
            {
                "task": "transcribe",
                "language": result.get("language") or language or "",
                "duration": None,
                "model": result.get("model") or result.get("provider") or model,
                "provider": result.get("provider") or "",
            }
        )
    return payload


@router.post("/speech")
def openai_speech(
    payload: OpenAISpeechRequest,
    synthesizer: SpeechSynthesizer = Depends(get_synthesizer),
    auth: str = Depends(require_speech_auth),
):
    """Synthesize ``input`` with the configured TTS provider."""
    mime, extension = AUDIO_FORMATS.get(
        (payload.response_format or "mp3").lower(), AUDIO_FORMATS["mp3"]
    )
    try:
        result = synthesizer.synthesize(
            text=payload.input,
            provider="",
            voice_id=payload.voice,
            language=payload.language,
            speed=payload.speed,
            style=None,
        )
    except Exception as ex:  # noqa: BLE001 - translated below
        raise _speech_error(ex)
    body = result.get("content") or b""
    return Response(
        content=body,
        media_type=result.get("mime") or mime,
        headers={
            "Content-Disposition": f'inline; filename="speech.{extension}"',
            "X-Voice-Provider": str(result.get("provider") or ""),
            "X-Voice-Model": str(result.get("model") or ""),
        },
    )


@router.get("/models")
def openai_speech_models(
    stt: SpeechToText = Depends(get_speech_to_text),
    synthesizer: SpeechSynthesizer = Depends(get_synthesizer),
):
    """Report the models this deployment can serve (discovery helper)."""
    transcription = stt.info()
    synthesis = synthesizer.info()
    models = []
    if transcription.get("available"):
        models.append(
            {"id": transcription.get("model") or "whisper-1", "object": "model"}
        )
    for provider in synthesis.get("providers") or []:
        if provider.get("available"):
            models.append(
                {
                    "id": provider.get("model") or provider.get("name") or "tts-1",
                    "object": "model",
                }
            )
    return {
        "object": "list",
        "data": models,
        "auth": {"mode": speech_auth_mode(), "header": "Authorization: Bearer <key>"},
    }


def _unused_base64_helper() -> str:  # pragma: no cover - keeps the import honest
    return base64.b64encode(b"").decode()
