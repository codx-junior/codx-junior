"""QA runner: execute a test suite and parse its result.

Design rules
    1. **No shell.** The command is an argv list executed with
       ``shell=False``; nothing the model writes can reach a shell parser.
    2. **Declared commands only.** The argv comes from the detected suite or
       from the project policy, never from free text. ``extra_args`` is
       validated character by character and rejected when it carries a shell
       metacharacter.
    3. **CISO first.** Before executing anything the composed command line is
       handed to the CISO command gate, so the QA subsystem inherits the
       security policy of the project instead of duplicating it.
    4. **Bounded.** Every run has a timeout and its output is truncated: a test
       suite that floods the console must not blow up the chat context.

Made with ❤️ by codx-junior
"""

import logging
import os
import re
import shlex
import subprocess
import time
from typing import Any, Dict, List, Optional, Tuple

from codx.junior.quality.qa.models import QaSuite, TestResult, TestRun

logger = logging.getLogger(__name__)

#: Output kept from a run (the tail carries the failures).
MAX_OUTPUT_CHARS = 8000

#: Characters an ``extra_args`` entry may contain. Anything else is refused:
#: the runner never needs a semicolon, a redirection or a heredoc.
SAFE_ARG_CHARS = re.compile(r"^[\w@%+=:,./\-\[\]{}()*?~^]+$")

#: Absolute ceiling for a single run, whatever the policy says.
MAX_TIMEOUT_SECONDS = 3600

_PYTEST_SUMMARY = re.compile(r"(\d+)\s+(passed|failed|error|errors|skipped|xfailed|xpassed|warnings?)")
_PYTEST_FAILURE = re.compile(r"^(?:FAILED|ERROR)\s+(\S+)(?:\s+-\s+(.*))?$", re.MULTILINE)
_NPM_SUMMARY = re.compile(r"Tests:\s*(.*)", re.IGNORECASE)
_NPM_COUNT = re.compile(r"(\d+)\s+(failed|passed|pending|skipped|todo)", re.IGNORECASE)
_NPM_FAILURE = re.compile(r"^\s*(?:✕|×|FAIL)\s+(.+)$", re.MULTILINE)

#: Lines that explain why a suite died before executing a single test.
_ERROR_HINT = re.compile(
    r"(no module named|command not found|not found|not available|permission denied|"
    r"error:|syntaxerror|traceback)",
    re.IGNORECASE,
)


# -----------------------------------------------------------------------------
# Command composition
# -----------------------------------------------------------------------------
def validate_args(extra_args: Optional[List[str]]) -> Tuple[List[str], Optional[str]]:
    """Validate the extra arguments of a run.

    Args:
        extra_args: Arguments the caller wants to append to the suite command.

    Returns:
        tuple: ``(accepted, error)``; ``error`` is a message when the list is
        refused (the runner then refuses to execute anything).

    Example:
        >>> validate_args(["-k", "login"])
        (['-k', 'login'], None)
        >>> validate_args(["a; rm -rf /"])[1] is not None
        True
    """
    if not extra_args:
        return [], None
    accepted: List[str] = []
    for raw in extra_args:
        item = str(raw)
        if not item or not SAFE_ARG_CHARS.match(item):
            return [], f"unsafe argument refused: {item!r}"
        accepted.append(item)
    return accepted, None


def _cwd_of(project_path: str, suite: QaSuite) -> str:
    """Return the working directory of *suite*."""
    if not suite.cwd or suite.cwd in (".", ""):
        return project_path
    return os.path.join(project_path, suite.cwd)


def _relative(project_path: str, suite: QaSuite, path: str) -> str:
    """Return *path* relative to the suite working directory (posix style)."""
    absolute = path if os.path.isabs(path) else os.path.join(project_path, path)
    cwd = _cwd_of(project_path, suite)
    try:
        relative = os.path.relpath(absolute, cwd)
    except ValueError:  # different drive on Windows
        return absolute
    return relative.replace(os.sep, "/")


#: Extensions a suite kind can collect when a run is restricted to paths.
#:
#: A file of another kind (a shell script of the installer handed to pytest)
#: makes the whole run die before executing a single test — pytest answers
#: "file or directory not found" for a ``.sh`` and exits with code 4.
_SUITE_SUFFIXES: Dict[str, Tuple[str, ...]] = {
    "pytest": (".py",),
    "npm": (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".mts", ".cts", ".vue"),
}


