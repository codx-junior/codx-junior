"""OpenAI Realtime (``/v1/realtime``) adapter for the voice conversation mode.

Every speech pipeline built in the last two years speaks the OpenAI Realtime
protocol: a WebSocket where the client appends raw audio, the server decides
where the turn ends, and the answer comes back as transcript deltas plus audio
deltas (``huggingface/speech-to-speech`` uses it, the OpenAI SDK implements it,
and any "realtime client" demo can be pointed at a base URL).

Until now codx-junior could only be driven by its own browser client: the HTTP
routes existed, but nothing could attach to it as a *voice engine*. This module
is that bridge, and it is deliberately built out of the pieces that already
ship:

* :class:`StreamingPcmVad` decides end-of-speech on the server with the same
  energy model as :mod:`codx.junior.voice.vad`, but incrementally, on the frames
  the client streams (no fixed silence timer, no round trip).
* :func:`build_engine` wires the real conversation service, so an external
  client gets the *whole* assistant - profile, RAG, permissioned tools, chat
  persistence - not a bare LLM.
* :class:`RealtimeEngine` speaks the protocol: ``input_audio_buffer.append`` ->
  transcription -> ``response.audio.delta``, with server-side barge-in (a new
  utterance cancels the running answer and marks it interrupted, exactly like
  ``POST /voice/sessions/{id}/interrupt``).

Design notes
------------
* Audio in: mono 16-bit PCM (``pcm16``) at the rate announced in
  ``session.update`` (24 kHz by default, the protocol default).
* Audio out: preferred ``pcm16``; when the configured TTS provider returns a
  container we cannot decode without ffmpeg (mp3/opus) the raw bytes are sent
  with their mime type in ``format``, so a client can still play them and a
  client that only understands ``pcm16`` is never fed garbage.
* The engine never raises: a protocol or backend failure is reported as an
  ``error`` event and the socket stays usable.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import functools
import logging
import math
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence

from codx.junior.voice.vad import (
    AGGRESSIVENESS_FACTOR,
    FRAME_MS,
    MIN_SPEECH_LEVEL,
    VoiceActivityDetector,
    encode_wav,
    pcm16_to_samples,
    server_vad_enabled,
)

logger = logging.getLogger(__name__)

#: The rate the protocol assumes for ``pcm16`` input/output when the client does
#: not say otherwise (it is the OpenAI realtime default).
DEFAULT_INPUT_SAMPLE_RATE = 24000

#: WebSocket query parameter carrying the single-use ticket.
TICKET_PARAM = "ticket"

#: Environment knob of the ticket lifetime (seconds).
TICKET_TTL_ENV = "CODX_JUNIOR_VOICE_REALTIME_TICKET_TTL"
DEFAULT_TICKET_TTL = 60
MAX_TICKETS = 500

#: Defaults of the streaming detector (milliseconds).
DEFAULT_MIN_SPEECH_MS = 150
DEFAULT_SILENCE_MS = 600
DEFAULT_PADDING_MS = 200
DEFAULT_WARMUP_FRAMES = 8

#: Sentence cap for one answer: a spoken turn must not become a podcast.
DEFAULT_MAX_AUDIO_SENTENCES = 20

_TRUE_VALUES = {"1", "true", "yes", "on"}


def realtime_enabled() -> bool:
    """Whether the realtime endpoint is allowed in this installation."""
    value = (os.environ.get("CODX_JUNIOR_VOICE_REALTIME", "1") or "").strip().lower()
    return value in _TRUE_VALUES


def _env_int(name: str, default: int, minimum: int = 5, maximum: int = 3600) -> int:
    try:
        value = int(str(os.environ.get(name, "")).strip())
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, value))


# ---------------------------------------------------------------------------
# Streaming voice activity detection
# ---------------------------------------------------------------------------


class StreamingPcmVad:
    """Incremental end-of-speech detector over a ``pcm16`` stream.

    The file-level :class:`~codx.junior.voice.vad.VoiceActivityDetector` needs the
    whole clip, so it cannot answer "did the user finish?" while the audio is
    still arriving. This class keeps the same model (energy against an adaptive
    noise floor) but consumes frames as they are appended:

    * during the first ``warmup_frames`` frames only the noise floor is learned,
      and nothing counts as speech - otherwise a noisy room's own noise becomes
      a phantom "word" and the floor never settles,
    * speech starts after ``min_speech_ms`` of voiced frames (one click cannot
      open a turn),
    * the turn ends after ``silence_ms`` of unvoiced frames (one breath cannot
      close it early).

    The floor is kept across ``reset()``: the room does not change between two
    turns of the same call.
    """

    def __init__(
        self,
        sample_rate: int = DEFAULT_INPUT_SAMPLE_RATE,
        *,
        aggressiveness: int = 2,
        min_speech_ms: int = DEFAULT_MIN_SPEECH_MS,
        silence_ms: int = DEFAULT_SILENCE_MS,
        warmup_frames: int = DEFAULT_WARMUP_FRAMES,
    ) -> None:
        self.sample_rate = max(8000, int(sample_rate or DEFAULT_INPUT_SAMPLE_RATE))
        self.frame_samples = max(1, int(self.sample_rate * FRAME_MS / 1000))
        self.frame_bytes = self.frame_samples * 2
        self.factor = AGGRESSIVENESS_FACTOR.get(
            int(aggressiveness), AGGRESSIVENESS_FACTOR[2]
        )
        self.min_speech_ms = max(FRAME_MS, int(min_speech_ms))
        self.silence_ms = max(FRAME_MS * 2, int(silence_ms))
        self.warmup_frames = max(1, int(warmup_frames))
        self._pending = b""
        self._reset_state()

    # -- state ------------------------------------------------------------
    def _reset_state(self) -> None:
        self.frames = 0
        self.elapsed_ms = 0
        self.speaking = False
        self.spoke = False
        self.speech_started_ms: Optional[int] = None
        self.last_voiced_ms: Optional[int] = None
        self.noise_floor: Optional[float] = None
        self.threshold: float = float(MIN_SPEECH_LEVEL)
        self._voiced_ms = 0
        self._silence_ms = 0

    def reset(self) -> None:
        """Start a new utterance, keeping the learned noise floor."""
        self._pending = b""
        floor = self.noise_floor
        self._reset_state()
        self.noise_floor = floor

    # -- detection --------------------------------------------------------
    def threshold_for(self, floor: float) -> float:
        """Return the level a frame must reach to count as speech."""
        return max(float(floor) * self.factor, float(MIN_SPEECH_LEVEL))

    @staticmethod
    def frame_level(samples: Sequence[int]) -> float:
        """RMS of one frame (the unit the noise floor is kept in)."""
        if not samples:
            return 0.0
        total = 0.0
        for value in samples:
            total += float(value) * float(value)
        return math.sqrt(total / float(len(samples)))

    def feed(self, pcm: bytes) -> Dict[str, Any]:
        """Consume ``pcm`` and report the boundaries it crossed."""
        if pcm:
            self._pending += pcm
        started = False
        stopped = False
        while len(self._pending) >= self.frame_bytes:
            frame = self._pending[: self.frame_bytes]
            self._pending = self._pending[self.frame_bytes :]
            level = self.frame_level(pcm16_to_samples(frame))
            frame_started, frame_stopped = self._consume_frame(level)
            started = started or frame_started
            stopped = stopped or frame_stopped
        return {
            "speech_started": started,
            "speech_stopped": stopped,
            "speaking": self.speaking,
            "frames": self.frames,
            "elapsed_ms": self.elapsed_ms,
            "noise_floor": round(self.noise_floor or 0.0, 1),
            "threshold": round(self.threshold, 1),
            "audio_start_ms": self.speech_started_ms,
            "audio_end_ms": self.elapsed_ms,
            "sample_rate": self.sample_rate,
        }

    def _consume_frame(self, level: float) -> tuple:
        """Update the state machine with one frame.

        Returns ``(speech_started, speech_stopped)`` for the boundaries this
        frame crossed, so a caller never sees the same boundary twice.
        """
        self.frames += 1
        self.elapsed_ms += FRAME_MS
        if self.noise_floor is None:
            self.noise_floor = level
        # Learn the room before judging it: a burst of noise in the first
        # frames must not become the reference for "speech".
        if self.frames <= self.warmup_frames:
            self.noise_floor = (self.noise_floor * (self.frames - 1) + level) / float(
                self.frames
            )
            self.threshold = self.threshold_for(self.noise_floor)
            return (False, False)
        self.threshold = self.threshold_for(self.noise_floor)
        voiced = level >= self.threshold
        if not self.speaking:
            if voiced:
                self._voiced_ms += FRAME_MS
                self.last_voiced_ms = self.elapsed_ms
                if self._voiced_ms >= self.min_speech_ms:
                    self.speaking = True
                    self.spoke = True
                    self.speech_started_ms = self.elapsed_ms - self._voiced_ms
                    self._silence_ms = 0
                    self._voiced_ms = 0
                    return (True, False)
            else:
                self._voiced_ms = 0
                # Only a frame that is not speech teaches the floor.
                self.noise_floor = self.noise_floor * 0.95 + level * 0.05
            return (False, False)
        if voiced:
            self._silence_ms = 0
            self.last_voiced_ms = self.elapsed_ms
            return (False, False)
        self._silence_ms += FRAME_MS
        if self._silence_ms >= self.silence_ms:
            self.speaking = False
            self._voiced_ms = 0
            return (False, True)
        return (False, False)

    def info(self) -> Dict[str, Any]:
        """Describe the detector (sent inside ``session.updated``)."""
        return {
            "type": "server_vad",
            "sample_rate": self.sample_rate,
            "frame_ms": FRAME_MS,
            "min_speech_ms": self.min_speech_ms,
            "silence_ms": self.silence_ms,
            "threshold": round(self.threshold, 1),
            "noise_floor": round(self.noise_floor or 0.0, 1),
        }


# ---------------------------------------------------------------------------
# Helpers: base64, sentences, audio payloads
# ---------------------------------------------------------------------------


def decode_audio_base64(value: str) -> bytes:
    """Decode an ``input_audio_buffer.append`` payload (tolerates a data URL)."""
    raw = (value or "").strip()
    if not raw:
        return b""
    if raw.startswith("data:"):
        raw = raw.split(",", 1)[-1]
    raw = raw.replace("\n", "").replace("\r", "")
    # Clients truncate the padding constantly; restore it instead of failing.
    raw += "=" * (-len(raw) % 4)
    try:
        return base64.b64decode(raw)
    except (binascii.Error, ValueError) as ex:
        raise ValueError(f"audio is not valid base64: {ex}") from ex


_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?\u2026])\s+|\n+")


def split_sentences(text: str, max_chars: int = 280) -> List[str]:
    """Split ``text`` into speech-sized chunks (punctuation aware, then length)."""
    clean = re.sub(r"[ \t]+", " ", (text or "").replace("\r", "")).strip()
    if not clean:
        return []
    parts = [part.strip() for part in _SENTENCE_BOUNDARY.split(clean) if part.strip()]
    merged: List[str] = []
    for part in parts:
        if merged and len(merged[-1]) + 1 + len(part) <= max_chars:
            merged[-1] = f"{merged[-1]} {part}"
        else:
            merged.append(part)
    chunks: List[str] = []
    for part in merged:
        while len(part) > max_chars:
            chunks.append(part[:max_chars].strip())
            part = part[max_chars:].strip()
        if part:
            chunks.append(part)
    return chunks


def text_chunks(text: str, size: int = 120) -> List[str]:
    """Word-aligned slices of ``text``, for transcript deltas."""
    chunks: List[str] = []
    current = ""
    for word in (text or "").split():
        if current and len(current) + 1 + len(word) > size:
            chunks.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        chunks.append(current)
    return chunks


def audio_delta_payload(content: bytes, mime: str = "") -> Dict[str, Any]:
    """Turn a synthesized clip into a ``response.audio.delta`` payload.

    ``pcm16`` is the format every realtime client understands, so a WAV clip is
    decoded into raw samples. Anything else (mp3/opus/aac) is passed through
    untouched with its mime type in ``format``: converting it would need ffmpeg
    and silently sending mp3 bytes labelled as ``pcm16`` would only produce
    noise at the far end.
    """
    payload = content or b""
    kind = (mime or "").split(";")[0].strip().lower()
    is_wav = payload[:4] == b"RIFF" and payload[8:12] == b"WAVE"
    if is_wav and kind in {"", "audio/wav", "audio/x-wav", "audio/wave", "audio/pcm"}:
        try:
            from codx.junior.voice.vad import decode_wav

            samples, sample_rate = decode_wav(payload)
            return {
                "format": "pcm16",
                "payload": samples.tobytes(),
                "sample_rate": int(sample_rate),
            }
        except ValueError:
            pass
    return {
        "format": kind or "audio/mpeg",
        "payload": payload,
        "sample_rate": DEFAULT_INPUT_SAMPLE_RATE,
    }


# ---------------------------------------------------------------------------
# Single-use tickets (the long lived JWT must never reach a WebSocket URL)
# ---------------------------------------------------------------------------


def ticket_ttl() -> int:
    """Ticket lifetime in seconds."""
    return _env_int(TICKET_TTL_ENV, DEFAULT_TICKET_TTL, minimum=5, maximum=3600)


@dataclass
class RealtimeTicket:
    """One pending realtime connection."""

    value: str
    username: str
    codx_path: str
    session_id: str
    created_at: float
    expires_at: float

    @property
    def expired(self) -> bool:
        return time.monotonic() >= self.expires_at


class RealtimeTicketStore:
    """In-memory, single-use tickets that bootstrap the realtime WebSocket.

    A ticket is bound to the user, the project (``codx_path``) and the voice
    session, is removed on the first successful :meth:`consume` and is not
    persisted: an API restart invalidates every pending connection, which is the
    safe default.
    """

    def __init__(self, ttl: Optional[int] = None, max_tickets: int = MAX_TICKETS) -> None:
        self.ttl = max(5, int(ttl or ticket_ttl()))
        self.max_tickets = max(1, int(max_tickets))
        self._tickets: Dict[str, RealtimeTicket] = {}
        self._lock = threading.Lock()

    def issue(
        self,
        *,
        username: str,
        codx_path: str,
        session_id: str,
    ) -> RealtimeTicket:
        """Create a ticket for one realtime connection."""
        path = (codx_path or "").strip()
        if not path:
            raise ValueError("a project path (codx_path) is required")
        now = time.monotonic()
        ticket = RealtimeTicket(
            value=secrets.token_urlsafe(32),
            username=getattr(username, "username", username) or "",
            codx_path=path,
            session_id=(session_id or "").strip(),
            created_at=now,
            expires_at=now + self.ttl,
        )
        with self._lock:
            self._purge_locked(now)
            if len(self._tickets) >= self.max_tickets:
                oldest = min(self._tickets.values(), key=lambda item: item.created_at)
                self._tickets.pop(oldest.value, None)
            self._tickets[ticket.value] = ticket
        return ticket

    def consume(self, value: str) -> Optional[RealtimeTicket]:
        """Validate and remove a ticket; ``None`` when it is unusable."""
        key = (value or "").strip()
        if not key:
            return None
        now = time.monotonic()
        with self._lock:
            self._purge_locked(now)
            ticket = self._tickets.pop(key, None)
        if ticket is None or ticket.expired:
            return None
        return ticket

    def _purge_locked(self, now: float) -> None:
        for key, ticket in list(self._tickets.items()):
            if ticket.expires_at <= now:
                self._tickets.pop(key, None)

    def __len__(self) -> int:
        with self._lock:
            return len(self._tickets)


#: Process wide ticket store used by the API layer.
realtime_tickets = RealtimeTicketStore()


# ---------------------------------------------------------------------------
# Protocol engine
# ---------------------------------------------------------------------------

SendFn = Callable[[Dict[str, Any]], Awaitable[None]]
TranscribeFn = Callable[[bytes, Optional[str]], Dict[str, Any]]
ReplyFn = Callable[[str, Optional[str], str], Awaitable[Dict[str, Any]]]
SynthesizeFn = Callable[[str, str, Optional[str]], Dict[str, Any]]
InterruptFn = Callable[[str, str], Dict[str, Any]]


def default_session_config() -> Dict[str, Any]:
    """Session defaults, overridable by ``session.update``."""
    return {
        "input_sample_rate": DEFAULT_INPUT_SAMPLE_RATE,
        "output_format": "pcm16",
        "output_voice": "",
        "language": None,
        "profile": "",
        "instructions": "",
        "max_audio_sentences": DEFAULT_MAX_AUDIO_SENTENCES,
        "turn_detection": {
            "type": "server_vad" if server_vad_enabled() else "none",
            "silence_ms": DEFAULT_SILENCE_MS,
            "min_speech_ms": DEFAULT_MIN_SPEECH_MS,
        },
    }


class RealtimeEngine:
    """The Realtime protocol, transport agnostic (it only needs ``send``).

    Every outbound event is one ``send(event)`` call, so the same engine runs
    behind a FastAPI ``WebSocket``, a socket.io room or a test double.
    """

    def __init__(
        self,
        *,
        send: SendFn,
        session_id: str,
        transcriber: Optional[TranscribeFn] = None,
        replier: Optional[ReplyFn] = None,
        synthesizer: Optional[SynthesizeFn] = None,
        interrupter: Optional[InterruptFn] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.send = send
        self.session_id = session_id or ""
        self.transcriber = transcriber
        self.replier = replier
        self.synthesizer = synthesizer
        self.interrupter = interrupter
        self.config = default_session_config()
        for key, value in (config or {}).items():
            if key == "turn_detection" and isinstance(value, dict):
                self.config["turn_detection"].update(value)
            else:
                self.config[key] = value
        self.vad = self._new_vad()
        self.buffer = bytearray()
        self.closed = False
        self.item_id: Optional[str] = None
        self.response_id: Optional[str] = None
        self.last_transcript = ""
        self.last_answer = ""
        self.pending_text = ""
        self.last_message_id = ""
        self.spoken_text = ""
        self.turn_count = 0
        self._items = 0
        self._responses = 0
        self._turn: Optional[asyncio.Task] = None
        self._cancelled = False

    # -- lifecycle --------------------------------------------------------
    def _new_vad(self) -> StreamingPcmVad:
        detection = self.config["turn_detection"]
        return StreamingPcmVad(
            sample_rate=int(self.config["input_sample_rate"]),
            min_speech_ms=int(detection.get("min_speech_ms") or DEFAULT_MIN_SPEECH_MS),
            silence_ms=int(detection.get("silence_ms") or DEFAULT_SILENCE_MS),
        )

    def session_payload(self) -> Dict[str, Any]:
        """The ``session`` object shared by ``session.created``/``updated``."""
        detection = dict(self.config["turn_detection"])
        detection.update(self.vad.info())
        return {
            "id": self.session_id,
            "object": "realtime.session",
            "model": "codx-junior",
            "voice": self.config["output_voice"],
            "input_audio_format": "pcm16",
            "output_audio_format": self.config["output_format"],
            "input_audio_transcription": {"model": "whisper"},
            "turn_detection": detection,
            "instructions": self.config["instructions"],
            "language": self.config["language"],
        }

    async def start(self) -> None:
        """Send the greeting event the protocol requires."""
        await self.send({"type": "session.created", "session": self.session_payload()})

    async def close(self) -> None:
        """Stop the engine; any running answer is abandoned silently."""
        self.closed = True
        await self._cancel_turn(notify=False, interrupt=False)

    async def wait_idle(self) -> None:
        """Await the running turn (tests and graceful shutdowns)."""
        task = self._turn
        if task is None:
            return
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            pass
        except Exception:  # noqa: BLE001 - the turn reported its own failure
            logger.debug("Realtime turn finished with an error", exc_info=True)

    # -- dispatch ---------------------------------------------------------
    async def handle(self, event: Dict[str, Any]) -> None:
        """Process one inbound protocol event."""
        kind = (event or {}).get("type") or ""
        handler = {
            "session.update": self._on_session_update,
            "input_audio_buffer.append": self._on_append,
            "input_audio_buffer.commit": self._on_commit,
            "input_audio_buffer.clear": self._on_clear,
            "conversation.item.create": self._on_item_create,
            "response.create": self._on_response_create,
            "response.cancel": self._on_cancel,
            "session.close": self._on_close,
            "close": self._on_close,
        }.get(kind)
        if handler is None:
            await self.error(
                f"unsupported event type '{kind}'", code="unsupported_event_type"
            )
            return
        await handler(event)

    # -- events -----------------------------------------------------------
    async def _on_session_update(self, event: Dict[str, Any]) -> None:
        incoming = dict(event.get("session") or {})
        audio = incoming.get("audio") or {}
        audio_in = audio.get("input") or {}
        audio_out = audio.get("output") or {}
        fmt = audio_in.get("format")
        if isinstance(fmt, dict) and fmt.get("rate"):
            self._set_sample_rate(int(fmt["rate"]))
        elif isinstance(fmt, str) and fmt.lower().startswith("pcm16"):
            self._set_sample_rate(DEFAULT_INPUT_SAMPLE_RATE)
        if audio_out.get("voice"):
            self.config["output_voice"] = str(audio_out["voice"])
        if audio_out.get("format"):
            self.config["output_format"] = str(audio_out["format"])
        detection = incoming.get("turn_detection")
        if isinstance(detection, dict):
            if detection.get("type") in {"server_vad", "none"}:
                self.config["turn_detection"]["type"] = detection["type"]
            for key in ("silence_ms", "min_speech_ms"):
                if detection.get(key):
                    self.config["turn_detection"][key] = int(detection[key])
            self.vad = self._new_vad()
        if incoming.get("language"):
            self.config["language"] = str(incoming["language"])
        if incoming.get("profile"):
            self.config["profile"] = str(incoming["profile"])
        if isinstance(incoming.get("instructions"), str):
            self.config["instructions"] = incoming["instructions"]
        if incoming.get("voice"):
            self.config["output_voice"] = str(incoming["voice"])
        await self.send({"type": "session.updated", "session": self.session_payload()})

    def _set_sample_rate(self, rate: int) -> None:
        rate = max(8000, min(48000, int(rate or DEFAULT_INPUT_SAMPLE_RATE)))
        if rate == self.config["input_sample_rate"]:
            return
        self.config["input_sample_rate"] = rate
        # Only the frame size changes: the buffer keeps the bytes it has.
        self.vad = self._new_vad()

    async def _on_append(self, event: Dict[str, Any]) -> None:
        raw = event.get("audio") or event.get("audio_base64") or ""
        try:
            pcm = decode_audio_base64(raw)
        except ValueError as ex:
            await self.error(str(ex), code="invalid_audio")
            return
        if not pcm:
            return
        if len(self.buffer) + len(pcm) > 64 * 1024 * 1024:
            await self.error("the audio buffer is too large", code="buffer_overflow")
            self.buffer = bytearray()
            self.vad.reset()
            return
        self.buffer += pcm
        info = self.vad.feed(pcm)
        if info["speech_started"]:
            await self._barge_in()
            await self.send(
                {
                    "type": "input_audio_buffer.speech_started",
                    "item_id": self.item_id,
                    "audio_start_ms": int(info.get("audio_start_ms") or 0),
                }
            )
        if info["speech_stopped"]:
            await self.send(
                {
                    "type": "input_audio_buffer.speech_stopped",
                    "item_id": self.item_id,
                    "audio_end_ms": int(info.get("audio_end_ms") or 0),
                }
            )
            if self.config["turn_detection"].get("type") == "server_vad":
                await self._commit_and_turn()

    async def _on_commit(self, event: Dict[str, Any]) -> None:
        await self._commit_and_turn()

    async def _on_clear(self, event: Dict[str, Any]) -> None:
        self.buffer = bytearray()
        self.vad.reset()
        await self.send({"type": "input_audio_buffer.cleared"})

    async def _on_item_create(self, event: Dict[str, Any]) -> None:
        item = dict(event.get("item") or {})
        content = item.get("content") or []
        text = ""
        for part in content if isinstance(content, list) else []:
            if str(part.get("type") or "").endswith("text"):
                text = str(part.get("text") or "")
                break
        text = text or str(item.get("text") or "")
        if not text.strip():
            await self.error(
                "conversation.item.create needs an input_text content",
                code="invalid_item",
            )
            return
        self.pending_text = text.strip()
        self._items += 1
        self.item_id = f"item_{self._items}"
        await self.send(
            {
                "type": "conversation.item.created",
                "item": {
                    "id": self.item_id,
                    "object": "realtime.item",
                    "type": "message",
                    "role": item.get("role") or "user",
                    "content": [{"type": "input_text", "text": self.pending_text}],
                },
            }
        )

    async def _on_response_create(self, event: Dict[str, Any]) -> None:
        text = self.pending_text.strip() or self.last_transcript.strip()
        if not text:
            await self.error(
                "no user utterance to answer yet", code="empty_conversation"
            )
            return
        self.pending_text = ""
        await self._cancel_turn(notify=True, interrupt=False)
        self._turn = asyncio.ensure_future(self._answer(text))

    async def _on_cancel(self, event: Dict[str, Any]) -> None:
        await self._cancel_turn(notify=True, interrupt=True)

    async def _on_close(self, event: Dict[str, Any]) -> None:
        await self.close()

    # -- turns ------------------------------------------------------------
    async def _commit_and_turn(self) -> None:
        pcm = bytes(self.buffer)
        self.buffer = bytearray()
        self.vad.reset()
        if len(pcm) < self.vad.frame_bytes:
            await self.error("input audio buffer is empty", code="input_audio_buffer_empty")
            return
        await self._cancel_turn(notify=True, interrupt=True)
        self._turn = asyncio.ensure_future(self._audio_turn(pcm))

    async def _audio_turn(self, pcm: bytes) -> None:
        """Transcribe one committed utterance, then answer it."""
        if self.transcriber is None:
            await self.error(
                "no transcription backend is configured on this server",
                code="transcription_unavailable",
                type_="server_error",
            )
            return
        samples = pcm16_to_samples(pcm)
        rate = self.vad.sample_rate
        if server_vad_enabled():
            # Trim the dead air before transcription: whisper gains both speed
            # and accuracy, and the turn keeps the words only.
            try:
                trimmed, _segments = VoiceActivityDetector(sample_rate=rate).trim(samples)
                if trimmed:
                    samples = trimmed
            except Exception:  # noqa: BLE001 - trimming is an optimisation
                logger.debug("Realtime: VAD trim failed", exc_info=True)
        wav = encode_wav(samples, rate)
        loop = asyncio.get_running_loop()
        try:
            result = await loop.run_in_executor(
                None,
                functools.partial(self.transcriber, wav, self.config.get("language")),
            )
        except asyncio.CancelledError:
            raise
        except Exception as ex:  # noqa: BLE001
            logger.warning("Realtime: transcription failed: %s", ex)
            await self.error(f"transcription failed: {ex}", code="transcription_failed", type_="server_error")
            return
        transcript = str((result or {}).get("text") or "").strip()
        self._items += 1
        self.item_id = f"item_{self._items}"
        self.last_transcript = transcript
        await self.send(
            {
                "type": "conversation.item.created",
                "item": {
                    "id": self.item_id,
                    "object": "realtime.item",
                    "type": "message",
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "transcript": transcript,
                        }
                    ],
                },
            }
        )
        await self.send(
            {
                "type": "conversation.item.input_audio_transcription.completed",
                "item_id": self.item_id,
                "transcript": transcript,
                "usage": {"type": "duration", "seconds": round(len(pcm) / (rate * 2), 2)},
            }
        )
        if not transcript:
            await self.error(
                "no speech was recognized in the committed audio",
                code="no_transcript",
            )
            return
        await self._answer(transcript)

    async def _answer(self, text: str) -> None:
        """Run the assistant turn and stream transcript + audio deltas."""
        if self.replier is None:
            await self.error(
                "no conversation service is configured on this server",
                code="reply_unavailable",
                type_="server_error",
            )
            return
        self._responses += 1
        self._cancelled = False
        self.response_id = f"resp_{self._responses}"
        response_id = self.response_id
        self.spoken_text = ""
        await self.send(
            {
                "type": "response.created",
                "response": {
                    "id": response_id,
                    "object": "realtime.response",
                    "status": "in_progress",
                    "output": [],
                },
            }
        )
        try:
            reply = await self.replier(
                text, self.config.get("language"), self.config.get("profile") or ""
            )
        except asyncio.CancelledError:
            raise
        except Exception as ex:  # noqa: BLE001
            logger.warning("Realtime: the assistant turn failed: %s", ex)
            await self.send(
                {
                    "type": "response.done",
                    "response": {
                        "id": response_id,
                        "status": "failed",
                        "status_details": {"error": {"message": str(ex)}},
                        "output": [],
                    },
                }
            )
            await self.error(
                f"the assistant could not answer: {ex}",
                code="reply_failed",
                type_="server_error",
            )
            return
        message = dict((reply or {}).get("message") or {})
        answer = str(message.get("content") or "").strip()
        self.last_message_id = str(message.get("doc_id") or "")
        self.last_answer = answer
        self.turn_count += 1
        latency = (reply or {}).get("latency")
        if answer:
            for chunk in text_chunks(answer):
                await self.send(
                    {
                        "type": "response.audio_transcript.delta",
                        "response_id": response_id,
                        "item_id": self.item_id,
                        "delta": chunk,
                    }
                )
        await self.send(
            {
                "type": "response.audio_transcript.done",
                "response_id": response_id,
                "item_id": self.item_id,
                "transcript": answer,
            }
        )
        await self._emit_audio(response_id, answer)
        await self.send(
            {
                "type": "response.done",
                "response": {
                    "id": response_id,
                    "object": "realtime.response",
                    "status": "cancelled" if self._cancelled else "completed",
                    "status_details": None,
                    "output": [
                        {
                            "id": self.item_id,
                            "type": "message",
                            "role": "assistant",
                            "content": [{"type": "text", "text": answer}],
                        }
                    ],
                    "usage": {
                        "input_tokens": len(text.split()),
                        "output_tokens": len(answer.split()),
                        "total_tokens": len(text.split()) + len(answer.split()),
                    },
                    "latency": latency,
                },
            }
        )
        if not self._cancelled:
            self.response_id = None

    async def _emit_audio(self, response_id: str, answer: str) -> None:
        """Synthesize the answer sentence by sentence and stream the deltas."""
        sentences = split_sentences(answer)[: int(self.config["max_audio_sentences"])]
        if not sentences:
            await self.send(
                {"type": "response.audio.done", "response_id": response_id, "format": "none"}
            )
            return
        if self.synthesizer is None:
            await self.send(
                {
                    "type": "response.audio.done",
                    "response_id": response_id,
                    "format": "none",
                    "reason": "no TTS provider is configured; use the transcript",
                }
            )
            return
        loop = asyncio.get_running_loop()
        sent = 0
        reason = ""
        for sentence in sentences:
            try:
                result = await loop.run_in_executor(
                    None,
                    functools.partial(
                        self.synthesizer,
                        sentence,
                        self.config.get("output_voice") or "",
                        self.config.get("language"),
                    ),
                )
            except asyncio.CancelledError:
                raise
            except Exception as ex:  # noqa: BLE001 - degrade to transcript only
                logger.warning("Realtime: synthesis failed: %s", ex)
                reason = str(ex)
                break
            payload = audio_delta_payload(
                (result or {}).get("content") or b"", (result or {}).get("mime") or ""
            )
            if not payload["payload"]:
                continue
            self.spoken_text = f"{self.spoken_text} {sentence}".strip()
            await self.send(
                {
                    "type": "response.audio.delta",
                    "response_id": response_id,
                    "item_id": self.item_id,
                    "delta": base64.b64encode(payload["payload"]).decode(),
                    "format": payload["format"],
                    "sample_rate": payload["sample_rate"],
                }
            )
            sent += 1
        done: Dict[str, Any] = {
            "type": "response.audio.done",
            "response_id": response_id,
            "format": "pcm16" if sent and not reason else "none",
            "chunks": sent,
        }
        if reason:
            done["reason"] = reason
        await self.send(done)

    # -- barge-in ---------------------------------------------------------
    async def _barge_in(self) -> None:
        """A new utterance while answering cancels the answer (server barge-in)."""
        if self.config["turn_detection"].get("type") == "none":
            return
        if self._turn is None or self._turn.done():
            return
        await self._cancel_turn(notify=True, interrupt=True)

    async def _cancel_turn(self, *, notify: bool, interrupt: bool) -> None:
        task = self._turn
        self._turn = None
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:  # noqa: BLE001 - the turn already reported it
                logger.debug("Realtime: turn ended while cancelling", exc_info=True)
        if interrupt and self.interrupter is not None and self.last_message_id:
            loop = asyncio.get_running_loop()
            try:
                await loop.run_in_executor(
                    None,
                    functools.partial(
                        self.interrupter,
                        self.last_message_id,
                        self.spoken_text,
                    ),
                )
            except Exception as ex:  # noqa: BLE001 - barge-in is best effort
                logger.warning("Realtime: could not mark the answer interrupted: %s", ex)
        if notify and self.response_id:
            await self.send(
                {
                    "type": "response.done",
                    "response": {
                        "id": self.response_id,
                        "object": "realtime.response",
                        "status": "cancelled",
                        "status_details": {"reason": "barge_in"},
                        "output": [],
                    },
                }
            )
            self.response_id = None
        self._cancelled = True

    # -- errors -----------------------------------------------------------
    async def error(
        self,
        message: str,
        *,
        code: str = "invalid_request_error",
        type_: str = "invalid_request_error",
    ) -> None:
        """Report a problem without closing the socket."""
        await self.send(
            {
                "type": "error",
                "error": {"type": type_, "code": code, "message": message},
            }
        )


# ---------------------------------------------------------------------------
# Wiring: a real project session behind the protocol
# ---------------------------------------------------------------------------


def build_engine(
    session: Any,
    *,
    send: SendFn,
    session_id: str,
    config: Optional[Dict[str, Any]] = None,
) -> RealtimeEngine:
    """Wire the real conversation service, transcription and TTS into an engine.

    ``session`` is a ``CODXJuniorSession``; everything the protocol needs is
    built from it, so an external client gets the same assistant the browser
    gets (profile, knowledge, tools, persisted transcript).
    """
    from codx.junior.voice.conversation import ConversationService
    from codx.junior.voice.model import VoiceConversationRequest, VoiceInterruptRequest
    from codx.junior.voice.speech import SpeechSynthesizer, SpeechToText

    conversation = ConversationService(session)
    speech_to_text = SpeechToText()
    synthesizer = SpeechSynthesizer()

    def transcriber(wav: bytes, language: Optional[str]) -> Dict[str, Any]:
        return speech_to_text.transcribe(
            wav, filename="utterance.wav", content_type="audio/wav", language=language
        )

    async def replier(text: str, language: Optional[str], profile: str) -> Dict[str, Any]:
        payload = VoiceConversationRequest(
            text=text, language=language, profile=profile or ""
        )
        return await conversation.reply(session_id, payload)

    def synthesize(text: str, voice: str, language: Optional[str]) -> Dict[str, Any]:
        return synthesizer.synthesize(
            text=text, voice_id=voice or "", language=language
        )

    def interrupt(message_id: str, spoken_text: str) -> Dict[str, Any]:
        return conversation.interrupt(
            session_id,
            VoiceInterruptRequest(
                message_id=message_id, reason="barge_in", spoken_text=spoken_text
            ),
        )

    return RealtimeEngine(
        send=send,
        session_id=session_id,
        transcriber=transcriber,
        replier=replier,
        synthesizer=synthesize,
        interrupter=interrupt,
        config=config,
    )


def realtime_capabilities() -> Dict[str, Any]:
    """Describe the realtime endpoint to clients and to ``/voice/capabilities``."""
    enabled = realtime_enabled()
    return {
        "available": enabled,
        "protocol": "openai-realtime",
        "path": "/api/v1/realtime",
        "ticket_path": "/api/v1/realtime/session",
        "input_audio_format": "pcm16",
        "sample_rate": DEFAULT_INPUT_SAMPLE_RATE,
        "turn_detection": ["server_vad", "none"],
        "barge_in": True,
        "ticket_ttl": ticket_ttl(),
        "events_in": [
            "session.update",
            "input_audio_buffer.append",
            "input_audio_buffer.commit",
            "input_audio_buffer.clear",
            "conversation.item.create",
            "response.create",
            "response.cancel",
            "session.close",
        ],
        "events_out": [
            "session.created",
            "session.updated",
            "input_audio_buffer.speech_started",
            "input_audio_buffer.speech_stopped",
            "input_audio_buffer.cleared",
            "conversation.item.created",
            "conversation.item.input_audio_transcription.completed",
            "response.created",
            "response.audio_transcript.delta",
            "response.audio_transcript.done",
            "response.audio.delta",
            "response.audio.done",
            "response.done",
            "error",
        ],
        "reason": None
        if enabled
        else "disabled by CODX_JUNIOR_VOICE_REALTIME=0",
    }
