"""Durable history of the QA test runs of a project.

The agent calls the QA tools and gets a verdict back; a *user* opening the QA
feature needs the same runs to still be there later, in order, with the numbers
of the project (how often the suite is green, how long it takes, which tests
keep failing). That is what this store provides.

Layout::

    .codx/qa/
      runs/
        index.json        # newest first, bounded summaries (KPI source)
        <run-id>.json     # full run: verdict, test runs, output tail, report

Every write is atomic (``tmp`` + ``os.replace``) and serialised with the
project-wide quality lock, so the API process and a background worker can record
a run at the same time without corrupting the index.

The index is the KPI source on purpose: a panel must not read twenty full run
files (each one carries the output tail of a suite) to draw a pass rate.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from codx.junior.utils.file_lock import interprocess_lock

logger = logging.getLogger(__name__)

#: Folder (inside ``.codx``) that holds the QA history.
STATE_FOLDER = "qa"
RUNS_FOLDER = "runs"
RUN_INDEX_FILE = "index.json"

#: Maximum summaries kept in the index. Full run files are pruned with it.
MAX_RUNS = 60

#: Maximum failing tests kept in one summary (they feed the "top failures" KPI).
MAX_SUMMARY_FAILURES = 25

#: Run ids become file names: keep them boring and impossible to traverse.
RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,120}$")


# -----------------------------------------------------------------------------
# Filesystem helpers
# -----------------------------------------------------------------------------
def qa_path(settings: Any, *parts: str) -> str:
    """Return a path inside the project's ``.codx/qa`` folder.

    Args:
        settings: Project settings (``codx_path`` is required).
        *parts: Path components below the QA folder.

    Returns:
        str: Absolute path (``""`` when the project has no ``codx_path``).
    """
    codx_path = getattr(settings, "codx_path", "") or ""
    if not codx_path:
        return ""
    return os.path.join(codx_path, STATE_FOLDER, *parts)


def utc_now() -> str:
    """Return the current UTC instant as an ISO 8601 string."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_run_id(prefix: str = "qa") -> str:
    """Return a sortable, unique run id (e.g. ``qa-20261130-101530-ab12cd``)."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{prefix}-{stamp}-{uuid.uuid4().hex[:6]}"


def _read_json(path: str, default: Any) -> Any:
    """Read a JSON file, returning *default* on any error."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def _write_json(path: str, value: Any) -> None:
    """Write JSON atomically (``tmp`` + ``os.replace``)."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    temporary = f"{path}.tmp-{os.getpid()}"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


# -----------------------------------------------------------------------------
# Summaries / KPIs
# -----------------------------------------------------------------------------
def _failures_of(run: Dict[str, Any]) -> List[Dict[str, str]]:
    """Return the failing tests of a stored run, bounded."""
    failures: List[Dict[str, str]] = []
    for verdict_run in run.get("runs") or []:
        for failure in verdict_run.get("failures") or []:
            if not isinstance(failure, dict):
                continue
            failures.append(
                {
                    "id": str(failure.get("id") or ""),
                    "suite": str(verdict_run.get("suite") or ""),
                    "status": str(failure.get("status") or "failed"),
                }
            )
            if len(failures) >= MAX_SUMMARY_FAILURES:
                return failures
    return failures


def _totals_of(run: Dict[str, Any]) -> Dict[str, int]:
    """Sum the counters of every test run of *run*."""
    totals = {"total": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    for verdict_run in run.get("runs") or []:
        for key in totals:
            try:
                totals[key] += int(verdict_run.get(key) or 0)
            except (TypeError, ValueError):
                continue
    totals["suites"] = len(run.get("runs") or [])
    return totals


def run_summary(run: Dict[str, Any]) -> Dict[str, Any]:
    """Return the index entry of a run (small enough to keep a long history).

    Args:
        run: Full run record.

    Returns:
        Dict: The summary stored in ``index.json`` and returned by the listing.
    """
    selection = run.get("selection") or {}
    return {
        "id": run.get("id"),
        "created_at": run.get("created_at"),
        "user": run.get("user") or "",
        "scope": run.get("scope") or "",
        "label": run.get("label") or selection.get("label") or "",
        "selection": {
            "scope": selection.get("scope") or run.get("scope") or "",
            "suite": selection.get("suite") or "",
            "paths": list(selection.get("paths") or [])[:50],
            "label": selection.get("label") or "",
        },
        "ok": bool(run.get("ok")),
        "passed": bool(run.get("passed")),
        "action": run.get("action") or "",
        "summary": run.get("summary") or "",
        "duration_seconds": round(float(run.get("duration_seconds") or 0), 2),
        "totals": _totals_of(run),
        "suites": [str(item.get("suite") or "") for item in (run.get("runs") or [])],
        "failures": _failures_of(run),
        "report": run.get("report") or "",
    }


def kpis(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate the KPIs of a run history (newest first).

    Args:
        runs: Run summaries (as stored in the index).

    Returns:
        Dict: Counters the QA panel shows: totals, pass rate, duration, the
        latest verdict, the recent trend and the tests that fail the most.
    """
    total = len(runs)
    green = len([run for run in runs if run.get("ok")])
    durations = [
        float(run.get("duration_seconds") or 0)
        for run in runs
        if run.get("duration_seconds")
    ]
    tests = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    failure_streak: Dict[str, Dict[str, Any]] = {}
    for run in runs:
        totals = run.get("totals") or {}
        for key in tests:
            try:
                tests[key] += int(totals.get(key) or 0)
            except (TypeError, ValueError):
                continue
        for failure in run.get("failures") or []:
            test_id = str(failure.get("id") or "")
            if not test_id:
                continue
            entry = failure_streak.setdefault(
                test_id,
                {"id": test_id, "suite": failure.get("suite") or "", "count": 0},
            )
            entry["count"] += 1

    latest = runs[0] if runs else None
    return {
        "runs": total,
        "green": green,
        "red": total - green,
        "pass_rate": round((green / total) * 100, 1) if total else None,
        "avg_duration_seconds": round(sum(durations) / len(durations), 1) if durations else None,
        "total_duration_seconds": round(sum(durations), 1) if durations else 0,
        "tests": tests,
        "latest": latest,
        "latest_at": (latest or {}).get("created_at") or "",
        "latest_action": (latest or {}).get("action") or "",
        "latest_ok": (latest or {}).get("ok") if latest else None,
        "last_green_at": next(
            (run.get("created_at") or "" for run in runs if run.get("ok")), ""
        ),
        "trend": [
            {
                "id": run.get("id"),
                "at": run.get("created_at"),
                "ok": bool(run.get("ok")),
                "passed": int((run.get("totals") or {}).get("passed") or 0),
                "failed": int((run.get("totals") or {}).get("failed") or 0)
                + int((run.get("totals") or {}).get("errors") or 0),
                "seconds": round(float(run.get("duration_seconds") or 0), 1),
            }
            for run in runs[:20]
        ],
        "top_failures": sorted(
            failure_streak.values(), key=lambda item: -item["count"]
        )[:8],
    }


