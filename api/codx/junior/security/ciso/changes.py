"""Per-file CISO severity for the files changed in the working tree.

The Git view lists the staged and not-staged files, but until now nothing in
that list said WHICH file the commit gate would stop on: the verdict only
existed at commit time (on stderr) or inside the scan report. This module
answers that question for the changed files themselves.

It reports the highest severity found **per path**, in the same vocabulary the
gate uses (``low``/``medium``/``high``/``critical``), and only the levels a
reviewer must see: ``medium``, ``high`` and ``critical``. A ``low`` warning next
to a filename is noise and never blocks anything.

What is inspected
    The staged files use the *index* blob (what the next commit carries), the
    worktree files use the content on disk, so a staged token is flagged even
    when the file was edited afterwards. Only the changed files are read, never
    the whole project.

What is never exposed
    Only the rule id, the severity and the location. The matched credential is
    not returned, so it cannot leak through the changes tree.

Made with ❤️ by codx-junior
"""

import os
import subprocess
from typing import Any, Dict, List, Optional

#: Working tree group keys, matching the Git view (`staged` / `changes`).
STAGED = "staged"
WORKTREE = "worktree"
GROUP_KEYS = (STAGED, WORKTREE)

#: Severity levels ordered from least to most severe.
SEVERITY_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}

#: Only these levels are reported in the changes tree, and the floor is a
#: deliberate product decision: `medium` is the point where a finding stops
#: being cosmetic.
REPORTED_SEVERITIES = ("medium", "high", "critical")
MIN_REPORTED_RANK = SEVERITY_RANK["medium"]

#: There is deliberately NO file cap: every staged and every modified file is
#: inspected, always. A reviewer must never be told "clean" because the tree
#: stopped reading after an arbitrary number of files, and a badge that only
#: covers the first N paths silently hides the file that blocks the commit. A
#: long change list only costs time, and the scan runs when the groups change,
#: not on every render.


def _severity_name(value: Any) -> str:
    """
    Return the lowercase name of a severity (enum or string).

    Args:
        value: ``SecuritySeverity`` member or its string representation.

    Returns:
        str: ``info``/``low``/``medium``/``high``/``critical`` (empty when
        unknown).
    """
    if value is None:
        return ""
    name = getattr(value, "value", None) or getattr(value, "name", None) or value
    return str(name).strip().lower()


def _git(repo_path: Optional[str], args: List[str]) -> str:
    """
    Run one git command and return its stdout (empty when it fails).

    Args:
        repo_path: Working directory of the command.
        args: Git arguments.

    Returns:
        str: Raw stdout, or ``""`` when git is missing or the command failed.
    """
    try:
        completed = subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            cwd=repo_path,
        )
    except OSError:
        return ""
    if completed.returncode != 0:
        return ""
    return completed.stdout or ""


def repo_root(repo_path: Optional[str] = None) -> str:
    """
    Return the repository root, so every reported path has one common base.

    Args:
        repo_path: Any directory inside the checkout.

    Returns:
        str: Absolute path of the checkout (falls back to *repo_path*).
    """
    root = _git(repo_path, ["rev-parse", "--show-toplevel"]).strip()
    if root:
        return root
    return os.path.abspath(repo_path or os.getcwd())


def _split_paths(output: str) -> List[str]:
    """Split a ``-z`` (NUL separated) git path listing into paths."""
    return [item for item in (output or "").split("\x00") if item.strip()]


def changed_paths(repo_path: Optional[str] = None) -> Dict[str, List[str]]:
    """
    List the changed files per group, relative to the repository root.

    ``--diff-filter=ACMR`` keeps only paths that still exist in the version
    being inspected: a deletion has no content to scan.

    Args:
        repo_path: Repository to inspect (``None`` = current directory).

    Returns:
        Dict: ``{"staged": [...], "worktree": [...]}``.
    """
    root = repo_root(repo_path)
    staged = _split_paths(
        _git(root, ["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"])
    )
    worktree = _split_paths(
        _git(root, ["diff", "--name-only", "--diff-filter=ACMR", "-z"])
    )
    worktree += _split_paths(
        _git(root, ["ls-files", "--others", "--exclude-standard", "-z"])
    )
    return {
        STAGED: sorted(set(staged)),
        WORKTREE: sorted(set(worktree)),
    }


