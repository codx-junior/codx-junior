import os
import time
import logging
import asyncio
from threading import Lock
from typing import Dict, Set

from datetime import datetime, timedelta

from codx.junior.events.event_manager import EventManager
from codx.junior.knowledge.knowledge_manager import Knowledge
from codx.junior.globals import (
  MAX_OUTDATED_TIME_TO_PROCESS_FILE_CHANGE_IN_SECS,
  MAX_OUTDATED_TIME_TO_PROVESS_FILE_MENTIONS_IN_SECS,
  CODX_JUNIOR_API_BACKGROUND
)
from codx.junior.mentions.mention_manager import MentionManager
from codx.junior.profiling.profiler import profile_function
from codx.junior.wiki.wiki_manager import WikiManager

from codx.junior.whisper.audio_manager import AudioManager

from langchain_core.documents import Document

from codx.junior.metrics.codx_junior_metrics import CODXJuniorMetrics

logger = logging.getLogger(__name__)

#: Upper bound of files handled by one project check. A brand new knowledge
#: index can hold thousands of files; indexing all of them in one burst pins a
#: core and the disk. The next check continues with the remaining files.
try:
    MAX_FILES_PER_CHECK = max(
        1, int(os.environ.get("CODX_JUNIOR_MAX_FILES_PER_CHECK", "200") or 200)
    )
except (TypeError, ValueError):
    MAX_FILES_PER_CHECK = 200

#: A file that produced no documents is not retried on every cycle: some files
#: (binaries, unsupported formats) never produce a document, and without this
#: cache they would be selected first forever and starve the rest of the tree.
try:
    EMPTY_INDEX_RETRY_SECONDS = max(
        1,
        int(os.environ.get("CODX_JUNIOR_EMPTY_INDEX_RETRY_SECONDS", "3600") or 3600),
    )
except (TypeError, ValueError):
    EMPTY_INDEX_RETRY_SECONDS = 3600

#: Detecting deleted documents means stat of every indexed source. One pass an
#: hour is enough to keep the index clean and avoids adding that cost to every
#: project check.
try:
    CLEANUP_INTERVAL_SECONDS = max(
        0,
        int(os.environ.get("CODX_JUNIOR_KNOWLEDGE_CLEANUP_INTERVAL_SECONDS", "3600") or 3600),
    )
except (TypeError, ValueError):
    CLEANUP_INTERVAL_SECONDS = 3600

#: Do not index a file that was written in the last N seconds: an editor or an
#: agent may still be writing it. Mentions are checked before this delay, so a
#: recent change is still noticed by the mention pipeline.
try:
    INDEX_QUIET_SECONDS = max(
        0,
        int(os.environ.get("CODX_JUNIOR_INDEX_QUIET_SECONDS", "600") or 600),
    )
except (TypeError, ValueError):
    INDEX_QUIET_SECONDS = 600

#: How many files of one project may be indexed concurrently. The indexer is
#: mostly embedding/IO bound; letting 200 files run at once produces a burst of
#: database writes instead of a steady stream.
try:
    MAX_CONCURRENT_FILE_INDEXING = max(
        1,
        int(os.environ.get("CODX_JUNIOR_MAX_CONCURRENT_FILE_INDEXING", "8") or 8),
    )
except (TypeError, ValueError):
    MAX_CONCURRENT_FILE_INDEXING = 8
_EMPTY_INDEX_CACHE: Dict[str, float] = {}
_EMPTY_INDEX_LOCK = Lock()


def _project_cache_key(settings) -> str:
    """Stable key used by the per-project caches in this module."""
    return str(
        getattr(settings, "project_id", None)
        or getattr(settings, "codx_path", None)
        or getattr(settings, "abs_project_path", None)
        or getattr(settings, "project_name", "unknown")
    )


def _source_paths(sources) -> Set[str]:
    """Return the known source paths of a ``get_all_sources`` result."""
    if not sources:
        return set()
    if isinstance(sources, dict):
        return set(sources.keys())
    return {str(source) for source in sources}


def _recently_produced_no_documents(project_key: str, file_path: str) -> bool:
    """Return True while a failed source is in its retry cooldown."""
    key = f"{project_key}:{file_path}"
    with _EMPTY_INDEX_LOCK:
        failed_at = _EMPTY_INDEX_CACHE.get(key)
        if failed_at is None:
            return False
        if (time.time() - failed_at) >= EMPTY_INDEX_RETRY_SECONDS:
            _EMPTY_INDEX_CACHE.pop(key, None)
            return False
        return True


