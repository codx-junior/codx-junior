"""QA service — the backend of the QA feature.

``codx/junior.quality.qa`` is the deterministic engine (discovery, runner,
mapping, coverage, policy, gates). This module is the *product* layer on top of
it: the four questions a user asks when they open QA.

    Where do we stand?     :func:`status`      policy, suites, KPIs, coverage
    Which tests exist?     :func:`test_inventory`  files, folders and suites
    Run them.              :func:`run_tests`   single / group / suite / all
    Change how QA behaves. :func:`update_policy` + :func:`profiles` + chat

Nothing here re-implements a decision: a run always goes through
:func:`codx.junior.quality.qa.gate.guard_tests` (so the CISO command gate, the
timeout and the audit journal apply exactly as they do for the agent) and a
verdict is always built by :func:`codx.junior.quality.qa.policy.evaluate`.
The service only *selects* what to run and *stores* what happened.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from typing import Any, Dict, List, Optional, Tuple

from codx.junior.quality.qa import gate as qa_gate
from codx.junior.quality.qa.discovery import detect_suites, select_suite, suite_catalog
from codx.junior.quality.qa.mapping import collect_test_files, is_test_file, normalize
from codx.junior.quality.qa.models import (
    QaAction,
    QaDomain,
    QaPolicy,
    QaSeverity,
    QaSuite,
)
from codx.junior.quality.qa.policy import (
    POLICY_SETTINGS_KEY,
    evaluate,
    policy_from_dict,
    policy_markdown,
    render_report,
    resolve_policy,
    stored_policy,
)
from codx.junior.quality.qa.coverage import read_coverage
from codx.junior.quality.qa.store import (
    MAX_RUNS,
    RunStore,
    clear_history,
    new_run_id,
    qa_path,
    run_summary,
    utc_now,
)

logger = logging.getLogger(__name__)

#: Profile the QA feature talks to (it owns the QA tools and instructions).
QA_PROFILE = "qa"

#: Extra profiles offered as the "file profiles" the user can polish.
FILE_PROFILE_TOOLS = (
    "qa_plan",
    "qa_run_tests",
    "qa_review_changes",
    "qa_coverage",
    "qa_flaky_check",
    "qa_policy",
)

#: Files inspected when counting the tests of the inventory.
MAX_COUNT_FILES = 900

#: Bytes read from each test file while counting (a huge generated file is cut).
MAX_COUNT_BYTES = 160_000

#: Maximum test files returned by the inventory (bounded payload for the UI).
MAX_INVENTORY_FILES = 1500

#: How the ladder is explained to the user. Written once, read by every screen.
LADDER: List[Dict[str, str]] = [
    {
        "action": "allow",
        "severity": "info",
        "meaning": "Everything ran and nothing was found. The change may cross the definition of done.",
    },
    {
        "action": "warn",
        "severity": "low",
        "meaning": "Something is missing (no test changed, no coverage report). It does not block; it is written down.",
    },
    {
        "action": "require_approval",
        "severity": "medium",
        "meaning": "A human must look at it: a changed source file has no test, coverage is below the threshold or a test is flaky.",
    },
    {
        "action": "block",
        "severity": "high",
        "meaning": "It cannot be delivered: a test failed, there is no runnable suite, the runner is missing or the run timed out.",
    },
]

#: Regexes used to count the tests declared in a file, per language.
_TEST_COUNTERS: Tuple[Tuple[re.Pattern, re.Pattern], ...] = (
    (re.compile(r"\.py$", re.I), re.compile(r"^\s*(?:async\s+)?def\s+test_\w+", re.M)),
    (
        re.compile(r"\.(ts|tsx|js|jsx|mjs|cjs|vue)$", re.I),
        re.compile(r"^\s*(?:it|test)(?:\.\w+)?\s*\(\s*['\"`]", re.M),
    ),
    (re.compile(r"\.go$", re.I), re.compile(r"^func\s+Test\w+\s*\(", re.M)),
    (re.compile(r"\.rb$", re.I), re.compile(r"^\s*def\s+test_\w+", re.M)),
    (re.compile(r"\.java$", re.I), re.compile(r"@Test\b", re.M)),
)

# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
_POLICY_LOCKS: Dict[str, threading.Lock] = {}
_POLICY_LOCKS_GUARD = threading.Lock()


def _policy_lock(path: str) -> threading.Lock:
    """Return the process lock that serialises the writes of one settings file."""
    with _POLICY_LOCKS_GUARD:
        lock = _POLICY_LOCKS.get(path)
        if lock is None:
            lock = threading.Lock()
            _POLICY_LOCKS[path] = lock
        return lock


def project_path(settings: Any) -> str:
    """Return the absolute project path of *settings*."""
    return str(getattr(settings, "abs_project_path", None) or os.getcwd())


def _codx_path(settings: Any) -> str:
    """Return the ``.codx`` folder of the project."""
    codx_path = getattr(settings, "codx_path", "") or ""
    if not codx_path:
        raise ValueError("The project has no codx_path")
    return str(codx_path)


def project_settings_path(settings: Any) -> str:
    """Return the ``project.json`` path of the project (same layout as CISO)."""
    getter = getattr(settings, "get_project_settings_file", None)
    if callable(getter):
        try:
            path = getter()
        except Exception:  # pragma: no cover - defensive
            path = None
        if path:
            return str(path)
    return os.path.join(_codx_path(settings), "project.json")


def _relative(settings: Any, path: str) -> str:
    """Return *path* relative to the project root, with forward slashes."""
    root = project_path(settings)
    try:
        value = os.path.relpath(path, root)
    except ValueError:  # pragma: no cover - different drives
        value = path
    return str(value).replace("\\", "/").lstrip("./")


def _count_tests(path: str) -> Optional[int]:
    """Count the tests declared in one test file (``None`` when not counted)."""
    for extension, pattern in _TEST_COUNTERS:
        if not extension.search(path):
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                content = handle.read(MAX_COUNT_BYTES)
        except OSError:
            return None
        return len(pattern.findall(content))
    return None


# -----------------------------------------------------------------------------
# Policy
# -----------------------------------------------------------------------------
def policy_state(settings: Any) -> Dict[str, Any]:
    """Return everything the rules screen needs about the QA policy.

    Args:
        settings: Project settings.

    Returns:
        Dict: Effective policy, stored overrides, defaults, the ladder and the
        Markdown rendering (what the agent reads).
    """
    policy = resolve_policy(settings)
    stored = stored_policy(settings)
    defaults = QaPolicy()
    return {
        "policy": policy.to_dict(),
        "stored": stored,
        "defaults": defaults.to_dict(),
        "is_default": not bool(stored),
        "enabled": bool(policy.enabled),
        "markdown": policy_markdown(policy, stored),
        "ladder": list(LADDER),
        "severities": [item.value for item in QaSeverity],
        "settings_key": POLICY_SETTINGS_KEY,
    }


def _persist_policy(settings: Any, payload: Dict[str, Any]) -> None:
    """Persist the validated QA policy into ``project.json`` atomically.

    The in-memory settings are updated too, so the next gate of this process
    resolves the new policy without a restart. ``save_project()`` is avoided on
    purpose: it rewrites every field of the model (see the CISO service, which
    documents the same trap).
    """
    path = project_settings_path(settings)
    data: Dict[str, Any] = {}
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, ValueError) as ex:
            raise ValueError(f"Cannot read the project settings: {ex}") from ex
    data[POLICY_SETTINGS_KEY] = payload
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    temporary = f"{path}.tmp-{os.getpid()}"
    with _policy_lock(path):
        try:
            with open(temporary, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):  # pragma: no cover - defensive
                try:
                    os.remove(temporary)
                except OSError:
                    pass

    # Keep the object every caller already holds in sync.
    settings_dict = getattr(settings, "settings", None)
    if isinstance(settings_dict, dict):
        settings_dict[POLICY_SETTINGS_KEY] = payload


def update_policy(
    settings: Any,
    changes: Dict[str, Any],
    reset: bool = False,
) -> Dict[str, Any]:
    """Merge *changes* into the project QA policy, validate and persist it.

    Args:
        settings: Project settings.
        changes: Partial policy (the keys of :class:`QaPolicy`).
        reset: Start from the defaults instead of the stored overrides.

    Returns:
        Dict: The new :func:`policy_state`.

    Raises:
        ValueError: When a key is unknown, a value cannot be coerced or the
            settings file cannot be written.
    """
    if not isinstance(changes, dict):
        raise ValueError("The policy payload must be a JSON object")
    allowed = set(QaPolicy.__dataclass_fields__.keys())  # type: ignore[attr-defined]
    unknown = sorted(set(changes) - allowed)
    if unknown:
        raise ValueError(f"Unknown QA policy field(s): {', '.join(unknown)}")

    current = {} if reset else stored_policy(settings)
    merged = dict(current)
    merged.update(changes)
    validated = policy_from_dict(merged).to_dict()
    # Drop the fields that are back to their default: a clean settings file is
    # easier to read than one that repeats every default.
    defaults = QaPolicy().to_dict()
    trimmed = {key: value for key, value in validated.items() if defaults.get(key) != value}
    _persist_policy(settings, trimmed)
    logger.info(
        "QA policy saved for %s (overrides=%d)",
        getattr(settings, "project_name", ""),
        len(trimmed),
    )
    return policy_state(settings)


def reset_policy(settings: Any) -> Dict[str, Any]:
    """Remove the QA policy overrides of the project (back to the defaults)."""
    path = project_settings_path(settings)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as ex:
            raise ValueError(f"Cannot read the project settings: {ex}") from ex
        if isinstance(data, dict):
            data.pop(POLICY_SETTINGS_KEY, None)
            temporary = f"{path}.tmp-{os.getpid()}"
            with _policy_lock(path):
                try:
                    with open(temporary, "w", encoding="utf-8") as handle:
                        json.dump(data, handle, indent=2, ensure_ascii=False)
                        handle.flush()
                        os.fsync(handle.fileno())
                    os.replace(temporary, path)
                finally:
                    if os.path.exists(temporary):  # pragma: no cover
                        try:
                            os.remove(temporary)
                        except OSError:
                            pass
    settings_dict = getattr(settings, "settings", None)
    if isinstance(settings_dict, dict):
        settings_dict.pop(POLICY_SETTINGS_KEY, None)
    return policy_state(settings)


# -----------------------------------------------------------------------------
# Test inventory
# -----------------------------------------------------------------------------
def _suite_for(settings: Any, suites: List[QaSuite], path: str) -> Optional[QaSuite]:
    """Return the suite that owns *path* (longest matching ``cwd`` wins)."""
    absolute = os.path.abspath(os.path.join(project_path(settings), path))
    best: Optional[QaSuite] = None
    best_length = -1
    for suite in suites:
        cwd = suite.cwd or project_path(settings)
        try:
            inside = os.path.commonpath([os.path.abspath(cwd), absolute]) == os.path.abspath(cwd)
        except ValueError:  # pragma: no cover - different drives
            inside = False
        if inside and len(cwd) > best_length:
            best, best_length = suite, len(cwd)
    if best is None:
        best = select_suite(suites, "auto")
    return best


def test_inventory(settings: Any, policy: Optional[QaPolicy] = None) -> Dict[str, Any]:
    """List every test of the project, grouped by folder and by suite.

    This is the "view all existing tests" payload: the files a run can target
    (``paths``), the folders that make a *group*, the suites that can run them
    and how many tests each file declares.

    Args:
        settings: Project settings.
        policy: Effective policy (resolved when omitted).

    Returns:
        Dict: ``{files, groups, suites, totals, counted, truncated}``.
    """
    policy = policy or resolve_policy(settings)
    root = project_path(settings)
    suites = detect_suites(root, policy)
    raw_files = collect_test_files(root, limit=MAX_INVENTORY_FILES)
    truncated = len(raw_files) >= MAX_INVENTORY_FILES

    files: List[Dict[str, Any]] = []
    groups: Dict[str, Dict[str, Any]] = {}
    counted = 0
    for index, raw in enumerate(raw_files):
        absolute = raw if os.path.isabs(raw) else os.path.join(root, raw)
        relative = _relative(settings, absolute) if os.path.isabs(raw) else normalize(raw)
        folder = os.path.dirname(relative) or "."
        suite = _suite_for(settings, suites, relative)
        tests = _count_tests(absolute) if index < MAX_COUNT_FILES else None
        if tests is not None:
            counted += 1
        entry = {
            "path": relative,
            "name": os.path.basename(relative),
            "folder": folder,
            "suite": suite.name if suite else "",
            "tests": tests,
            "runnable": bool(suite and suite.available),
        }
        files.append(entry)
        group = groups.setdefault(
            folder,
            {
                "id": folder,
                "label": folder,
                "path": folder,
                "files": 0,
                "tests": 0,
                "suite": entry["suite"],
                "runnable": False,
            },
        )
        group["files"] += 1
        group["tests"] += tests or 0
        group["runnable"] = group["runnable"] or entry["runnable"]

    total_tests = sum(item["tests"] or 0 for item in files)
    ordered_groups = sorted(
        groups.values(), key=lambda item: (-item["files"], item["label"])
    )
    return {
        "files": files,
        "groups": ordered_groups,
        "suites": suite_catalog(suites),
        "totals": {
            "files": len(files),
            "groups": len(ordered_groups),
            "tests": total_tests,
            "suites": len(suites),
            "files_with_tests": counted,
        },
        "counted": counted >= len(files),
        "truncated": truncated,
    }


# -----------------------------------------------------------------------------
# Running tests
# -----------------------------------------------------------------------------
def _merge_verdicts(
    settings: Any,
    verdicts: List[Any],
    policy: QaPolicy,
    selection: Dict[str, Any],
):
    """Merge the per-suite verdicts into the single verdict of the run."""
    findings: List[Any] = []
    runs: List[Any] = []
    for verdict in verdicts:
        findings.extend(verdict.findings or [])
        runs.extend(verdict.runs or [])
    metrics = {
        "scope": selection.get("scope"),
        "suites": len(runs),
        "passed": sum(int(run.passed or 0) for run in runs),
        "failed": sum(int(run.failed or 0) for run in runs),
        "errors": sum(int(run.errors or 0) for run in runs),
        "skipped": sum(int(run.skipped or 0) for run in runs),
        "seconds": round(sum(float(run.duration_seconds or 0) for run in runs), 1),
    }
    return evaluate(QaDomain.TEST_RUN, findings, policy, runs=runs, metrics=metrics)


def _selection_label(scope: str, suite: Optional[str], paths: List[str]) -> str:
    """Return the human label of what is being run."""
    if scope == "all":
        return "All tests"
    if suite and not paths:
        return f"Suite {suite}"
    if len(paths) == 1:
        return paths[0]
    if paths:
        return f"{len(paths)} test files"
    return "All tests"


def run_tests(
    settings: Any,
    scope: str = "all",
    suite: str = "",
    paths: Optional[List[str]] = None,
    extra_args: Optional[List[str]] = None,
    timeout: Optional[int] = None,
    user: str = "",
) -> Dict[str, Any]:
    """Run tests (single file, group of files, one suite or everything) and store it.

    Args:
        settings: Project settings.
        scope: ``all`` | ``suite`` | ``group`` | ``paths`` | ``single``.
        suite: Suite name/kind (``auto`` selects the project default).
        paths: Test files or folders to run (required for the path scopes).
        extra_args: Extra runner arguments (validated by the runner).
        timeout: Seconds before the run is killed (policy default when omitted).
        user: User that asked for the run (recorded in the history).

    Returns:
        Dict: The stored run record: ``id``, ``ok``, ``action``, ``totals``,
        ``runs`` (per suite), ``verdict`` and the Markdown ``report``.

    Raises:
        ValueError: When QA is disabled, the scope is unknown, no path was
            given or the project cannot store the run.
    """
    scope = str(scope or "all").strip().lower()
    if scope not in ("all", "suite", "group", "paths", "single"):
        raise ValueError(f"Unknown QA scope: {scope!r}")
    policy = resolve_policy(settings)
    if not policy.enabled:
        raise ValueError("QA is disabled for this project (see the QA policy)")

    selected_paths = [str(item).strip() for item in (paths or []) if str(item or "").strip()]
    if scope in ("group", "paths", "single") and not selected_paths:
        raise ValueError(f"scope={scope!r} needs at least one path")

    root = project_path(settings)
    suites = detect_suites(root, policy)

    targets: List[Tuple[Optional[str], List[str]]] = []
    if scope == "all":
        available = [item for item in suites if item.available]
        targets = [(item.name, []) for item in available] or [(None, [])]
    elif scope == "suite":
        chosen = select_suite(suites, suite or "auto")
        if chosen is None:
            raise ValueError(
                "No suite matches "
                f"{suite!r}; available: "
                + (", ".join(item.name for item in suites) or "none")
            )
        targets = [(chosen.name, [])]
    else:
        # Path selection: every file may belong to a different suite (a monorepo
        # with a pytest tree and an npm one), so group the paths by their owner
        # instead of running all of them on the default suite and collecting
        # "no tests ran" from the half that does not belong there.
        per_suite: Dict[str, List[str]] = {}
        fallback = select_suite(suites, suite or "auto")
        for path in selected_paths:
            owner = _suite_for(settings, suites, path) or fallback
            key = owner.name if owner else ""
            per_suite.setdefault(key, []).append(path)
        targets = [(key or None, items) for key, items in per_suite.items()]
        if not targets:
            targets = [(fallback.name if fallback else None, selected_paths)]

    label = _selection_label(scope, suite, selected_paths)
    record_id = new_run_id()
    verdicts = []
    for suite_name, suite_paths in targets:
        verdict = qa_gate.guard_tests(
            settings,
            suite_name,
            paths=suite_paths or None,
            timeout=timeout or policy.max_test_seconds,
            extra_args=extra_args,
        )
        verdicts.append(verdict)

    verdict = _merge_verdicts(
        settings,
        verdicts,
        policy,
        {"scope": scope, "suite": suite, "paths": selected_paths},
    )
    runs = list(verdict.runs or [])
    record = {
        "id": record_id,
        "schema": 1,
        "created_at": utc_now(),
        "user": user,
        "scope": scope,
        "label": label,
        "selection": {
            "scope": scope,
            "suite": suite or (runs[0].suite if runs else ""),
            "paths": selected_paths,
            "label": label,
            "targets": [
                {"suite": name or "", "paths": items} for name, items in targets
            ],
        },
        "ok": bool(runs) and all(bool(run.ok) for run in runs),
        "passed": bool(verdict.passed),
        "action": verdict.action.value,
        "summary": verdict.summary,
        "duration_seconds": round(
            sum(float(run.duration_seconds or 0) for run in runs), 2
        ),
        "totals": verdict.metrics,
        "verdict": verdict.to_dict(),
        "runs": [run.to_dict() for run in runs],
        "report": render_report(verdict, title=f"QA report · {label}"),
    }
    try:
        RunStore(settings).save_run(record)
    except ValueError as ex:
        # The verdict is still valid; only the history is missing.
        logger.warning("QA: the run could not be stored: %s", ex)
        record["stored"] = False
    else:
        record["stored"] = True
    return record


# -----------------------------------------------------------------------------
# Status / KPIs
# -----------------------------------------------------------------------------
def coverage_state(settings: Any, policy: QaPolicy) -> Dict[str, Any]:
    """Return the coverage report of the project compared with the policy."""
    try:
        report = read_coverage(project_path(settings))
    except Exception as ex:  # pragma: no cover - a broken report is not an error
        logger.debug("QA: cannot read the coverage report: %s", ex)
        report = None
    payload = report.to_dict() if report else None
    percent = float((payload or {}).get("percent") or 0)
    return {
        "available": bool(payload),
        "percent": percent if payload else None,
        "source": (payload or {}).get("source", ""),
        "details": (payload or {}).get("details", {}),
        "threshold": policy.min_coverage,
        "status": (
            "unavailable"
            if not payload
            else ("ok" if percent >= policy.min_coverage else "below-threshold")
        ),
    }


def file_profiles(settings: Any) -> List[Dict[str, Any]]:
    """Return the profiles that react to a file match (the QA ones first).

    A "file profile" is a profile with a ``file_match``: it is attached to the
    chats that touch the files it owns, so its rules ARE the QA behaviour of
    those files. The QA profile itself carries the QA ``file_match`` and is
    exposed first, marked ``primary``.
    """
    from codx.junior.profiles.profile_manager import ProfileManager

    manager = ProfileManager(settings)
    try:
        profiles = manager.list_all_profiles()
    except Exception as ex:  # pragma: no cover - profiles are optional
        logger.warning("QA: cannot list the profiles: %s", ex)
        return []

    rows: List[Dict[str, Any]] = []
    for profile in profiles:
        file_match = str(getattr(profile, "file_match", "") or "").strip()
        if not file_match:
            continue
        name = str(getattr(profile, "name", "") or "")
        try:
            rules = manager.profile_rules(name)
        except Exception:  # pragma: no cover - a broken enrich.md
            rules = []
        tools = list(getattr(profile, "tools", None) or [])
        rows.append(
            {
                "name": name,
                "description": str(getattr(profile, "description", "") or ""),
                "category": str(getattr(profile, "category", "") or ""),
                "file_match": file_match,
                "primary": name == QA_PROFILE,
                "is_guardian": str(getattr(profile, "category", "") or "") in
                ("guardian", "file"),
                "rules": [
                    {
                        "title": str(rule.get("title") or ""),
                        "content": str(rule.get("content") or ""),
                        "editable": bool(rule.get("editable", True)),
                        "source": str(rule.get("source") or ""),
                    }
                    for rule in rules
                ],
                "rules_count": len(rules),
                "tools": tools,
                "qa_tools": [tool for tool in tools if tool in FILE_PROFILE_TOOLS],
            }
        )
    rows.sort(key=lambda item: (not item["primary"], -item["rules_count"], item["name"]))
    return rows


def how_it_works(policy: QaPolicy, suites: List[QaSuite]) -> str:
    """Return the Markdown explanation of the QA system shown in the feature."""
    ladder = "\n".join(
        f"| `{item['action']}` | `{item['severity']}` | {item['meaning']} |"
        for item in LADDER
    )
    suite_lines = "\n".join(
        f"- `{suite.name}` ({suite.kind}) — "
        + ("available" if suite.available else f"unavailable: {suite.reason or 'unknown'}")
        for suite in suites
    ) or "- no suite detected yet"
    return "\n".join(
        [
            "# How QA works",
            "",
            "QA is a **deterministic** gate, not an opinion. A change counts as",
            "verified only when a check produced the verdict; everything else is a",
            "note.",
            "",
            "## The ladder",
            "",
            "| Decision | Severity | Meaning |",
            "| --- | --- | --- |",
            ladder,
            "",
            "## What is executed",
            "",
            "1. **Discovery** finds the suites of the project (pytest, npm) plus the",
            "   ones declared in `qa_policy.suites`.",
            "2. **The runner** executes the declared argv with `shell=False`, behind the",
            "   CISO command gate, with a timeout and truncated output.",
            "3. **The policy** turns counters and findings into the ladder decision",
            "   above; it never runs anything itself.",
            "",
            "## Suites of this project",
            "",
            suite_lines,
            "",
            "## What the policy controls",
            "",
            f"- Enabled: `{policy.enabled}`",
            f"- Block above `{policy.block_above.value}`, approval above "
            f"`{policy.approval_above.value}`, warn above `{policy.warn_above.value}`",
            f"- Failures block: `{policy.block_on_failures}` · missing tests block: "
            f"`{policy.block_missing_tests}` · fail closed: `{policy.fail_closed}`",
            f"- Coverage threshold: `{policy.min_coverage}%` · timeout: "
            f"`{policy.max_test_seconds}s` · flaky repeats: `{policy.flaky_repeats}`",
            "",
            "## Who decides",
            "",
            f"- The `{QA_PROFILE}` profile owns the gate: it plans the verification,",
            "  runs the suites and reports the verdict before a change is called done.",
            "- **File profiles** (profiles with a `file_match`) carry the rules of the",
            "  files they own: polishing their rules changes what QA asks for those",
            "  files.",
            "- This screen shows the same numbers the agent sees. Changing the policy",
            "  or a profile rule here changes the behaviour of every next gate.",
            "",
            "## Where the data lives",
            "",
            "- Policy overrides: `qa_policy` of the project settings.",
            "- Run history: `.codx/qa/runs/`.",
            "- Audit journal: `.codx/harness/audit.jsonl` (`qa_verdict` entries).",
        ]
    )


def status(settings: Any, runs_limit: int = 20) -> Dict[str, Any]:
    """Return the whole state of QA for one project.

    Args:
        settings: Project settings.
        runs_limit: How many run summaries the history carries.

    Returns:
        Dict: Policy, suites, tests, KPIs, coverage, profiles and the
        explanation of how QA works.
    """
    policy = resolve_policy(settings)
    root = project_path(settings)
    suites = detect_suites(root, policy)
    inventory = test_inventory(settings, policy)
    store = RunStore(settings)
    history = store.list_runs(limit=runs_limit)
    return {
        "project": {
            "id": str(getattr(settings, "project_id", "") or ""),
            "name": str(getattr(settings, "project_name", "") or ""),
            "path": root,
            "codx_path": str(getattr(settings, "codx_path", "") or ""),
            "runs_folder": qa_path(settings, "runs"),
        },
        "enabled": bool(policy.enabled),
        "profile": QA_PROFILE,
        "policy": policy_state(settings),
        "suites": suite_catalog(suites),
        "tests": {key: inventory[key] for key in ("totals", "groups", "counted", "truncated")},
        "coverage": coverage_state(settings, policy),
        "kpis": store.kpis(),
        "runs": history,
        "latest": store.latest_run(),
        "profiles": file_profiles(settings),
        "how_it_works": how_it_works(policy, suites),
        "max_runs": MAX_RUNS,
    }


def history(settings: Any, limit: int = 20) -> Dict[str, Any]:
    """Return the run history and the KPIs derived from it."""
    store = RunStore(settings)
    return {
        "runs": store.list_runs(limit=limit),
        "kpis": store.kpis(),
        "latest": store.latest_run(),
    }


def clear_runs(settings: Any) -> Dict[str, Any]:
    """Delete the run history of the project (the policy is untouched)."""
    removed = clear_history(settings)
    return {"removed": removed, "runs": [], "kpis": RunStore(settings).kpis()}


# -----------------------------------------------------------------------------
# QA conversation
# -----------------------------------------------------------------------------
def chat_context(
    settings: Any,
    question: str = "",
    profile: str = "",
    profile_rules: Optional[List[str]] = None,
) -> str:
    """Build the message that starts a QA conversation with the agent.

    The conversation must be able to change behaviour, so it starts from the
    evidence: the policy, the last runs, the suites, the failing tests and the
    rules of the profile being polished.

    Args:
        settings: Project settings.
        question: What the user wants to change or understand.
        profile: File profile being polished (``""`` = the QA profile itself).
        profile_rules: Rule titles the user selected in that profile.

    Returns:
        str: Markdown message for the ``qa`` profile.
    """
    policy = resolve_policy(settings)
    store = RunStore(settings)
    kpis = store.kpis()
    latest = store.latest_run()
    suites = detect_suites(project_path(settings), policy)
    lines = [
        "# QA review request",
        "",
        f"Project: **{getattr(settings, 'project_name', '') or 'project'}**",
        f"Policy: `enabled={policy.enabled}`, block >= `{policy.block_above.value}`, "
        f"approval >= `{policy.approval_above.value}`, warn >= `{policy.warn_above.value}`, "
        f"min coverage `{policy.min_coverage}%`, fail_closed={policy.fail_closed}",
        "",
        "## Suites",
        *[
            f"- `{suite.name}` ({suite.kind}) "
            + ("available" if suite.available else f"unavailable: {suite.reason}")
            for suite in suites
        ],
        "",
        "## Last runs",
        f"- Runs recorded: {kpis.get('runs')} · green: {kpis.get('green')} · "
        f"pass rate: {kpis.get('pass_rate')}%",
        f"- Last run: {kpis.get('latest_at') or 'never'} "
        f"({kpis.get('latest_action') or 'n/a'})",
    ]
    if latest:
        totals = latest.get("totals") or {}
        lines.append(
            f"- `{latest.get('label') or latest.get('scope')}` — "
            f"{totals.get('passed', 0)} passed, {totals.get('failed', 0)} failed, "
            f"{totals.get('errors', 0)} errors in {latest.get('duration_seconds')}s"
        )
        for run in (latest.get("runs") or [])[:5]:
            lines.append(f"  - {run.get('suite')}: {run.get('error') or 'ok'}")
            for failure in (run.get("failures") or [])[:10]:
                lines.append(f"    - failing: `{failure.get('id')}`")
    if kpis.get("top_failures"):
        lines += ["", "## Tests that fail the most"]
        lines += [
            f"- `{item['id']}` ({item['suite']}) — {item['count']} run(s)"
            for item in kpis["top_failures"]
        ]

    lines += ["", "## Rules under revision"]
    target = profile or QA_PROFILE
    if profile_rules:
        lines.append(f"Profile **{target}**, rules: {', '.join(f'`{r}`' for r in profile_rules)}")
    else:
        lines.append(f"Profile **{target}** (its whole rule set).")

    question = str(question or "").strip()
    if question:
        lines += ["", "## My request", question[:4000]]
    else:
        lines += [
            "",
            "## My request",
            "Review these QA rules against the evidence above and tell me what to change "
            "so the gate protects this project without slowing it down.",
        ]
    lines += [
        "",
        "## Output format",
        "1. What the QA rules should change (one bullet per rule, with the exact text to",
        "   add or replace, in Markdown).",
        "2. What to change in the QA policy (field → value, and why).",
        "3. What the next run should prove.",
    ]
    return "\n".join(lines)[:60000]


# -----------------------------------------------------------------------------
# Report helpers used by the router
# -----------------------------------------------------------------------------
def plain_verdict(record: Dict[str, Any]) -> Dict[str, Any]:
    """Return the compact verdict block of a run record (for a table row)."""
    verdict = record.get("verdict") or {}
    return {
        "action": verdict.get("action") or record.get("action") or "",
        "passed": bool(verdict.get("passed", record.get("passed"))),
        "summary": verdict.get("summary") or record.get("summary") or "",
        "metrics": verdict.get("metrics") or {},
        "findings": [
            {
                "rule_id": finding.get("rule_id"),
                "title": finding.get("title"),
                "severity": finding.get("severity"),
                "path": finding.get("path"),
                "remediation": finding.get("remediation"),
            }
            for finding in (verdict.get("findings") or [])
        ],
    }


def is_action(value: str) -> bool:
    """Whether *value* is a known ladder action."""
    return str(value or "") in {item.value for item in QaAction}


def coverage_note(policy: QaPolicy, settings: Any) -> str:
    """Return a one line coverage note (used by the status payload)."""
    state = coverage_state(settings, policy)
    if not state["available"]:
        return "no coverage report found (coverage.xml, coverage.json or istanbul coverage-summary.json)"
    return f"{state['percent']}% vs threshold {state['threshold']}% ({state['status']})"


def summary_line(record: Dict[str, Any]) -> str:
    """Return the one line summary of a stored run."""
    return str(record.get("summary") or run_summary(record).get("summary") or "")


__all__ = [
    "LADDER",
    "QA_PROFILE",
    "chat_context",
    "clear_runs",
    "coverage_note",
    "coverage_state",
    "file_profiles",
    "history",
    "how_it_works",
    "policy_state",
    "project_path",
    "reset_policy",
    "run_tests",
    "status",
    "summary_line",
    "test_inventory",
    "update_policy",
]

# Made with ❤️ by codx-junior
