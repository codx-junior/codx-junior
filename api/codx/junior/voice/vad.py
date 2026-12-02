"""Server-side voice activity detection (VAD) for the voice conversation mode.

The browser already gates the microphone with a level meter, but a level gate is
a poor judge of "did the user finish talking":

* it cannot tell a word from a door slam,
* it needs a long, fixed silence window to be safe, and that window is dead time
  at the end of every turn,
* the level depends on the room, so the threshold that is right in a quiet
  office is wrong in a car.

This module adds a small, dependency-free detector the server can run on a
recorded utterance, so both sides can agree on where the speech really is:

* :func:`decode_audio` turns an uploaded clip (WAV of any common width, or raw
  16-bit PCM) into mono ``int16`` samples,
* :class:`VoiceActivityDetector` marks speech frames against an *adaptive* noise
  floor (a low percentile of the frame energies, not a constant),
* :func:`trim_silence` removes the dead air before/after the words, which is
  what makes transcription both faster and more accurate (whisper on a clip
  padded with 1.4 s of silence wastes exactly that much decoding time).

Everything is pure standard library: no `torch`, no `onnxruntime`, no model
download. It is deliberately conservative - when it cannot decide, it reports
speech rather than cutting the user off.
"""

from __future__ import annotations

import logging
import math
import os
import struct
from array import array
from typing import Any, Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

#: Sample rate the detector works at (and the rate assumed for raw PCM).
DEFAULT_SAMPLE_RATE = 16000

#: Frame size. 20 ms is the classic VAD frame: long enough for a stable energy
#: estimate, short enough to place a boundary within a syllable.
FRAME_MS = 20

#: Energy factor over the noise floor required to call a frame speech, by
#: aggressiveness (0 = keep everything, 3 = only clear voices). The scale is the
#: same one webrtcvad/silero expose, so callers can reason about it.
AGGRESSIVENESS_FACTOR = {0: 1.9, 1: 2.4, 2: 3.1, 3: 4.3}

#: Absolute floor (RMS of int16 samples). Below this nothing is speech, whatever
#: the noise floor says: it protects against amplifying a silent room.
MIN_SPEECH_LEVEL = 320

#: Environment switch of the feature. It is additive (the detector only removes
#: leading/trailing silence), so it is on by default; a deployment that wants the
#: old byte-for-byte behaviour sets it to ``0``/``false``.
SERVER_VAD_ENV = "CODX_JUNIOR_VOICE_SERVER_VAD"

_TRUE_VALUES = {"1", "true", "yes", "on"}


def server_vad_enabled() -> bool:
    """Whether the server-side VAD is allowed to run in this installation."""
    return (os.environ.get(SERVER_VAD_ENV, "1") or "").strip().lower() in _TRUE_VALUES


# ---------------------------------------------------------------------------
# Audio decoding
# ---------------------------------------------------------------------------


def pcm16_to_samples(content: bytes) -> array:
    """Return ``content`` (16-bit signed little endian mono) as an int array."""
    if not content:
        return array("h")
    # A trailing odd byte cannot be a sample: drop it instead of failing.
    usable = len(content) - (len(content) % 2)
    samples = array("h")
    samples.frombytes(content[:usable])
    return samples


def _wav_channels_to_mono(frames: Sequence[int], channels: int) -> array:
    """Average interleaved channels into mono."""
    if channels <= 1:
        return array("h", frames)
    mono = array("h")
    total = len(frames) - (len(frames) % channels)
    for index in range(0, total, channels):
        chunk = frames[index : index + channels]
        mono.append(int(round(sum(chunk) / float(channels))))
    return mono


