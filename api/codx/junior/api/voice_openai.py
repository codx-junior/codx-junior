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
import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from codx.junior.api.voice import get_speech_to_text, get_synthesizer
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
    return {"object": "list", "data": models}


def _unused_base64_helper() -> str:  # pragma: no cover - keeps the import honest
    return base64.b64encode(b"").decode()