def _mark_no_documents(project_key: str, file_path: str) -> None:
    """Remember that a source produced no documents."""
    with _EMPTY_INDEX_LOCK:
        _EMPTY_INDEX_CACHE[f"{project_key}:{file_path}"] = time.time()


def _mtime(file_path: str) -> float:
    """Return a file mtime, or 0 when it disappeared."""
    try:
        return os.stat(file_path).st_mtime
    except OSError:
        return 0.0


def _age_seconds(file_path: str, now: float) -> float:
    """Return how long ago a file was modified (a missing file is very old)."""
    mtime = _mtime(file_path)
    if mtime <= 0:
        return float("inf")
    return max(0.0, now - mtime)

class ChangeManager:
    def __init__(self, settings, event_manager=None):
        self.settings = settings
        if not event_manager:
            event_manager = EventManager(codx_path=settings.codx_path)
        self.event_manager = event_manager
        self.mention_manager = MentionManager(settings=settings, event_manager=event_manager)
        self.knowledge = Knowledge(settings=self.settings)
        self.wiki_manager = WikiManager(settings=settings)
        self.audio_manager = AudioManager()
        self._last_cleanup_at = 0.0

    @classmethod
    async def check_mentions_on_all_projects(cls, all_projects):
        tasks = []
        for project in all_projects:
            try:
                change_manager = ChangeManager(settings=project)

                getter = getattr(
                    change_manager.knowledge, "get_all_sources_metadata", None
                )
                current_sources_and_updates = (
                    getter()
                    if callable(getter)
                    else change_manager.knowledge.get_db().get_all_sources()
                )
                project_changes, _ = change_manager.knowledge.detect_changes(current_sources_and_updates)
        
                recent_files = [
                    file_path for file_path in project_changes
                    if int(time.time()) - os.stat(file_path).st_mtime < MAX_OUTDATED_TIME_TO_PROVESS_FILE_MENTIONS_IN_SECS
                ]
                logger.info("MENTION CHECKS: %s: %s", project.project_name, recent_files)
                for file_path in recent_files:
                    tasks.append(change_manager.process_project_mentions(file_path=file_path))
            except Exception as ex:
                logger.error("Error checking mentions for %s: %s", project.project_name, ex)
        await asyncio.gather(*tasks)

    async def process_project_changes(self) -> int:
        """
        Check one project and index the files that changed.

        Returns:
            Number of files that were indexed by this call. ``0`` means there
            was nothing to do, which is the normal case for an idle project.
        """
        getter = getattr(self.knowledge, "get_all_sources_metadata", None)
        current_sources = (
            getter()
            if callable(getter)
            else self.knowledge.get_db().get_all_sources()
        )
        new_files, _ = self.knowledge.detect_changes(current_sources)

        # Mentions are a short-lived signal: only files modified inside the
        # mention window are worth checking. The old code checked *every* new
        # file, which on a cold index means every file in the repository.
        mention_files = [
            file_path for file_path in new_files
            if (int(time.time()) - int(_mtime(file_path)))
            < MAX_OUTDATED_TIME_TO_PROVESS_FILE_MENTIONS_IN_SECS
        ]
        if mention_files:
            await asyncio.gather(*[
                self.process_project_mentions(file_path=file_path)
                for file_path in mention_files
            ])

        if not self.settings.watching:
            return 0

        # Drop indexed documents whose files disappeared. This stats every
        # source, so it runs periodically rather than on every check.
        now = time.time()
        last_cleanup = float(getattr(self, "_last_cleanup_at", 0.0) or 0.0)
        if CLEANUP_INTERVAL_SECONDS <= 0 or (now - last_cleanup) >= CLEANUP_INTERVAL_SECONDS:
            self.knowledge.clean_deleted_documents()
            self._last_cleanup_at = now

        known_sources = _source_paths(current_sources)
        project_key = _project_cache_key(self.settings)

        # A file that is not in the index is new even if it is old: it is not
        # subject to the one-hour update window. Both new and updated files
        # still wait for the quiet window (a file may be half written).
        now = time.time()
        brand_new = [
            file_path for file_path in new_files
            if file_path not in known_sources
            and _age_seconds(file_path, now) >= INDEX_QUIET_SECONDS
            and not _recently_produced_no_documents(project_key, file_path)
        ]
        updated = [
            file_path for file_path in new_files
            if file_path in known_sources
            and INDEX_QUIET_SECONDS
            <= _age_seconds(file_path, now)
            < MAX_OUTDATED_TIME_TO_PROCESS_FILE_CHANGE_IN_SECS
        ]

        # Do not sort here: it would stat every new file a second time. Files
        # that keep producing no documents are filtered by the per-project
        # cooldown above, so a capped batch still makes progress. Updates get
        # the first slots so a long initial backfill cannot starve them.
        files_to_index = updated + brand_new[: max(0, MAX_FILES_PER_CHECK - len(updated))]
        files_to_index = files_to_index[:MAX_FILES_PER_CHECK]

        if not files_to_index:
            return 0

        logger.info(
            "Checking project %s - %d file(s) to index (new=%d, updated=%d)",
            self.settings.project_name,
            len(files_to_index),
            len(brand_new),
            len(updated),
        )

        # Quality guardians: coalesce these file changes and run the fast lane
        # (deterministic checks) after the project is quiet. The scheduler is a
        # best-effort side channel: a missing linter or a broken guardian must
        # never stop knowledge indexing.
        try:
            from codx.junior.quality.guardians.triggers import schedule_guardian_run

            schedule_guardian_run(
                self.settings,
                files=files_to_index,
                reason="file-change",
            )
        except Exception as ex:  # pragma: no cover - defensive
            logger.warning("Could not schedule quality guardian checks: %s", ex)

        limiter = asyncio.Semaphore(MAX_CONCURRENT_FILE_INDEXING)

        async def index_one(file_path: str) -> bool:
            async with limiter:
                return await self.process_project_change(file_path=file_path)

        tasks = [index_one(file_path) for file_path in files_to_index]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        indexed = 0
        for file_path, result in zip(files_to_index, results):
            if isinstance(result, BaseException):
                logger.error(
                    "Error indexing %s: %s", file_path, result
                )
                continue
            if result:
                indexed += 1
            else:
                # Some files never produce a document (binary, unsupported
                # format). Do not select them first on every cycle.
                _mark_no_documents(project_key, file_path)
        return indexed

    async def process_project_mentions(self, file_path: str):
        # logger.info("Processing mention check: %s", file_path)
        await self.mention_manager.check_file_for_mentions(file_path=file_path)

    async def process_project_change(self, file_path: str) -> bool:
        logger.info(f"[process_project_changes] Processing file changes {file_path}")
        is_media_file = self.audio_manager.is_valid_media_file(file_path=file_path)
        logger.info(f"Reload knowledge file {file_path} - is media: {is_media_file}")    
        if is_media_file:
            logger.info(f"Converting media file {file_path}")
            transcript_info = self.audio_manager.transcribe_from_file(file_path=file_path)
            self.knowledge.get_db().index_documents(documents=[Document(page_content="", metadata={
              "source": file_path,
              "language": file_path.split(".")[-1],
              "type": "audio"
            })])
            if not transcript_info["is_new"]:
                return False
            file_path = transcript_info["transcript_file_path"]

        # ``reload_path`` is async: the old fire-and-forget call built a
        # coroutine and never ran it, so the index stayed empty and the next
        # cycle treated the whole repository as new again.
        indexed = await self.knowledge.reload_path(path=file_path)
        self.event_manager.send_knowled_event(type="loaded", file_path=file_path)
        
        if self.settings.project_wiki:
            try:
                # Do not regenerate documentation on every save. The scheduler
                # waits for a quiet period (60s by default) and then updates only
                # the files that changed. See wiki/scheduler.py.
                from codx.junior.wiki.scheduler import schedule_wiki_update

                scheduled = schedule_wiki_update(
                    self.settings,
                    files=[file_path],
                    reason="file-change",
                )
                if not scheduled:
                    logger.debug(
                        "Wiki auto-update disabled for %s", self.settings.project_name
                    )
            except Exception as ex:
                logger.exception(f"Error scheduling wiki changes for file {file_path}", ex)

        # Keep the project atlas warm without blocking the change pipeline. The
        # atlas also refreshes itself before a query, so this is latency
        # optimisation, not correctness.
        try:
            from codx.junior.atlas.curator import schedule_atlas_refresh

            schedule_atlas_refresh(self.settings, files=[file_path])
        except Exception as ex:
            logger.debug("Error scheduling atlas refresh for %s: %s", file_path, ex)

        # The file tree changed: the structure tools must not serve a stale
        # in-memory inventory.
        try:
            from codx.junior.tools.project_tools import invalidate_project_files_cache

            invalidate_project_files_cache(self.settings)
        except Exception as ex:
            logger.debug("Error invalidating project file cache: %s", ex)

        return bool(indexed)

    def update_project_metrics(self):
        metrics_manager = CODXJuniorMetrics(settings=self.settings)
        self.metrics = metrics_manager.project_metrics()