# -----------------------------------------------------------------------------
# Store
# -----------------------------------------------------------------------------
class RunStore:
    """Read/write the QA run history of one project."""

    def __init__(self, settings: Any):
        self.settings = settings
        self.root = qa_path(settings)
        self.runs_path = qa_path(settings, RUNS_FOLDER)
        self.index_path = qa_path(settings, RUNS_FOLDER, RUN_INDEX_FILE)
        self.lock_path = qa_path(settings, ".lock")

    @property
    def available(self) -> bool:
        """Whether the project can persist a run (it needs a ``codx_path``)."""
        return bool(self.root)

    def save_run(self, run: Dict[str, Any]) -> Dict[str, Any]:
        """Persist a run and prepend its summary to the index.

        Args:
            run: Run record produced by the service.

        Returns:
            Dict: The stored run (the same object, normalised).

        Raises:
            ValueError: When the run has no valid id, or the project has no
                ``codx_path`` to store it in.
        """
        run_id = str(run.get("id") or "").strip()
        if not RUN_ID_PATTERN.match(run_id):
            raise ValueError(f"Invalid QA run id: {run_id!r}")
        if not self.available:
            raise ValueError("The project has no codx_path to store the run in")

        run.setdefault("created_at", utc_now())
        run.setdefault("schema", 1)
        with interprocess_lock(self.lock_path):
            _write_json(os.path.join(self.runs_path, f"{run_id}.json"), run)

            index = _read_json(self.index_path, {"version": 1, "runs": []})
            summaries = [
                item
                for item in (index.get("runs") or [])
                if isinstance(item, dict) and item.get("id") != run_id
            ]
            summaries.insert(0, run_summary(run))
            summaries = summaries[:MAX_RUNS]
            _write_json(self.index_path, {"version": 1, "runs": summaries})
            self._prune_runs({item.get("id") for item in summaries})
        return run

    def _prune_runs(self, keep_ids: set) -> None:
        """Delete the run files that fell out of the index (best effort)."""
        try:
            names = os.listdir(self.runs_path)
        except OSError:
            return
        for name in names:
            if not name.endswith(".json") or name == RUN_INDEX_FILE:
                continue
            run_id = name[:-5]
            if run_id in keep_ids:
                continue
            try:
                os.remove(os.path.join(self.runs_path, name))
            except OSError as ex:  # pragma: no cover - best effort
                logger.debug("Cannot prune QA run %s: %s", name, ex)

    def list_runs(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Return the newest run summaries (bounded by *limit*)."""
        if not self.index_path:
            return []
        index = _read_json(self.index_path, {"version": 1, "runs": []})
        runs = [item for item in (index.get("runs") or []) if isinstance(item, dict)]
        try:
            limit = max(1, min(int(limit), MAX_RUNS))
        except (TypeError, ValueError):
            limit = 20
        return runs[:limit]

    def read_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Read one full run (``None`` when it does not exist)."""
        run_id = str(run_id or "").strip()
        if not self.runs_path or not RUN_ID_PATTERN.match(run_id):
            return None
        data = _read_json(os.path.join(self.runs_path, f"{run_id}.json"), None)
        return data if isinstance(data, dict) else None

    def latest_run(self) -> Optional[Dict[str, Any]]:
        """Return the newest full run (``None`` when the history is empty)."""
        for summary in self.list_runs(limit=1):
            run = self.read_run(str(summary.get("id") or ""))
            if run:
                return run
        return None

    def kpis(self) -> Dict[str, Any]:
        """Return the KPIs of the whole stored history."""
        return kpis(self.list_runs(limit=MAX_RUNS))


def clear_history(settings: Any) -> int:
    """Delete the run history of a project (the policy is untouched).

    Args:
        settings: Project settings.

    Returns:
        int: Number of run files removed.
    """
    folder = qa_path(settings, RUNS_FOLDER)
    if not folder:
        return 0
    removed = 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    for name in names:
        if not name.endswith(".json"):
            continue
        try:
            os.remove(os.path.join(folder, name))
            removed += 1
        except OSError:  # pragma: no cover - best effort
            continue
    return removed


def _touch_marker(settings: Any) -> None:
    """Create the QA state folder (used so the panel can show where it lives)."""
    folder = qa_path(settings)
    if not folder:
        return
    try:
        os.makedirs(folder, exist_ok=True)
        marker = os.path.join(folder, ".keep")
        if not os.path.exists(marker):
            with open(marker, "w", encoding="utf-8") as handle:
                handle.write(f"created_at={utc_now()}\n")
    except OSError:  # pragma: no cover - best effort
        logger.debug("QA: cannot create the state folder", exc_info=True)


def started_at() -> float:
    """Return a monotonic timestamp (kept here so the service stays testable)."""
    return time.monotonic()


# Made with ❤️ by codx-junior