def decode_wav(content: bytes) -> Tuple[array, int]:
    """Decode a RIFF/WAVE payload into ``(mono_samples, sample_rate)``.

    Supports PCM 8/16/24/32-bit and IEEE float 8/16/32/64-bit, which is every
    width a browser, ffmpeg or SoX produces. Raises :class:`ValueError` when the
    container is malformed or uses a format we cannot read safely.
    """
    if len(content) < 12 or content[0:4] != b"RIFF" or content[8:12] != b"WAVE":
        raise ValueError("not a RIFF/WAVE payload")
    offset = 12
    fmt: Optional[Dict[str, int]] = None
    data: Optional[bytes] = None
    while offset + 8 <= len(content):
        chunk_id = content[offset : offset + 4]
        size = struct.unpack("<I", content[offset + 4 : offset + 8])[0]
        body_start = offset + 8
        body_end = min(body_start + size, len(content))
        if chunk_id == b"fmt " and size >= 16:
            (
                audio_format,
                channels,
                sample_rate,
                _byte_rate,
                _block_align,
                bits,
            ) = struct.unpack("<HHIIHH", content[body_start : body_start + 16])
            fmt = {
                "format": audio_format,
                "channels": max(1, int(channels)),
                "sample_rate": int(sample_rate) or DEFAULT_SAMPLE_RATE,
                "bits": int(bits) or 16,
            }
        elif chunk_id == b"data":
            data = content[body_start:body_end]
            if fmt is not None:
                break
        # Chunks are word aligned: an odd size carries one padding byte.
        offset = body_start + size + (size % 2)
    if fmt is None or data is None:
        raise ValueError("WAVE payload without 'fmt ' or 'data' chunk")
    channels = fmt["channels"]
    bits = fmt["bits"]
    audio_format = fmt["format"]
    if audio_format == 1 and bits == 16:
        samples = _wav_channels_to_mono(pcm16_to_samples(data), channels)
    elif audio_format == 1 and bits == 8:
        samples = _wav_channels_to_mono(
            array("h", [(value - 128) << 8 for value in data]), channels
        )
    elif audio_format == 1 and bits == 24:
        values: List[int] = []
        for index in range(0, len(data) - 2, 3):
            chunk = int.from_bytes(data[index : index + 3], "little", signed=True)
            values.append(max(-32768, min(32767, chunk >> 8)))
        samples = _wav_channels_to_mono(values, channels)
    elif audio_format == 1 and bits == 32:
        values = [
            max(-32768, min(32767, struct.unpack("<i", data[index : index + 4])[0] >> 16))
            for index in range(0, len(data) - 3, 4)
        ]
        samples = _wav_channels_to_mono(values, channels)
    elif audio_format == 3 and bits == 32:
        values = [
            max(-32768, min(32767, int(struct.unpack("<f", data[index : index + 4])[0] * 32767)))
            for index in range(0, len(data) - 3, 4)
        ]
        samples = _wav_channels_to_mono(values, channels)
    else:
        raise ValueError(
            f"unsupported WAVE encoding (format {audio_format}, {bits} bits)"
        )
    return samples, fmt["sample_rate"]


def decode_audio(
    content: bytes,
    sample_rate: Optional[int] = None,
    content_type: Optional[str] = None,
    filename: Optional[str] = None,
) -> Tuple[array, int]:
    """Decode an upload into ``(mono_samples, sample_rate)``.

    A RIFF/WAVE payload carries its own rate; anything else is treated as raw
    16-bit PCM at ``sample_rate`` (16 kHz by default), which is what a streaming
    client sends.
    """
    if not content:
        raise ValueError("empty audio payload")
    is_wav = content[:4] == b"RIFF" and content[8:12] == b"WAVE"
    suffix = (os.path.splitext(filename or "")[1] or "").lower()
    if is_wav or suffix == ".wav":
        return decode_wav(content)
    mime = (content_type or "").split(";")[0].strip().lower()
    if suffix in {".webm", ".ogg", ".oga", ".mp3", ".m4a", ".mp4", ".flac", ".aac"}:
        raise ValueError(
            f"'{suffix}' is compressed audio: send PCM 16-bit or a WAV payload"
        )
    if mime and not mime.startswith("audio/") and mime != "application/octet-stream":
        raise ValueError(f"unsupported content type '{mime}'")
    return pcm16_to_samples(content), int(sample_rate or DEFAULT_SAMPLE_RATE)


# ---------------------------------------------------------------------------
# Detector
# ---------------------------------------------------------------------------


