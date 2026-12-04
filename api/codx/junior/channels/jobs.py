"""Background delegation of long requests received in a Messenger channel.

A channel is a *group* conversation: while a turn runs, every other member of
the channel is blocked behind it. A short question must keep being answered in
line, but a long request (a refactor, a research, an audit) has to be handed to
a background task so the channel keeps working.

This module owns that decision and the delegation:

    * :func:`decide_background` — pure, testable heuristic that says whether a
      request is long enough to leave the channel.
    * :class:`ChannelJobStore` — durable record of every delegation, one JSON
      file per job under ``<project>/.codx/channels/jobs`` so a restart keeps
      the history and the status survives a crash.
    * :class:`ChannelJobManager` — creates the background task, writes the
      INDICATOR message into the channel (it carries the job id and the status
      and is updated in place) and keeps both in sync.
    * the worker (:func:`start_channel_job_worker`) — a daemon thread that
      claims queued jobs and runs the delegated task without blocking the
      channel.

Statuses: ``queued`` → ``running`` → ``done`` / ``error``.

Everything here is importable without a running API: the store, the heuristic
and :func:`process_next` (which accepts an injected runner) are unit-testable.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

#: Terminal statuses of a job
JOB_STATUSES = ("queued", "running", "done", "error")
#: Statuses that still need the worker
PENDING_STATUSES = ("queued",)

#: How many characters of the delegated answer are mirrored into the channel
MAX_RESULT_CHARS = int(
    os.environ.get("CODX_JUNIOR_CHANNEL_JOB_RESULT_CHARS", "1600") or 1600
)
#: Words from which a request is considered long
WORD_THRESHOLD = int(
    os.environ.get("CODX_JUNIOR_CHANNEL_BACKGROUND_WORDS", "45") or 45
)
#: Score from which a request is delegated (see :func:`decide_background`)
BACKGROUND_SCORE = 2
#: Seconds between two draining cycles of the worker
POLL_INTERVAL_SECONDS = float(
    os.environ.get("CODX_JUNIOR_CHANNEL_JOB_POLL_SECONDS", "5") or 5
)
#: Upper bound of jobs a single worker cycle runs
MAX_JOBS_PER_CYCLE = 5
#: Marker key used in ``Message.meta_data`` to render the indicator card
META_KEY = "channel_job"

#: Verbs/keywords of a request that cannot be answered in a couple of seconds
HEAVY_KEYWORDS = (
    "refactor", "refactoriza", "migra", "migración", "implementa",
    "implement", "audita", "audit", "analiza", "analyze", "research",
    "investiga", "genera", "generate", "despliega", "deploy", "diseña",
    "documenta", "revisa todo", "todos los ficheros", "todos los archivos",
    "end to end", "de punta a punta", "ejecuta los tests", "run the tests",
    "arregla", "corrige", "crea un", "crea una", "build", "compila",
    "escribe", "write", "compara", "compare",
)
#: Explicit request to work out of the channel
BACKGROUND_HINTS = (
    "en segundo plano", "segundo plano", "background", "no bloquees",
    "sin bloquear", "en background",
)


def _now() -> str:
    """Current instant as an ISO string (second resolution)."""
    return datetime.now().isoformat(timespec="seconds")


def _shorten(value: Any, max_chars: int) -> str:
    """Return *value* as text, truncated to *max_chars* with an ellipsis."""
    text = str(value or "").strip()
    if len(text) <= max_chars:
        return text
    return text[: max(0, max_chars - 1)].rstrip() + "…"


def _projects_root(codx_path: Optional[str]) -> Optional[str]:
    """Folder holding the channel job records of a project."""
    if not codx_path:
        return None
    return os.path.join(str(codx_path), ".codx", "channels", "jobs")


# ---------------------------------------------------------------------------
# Decision: answer in line or delegate?
# ---------------------------------------------------------------------------
@dataclass
class ChannelJobDecision:
    """Outcome of :func:`decide_background` with the reasons behind it."""

    background: bool = False
    score: int = 0
    words: int = 0
    reasons: List[str] = field(default_factory=list)

    def to_payload(self) -> Dict[str, Any]:
        """Serialize for the API (a client may show WHY it was delegated)."""
        return {
            "background": self.background,
            "score": self.score,
            "words": self.words,
            "reasons": list(self.reasons),
        }


def decide_background(prompt: str) -> ChannelJobDecision:
    """
    Decide whether *prompt* must be delegated to a background task.

    The heuristic is deliberately conservative: a short question is always
    answered in line, and only a request that a human would also consider
    "long" (many words, several paragraphs, a list of steps, code to work on,
    or an explicit "in the background") leaves the channel.

    Args:
        prompt: The text the user sent to the channel.

    Returns:
        A :class:`ChannelJobDecision`; ``decision.background`` is the answer.

    Example:
        >>> decide_background("thanks!").background
        False
        >>> decide_background("Refactoriza el módulo de auth y ejecuta los tests").background
        True
    """
    text = str(prompt or "").strip()
    lower = text.lower()
    words = len(text.split())
    paragraphs = [part for part in re.split(r"\n\s*\n", text) if part.strip()]
    bullets = len(re.findall(r"^\s*(?:[-*+]|\d+[.)])\s+", text, flags=re.MULTILINE))
    code_blocks = text.count("```") // 2

    score = 0
    reasons: List[str] = []

    if words >= WORD_THRESHOLD:
        score += 2
        reasons.append(f"{words} words")
    elif words >= max(1, WORD_THRESHOLD // 2):
        score += 1
        reasons.append(f"{words} words")

    if any(keyword in lower for keyword in HEAVY_KEYWORDS):
        score += 2
        reasons.append("multi-step request")

    if len(paragraphs) >= 3:
        score += 1
        reasons.append("several paragraphs")

    if bullets >= 4:
        score += 1
        reasons.append("list of steps")

    if code_blocks:
        score += 1
        reasons.append("code to work on")

    if any(hint in lower for hint in BACKGROUND_HINTS):
        score += 3
        reasons.append("asked to run in the background")

    # An empty or trivially short message can never be a long request, even if
    # it contains one of the keywords ("ok").
    if words < 3:
        score = 0
        reasons = []

    return ChannelJobDecision(
        background=score >= BACKGROUND_SCORE,
        score=score,
        words=words,
        reasons=reasons,
    )


# ---------------------------------------------------------------------------
# Durable record
# ---------------------------------------------------------------------------
@dataclass
class ChannelJob:
    """One delegated request and everything needed to resume or display it."""

    id: str = ""
    chat_id: str = ""            # the channel the request came from
    chat_name: str = ""
    codx_path: str = ""          # project the work runs against
    prompt: str = ""
    user: Optional[str] = None
    profiles: List[str] = field(default_factory=list)
    task_id: Optional[str] = None  # the delegated (background) chat
    message_id: Optional[str] = None  # the indicator message in the channel
    status: str = "queued"
    reason: str = ""
    score: int = 0
    result: str = ""
    error: str = ""
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)
    started_at: Optional[str] = None
    finished_at: Optional[str] = None

    def to_payload(self) -> Dict[str, Any]:
        """Serialize the job for the API and for the indicator message."""
        return {
            "id": self.id,
            "chat_id": self.chat_id,
            "chat_name": self.chat_name,
            "task_id": self.task_id,
            "message_id": self.message_id,
            "status": self.status,
            "prompt": self.prompt,
            "user": self.user,
            "profiles": list(self.profiles or []),
            "reason": self.reason,
            "score": self.score,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "done": self.status in ("done", "error"),
        }

    def to_dict(self) -> Dict[str, Any]:
        """Full record, as persisted on disk."""
        payload = self.to_payload()
        payload["codx_path"] = self.codx_path
        return payload

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ChannelJob":
        """Rebuild a job from its persisted form (unknown keys ignored)."""
        known = {name for name in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{key: value for key, value in (data or {}).items() if key in known})


class ChannelJobStore:
    """
    Durable, one-file-per-job store of a project's channel delegations.

    The write is atomic (temporary file + ``os.replace``), so a crash while
    saving never leaves a half JSON that would make the job unreadable.
    """

    def __init__(self, codx_path: Optional[str]) -> None:
        self.codx_path = codx_path
        self.folder = _projects_root(codx_path)
        self._lock = threading.Lock()

    # -- paths ------------------------------------------------------------
    @property
    def enabled(self) -> bool:
        """Whether the store has a project folder to write to."""
        return bool(self.folder)

    def _path(self, job_id: str) -> str:
        """Absolute path of the JSON file of *job_id*."""
        return os.path.join(self.folder or "", f"{job_id}.json")

    def _ensure_folder(self) -> None:
        """Create the store folder on demand."""
        if self.folder and not os.path.isdir(self.folder):
            os.makedirs(self.folder, exist_ok=True)

    # -- writes -----------------------------------------------------------
    def save(self, job: ChannelJob) -> ChannelJob:
        """Persist *job* (creating the folder when needed)."""
        job.updated_at = _now()
        if not self.enabled:
            return job
        with self._lock:
            self._ensure_folder()
            path = self._path(job.id)
            tmp = f"{path}.{uuid.uuid4().hex[:6]}.tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(job.to_dict(), fh, indent=2, ensure_ascii=False)
                os.replace(tmp, path)
            finally:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:  # pragma: no cover - best effort
                        pass
        return job

    def create(self, **kwargs: Any) -> ChannelJob:
        """Build, persist and return a new job."""
        job = ChannelJob(**kwargs)
        job.id = job.id or uuid.uuid4().hex[:12]
        job.profiles = list(job.profiles or [])
        job.created_at = job.created_at or _now()
        return self.save(job)

    # -- reads ------------------------------------------------------------
    def get(self, job_id: str) -> Optional[ChannelJob]:
        """Return the job with *job_id*, or ``None``."""
        if not self.enabled or not job_id:
            return None
        path = self._path(job_id)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return ChannelJob.from_dict(json.load(fh))
        except Exception as ex:  # noqa: BLE001 - a broken file must not crash
            logger.warning("channel job '%s' unreadable: %s", job_id, ex)
            return None

    def list(self, chat_id: Optional[str] = None, limit: int = 50) -> List[ChannelJob]:
        """Jobs of one channel (or of the whole project), newest first."""
        if not self.enabled or not (self.folder and os.path.isdir(self.folder)):
            return []
        jobs: List[ChannelJob] = []
        for name in os.listdir(self.folder):
            if not name.endswith(".json"):
                continue
            job = self.get(name[:-5])
            if job is None:
                continue
            if chat_id and job.chat_id != chat_id:
                continue
            jobs.append(job)
        jobs.sort(key=lambda item: item.created_at, reverse=True)
        return jobs[: max(1, limit)]

    def claim_next(self) -> Optional[ChannelJob]:
        """Return the oldest queued job already moved to ``running``."""
        queued = [job for job in self.list(limit=200) if job.status in PENDING_STATUSES]
        if not queued:
            return None
        job = sorted(queued, key=lambda item: item.created_at)[0]
        job.status = "running"
        job.started_at = _now()
        return self.save(job)

    # -- transitions ------------------------------------------------------
    def finish(self, job: ChannelJob, result: str = "") -> ChannelJob:
        """Mark *job* as done with its final answer."""
        job.status = "done"
        job.result = str(result or "")
        job.error = ""
        job.finished_at = _now()
        return self.save(job)

    def fail(self, job: ChannelJob, error: Any) -> ChannelJob:
        """Mark *job* as failed with the reason."""
        job.status = "error"
        job.error = _shorten(error, 2000)
        job.finished_at = _now()
        return self.save(job)


# ---------------------------------------------------------------------------
# Indicator message in the channel
# ---------------------------------------------------------------------------
STATUS_ICONS = {"queued": "⏳", "running": "🔄", "done": "✅", "error": "⚠️"}
STATUS_LABELS = {
    "queued": "queued",
    "running": "in progress",
    "done": "finished",
    "error": "failed",
}


def render_indicator(job: ChannelJob) -> str:
    """
    Markdown body of the indicator message of *job*.

    The message is deliberately COMPACT: it is the durable anchor of the job in
    the channel (icon + id + status + a link to the delegated task), and the
    client renders the rich card from ``meta_data.channel_job`` (the prompt,
    the result and the error). Keeping the body short is what lets the same
    message be updated in place at every status change without repeating the
    answer twice on screen.

    Args:
        job: The job to render.

    Returns:
        The markdown content of the indicator message.
    """
    icon = STATUS_ICONS.get(job.status, "⏳")
    label = STATUS_LABELS.get(job.status, job.status)
    lines = [f"{icon} **Background task `{job.id}`** — {label}"]
    if job.task_id:
        chat_name = _shorten(job.chat_name or "background task", 40).replace("/", " ")
        lines.append(
            f"[Open the task](/chats/{job.task_id}/{chat_name}) · "
            f"_the channel keeps working meanwhile_"
        )
    if job.status == "error" and job.error:
        lines.append(f"**Error:** {_shorten(job.error, 300)}")
    return "\n".join(lines)


class ChannelJobManager:
    """
    Delegate a channel request to a background task and keep the channel told.

    Args:
        chat_manager: The project chat manager holding the channel.
        settings: The project settings (used for ``codx_path`` and profiles).
    """

    def __init__(self, chat_manager: Any, *, settings: Any = None) -> None:
        self.chat_manager = chat_manager
        self.settings = settings
        codx_path = (
            getattr(settings, "codx_path", None)
            or getattr(settings, "project_path", None)
            if settings is not None
            else None
        )
        self.store = ChannelJobStore(codx_path)

    # -- chat helpers -----------------------------------------------------
    def _chat(self, chat_id: str) -> Any:
        """Load a chat by id (``None`` when it disappeared)."""
        if not chat_id:
            return None
        try:
            return self.chat_manager.find_by_id(chat_id=chat_id)
        except Exception as ex:  # noqa: BLE001
            logger.warning("channel jobs: cannot load chat '%s': %s", chat_id, ex)
            return None

    def _save_indicator(self, job: ChannelJob, *, update: bool) -> None:
        """Create or update the indicator message of *job* in its channel."""
        from codx.junior.db import Message

        chat = self._chat(job.chat_id)
        if chat is None:
            return
        content = render_indicator(job)
        meta_data = {META_KEY: job.to_payload()}
        try:
            if update and job.message_id:
                message = next(
                    (
                        item
                        for item in (chat.messages or [])
                        if getattr(item, "doc_id", None) == job.message_id
                    ),
                    None,
                )
                if message is not None:
                    message.content = content
                    message.meta_data = meta_data
                    self.chat_manager.update_message(chat=chat, message=message)
                    return
            message = Message(
                doc_id=str(uuid.uuid4()),
                role="assistant",
                content=content,
                meta_data=meta_data,
                user=job.user,
            )
            self.chat_manager.add_message(chat=chat, message=message)
            job.message_id = message.doc_id
            self.store.save(job)
        except Exception as ex:  # noqa: BLE001 - never break the channel
            logger.exception("channel jobs: cannot write the indicator: %s", ex)

    def sync_indicator(self, job: ChannelJob) -> None:
        """Refresh the status card of *job* in its channel."""
        self._save_indicator(job, update=True)

    # -- delegation -------------------------------------------------------
    def submit(
        self,
        chat: Any,
        prompt: str,
        *,
        user: Optional[str] = None,
        decision: Optional[ChannelJobDecision] = None,
        force: Optional[bool] = None,
    ) -> Tuple[str, Optional[ChannelJob]]:
        """
        Answer in line or delegate *prompt* to a background task.

        Args:
            chat: The channel chat the request came from.
            prompt: Text of the user request.
            user: Author of the request (for the record and the message).
            decision: Pre-computed decision (mainly for tests).
            force: Force the mode instead of using the heuristic.

        Returns:
            ``("inline", None)`` when the channel answers the request itself,
            ``("background", job)`` when the work was delegated.
        """
        decision = decision or decide_background(prompt)
        background = decision.background if force is None else bool(force)
        if not background:
            return "inline", None

        profiles = [
            str(name)
            for name in (getattr(chat, "profiles", None) or [])
            if str(name).strip()
        ]
        job = self.store.create(
            chat_id=str(getattr(chat, "id", "") or ""),
            chat_name=str(getattr(chat, "name", "") or ""),
            codx_path=str(getattr(self.store, "codx_path", "") or ""),
            prompt=str(prompt or ""),
            user=user,
            profiles=profiles,
            reason=", ".join(decision.reasons),
            score=decision.score,
            status="queued",
        )
        self._save_indicator(job, update=False)
        logger.info(
            "channel jobs: delegated '%s' to job %s (%s)",
            _shorten(prompt, 60), job.id, job.reason,
        )
        return "background", job

    def jobs(self, chat_id: str, limit: int = 50) -> List[ChannelJob]:
        """Delegations of one channel (newest first)."""
        return self.store.list(chat_id=chat_id, limit=limit)

    def job(self, chat_id: str, job_id: str) -> Optional[ChannelJob]:
        """One delegation of *chat_id*, or ``None`` when it does not belong."""
        job = self.store.get(job_id)
        if job is None or (chat_id and job.chat_id != chat_id):
            return None
        return job


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------
def _session_for(job: ChannelJob):
    """Build the project session the delegated task runs in."""
    from codx.junior.engine import CODXJuniorSession

    return CODXJuniorSession(codx_path=job.codx_path)


def _last_answer(chat: Any) -> str:
    """Final assistant answer of a chat (last non empty assistant message)."""
    for message in reversed(list(getattr(chat, "messages", None) or [])):
        if str(getattr(message, "role", "")) != "assistant":
            continue
        content = str(getattr(message, "content", "") or "").strip()
        if content:
            return content
    return ""


def _create_task(session: Any, job: ChannelJob) -> Optional[str]:
    """Create the background task card of *job*; return its chat id."""
    name = _shorten(job.prompt.splitlines()[0] if job.prompt else "Channel request", 70)
    description = (
        "## Background task delegated from a Messenger channel\n\n"
        f"Channel: `{job.chat_name or job.chat_id}`\n\n"
        f"Requested by: `{job.user or 'user'}`\n\n"
        f"Job: `{job.id}`\n\n"
        "## Request\n\n"
        f"{job.prompt}\n\n"
        "## Done when\n\n"
        "The request is answered with the concrete result, and the answer is "
        "left in this chat so the channel can read it."
    )
    task = session.get_task_manager().create_task(
        name=name or "Channel request",
        description=description,
        content=job.prompt,
        profiles=list(job.profiles or []) or None,
        parent_id=job.chat_id,
        tags=["channel-background"],
        user=job.user,
    )
    return str(getattr(task, "id", "") or "") or None


def run_job(
    job: ChannelJob,
    store: ChannelJobStore,
    *,
    session_factory: Optional[Callable[[ChannelJob], Any]] = None,
) -> ChannelJob:
    """
    Execute one delegated job: create/append the task, run the turn, record it.

    The work happens in the delegated chat, never in the channel, so the
    channel stays responsive. When the task cannot be created the request is
    answered in the channel chat itself (still in the background thread).

    Args:
        job: The claimed job (status ``running``).
        store: The store the job is persisted in.
        session_factory: Override of :func:`_session_for` (tests).

    Returns:
        The updated job.
    """
    factory = session_factory or _session_for
    try:
        session = factory(job)
        target_id = job.task_id
        if not target_id:
            try:
                target_id = _create_task(session, job)
            except Exception as ex:  # noqa: BLE001 - fall back to the channel
                logger.warning(
                    "channel job %s: cannot create the task (%s), answering in "
                    "the channel chat", job.id, ex,
                )
                target_id = job.chat_id
            job.task_id = target_id
            store.save(job)

        asyncio.run(session.chat_with_project(chat_id=target_id))

        answer = ""
        try:
            answer = _last_answer(session.find_chat(chat_id=target_id, owner_project_id=None))
        except Exception as ex:  # noqa: BLE001
            logger.debug("channel job %s: cannot read the answer: %s", job.id, ex)
        return store.finish(job, _shorten(answer, MAX_RESULT_CHARS))
    except Exception as ex:  # noqa: BLE001 - a job never kills the worker
        logger.exception("channel job %s failed: %s", job.id, ex)
        return store.fail(job, ex)


def process_next(
    store: Optional[ChannelJobStore] = None,
    *,
    codx_path: Optional[str] = None,
    runner: Optional[Callable[[ChannelJob], ChannelJob]] = None,
) -> Optional[ChannelJob]:
    """
    Claim and run ONE queued job, then refresh its indicator card.

    Args:
        store: The store to drain (a new one is built from *codx_path*).
        codx_path: Project folder, when *store* is not given.
        runner: Override of :func:`run_job` (tests run without an AI model).

    Returns:
        The finished job, or ``None`` when there was nothing to do.
    """
    store = store or ChannelJobStore(codx_path)
    job = store.claim_next()
    if job is None:
        return None
    run = runner or (lambda item: run_job(item, store))
    finished = run(job)

    # Mirror the terminal status into the channel indicator.
    try:
        from codx.junior.chat_manager import ChatManager
        from codx.junior.project.project_discover import find_all_projects

        for settings in find_all_projects().values():
            if str(getattr(settings, "codx_path", "") or "") != job.codx_path:
                continue
            manager = ChannelJobManager(
                ChatManager(settings=settings), settings=settings
            )
            manager.sync_indicator(finished)
            break
    except Exception as ex:  # noqa: BLE001 - the card is best effort
        logger.debug("channel job %s: indicator not updated: %s", finished.id, ex)
    return finished


# ---------------------------------------------------------------------------
# Worker thread (wired from codx.junior.background)
# ---------------------------------------------------------------------------
_THREAD_LOCK = threading.Lock()
_thread: Optional[threading.Thread] = None
_stop_event: Optional[threading.Event] = None


def _worker_loop(stop_event: threading.Event) -> None:
    """Drain every project's channel job queue until asked to stop."""
    logger.info("Channel job worker started")
    while not stop_event.is_set():
        try:
            from codx.junior.project.project_discover import find_all_projects

            for settings in list(find_all_projects().values()):
                codx_path = str(getattr(settings, "codx_path", "") or "")
                if not codx_path:
                    continue
                store = ChannelJobStore(codx_path)
                for _ in range(MAX_JOBS_PER_CYCLE):
                    if stop_event.is_set():
                        break
                    if process_next(store) is None:
                        break
        except Exception as ex:  # noqa: BLE001 - never kill the worker
            logger.warning("Channel job worker cycle failed: %s", ex)
        stop_event.wait(POLL_INTERVAL_SECONDS)
    logger.info("Channel job worker stopped")


def start_channel_job_worker(stop_event: Optional[threading.Event] = None) -> None:
    """Start the background worker (idempotent)."""
    global _thread, _stop_event
    with _THREAD_LOCK:
        if _thread is not None and _thread.is_alive():
            return
        event = stop_event or threading.Event()
        _stop_event = event
        _thread = threading.Thread(
            target=_worker_loop, args=(event,), name="ChannelJobWorker", daemon=True
        )
        _thread.start()


def stop_channel_job_worker() -> None:
    """Stop the worker thread; safe when it was never started."""
    global _thread, _stop_event
    with _THREAD_LOCK:
        thread, event = _thread, _stop_event
        _thread, _stop_event = None, None
    if event is not None:
        event.set()
    if thread is not None and thread.is_alive():
        thread.join(timeout=5.0)
    if thread is not None:
        logger.info("Channel job worker stopped")


# Made with ❤️ by codx-junior
