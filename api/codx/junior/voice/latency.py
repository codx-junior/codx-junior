"""Turn latency instrumentation for the voice conversation mode.

A phone call is judged on how long the other side takes to answer. Until this
module existed the voice turn had **no numbers at all**: the code could be fast
or slow and nothing in the deployment could tell the difference, which is why a
comparison against another speech pipeline was impossible.

The instrumentation is cheap and honest:

* :class:`TurnTimer` records monotonic marks inside one turn
  (``received`` -> ``first_token`` -> ``first_sentence`` -> ``done``) and turns
  them into milliseconds,
* :func:`has_sentence` decides when the streamed text already contains a
  complete first sentence - that is the real "time to first speech" boundary,
  because the player cannot start before it,
* :class:`VoiceLatencyStore` appends one JSON line per turn and aggregates them
  (p50/p95) for ``GET /api/voice/metrics``.

The store is deliberately a file, not a database: a deployment can read it, tail
it or delete it without a migration, and a write failure never fails a call.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

#: Records kept in the file before it is rotated (half are dropped).
MAX_RECORDS = 2000

#: Sentence terminators a model actually emits. A first sentence shorter than
#: ``MIN_SENTENCE_CHARS`` is not "speakable" (it is a "Yes." / "No." alone), so
#: it does not count as the first speech boundary.
SENTENCE_ENDINGS = ".!?…\n"
MIN_SENTENCE_CHARS = 4

#: Metric keys aggregated by :meth:`VoiceLatencyStore.summarize`.
METRIC_KEYS = (
    "stt_ms",
    "llm_first_token_ms",
    "llm_first_sentence_ms",
    "generation_ms",
    "e2e_ms",
    "tts_ttfa_ms",
)

_STORE_LOCK = threading.Lock()


def _percentile(values: List[float], fraction: float) -> Optional[float]:
    """Linear-interpolated percentile, ``None`` for an empty sample."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 1)
    position = max(0.0, min(1.0, fraction)) * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    value = ordered[lower] * (1 - weight) + ordered[upper] * weight
    return round(float(value), 1)


def has_sentence(text: Optional[str], min_chars: int = MIN_SENTENCE_CHARS) -> bool:
    """Whether ``text`` already contains a complete, speakable first sentence."""
    value = (text or "").strip()
    if len(value) < min_chars:
        return False
    for index, char in enumerate(value):
        if char in SENTENCE_ENDINGS and index + 1 >= min_chars:
            return True
    return False


class TurnTimer:
    """Monotonic marks of one voice turn."""

    def __init__(
        self,
        session_id: str = "",
        chat_id: str = "",
        message_id: str = "",
        language: str = "",
        profile: str = "",
        stt_ms: Optional[float] = None,
        client_stt_ms: Optional[float] = None,
    ) -> None:
        self.session_id = session_id
        self.chat_id = chat_id
        self.message_id = message_id
        self.language = language
        self.profile = profile
        self.stt_ms = stt_ms
        self.client_stt_ms = client_stt_ms
        self.received_at = time.monotonic()
        self._marks: Dict[str, float] = {"received": self.received_at}
        self.chars = 0
        self.interrupted = False
        self.error: Optional[str] = None

    # -- marks -------------------------------------------------------------
    def mark(self, name: str) -> float:
        """Record ``name`` once (the first occurrence wins) and return its ms."""
        if name not in self._marks:
            self._marks[name] = time.monotonic()
        return self.elapsed_ms(name)

    def elapsed_ms(self, name: str) -> Optional[float]:
        at = self._marks.get(name)
        if at is None:
            return None
        return round((at - self.received_at) * 1000, 1)

    def mark_first_token(self) -> None:
        self.mark("first_token")

    def mark_first_sentence(self) -> None:
        self.mark("first_sentence")

    def mark_done(self, chars: int = 0, interrupted: bool = False) -> None:
        self.chars = int(chars or 0)
        self.interrupted = bool(interrupted)
        self.mark("done")

    # -- output ------------------------------------------------------------
    def to_dict(self, **extra: Any) -> Dict[str, Any]:
        """Milliseconds per stage, ready to be stored or returned by the API."""
        e2e = self.elapsed_ms("done") or round(
            (time.monotonic() - self.received_at) * 1000, 1
        )
        report: Dict[str, Any] = {
            "session_id": self.session_id,
            "chat_id": self.chat_id,
            "message_id": self.message_id,
            "language": self.language,
            "profile": self.profile,
            "stt_ms": self.stt_ms if self.stt_ms is not None else self.client_stt_ms,
            "llm_first_token_ms": self.elapsed_ms("first_token"),
            "llm_first_sentence_ms": self.elapsed_ms("first_sentence"),
            "generation_ms": self.elapsed_ms("done"),
            "e2e_ms": e2e,
            "tts_ttfa_ms": None,
            "chars": self.chars,
            "interrupted": self.interrupted,
            "error": self.error,
            "at": None,
        }
        report.update(extra)
        return report


