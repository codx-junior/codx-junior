"""
File persistence for companies.

Storage layout (one folder per company, mirroring ``.codx`` projects)::

    <companies_root>/<company_id>/company.json   # the Company document
    <companies_root>/<company_id>/journal.jsonl  # append-only event journal
    <companies_root>/<company_id>/logo.png       # brand asset (optional)

Project-owned documents
-----------------------
A company document that **belongs to a project** (``Company.project_path``) is
stored inside that project instead of the global root::

    <project>/.codx/company/<company_id>/company.json

The project is the root of the product, so its content (teams, missions,
spaces, journal) travels with the project: ``git clone``, backup or move the
project folder and its company content goes with it. The mapping lives in
``<companies_root>/_owners.json`` so a document can be located from its id
alone, before any document is read.

Why one folder per company
--------------------------
* The id (not the name) is the folder name, so renaming a company never moves
  files or breaks references.
* Deleting a company is deleting one folder: there are no orphan rows.
* The journal is append-only and line-delimited, so a crash cannot corrupt the
  events already written and a human can read the history with ``tail``.

Concurrency
-----------
Writes are atomic (temp file + ``os.replace``) and each company has a file lock
(``fcntl.flock`` on POSIX, a process-local lock elsewhere). The autopilot and
the API therefore cannot interleave a read-modify-write on the same document.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import threading

from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional

from .models import Company, CompanyEvent, new_id, now_iso

logger = logging.getLogger(__name__)

COMPANY_FILE = "company.json"
JOURNAL_FILE = "journal.jsonl"

#: Base name of the logo file kept next to the document. The extension follows
#: the image type, so the folder stays readable (``logo.png``, ``logo.svg``).
LOGO_BASENAME = "logo"

#: Extensions a stored logo file may use.
LOGO_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg")

#: Index file mapping a project-owned company id to its project root.
OWNERS_FILE = "_owners.json"

#: Folder inside a project that holds its company documents.
PROJECT_COMPANY_FOLDER = os.path.join(".codx", "company")

#: Environment variable that overrides the companies root (tests, containers).
COMPANIES_PATH_ENV = "CODX_JUNIOR_COMPANIES_PATH"

#: Default root, next to the other global codx-junior data folders.
DEFAULT_COMPANIES_PATH = "/home/codx-junior/companies"

#: Maximum number of journal entries kept in memory when a caller asks for all.
MAX_JOURNAL_ENTRIES = 5000

try:  # POSIX file locks; fall back to thread locks on other platforms.
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX
    fcntl = None  # type: ignore[assignment]


class CompanyStoreError(RuntimeError):
    """Raised when a company document cannot be read or written."""


class CompanyNotFound(CompanyStoreError):
    """The requested company id does not exist."""


def get_companies_root() -> str:
    """
    Resolve the root folder of every company.

    Resolution order: ``CODX_JUNIOR_COMPANIES_PATH``, the
    ``codx.junior.globals`` override when available, then
    :data:`DEFAULT_COMPANIES_PATH`.

    Returns:
        Absolute path of the companies root.
    """
    configured = os.environ.get(COMPANIES_PATH_ENV)
    if configured:
        return os.path.abspath(os.path.expanduser(configured))
    try:
        from codx.junior.globals import CODX_JUNIOR_COMPANIES_PATH

        if CODX_JUNIOR_COMPANIES_PATH:
            return os.path.abspath(os.path.expanduser(CODX_JUNIOR_COMPANIES_PATH))
    except Exception:  # pragma: no cover - import guard
        pass
    return DEFAULT_COMPANIES_PATH


def _atomic_write(path: str, content: str) -> None:
    """
    Write *content* to *path* atomically.

    A crash either leaves the previous file untouched or the complete new one,
    never a half-written JSON document.

    Args:
        path: Destination path.
        content: Full file content.

    Raises:
        OSError: If the file cannot be written.
    """
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".company-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            tmp_file.write(content)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


class CompanyStore:
    """
    Read/write companies and their journals.

    Args:
        root_path: Companies root. Defaults to :func:`get_companies_root`.
    """

    def __init__(self, root_path: Optional[str] = None):
        self.root_path = os.path.abspath(
            os.path.expanduser(root_path or get_companies_root())
        )
        self._locks: Dict[str, threading.RLock] = {}
        self._locks_guard = threading.Lock()
        self._owners_cache: Optional[Dict[str, str]] = None
        self._owners_stamp: Optional[tuple] = None

    # -- project ownership -------------------------------------------------

    @property
    def owners_path(self) -> str:
        """Path of the ``_owners.json`` index (id -> project root)."""
        return os.path.join(self.root_path, OWNERS_FILE)

    def _owners(self) -> Dict[str, str]:
        """
        Return the ``company id -> project root`` index.

        The file is cached by ``(mtime, size)`` so the resolution of a company
        folder does not re-read the index on every call, while a concurrent
        writer (another API worker) is still picked up.
        """
        try:
            stat = os.stat(self.owners_path)
            stamp = (stat.st_mtime, stat.st_size)
        except OSError:
            self._owners_cache = {}
            self._owners_stamp = None
            return {}
        if self._owners_cache is not None and stamp == self._owners_stamp:
            return self._owners_cache
        try:
            with open(self.owners_path, "r", encoding="utf-8") as owners_file:
                payload = json.load(owners_file)
            index = {
                str(key): os.path.abspath(os.path.expanduser(str(value)))
                for key, value in (payload or {}).items()
                if key and value
            }
        except Exception as ex:  # pragma: no cover - defensive
            logger.warning("Company: unreadable owners index: %s", ex)
            index = {}
        self._owners_cache = index
        self._owners_stamp = stamp
        return index

    def _write_owners(self, index: Dict[str, str]) -> None:
        """Persist the owners index atomically."""
        try:
            _atomic_write(
                self.owners_path,
                json.dumps(index, indent=2, sort_keys=True, ensure_ascii=False),
            )
        except OSError as ex:
            raise CompanyStoreError(f"Owners index could not be saved: {ex}") from ex
        self._owners_cache = dict(index)
        try:
            stat = os.stat(self.owners_path)
            self._owners_stamp = (stat.st_mtime, stat.st_size)
        except OSError:  # pragma: no cover - defensive
            self._owners_stamp = None

    def owner_of(self, company_id: str) -> str:
        """Return the project root that owns *company_id* (empty when global)."""
        return self._owners().get((company_id or "").strip(), "")

    def register_owner(self, company_id: str, project_path: str) -> str:
        """
        Bind a company document to the project that owns it.

        Args:
            company_id: Company id.
            project_path: Root folder of the owning project.

        Returns:
            The folder the document will be stored in.
        """
        company_id = (company_id or "").strip()
        if not company_id or not project_path:
            return self.company_dir(company_id)
        project_root = os.path.abspath(os.path.expanduser(project_path))
        index = dict(self._owners())
        if index.get(company_id) != project_root:
            index[company_id] = project_root
            self._write_owners(index)
        return self.company_dir(company_id)

    def forget_owner(self, company_id: str) -> None:
        """Drop the ownership binding of a company document."""
        company_id = (company_id or "").strip()
        index = dict(self._owners())
        if company_id and company_id in index:
            index.pop(company_id)
            self._write_owners(index)

    def owned_ids(self) -> List[str]:
        """Return every company id bound to a project."""
        return sorted(self._owners().keys())

    def owner_of_project(self, project_id: str) -> Optional[Company]:
        """
        Return the company document owned by *project_id*.

        The reverse lookup the project context uses before creating anything: it
        only loads documents already bound to a project, so an installation with
        a single global document costs nothing.

        Args:
            project_id: codx-junior project id.

        Returns:
            The owned document, or ``None`` when the project has none yet.
        """
        project_id = (project_id or "").strip()
        if not project_id:
            return None
        for company_id in self.owned_ids():
            try:
                company = self.load(company_id)
            except CompanyStoreError:
                continue
            if company.project_id == project_id and company.status != "archived":
                return company
        return None

    # -- paths -------------------------------------------------------------

    def company_dir(self, company_id: str) -> str:
        """
        Return the folder of a company.

        A project-owned document lives in ``<project>/.codx/company/<id>``; any
        other document lives under the companies root. The id is validated
        before touching the filesystem: an id containing a path separator could
        escape the root.

        Args:
            company_id: Company id.

        Returns:
            Absolute folder path.

        Raises:
            ValueError: If the id is empty, ``.``/``..`` or contains a separator.
        """
        company_id = (company_id or "").strip()
        if (
            not company_id
            or company_id in (".", "..")
            or "/" in company_id
            or "\\" in company_id
        ):
            raise ValueError(f"invalid company id: {company_id!r}")
        owner = self.owner_of(company_id)
        if owner:
            return os.path.join(owner, PROJECT_COMPANY_FOLDER, company_id)
        return os.path.join(self.root_path, company_id)

    def company_path(self, company_id: str) -> str:
        """Return the path of the ``company.json`` document."""
        return os.path.join(self.company_dir(company_id), COMPANY_FILE)

    def journal_path(self, company_id: str) -> str:
        """Return the path of the append-only journal."""
        return os.path.join(self.company_dir(company_id), JOURNAL_FILE)

    # -- logo --------------------------------------------------------------

    def logo_path(self, company_id: str) -> Optional[str]:
        """
        Return the stored logo file of a company, when it has one.

        The logo lives next to the document, so a company folder stays
        self-contained and deleting the company deletes its brand asset too.
        At most one logo file exists (:meth:`write_logo` replaces it), but the
        extension is unknown, hence the scan.

        Args:
            company_id: Company id.

        Returns:
            Absolute path of the logo file, or ``None`` when there is none.
        """
        folder = self.company_dir(company_id)
        if not os.path.isdir(folder):
            return None
        for name in sorted(os.listdir(folder)):
            stem, extension = os.path.splitext(name)
            if stem == LOGO_BASENAME and extension.lower() in LOGO_EXTENSIONS:
                return os.path.join(folder, name)
        return None

    def write_logo(self, company_id: str, content: bytes, extension: str) -> str:
        """
        Store the logo file of a company, replacing the previous one.

        The bytes are written to a temporary file and moved into place, so a
        crash never leaves a half-written image being served. Any other
        ``logo.*`` file is removed, otherwise a PNG uploaded after an SVG would
        leave two candidates behind.

        Args:
            company_id: Company id.
            content: Raw image bytes.
            extension: File extension including the dot (``.png``).

        Returns:
            Absolute path of the written file.

        Raises:
            OSError: If the file cannot be written.
        """
        extension = extension if extension.startswith(".") else f".{extension}"
        folder = self.company_dir(company_id)
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, f"{LOGO_BASENAME}{extension.lower()}")
        temporary = f"{target}.tmp"
        with open(temporary, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
        for name in os.listdir(folder):
            stem, other = os.path.splitext(name)
            if stem == LOGO_BASENAME and other.lower() in LOGO_EXTENSIONS:
                leftover = os.path.join(folder, name)
                if leftover != target:
                    try:
                        os.remove(leftover)
                    except OSError:  # pragma: no cover - defensive
                        logger.warning("Could not remove old company logo: %s", leftover)
        return target

    def remove_logo(self, company_id: str) -> bool:
        """
        Delete the logo file of a company.

        Args:
            company_id: Company id.

        Returns:
            True when a file was removed.
        """
        removed = False
        while True:
            path = self.logo_path(company_id)
            if not path:
                return removed
            try:
                os.remove(path)
                removed = True
            except OSError:  # pragma: no cover - defensive
                logger.warning("Could not remove company logo: %s", path)
                return removed

    # -- existence / listing ----------------------------------------------

    def exists(self, company_id: str) -> bool:
        """Tell whether a company document exists."""
        try:
            return os.path.isfile(self.company_path(company_id))
        except ValueError:
            return False

    def list_ids(self) -> List[str]:
        """
        List every company id stored under the root.

        Returns:
            Company ids sorted by folder modification time (newest first), then
            name for a stable order.
        """
        entries: List[tuple] = []
        seen: set = set()
        if os.path.isdir(self.root_path):
            for name in os.listdir(self.root_path):
                folder = os.path.join(self.root_path, name)
                if not os.path.isfile(os.path.join(folder, COMPANY_FILE)):
                    continue
                try:
                    mtime = os.path.getmtime(folder)
                except OSError:
                    mtime = 0.0
                entries.append((mtime, name))
                seen.add(name)
        # Project-owned documents are not under the root: they are resolved
        # through the owners index so the catalogue stays complete.
        for name in self.owned_ids():
            if name in seen:
                continue
            try:
                folder = self.company_dir(name)
            except ValueError:  # pragma: no cover - defensive
                continue
            if not os.path.isfile(os.path.join(folder, COMPANY_FILE)):
                continue
            try:
                mtime = os.path.getmtime(folder)
            except OSError:
                mtime = 0.0
            entries.append((mtime, name))
        entries.sort(key=lambda entry: (-entry[0], entry[1]))
        return [name for _, name in entries]

    # -- reads / writes ----------------------------------------------------

    def load(self, company_id: str) -> Company:
        """
        Load one company.

        Args:
            company_id: Company id.

        Returns:
            The validated company.

        Raises:
            CompanyNotFound: If the document does not exist.
            CompanyStoreError: If the document is unreadable or invalid.
        """
        path = self.company_path(company_id)
        if not os.path.isfile(path):
            raise CompanyNotFound(f"Company '{company_id}' not found")
        try:
            with open(path, "r", encoding="utf-8") as company_file:
                payload = json.load(company_file)
            return Company(**payload)
        except CompanyNotFound:
            raise
        except Exception as ex:
            raise CompanyStoreError(
                f"Company '{company_id}' could not be loaded: {ex}"
            ) from ex

    def save(self, company: Company) -> Company:
        """
        Persist a company atomically.

        Args:
            company: Company to persist (its ``updated_at`` is refreshed).

        Returns:
            The persisted company.

        Raises:
            CompanyStoreError: If the document cannot be written.
        """
        if not company.id:
            company.id = new_id("company")
        company.updated_at = now_iso()
        project_path = str(getattr(company, "project_path", "") or "").strip()
        previous_dir = ""
        try:
            previous_dir = self.company_dir(company.id)
        except ValueError:  # pragma: no cover - defensive
            previous_dir = ""
        if project_path:
            self.register_owner(company.id, project_path)
        elif self.owner_of(company.id):
            # The project was detached from the document: it goes back to the
            # global root on the next write.
            self.forget_owner(company.id)
        path = self.company_path(company.id)
        payload = company.model_dump()
        try:
            _atomic_write(path, json.dumps(payload, indent=2, ensure_ascii=False))
        except OSError as ex:
            raise CompanyStoreError(
                f"Company '{company.id}' could not be saved: {ex}"
            ) from ex
        # Ownership can move a document into a project: the previous folder is
        # removed so a stale copy is never listed twice.
        if previous_dir and os.path.abspath(os.path.dirname(path)) != os.path.abspath(
            previous_dir
        ):
            shutil.rmtree(previous_dir, ignore_errors=True)
        return company

    def delete(self, company_id: str) -> None:
        """
        Delete a company folder (document + journal).

        Args:
            company_id: Company id.

        Raises:
            CompanyNotFound: If the company does not exist.
        """
        folder = self.company_dir(company_id)
        if not os.path.isdir(folder):
            raise CompanyNotFound(f"Company '{company_id}' not found")
        shutil.rmtree(folder)
        self.forget_owner(company_id)
        logger.info("Company deleted: %s", company_id)

    # -- journal -----------------------------------------------------------

    def append_event(self, company_id: str, event: CompanyEvent) -> CompanyEvent:
        """
        Append one event to the company journal.

        Journal failures never break the business operation: an audit line is
        important, but losing it must not roll back a mission dispatch.

        Args:
            company_id: Company id.
            event: Event to append.

        Returns:
            The event (with id/timestamp filled when missing).
        """
        if not event.id:
            event.id = new_id("event")
        if not event.at:
            event.at = now_iso()
        try:
            line = json.dumps(event.model_dump(), ensure_ascii=False)
            with open(self.journal_path(company_id), "a", encoding="utf-8") as journal:
                journal.write(line + "\n")
                journal.flush()
        except OSError as ex:  # pragma: no cover - defensive
            logger.warning(
                "Company journal append failed for '%s': %s", company_id, ex
            )
        return event

    def read_events(self, company_id: str, limit: int = 100) -> List[CompanyEvent]:
        """
        Read the most recent journal events, newest last.

        Args:
            company_id: Company id.
            limit: Maximum number of entries returned.

        Returns:
            Parsed events; malformed lines are skipped instead of hiding the
            rest of the journal.
        """
        path = self.journal_path(company_id)
        if not os.path.isfile(path):
            return []
        events: List[CompanyEvent] = []
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as journal:
                for line in journal:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        events.append(CompanyEvent(**json.loads(line)))
                    except Exception:
                        logger.debug("Skipping malformed company journal line")
        except OSError as ex:
            logger.warning("Company journal read failed for '%s': %s", company_id, ex)
            return []
        if limit and len(events) > limit:
            events = events[-limit:]
        return events

    # -- locking -----------------------------------------------------------

    def _thread_lock(self, company_id: str) -> threading.RLock:
        """Return the process-local lock of a company."""
        with self._locks_guard:
            if company_id not in self._locks:
                self._locks[company_id] = threading.RLock()
            return self._locks[company_id]

    @contextmanager
    def lock(self, company_id: str) -> Iterator[None]:
        """
        Serialize a read-modify-write on one company.

        Uses ``fcntl.flock`` so two processes (API + autopilot) cannot interleave
        updates; falls back to a thread lock when ``fcntl`` is unavailable.

        Args:
            company_id: Company id.

        Yields:
            Nothing; the lock is held while the context is active.
        """
        thread_lock = self._thread_lock(company_id)
        with thread_lock:
            if fcntl is None:
                yield
                return
            lock_path = os.path.join(self.company_dir(company_id), ".lock")
            os.makedirs(os.path.dirname(lock_path), exist_ok=True)
            handle = open(lock_path, "a+", encoding="utf-8")
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                yield
            finally:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                finally:
                    handle.close()

    @contextmanager
    def installation_lock(self, name: str = "bootstrap") -> Iterator[None]:
        """
        Serialize an installation-wide operation across processes.

        Used by the default-company bootstrap: two API workers that both see an
        empty store must not each create a default company. The lock lives at
        the companies root (not inside a company), so it also covers the
        "no company exists yet" window.

        Args:
            name: Logical lock name (``default-company``).

        Yields:
            Nothing; the lock is held while the context is active.
        """
        thread_lock = self._thread_lock(f"__installation__:{name}")
        with thread_lock:
            if fcntl is None:
                yield
                return
            os.makedirs(self.root_path, exist_ok=True)
            lock_path = os.path.join(self.root_path, f".{name}.lock")
            handle = open(lock_path, "a+", encoding="utf-8")
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                yield
            finally:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                finally:
                    handle.close()

    # -- helpers -----------------------------------------------------------

    def snapshot_paths(self) -> List[str]:
        """Return every existing company document path (diagnostics/tests)."""
        return [self.company_path(company_id) for company_id in self.list_ids()]

    def event(self, **kwargs: Any) -> CompanyEvent:
        """Build an event (small convenience used by the manager)."""
        return CompanyEvent(**kwargs)


# Made with ❤️ by codx-junior