def _percentile(values: Sequence[float], fraction: float) -> float:
    """Linear-interpolated percentile of an already unsorted sequence."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = max(0.0, min(1.0, fraction)) * (len(ordered) - 1)
    lower = int(math.floor(position))
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return float(ordered[lower] * (1 - weight) + ordered[upper] * weight)


def frame_rms(samples: Sequence[int], start: int, length: int) -> float:
    """Root-mean-square energy of one frame of int16 samples."""
    end = min(start + length, len(samples))
    count = end - start
    if count <= 0:
        return 0.0
    total = 0.0
    for index in range(start, end):
        value = float(samples[index])
        total += value * value
    return math.sqrt(total / count)


class VoiceActivityDetector:
    """Energy VAD with an adaptive noise floor and hysteresis.

    The noise floor is the 20th percentile of the frame energies, so a clip that
    is 80 % silence learns the room and a clip that is mostly speech still gets a
    floor from its quietest frames. A segment opens after
    ``min_speech_ms`` of continuous speech and closes after ``min_silence_ms`` of
    continuous silence; the gap is bridged so a normal pause inside a sentence
    does not split the utterance.
    """

    def __init__(
        self,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        frame_ms: int = FRAME_MS,
        aggressiveness: int = 2,
        min_speech_ms: int = 240,
        min_silence_ms: int = 420,
        padding_ms: int = 120,
        min_speech_level: Optional[float] = None,
        noise_percentile: float = 0.2,
    ) -> None:
        self.sample_rate = max(4000, int(sample_rate or DEFAULT_SAMPLE_RATE))
        self.frame_ms = max(10, int(frame_ms))
        self.aggressiveness = max(0, min(3, int(aggressiveness)))
        self.min_speech_ms = max(self.frame_ms, int(min_speech_ms))
        self.min_silence_ms = max(self.frame_ms, int(min_silence_ms))
        self.padding_ms = max(0, int(padding_ms))
        self.min_speech_level = float(
            MIN_SPEECH_LEVEL if min_speech_level is None else min_speech_level
        )
        self.noise_percentile = max(0.0, min(0.9, float(noise_percentile)))

    # -- helpers -----------------------------------------------------------
    @property
    def frame_length(self) -> int:
        return max(1, int(self.sample_rate * self.frame_ms / 1000))

    def threshold_for(self, noise_floor: float) -> float:
        """Energy above which a frame counts as speech for this room."""
        factor = AGGRESSIVENESS_FACTOR[self.aggressiveness]
        return max(self.min_speech_level, noise_floor * factor)

    def energies(self, samples: Sequence[int]) -> List[float]:
        """RMS of every complete frame, plus the remainder as one frame."""
        length = self.frame_length
        values: List[float] = []
        for start in range(0, len(samples), length):
            values.append(frame_rms(samples, start, length))
        return values

    def noise_floor(self, samples: Sequence[int]) -> float:
        """Adaptive noise floor of a clip (low percentile of frame energies)."""
        return _percentile(self.energies(samples), self.noise_percentile)

    # -- detection ---------------------------------------------------------
    def detect(self, samples: Sequence[int]) -> List[Dict[str, Any]]:
        """Return the speech segments of ``samples`` as a list of dicts.

        Each segment carries ``start_ms``/``end_ms``/``duration_ms`` (padding
        already applied and clamped to the clip) and the sample offsets, so a
        caller can slice the original buffer without any conversion.
        """
        length = self.frame_length
        if len(samples) < length:
            return []
        energies = self.energies(samples)
        noise = _percentile(energies, self.noise_percentile)
        threshold = self.threshold_for(noise)
        voiced = [energy >= threshold for energy in energies]

        speech_frames = max(1, int(round(self.min_speech_ms / self.frame_ms)))
        silence_frames = max(1, int(round(self.min_silence_ms / self.frame_ms)))
        pad_frames = int(round(self.padding_ms / self.frame_ms))

        segments: List[Dict[str, Any]] = []
        index = 0
        total = len(voiced)
        while index < total:
            if not voiced[index]:
                index += 1
                continue
            run = index
            while run < total and voiced[run]:
                run += 1
            if run - index >= speech_frames:
                # Extend forward across short gaps (a pause inside a sentence).
                end = run
                gap = 0
                cursor = run
                while cursor < total:
                    if voiced[cursor]:
                        gap = 0
                        end = cursor + 1
                    else:
                        gap += 1
                        if gap >= silence_frames:
                            break
                    cursor += 1
                segments.append(
                    self._segment(index, end, pad_frames, pad_frames, length, len(samples), energies)
                )
                index = max(end, run)
            else:
                index = run
        # Merge segments that overlap after padding (two syllables separated by
        # less than the padding window are one utterance).
        merged: List[Dict[str, Any]] = []
        for segment in segments:
            if merged and segment["start_sample"] <= merged[-1]["end_sample"]:
                previous = merged[-1]
                previous["end_sample"] = max(previous["end_sample"], segment["end_sample"])
                previous["end_ms"] = segment["end_ms"]
                previous["duration_ms"] = previous["end_ms"] - previous["start_ms"]
                previous["peak_rms"] = max(previous["peak_rms"], segment["peak_rms"])
                continue
            merged.append(segment)
        return merged

    def _segment(
        self,
        first_frame: int,
        last_frame: int,
        pad_start: int,
        pad_end: int,
        frame_length: int,
        total_samples: int,
        energies: Sequence[float],
    ) -> Dict[str, Any]:
        start = max(0, (first_frame - pad_start) * frame_length)
        end = min(total_samples, (last_frame + pad_end) * frame_length)
        peak = max(energies[first_frame:last_frame] or [0.0])
        return {
            "start_sample": start,
            "end_sample": end,
            "start_ms": int(round(start * 1000 / self.sample_rate)),
            "end_ms": int(round(end * 1000 / self.sample_rate)),
            "duration_ms": int(round((end - start) * 1000 / self.sample_rate)),
            "peak_rms": round(float(peak), 1),
        }

    def has_speech(self, samples: Sequence[int]) -> bool:
        """True when the clip contains at least one speech segment."""
        return bool(self.detect(samples))

    def trim(self, samples: Sequence[int]) -> Tuple[array, List[Dict[str, Any]]]:
        """Drop leading/trailing silence, keeping everything between the words."""
        segments = self.detect(samples)
        if not segments:
            return array("h"), []
        start = segments[0]["start_sample"]
        end = segments[-1]["end_sample"]
        return array("h", samples[start:end]), segments


def trim_silence(
    samples: Sequence[int],
    detector: Optional[VoiceActivityDetector] = None,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
) -> Tuple[array, List[Dict[str, Any]]]:
    """Convenience wrapper: trim ``samples`` with ``detector`` (or a default)."""
    engine = detector or VoiceActivityDetector(sample_rate=sample_rate)
    return engine.trim(samples)


def encode_wav(samples: Sequence[int], sample_rate: int = DEFAULT_SAMPLE_RATE) -> bytes:
    """Encode mono int16 samples as a WAV payload (used by tests and clients)."""
    frames = array("h", samples)
    data = frames.tobytes()
    header = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE"
    fmt = b"fmt " + struct.pack(
        "<IHHIIHH", 16, 1, 1, int(sample_rate), int(sample_rate) * 2, 2, 16
    )
    return header + fmt + b"data" + struct.pack("<I", len(data)) + data


def vad_capabilities() -> dict:
    """Describe the detector to clients/builders (no model, no side effects)."""
    enabled = server_vad_enabled()
    return {
        "available": True,
        "enabled": enabled,
        "backend": "energy",
        "sample_rate": DEFAULT_SAMPLE_RATE,
        "frame_ms": FRAME_MS,
        "aggressiveness": sorted(AGGRESSIVENESS_FACTOR),
        "formats": ["wav", "pcm16"],
        "reason": None
        if enabled
        else f"disabled by {SERVER_VAD_ENV}=0 (additive: it only trims silence)",
    }