class VoiceLatencyStore:
    """Append-only JSONL store of turn latencies for one project."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @classmethod
    def for_settings(cls, settings: Any) -> "VoiceLatencyStore":
        """Resolve ``<codx_path>/voice/latency.jsonl`` for a project settings."""
        base = getattr(settings, "codx_path", None) or os.path.join(
            os.path.expanduser("~"), ".codx"
        )
        return cls(Path(base) / "voice" / "latency.jsonl")

    # -- write -------------------------------------------------------------
    def record(self, report: Dict[str, Any]) -> Dict[str, Any]:
        """Append one turn report (best effort: never breaks the call)."""
        value = dict(report or {})
        value.setdefault("at", None)
        try:
            value["at"] = value.get("at") or time.strftime(
                "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
            )
            self.path.parent.mkdir(parents=True, exist_ok=True)
            line = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            with _STORE_LOCK:
                with open(self.path, "a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
                self._rotate_if_needed()
        except Exception:  # noqa: BLE001 - telemetry must never fail a call
            logger.debug("Could not record voice latency", exc_info=True)
        return value

    def _rotate_if_needed(self) -> None:
        """Keep the file bounded: drop the oldest half when it grows too much."""
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return
        if len(lines) <= MAX_RECORDS:
            return
        keep = lines[-(MAX_RECORDS // 2) :]
        try:
            self.path.write_text("\n".join(keep) + "\n", encoding="utf-8")
        except OSError:
            logger.debug("Could not rotate the voice latency log", exc_info=True)

    # -- read --------------------------------------------------------------
    def recent(self, limit: int = 200) -> List[Dict[str, Any]]:
        """Return the newest reports (oldest first)."""
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        reports: List[Dict[str, Any]] = []
        for line in lines[-max(1, int(limit)) :]:
            line = line.strip()
            if not line:
                continue
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                reports.append(value)
        return reports

    def summarize(self, limit: int = 200) -> Dict[str, Any]:
        """Aggregate the last ``limit`` turns (p50/p95 per metric)."""
        reports = self.recent(limit)
        metrics: Dict[str, Any] = {}
        for key in METRIC_KEYS:
            values = [
                float(report[key])
                for report in reports
                if isinstance(report.get(key), (int, float))
            ]
            metrics[key] = {
                "count": len(values),
                "p50": _percentile(values, 0.5),
                "p95": _percentile(values, 0.95),
                "min": round(min(values), 1) if values else None,
                "max": round(max(values), 1) if values else None,
            }
        return {
            "turns": len(reports),
            "window": max(1, int(limit)),
            "interrupted": sum(1 for report in reports if report.get("interrupted")),
            "errors": sum(1 for report in reports if report.get("error")),
            "metrics": metrics,
            "path": str(self.path),
        }


def latency_capabilities() -> dict:
    """Describe the turn telemetry to the client."""
    return {
        "available": True,
        "metrics": list(METRIC_KEYS),
        "store": "jsonl",
        "max_records": MAX_RECORDS,
    }