def _path_text(path: str, group: str, root: str, policy: Any, scanner: Any) -> Optional[str]:
    """
    Return the content to scan for *path*: the index blob or the disk file.

    Args:
        path: Repository-relative path.
        group: ``staged`` or ``worktree``.
        root: Repository root.
        policy: Effective CISO policy (size limit).
        scanner: The scanner module (imported by the caller).

    Returns:
        Optional[str]: Text to scan, or ``None`` when it cannot be read.
    """
    if group == STAGED:
        from codx.junior.security.ciso import precommit

        return precommit.staged_content(path, root)
    absolute = os.path.join(root, path)
    if not os.path.isfile(absolute):
        return None
    content, _truncated = scanner.read_text_file(absolute, policy.max_scan_bytes)
    return content


def _empty_entry(path: str) -> dict:
    """Return a new aggregate for *path* (highest severity wins)."""
    return {
        "path": path,
        "severity": "",
        "rank": 0,
        "rules": [],
        "groups": [],
        "findings": 0,
        "blocking": False,
    }


def scan_changed_files(repo_path: Optional[str] = None, settings: Any = None) -> dict:
    """
    Scan the changed files and report a severity for each one of them.

    Args:
        repo_path: Repository to inspect (``None`` = current directory).
        settings: Optional project settings, used to resolve the CISO policy.

    Returns:
        dict: ``success``, ``error``, ``scanned``, ``skipped``, ``truncated``
        (always ``False``: every changed file is inspected), ``staged``/
        ``worktree`` (changed file counters) and ``files``: a map of
        repository-relative path to ``{path, severity, rules, groups, findings,
        blocking}``. Only ``medium``/``high``/``critical`` entries appear.

    Example:
        >>> scan_changed_files("/path/to/project")["files"]
        {'config.py': {'path': 'config.py', 'severity': 'critical',
                       'rules': ['secret.openai-key'], 'groups': ['staged'],
                       'findings': 1, 'blocking': True}}
    """
    result = {
        "success": True,
        "error": None,
        "scanned": 0,
        "skipped": 0,
        "truncated": False,
        "staged": 0,
        "worktree": 0,
        "files": {},
    }
    try:
        from codx.junior.security.ciso import policy as ciso_policy
        from codx.junior.security.ciso import precommit, scanner
        from codx.junior.security.ciso.models import SecurityCategory
    except Exception as ex:  # pragma: no cover - depends on the environment
        result["success"] = False
        result["error"] = f"the security scanner is not importable ({ex})"
        return result

    policy = ciso_policy.resolve_policy(settings)
    if not getattr(policy, "enabled", True):
        # The project disabled CISO: the tree shows no badge at all instead of
        # a stale one.
        return result

    try:
        root = repo_root(repo_path)
        groups = changed_paths(root)
    except (OSError, subprocess.CalledProcessError) as ex:
        result["success"] = False
        result["error"] = f"could not read the changed files ({ex})"
        return result

    result["staged"] = len(groups[STAGED])
    result["worktree"] = len(groups[WORKTREE])

    entries: Dict[str, dict] = {}
    for group in GROUP_KEYS:
        for path in groups[group]:
            if not path or scanner.is_binary_path(path):
                result["skipped"] += 1
                continue
            text = _path_text(path, group, root, policy, scanner)
            if not text:
                result["skipped"] += 1
                continue
            try:
                findings, _truncated = scanner.collect_findings(
                    text, path=path, policy=policy
                )
                findings = precommit.relevant_findings(findings)
            except Exception:
                # A detector failure on one file must not hide the others.
                result["skipped"] += 1
                continue
            result["scanned"] += 1
            entry = entries.setdefault(path, _empty_entry(path))
            if group not in entry["groups"]:
                entry["groups"].append(group)
            for finding in findings:
                severity = _severity_name(getattr(finding, "severity", None))
                rank = SEVERITY_RANK.get(severity, 0)
                if rank < MIN_REPORTED_RANK:
                    continue
                entry["findings"] += 1
                rule = getattr(finding, "rule_id", "") or ""
                if rule and rule not in entry["rules"]:
                    entry["rules"].append(rule)
                if rank > entry["rank"]:
                    entry["rank"] = rank
                    entry["severity"] = severity
                if not entry["blocking"]:
                    entry["blocking"] = bool(
                        precommit.blocking_findings(findings, SecurityCategory)
                    )

    files: Dict[str, dict] = {}
    for path, entry in entries.items():
        if entry["rank"] < MIN_REPORTED_RANK:
            continue
        files[path] = {
            "path": path,
            "severity": entry["severity"],
            "rules": entry["rules"],
            "groups": entry["groups"],
            "findings": entry["findings"],
            "blocking": entry["blocking"],
        }
    result["files"] = dict(
        sorted(
            files.items(),
            key=lambda item: (-SEVERITY_RANK.get(item[1]["severity"], 0), item[0]),
        )
    )
    return result