def _inside(path: str, directory: str) -> bool:
    """Return ``True`` when *path* is *directory* or lives inside it."""
    root = os.path.realpath(directory)
    candidate = os.path.realpath(path)
    return candidate == root or candidate.startswith(root + os.sep)


def _project_relative(project_path: str, absolute: str) -> str:
    """Return *absolute* relative to the project root (posix style)."""
    try:
        relative = os.path.relpath(absolute, project_path)
    except ValueError:  # pragma: no cover - different drive on Windows
        return absolute
    return relative.replace(os.sep, "/")


def _resolve_selection(
    project_path: str, suite: QaSuite, paths: Optional[List[str]]
) -> Tuple[List[str], List[str]]:
    """Resolve the caller selection against the suite working directory.

    A caller names tests **project-root-relative** (``api/tests/x.py``) while the
    process starts in the suite ``cwd`` (``api``): pytest then answers "file or
    directory not found" and exits with code 4, executing nothing — the run was
    reported as a mild ``tests.run-error`` and the change could still be scored
    as green. Every path is therefore resolved once, here, and the form the
    command needs is produced by :func:`selection_paths`.

    Args:
        project_path: Absolute project path.
        suite: Suite to execute.
        paths: Test files / folders the caller selected.

    Returns:
        tuple: ``(accepted, dropped)``; ``accepted`` are absolute paths inside
        the suite directory, ``dropped`` are ``"<path> (<reason>)"`` strings.
    """
    allowed = _SUITE_SUFFIXES.get(str(suite.kind or "").lower())
    cwd = _cwd_of(project_path, suite)
    accepted: List[str] = []
    dropped: List[str] = []
    for raw in paths or []:
        path = str(raw or "").strip()
        if not path:
            continue
        absolute = path if os.path.isabs(path) else os.path.join(project_path, path)
        if not os.path.exists(absolute) and not os.path.isabs(path):
            # Callers also name paths relative to the suite cwd (the form the
            # file tools show), so try that form before dropping the path.
            alternative = os.path.join(cwd, path)
            if os.path.exists(alternative):
                absolute = alternative
        if not os.path.exists(absolute):
            dropped.append(f"{path} (not found)")
            continue
        if not _inside(absolute, cwd):
            dropped.append(
                f"{path} (outside the suite directory `{suite.cwd or '.'}`)"
            )
            continue
        if not os.path.isdir(absolute) and allowed:
            if os.path.splitext(absolute)[1].lower() not in allowed:
                dropped.append(f"{path} (not a `{suite.kind}` test file)")
                continue
        accepted.append(absolute)
    if dropped:
        logger.info(
            "qa run: %s cannot collect %s, running the rest",
            suite.label,
            "; ".join(dropped[:5]),
        )
    return accepted, dropped


def selection_paths(
    project_path: str, suite: QaSuite, paths: Optional[List[str]]
) -> Tuple[List[str], List[str]]:
    """Return ``(argv_paths, dropped)`` for a run restricted to *paths*.

    ``argv_paths`` are relative to the directory the process really runs in (the
    suite ``cwd``), which is the only form pytest can resolve from there.
    """
    accepted, dropped = _resolve_selection(project_path, suite, paths)
    return [_relative(project_path, suite, absolute) for absolute in accepted], dropped


def _collectable_paths(
    project_path: str, suite: QaSuite, paths: Optional[List[str]]
) -> List[str]:
    """Return the *paths* the suite can actually collect.

    A change set mapped to tests can name files the suite does not own (a shell
    test of the installer inside a pytest run) or files that no longer exist (a
    deleted test). Passing them to the command makes the suite fail before
    running anything, which reports the *change* as broken for a reason that has
    nothing to do with it. Those paths are dropped here, so the run still covers
    the tests it can collect.

    Args:
        project_path: Absolute project path.
        suite: Suite to execute.
        paths: Test files / folders the caller selected.

    Returns:
        List[str]: The paths that exist and that the suite kind can collect.
            Folders are always kept (the suite discovers inside them) and an
            unknown kind keeps everything that exists.
    """
    accepted, _ = _resolve_selection(project_path, suite, paths)
    return [_project_relative(project_path, absolute) for absolute in accepted]


#: Public alias: a gate must know whether a selection is collectable *before*
#: it decides to execute anything, without importing a private helper.
collectable_paths = _collectable_paths


def build_command(
    project_path: str,
    suite: QaSuite,
    paths: Optional[List[str]] = None,
    extra_args: Optional[List[str]] = None,
) -> Tuple[List[str], Optional[str]]:
    """Compose the argv of a run.

    Args:
        project_path: Absolute project path.
        suite: Suite to execute.
        paths: Optional test files / folders to restrict the run.
        extra_args: Validated extra arguments.

    Returns:
        tuple: ``(argv, error)``.
    """
    args, error = validate_args(extra_args)
    if error:
        return [], error

    argv = list(suite.command) + args
    selected, _ = selection_paths(project_path, suite, paths)
    argv.extend(selected)
    return argv, None


def _ciso_block(command_line: str, settings: Any) -> Optional[str]:
    """Ask the CISO gate whether *command_line* may run.

    Args:
        command_line: Human readable command (for the verdict).
        settings: Project settings.

    Returns:
        Optional[str]: The block reason, or ``None`` when it may run.
    """
    try:
        from codx.junior.security.ciso import gate as ciso_gate

        verdict = ciso_gate.guard_command(command_line, settings=settings)
        if verdict is not None and getattr(verdict, "blocked", False):
            return f"blocked by the CISO command gate ({verdict.summary})"
    except Exception as ex:  # pragma: no cover - the gate must never break QA
        logger.debug("QA runner: CISO command gate unavailable: %s", ex)
    return None


# -----------------------------------------------------------------------------
# Output parsing
# -----------------------------------------------------------------------------
def _output_of(stdout: str, stderr: str) -> str:
    """Join and truncate the process output."""
    merged = "\n".join(part for part in (stdout or "", stderr or "") if part)
    if len(merged) > MAX_OUTPUT_CHARS:
        merged = "…\n" + merged[-MAX_OUTPUT_CHARS:]
    return merged


def _error_detail(output: str, limit: int = 300) -> str:
    """Return the line of *output* that explains a run that never started.

    When a suite dies before pytest prints its summary (missing module, wrong
    interpreter, unreadable file) the exit code alone says nothing: the reason
    is in stderr. Keep the most relevant line so the verdict is actionable.

    Args:
        output: Combined stdout/stderr of the run.
        limit: Maximum length of the returned line.

    Returns:
        str: The explaining line, or ``""`` when the output is empty.

    Example:
        >>> _error_detail("/usr/bin/python3: No module named pytest")
        '/usr/bin/python3: No module named pytest'
    """
    lines = [line.strip() for line in (output or "").splitlines() if line.strip()]
    if not lines:
        return ""
    detail = next((line for line in reversed(lines) if _ERROR_HINT.search(line)), lines[-1])
    return detail[:limit]


def parse_pytest(output: str) -> Dict[str, Any]:
    """Parse the counters and the failures of a pytest run.

    Args:
        output: Combined stdout/stderr of the run.

    Returns:
        dict: ``passed``, ``failed``, ``errors``, ``skipped`` and ``failures``.
    """
    counts = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    for match in _PYTEST_SUMMARY.finditer(output or ""):
        number = int(match.group(1))
        kind = match.group(2)
        if kind == "error" or kind == "errors":
            counts["errors"] = max(counts["errors"], number)
        elif kind in counts:
            counts[kind] = max(counts[kind], number)

    failures: List[TestResult] = []
    for match in _PYTEST_FAILURE.finditer(output or ""):
        status = "failed" if match.group(0).startswith("FAILED") else "error"
        failures.append(
            TestResult(id=match.group(1).strip(), status=status, message=(match.group(2) or "").strip())
        )
    return {**counts, "failures": failures}


def parse_npm(output: str) -> Dict[str, Any]:
    """Parse the counters and the failures of an ``npm test`` run."""
    counts = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    for line in _NPM_SUMMARY.findall(output or ""):
        for number, kind in _NPM_COUNT.findall(line):
            key = "failed" if kind == "failed" else ("skipped" if kind in ("skipped", "todo", "pending") else "passed")
            counts[key] = max(counts[key], int(number))

    failures: List[TestResult] = [
        TestResult(id=match.strip(), status="failed")
        for match in _NPM_FAILURE.findall(output or "")
    ]
    return {**counts, "failures": failures}


def parse_output(kind: str, output: str) -> Dict[str, Any]:
    """Parse the output of a suite, according to its kind."""
    if kind == "pytest":
        return parse_pytest(output)
    if kind in ("npm", "node"):
        return parse_npm(output)
    parsed = parse_pytest(output)
    if not any(parsed[key] for key in ("passed", "failed", "errors", "skipped")):
        parsed = parse_npm(output)
    return parsed


# -----------------------------------------------------------------------------
# Execution
# -----------------------------------------------------------------------------
def run_suite(
    suite: QaSuite,
    project_path: str,
    paths: Optional[List[str]] = None,
    timeout: Optional[int] = None,
    extra_args: Optional[List[str]] = None,
    settings: Any = None,
) -> TestRun:
    """Run one test suite and return its result.

    Args:
        suite: Suite to execute.
        project_path: Absolute project path.
        paths: Optional test files / folders to restrict the run.
        timeout: Seconds before the run is killed (policy default when omitted).
        extra_args: Extra arguments (validated, rejected when unsafe).
        settings: Project settings (used by the CISO command gate).

    Returns:
        TestRun: Result of the execution; ``error`` is set when it never ran.

    Example:
        >>> run_suite(QaSuite(name="s", kind="pytest", command=["true"]), ".")  # doctest: +SKIP
    """
    seconds = min(int(timeout or 900), MAX_TIMEOUT_SECONDS)
    cwd = _cwd_of(project_path, suite)
    run = TestRun(suite=suite.name or suite.kind, cwd=cwd)

    if not suite.available:
        run.ok = False
        run.error = suite.reason or "suite not available"
        return run

    argv, error = build_command(project_path, suite, paths=paths, extra_args=extra_args)
    if error:
        run.ok = False
        run.error = error
        return run
    run.command = argv

    block_reason = _ciso_block(shlex.join(argv), settings)
    if block_reason:
        run.ok = False
        run.error = block_reason
        return run

    started = time.time()
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, shell disabled
            argv,
            cwd=cwd if os.path.isdir(cwd) else project_path,
            capture_output=True,
            text=True,
            timeout=seconds,
            shell=False,
            check=False,
        )
        stdout, stderr, code = completed.stdout or "", completed.stderr or "", completed.returncode
    except subprocess.TimeoutExpired as ex:
        run.duration_seconds = time.time() - started
        run.timed_out = True
        run.ok = False
        run.returncode = -1
        run.error = f"timed out after {seconds}s"
        run.output_tail = _output_of(
            ex.stdout.decode(errors="replace") if isinstance(ex.stdout, bytes) else (ex.stdout or ""),
            ex.stderr.decode(errors="replace") if isinstance(ex.stderr, bytes) else (ex.stderr or ""),
        )
        return run
    except FileNotFoundError:
        run.duration_seconds = time.time() - started
        run.ok = False
        run.error = f"command not found: {argv[0] if argv else ''}"
        return run
    except Exception as ex:
        run.duration_seconds = time.time() - started
        run.ok = False
        run.error = f"{type(ex).__name__}: {ex}"
        return run

    run.duration_seconds = time.time() - started
    run.returncode = code
    run.output_tail = _output_of(stdout, stderr)
    parsed = parse_output(suite.kind, run.output_tail)
    run.passed = parsed["passed"]
    run.failed = parsed["failed"]
    run.errors = parsed["errors"]
    run.skipped = parsed["skipped"]
    run.failures = parsed["failures"][:25]
    run.total = run.passed + run.failed + run.errors + run.skipped
    run.ok = code == 0 and run.failed == 0 and run.errors == 0
    _, dropped = selection_paths(project_path, suite, paths)
    if paths and (code in (4, 5) or (run.total == 0 and not run.failures)):
        # A selection that executes nothing must never reach the gate as a mild
        # environment warning: `passed=0, failed=0` left the verdict at `allow`
        # (or `require_approval`) while not a single test had run. The gate
        # escalates an error that names a missing path to HIGH severity, so the
        # wording says what really happened instead of only quoting the code.
        run.error = (
            f"`{suite.label}` executed no test from the selection "
            f"(cwd `{suite.cwd or '.'}`, exit code {code}): the selected tests "
            "were not found by the runner"
            + (f"; dropped: {'; '.join(dropped[:5])}" if dropped else "")
            + ". Nothing was executed, so nothing is proven."
        )
        return run
    if not run.ok and not run.failures and not run.total:
        if code == 5 and str(suite.kind or "").lower() == "pytest":
            # pytest exit code 5 = "no tests collected": the selection names
            # files that declare no test, so nothing was executed.
            run.error = (
                "pytest collected no test from the selection — nothing was executed, "
                "so nothing is proven. Call `qa_plan` to see the tests mapped to the "
                "change, or name a test file / folder that declares tests."
            )
        else:
            detail = _error_detail(run.output_tail)
            run.error = f"exited with code {code}" + (f": {detail}" if detail else "")
    return run
