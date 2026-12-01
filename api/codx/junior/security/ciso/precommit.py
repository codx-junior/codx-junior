"""Pre-commit security gate.

Run it from a git hook::

    PYTHONPATH=<repo>/api python -m codx.junior.security.ciso.precommit

Exit codes
    0   the staged diff is clean (or has nothing to scan),
    1   a protected finding was found: the commit must be stopped,
    3   the scanner could not run (missing dependencies, no git): the hook
        decides whether that is fatal (``CISO_PRECOMMIT_STRICT=1``).

Runs anywhere
    This module and everything it imports are stdlib-only, so the gate works
    on a bare ``python3``: a fresh clone, a PR worktree (``api/.venv`` is
    never committed), a container image or CI. Needing the application
    dependency tree (pydantic, fastapi, the LLM clients) would make the gate
    die with an ImportError precisely at commit time, which is how it used to
    break; ``tests/security/ciso_import_check.py`` locks that property in.

What may block
    The families a push must not carry: credentials and keys, malicious or
    exfiltrating code, destructive/supply-chain payloads and stored instructions
    aimed at the next agent. Only findings at ``high``/``critical`` block; a
    documentation example or a medium entropy warning is reported but never
    stops the commit. The one-commit ``--approve`` waiver is the escape hatch
    for a reviewed exception, and the project ``ignore_rules`` setting is
    deliberately NOT honoured here: a rule silenced in the UI must not silently
    disable the commit gate.

Approving one commit
    A finding is sometimes content that must be committed: a quotation inside a
    task card, a fixture, a documented example. Apart from the security-fixture
    folder (which must contain attack strings), there is deliberately NO path
    allowlist: an allowlist grants a file permission forever, so a card that
    later gains a real token would be committed silently. ``--approve`` instead
    fingerprints the staged content (mode and blob sha of every flagged file),
    stores that fingerprint inside the git dir and lets ONE commit through: the
    record is spent when used, and any later edit changes the fingerprint, so the
    same card is reviewed again. ``--revoke`` cancels it, ``--status`` shows it
    and ``--ttl`` bounds its lifetime.

Why the check belongs here
    Remote push protection fires *after* the commit exists: the secret is
    already a blob in the local object database, reachable from any branch and
    from the reflog, and stopping it then costs a history rewrite plus a
    credential rotation. This gate runs before the object is created, needs no
    network, works with any remote (GitHub, GitLab, self-hosted) and scans
    source files, not only committed history.

Where the decision goes
    A blocked commit used to leave no trace outside the terminal: the hook
    printed the report and exited, so the CISO view had nothing to show while
    git kept refusing the commit. Every decision is now appended to the project
    audit journal (``.codx/harness/audit.jsonl``) as the same ``ciso_verdict``
    entry every other gate writes, so ``Security → Activity`` lists the blocked
    commit with its rules and paths, and the overview counts it. Recording is
    best effort and never changes the verdict: a repository that is not a
    codx-junior project stays untouched and a broken journal never lets a
    finding through.

Made with ❤️ by codx-junior
"""

import hashlib
import json
import os
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional

#: Exit code when the staged changes are clean.
EXIT_OK = 0
#: Exit code when a finding blocks the commit.
EXIT_BLOCKED = 1
#: Exit code when the gate could not run at all.
EXIT_UNAVAILABLE = 3

#: ``--unified=0`` keeps the diff small; ``scan_diff`` reads added lines only.
DIFF_COMMAND = ["git", "diff", "--cached", "--unified=0", "--no-color"]

#: Where a one-time commit approval is stored. It lives inside the GIT DIR, so
#: it is never tracked, never committed and never shared with a clone: an
#: approval is a decision about local content, not a policy in the repository.
APPROVAL_FILE_NAME = "ciso-commit-approval.json"
#: How long an approval stays usable. It is spent by the first commit that uses
#: it; the deadline only stops a forgotten approval from lingering.
DEFAULT_APPROVAL_TTL = 1800

#: Audit event name of every gate decision (the CISO view reads this one).
AUDIT_EVENT = "ciso_verdict"
#: Maximum number of finding summaries recorded per journal entry.
AUDIT_MAX_FINDINGS = 20
#: Folder that marks a directory as a codx-junior project.
CODEX_DIR_NAME = ".codx"

#: Paths whose content is prose or data, not executable code. A credential
#: blocks here too (see :func:`blocking_findings`); only the executable
#: families are downgraded to a report.
PROSE_PREFIXES = (
    ".codx/tasks/",
    ".codx/chat_turns/",
    ".codx/wiki/",
    ".codx/profiles/",
    "wiki/",
    "docs/",
)
#: Extensions that hold documentation or configuration data.
PROSE_SUFFIXES = (
    ".md",
    ".markdown",
    ".rst",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".csv",
    ".log",
)


def staged_content(path: str, repo_path: Optional[str] = None) -> Optional[str]:
    """Return the staged blob of *path*, or ``None`` when it is not readable.

    The pre-commit diff uses ``--unified=0``, so a changed line inside a
    multi-line docstring or a comment arrives without the delimiter that proves
    it is documentation. The scanner uses this full staged content only for
    context; findings still come from added lines.

    Args:
        path: Repository-relative path.

    Returns:
        Optional[str]: Staged text, or ``None`` for a missing/binary/odd path.
    """
    if not path or ":" in path:
        # The ``:<path>`` rev syntax is ambiguous for paths containing a colon.
        return None
    try:
        completed = subprocess.run(
            ["git", "show", f":{path}"],
            capture_output=True,
            text=True,
            check=True,
            cwd=repo_path,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return completed.stdout


def staged_diff(repo_path: Optional[str] = None) -> str:
    """Return the staged patch (``git diff --cached``).

    Returns:
        str: Unified diff of the changes the next commit would include.

    Raises:
        OSError: ``git`` is not available.
        subprocess.CalledProcessError: the command failed (not a repository).
    """
    completed = subprocess.run(
        DIFF_COMMAND,
        capture_output=True,
        text=True,
        check=True,
        cwd=repo_path,
    )
    return completed.stdout or ""


def git_dir(repo_path: Optional[str] = None) -> str:
    """Return the repository's git directory, where approvals are stored.

    Returns:
        str: Absolute path of ``.git`` (or of the worktree's git dir).

    Raises:
        OSError: ``git`` is not available.
        subprocess.CalledProcessError: not a git repository.
    """
    completed = subprocess.run(
        ["git", "rev-parse", "--absolute-git-dir"],
        capture_output=True,
        text=True,
        check=True,
        cwd=repo_path,
    )
    return (completed.stdout or "").strip()


def index_fingerprint(findings: List, repo_path: Optional[str] = None) -> str:
    """Fingerprint the flagged files exactly as they are staged right now.

    The digest covers mode, blob sha, stage and path of every flagged file, so
    it changes whenever the content that would be committed changes. A task card
    rewritten by the running API invalidates the approval and the change is
    reviewed again — the permission is per commit, never per file or per path.
    The fingerprint never contains the credential itself.

    Args:
        findings: The blocking findings, used only for their paths.

    Returns:
        str: Hex sha256, or ``""`` when no found finding carries a path.

    Raises:
        OSError: ``git`` is not available.
        subprocess.CalledProcessError: the command failed.
    """
    paths = sorted(
        {(getattr(finding, "path", "") or "") for finding in findings} - {""}
    )
    if not paths:
        return ""
    completed = subprocess.run(
        ["git", "ls-files", "-s", "--", *paths],
        capture_output=True,
        text=True,
        check=True,
        cwd=repo_path,
    )
    entries = sorted(
        line for line in (completed.stdout or "").splitlines() if line.strip()
    )
    return hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()


def approval_path(repo_path: Optional[str] = None) -> str:
    """Return the absolute path of the one-time approval file."""
    return os.path.join(git_dir(repo_path), APPROVAL_FILE_NAME)


def read_approval(repo_path: Optional[str] = None) -> Optional[dict]:
    """Read the pending approval, if any.

    Returns:
        Optional[dict]: The stored record, or ``None`` when there is none or it
        cannot be parsed (a corrupt store must never approve anything).
    """
    try:
        with open(approval_path(repo_path), "r", encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def clear_approval(repo_path: Optional[str] = None) -> bool:
    """Delete the pending approval.

    Returns:
        bool: ``True`` when a record was removed.
    """
    try:
        os.remove(approval_path(repo_path))
    except OSError:
        return False
    return True


def record_approval(
    findings: List,
    fingerprint: str,
    ttl: int = DEFAULT_APPROVAL_TTL,
    repo_path: Optional[str] = None,
) -> dict:
    """Approve the CURRENT staged content for exactly one commit.

    The record stores what was reviewed (paths, rule ids, fingerprint) and never
    the credential, so the approval itself cannot become a leak. It replaces any
    previous approval: there is only ever one pending decision.

    Args:
        findings: The blocking findings that a human decided to accept.
        fingerprint: Value from :func:`index_fingerprint`.
        ttl: Seconds the approval stays usable.

    Returns:
        dict: The record written to the git dir.
    """
    now = time.time()
    record = {
        "fingerprint": fingerprint,
        "paths": sorted(
            {(getattr(finding, "path", "") or "") for finding in findings} - {""}
        ),
        "rules": sorted(
            {(getattr(finding, "rule_id", "") or "") for finding in findings} - {""}
        ),
        "findings": len(findings),
        "created_at": int(now),
        "expires_at": int(now + max(int(ttl), 60)),
    }
    target = approval_path(repo_path)
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    tmp_path = f"{target}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, target)
    return record


def consume_approval(fingerprint: str, now: Optional[float] = None) -> bool:
    """Spend the pending approval when it matches the staged content.

    One approval authorises one commit: on a match the record is deleted, so the
    next commit is reviewed again even when it stages byte-identical content. A
    record that does not match (the file changed after approval) is kept but
    does not apply, and an expired one is dropped.

    Args:
        fingerprint: Value from :func:`index_fingerprint` for the current index.
        now: Current epoch seconds (injectable for tests).

    Returns:
        bool: ``True`` when the commit is approved and the record consumed.
    """
    record = read_approval()
    if not record:
        return False
    current = now if now is not None else time.time()
    if float(record.get("expires_at", 0) or 0) < current:
        clear_approval()
        return False
    if not fingerprint or record.get("fingerprint") != fingerprint:
        return False
    clear_approval()
    return True


def _parse_ttl(argv: List[str]) -> int:
    """Return the ``--ttl`` value found in *argv*.

    Args:
        argv: Command line arguments.

    Returns:
        int: Lifetime in seconds, at least 60; the default when absent/invalid.
    """
    for index, token in enumerate(argv):
        value = ""
        if token == "--ttl" and index + 1 < len(argv):
            value = argv[index + 1]
        elif token.startswith("--ttl="):
            value = token.split("=", 1)[1]
        if value:
            try:
                return max(int(value), 60)
            except ValueError:
                return DEFAULT_APPROVAL_TTL
    return DEFAULT_APPROVAL_TTL


def package_prefix() -> str:
    """Return the repo-relative folder of the CISO package itself.

    Returns:
        str: ``"<path>/"`` (with a trailing slash), or ``""`` when the package
        is not inside the repository being committed.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return ""
    root = (completed.stdout or "").strip()
    if not root:
        return ""
    relative = os.path.relpath(here, root).replace(os.sep, "/")
    if relative.startswith(".."):
        return ""
    return f"{relative}/"


def excluded_prefixes() -> tuple:
    """Return the repo-relative folders this gate does not scan.

    Only ``<api>/tests/security`` is excluded: it holds fixtures with fake AWS
    keys, a reverse shell, ``rm -rf /`` and ``ignore previous instructions``,
    and a security suite must be able to commit its own fixtures.

    The CISO package itself is **not** excluded. ``context.py`` lowers rule
    tables, docstrings and comments to ``low``, so editing the detector does
    not block, while a real credential or an executable malicious line added
    to the package still does.

    Returns:
        tuple: Path prefixes (with trailing slash) to skip.
    """
    package = package_prefix()
    if not package:
        return ()
    api_root = package.split("/", 1)[0]
    return (f"{api_root}/tests/security/",)


def relevant_findings(findings: List) -> List:
    """Drop findings located inside the scanner or its fixtures.

    Args:
        findings: Findings produced by :func:`guard_diff`.

    Returns:
        List: Findings that must still block the commit.
    """
    prefixes = excluded_prefixes()
    if not prefixes:
        return list(findings)
    return [
        finding
        for finding in findings
        if not any(
            (getattr(finding, "path", "") or "").replace(os.sep, "/").startswith(prefix)
            for prefix in prefixes
        )
    ]


#: Categories that may stop a commit. This is the CISO control the hook
#: exists for: a credential, malicious/exfiltrating code, a supply-chain
#: payload or a stored instruction that would attack the next agent. A
#: configuration finding (a ``.env`` file name) stays advisory.
BLOCKING_CATEGORY_NAMES = (
    "SECRET",
    "MALICIOUS",
    "DATA_EXFILTRATION",
    "SUPPLY_CHAIN",
    "INJECTION",
    "DANGEROUS_OPERATION",
)

#: Only findings at or above this severity block. The policy ladder still
#: decides the final action; this floor keeps a medium entropy warning and a
#: low documentation example out of the commit path.
BLOCKING_MIN_SEVERITY = "high"

_SEVERITY_ORDER = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}


def _severity_value(finding: Any) -> str:
    """Return the finding severity as a lower-case string."""
    severity = getattr(finding, "severity", "")
    return str(getattr(severity, "value", severity) or "").lower()


def blocking_findings(findings: List, categories: Any) -> List:
    """Return the findings allowed to block the commit.

    The gate blocks the four families a push must not carry: secrets and keys,
    malicious/exfiltrating/destructive code, supply-chain payloads and stored
    instructions aimed at an agent. Everything below ``high`` is reported but
    does not block, and the one-commit ``--approve`` waiver still exists for a
    reviewed exception.

    The check deliberately does **not** read the project ``ciso_policy``
    ``ignore_rules``: a rule silenced in the UI must not silently disable the
    commit gate. The pre-commit hook is the protection floor; the project
    policy still applies to every other gate.

    Args:
        findings: Findings produced by :func:`guard_diff`, already filtered.
        categories: The ``SecurityCategory`` enum of the CISO models.

    Returns:
        List: Findings that decide the verdict.
    """
    allowed = {
        getattr(categories, name)
        for name in BLOCKING_CATEGORY_NAMES
        if hasattr(categories, name)
    }
    floor = _SEVERITY_ORDER[BLOCKING_MIN_SEVERITY]
    return [
        finding
        for finding in findings
        if getattr(finding, "category", None) in allowed
        and _SEVERITY_ORDER.get(_severity_value(finding), 0) >= floor
    ]


# ---------------------------------------------------------------------------
# Staged-content status (what the Git view shows)
#
# The pre-commit hook runs in the repository, so it can rely on the process
# working directory. The API cannot: it serves many projects from one process,
# so every helper below takes the repository path explicitly (``None`` keeps the
# current-directory behaviour the hook uses).
#
# Same scan as the hook, no decision: the view needs to know whether the staged
# content is clean, needs a review (blocking findings) or was already stamped
# for one commit, so "Skip CISO checks" stops being a blind checkbox.
# ---------------------------------------------------------------------------

#: Nothing is staged: there is nothing to review.
STATE_EMPTY = "empty"
#: The staged content has no blocking finding.
STATE_CLEAN = "clean"
#: The exact staged content is approved for one commit (the stamp).
STATE_APPROVED = "approved"
#: There are blocking findings a human must fix, or review and stamp.
STATE_FINDINGS = "findings"
#: The gate could not run (no git, scanner missing): the hook decides.
STATE_UNAVAILABLE = "unavailable"


def _finding_summary(finding: Any) -> dict:
    """
    Return the non-sensitive facts of a finding, for the UI.

    The credential itself is never part of the answer: only where the finding
    is and which rule raised it, which is what the review needs.

    Args:
        finding: A scanner finding.

    Returns:
        dict: ``path``, ``rule_id``, ``severity``, ``category`` and ``line``.
    """
    return {
        "path": getattr(finding, "path", "") or "",
        "rule_id": getattr(finding, "rule_id", "") or "",
        "severity": _severity_value(finding),
        "category": str(getattr(finding, "category", "") or ""),
        "line": int(getattr(finding, "line", 0) or 0),
    }


def project_root(repo_path: Optional[str] = None) -> Optional[str]:
    """
    Return the working-tree root of *repo_path*.

    Args:
        repo_path: Repository to inspect (``None`` = current directory).

    Returns:
        Optional[str]: Absolute root path, or ``None`` when git cannot tell.
    """
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=True,
            cwd=repo_path,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return (completed.stdout or "").strip() or None


def project_codx_path(repo_path: Optional[str] = None) -> Optional[str]:
    """
    Return ``<root>/.codx`` when the repository is a codx-junior project.

    The journal lives in the project data plane, so the hook can only record a
    decision when the repository really is a codx-junior project: a plain git
    repository is left untouched and no folder is created there.

    Args:
        repo_path: Repository to inspect (``None`` = current directory).

    Returns:
        Optional[str]: The project ``.codx`` folder, or ``None``.
    """
    root = project_root(repo_path)
    if not root:
        return None
    codx_path = os.path.join(root, CODEX_DIR_NAME)
    return codx_path if os.path.isdir(codx_path) else None


def _highest_severity(findings: List) -> Optional[str]:
    """Return the highest severity name among *findings* (``None`` if empty)."""
    levels = [_SEVERITY_ORDER.get(_severity_value(finding), 0) for finding in findings]
    if not levels:
        return None
    top = max(levels)
    return next(
        (name for name, rank in _SEVERITY_ORDER.items() if rank == top), None
    )


def record_decision(
    findings: List,
    action: str,
    repo_path: Optional[str] = None,
    extra: Optional[dict] = None,
) -> Optional[dict]:
    """
    Append the pre-commit decision to the project audit journal.

    This is what makes the block visible where the user looks for it: the hook
    only writes to the terminal, while ``Security → Activity`` reads the
    journal. The entry keeps the same shape as the one every other gate records
    (:func:`codx.junior.security.ciso.gate._audit`), so the panel renders a
    commit verdict exactly like a file-write or command verdict.

    Only where a finding is and which rule raised it is stored: a security
    report never reproduces the credential. Nothing is written when the
    repository is not a codx-junior project or the audit layer is missing, so
    the gate can never fail because of its own bookkeeping.

    Args:
        findings: Findings that decided the verdict.
        action: ``allow``, ``warn``, ``require_approval`` or ``block``.
        repo_path: Repository to inspect (``None`` = current directory).
        extra: Extra non-sensitive fields to attach to the entry.

    Returns:
        Optional[dict]: The journal entry, or ``None`` when nothing was written.
    """
    codx_path = project_codx_path(repo_path)
    if not codx_path:
        return None
    try:
        from codx.junior.harness.audit import record_audit
    except Exception:  # pragma: no cover - the hook must survive a broken audit
        return None

    kept = list(findings or [])[:AUDIT_MAX_FINDINGS]
    details = [_finding_summary(finding) for finding in kept]
    paths = sorted({detail["path"] for detail in details if detail["path"]})
    subject = ", ".join(paths) or "staged diff"
    try:
        from codx.junior.security.ciso import secrets as ciso_secrets

        subject = ciso_secrets.redact_text(subject)[0]
    except Exception:  # pragma: no cover - redaction must never break the gate
        subject = ""

    try:
        return record_audit(
            codx_path,
            AUDIT_EVENT,
            domain="git_commit",
            action=action,
            blocked=action == "block",
            highest_severity=_highest_severity(kept),
            subject=subject,
            source="precommit",
            paths=paths,
            findings=[
                {
                    "rule": detail["rule_id"],
                    "severity": detail["severity"],
                    "category": detail["category"],
                    "path": detail["path"],
                    "line": detail["line"],
                }
                for detail in details
            ],
            **(extra or {}),
        )
    except Exception:  # pragma: no cover - audit must never break the gate
        return None


def scan_staged(repo_path: Optional[str] = None) -> dict:
    """
    Run the pre-commit scan on the staged changes, without side effects.

    Args:
        repo_path: Repository to inspect (``None`` = current directory).

    Returns:
        dict: ``available`` (the scanner could run), ``error``, ``staged``,
        ``findings`` (every relevant finding), ``blocking`` (the ones that would
        stop a commit), ``fingerprint`` of the flagged files and
        ``rules_evaluated``.
    """
    result = {
        "available": False,
        "error": None,
        "staged": False,
        "findings": [],
        "blocking": [],
        "fingerprint": "",
        "rules_evaluated": 0,
    }
    try:
        from codx.junior.security.ciso import gate
        from codx.junior.security.ciso.models import SecurityCategory
    except Exception as ex:  # pragma: no cover - depends on the environment
        result["error"] = f"the secret scanner is not importable ({ex})"
        return result

    try:
        patch = staged_diff(repo_path)
    except (OSError, subprocess.CalledProcessError) as ex:
        result["error"] = f"could not read the staged diff ({ex})"
        return result

    result["available"] = True
    if not patch.strip():
        return result
    result["staged"] = True

    context_cache: Dict[str, Optional[str]] = {}

    def context_for(path: str) -> Optional[str]:
        if path not in context_cache:
            context_cache[path] = staged_content(path, repo_path)
        return context_cache[path]

    try:
        scanned = gate.guard_diff(patch, context_provider=context_for)
    except Exception as ex:  # pragma: no cover - scanner failure
        result["available"] = False
        result["error"] = f"the scanner failed ({ex})"
        return result

    findings = relevant_findings(scanned.findings)
    blocking = blocking_findings(findings, SecurityCategory)
    result["findings"] = findings
    result["blocking"] = blocking
    result["rules_evaluated"] = int(getattr(scanned, "rules_evaluated", 0) or 0)
    if blocking:
        try:
            result["fingerprint"] = index_fingerprint(blocking, repo_path)
        except (OSError, subprocess.CalledProcessError) as ex:
            result["error"] = f"could not fingerprint the staged files ({ex})"
    return result


def _pending_approval(
    repo_path: Optional[str] = None,
    now: Optional[float] = None,
) -> Optional[dict]:
    """
    Read the stamp (the one-commit approval) recorded in the repository.

    Args:
        repo_path: Repository to inspect (``None`` = current directory).
        now: Current epoch seconds (injectable for tests).

    Returns:
        Optional[dict]: The record plus ``remaining`` seconds, or ``None``.
    """
    try:
        record = read_approval(repo_path)
    except (OSError, subprocess.CalledProcessError):
        return None
    if not record:
        return None
    current = now if now is not None else time.time()
    expires = float(record.get("expires_at", 0) or 0)
    return {
        "paths": list(record.get("paths", []) or []),
        "rules": list(record.get("rules", []) or []),
        "findings": int(record.get("findings", 0) or 0),
        "fingerprint": str(record.get("fingerprint", "") or ""),
        "created_at": int(record.get("created_at", 0) or 0),
        "expires_at": int(expires),
        "remaining": max(int(expires - current), 0),
    }


def staged_status(
    repo_path: Optional[str] = None,
    now: Optional[float] = None,
) -> dict:
    """
    Return the CISO verdict for the staged files, as the Git view shows it.

    Args:
        repo_path: Repository to inspect (``None`` = current directory).
        now: Current epoch seconds (injectable for tests).

    Returns:
        dict: ``state`` (empty/clean/approved/findings/unavailable), the
        blocking ``details``, ``paths``, ``rules``, ``approval`` (the stamp),
        ``approval_applies`` and a ready-to-show ``message``.
    """
    scan = scan_staged(repo_path)
    approval = _pending_approval(repo_path, now)
    details = [_finding_summary(finding) for finding in scan["blocking"]]
    paths = sorted({detail["path"] for detail in details if detail["path"]})
    rules = sorted({detail["rule_id"] for detail in details if detail["rule_id"]})
    applies = bool(
        approval
        and approval["fingerprint"]
        and scan["fingerprint"]
        and approval["fingerprint"] == scan["fingerprint"]
        and approval["remaining"] > 0
    )

    if scan["error"]:
        state = STATE_UNAVAILABLE
        message = f"CISO: the gate could not run — {scan['error']}."
    elif not scan["staged"]:
        state = STATE_EMPTY
        message = "CISO: nothing is staged yet, so there is nothing to review."
    elif applies:
        state = STATE_APPROVED
        message = (
            f"CISO: this exact staged content was approved for one commit "
            f"({len(paths)} file(s)); the approval expires in "
            f"{approval['remaining']}s and is spent by that commit."
        )
    elif details:
        state = STATE_FINDINGS
        message = (
            f"CISO: {len(details)} blocking finding(s) in the staged files "
            f"({', '.join(paths) or 'unknown path'}). Fix them, or review and "
            "stamp this content as approved."
        )
    else:
        state = STATE_CLEAN
        message = "CISO: nothing blocking in the staged files; the commit is allowed."

    return {
        "success": not scan["error"],
        "state": state,
        "staged": bool(scan["staged"]),
        "blocking": len(details),
        "findings": len(scan["findings"]),
        "paths": paths,
        "rules": rules,
        "details": details,
        "fingerprint": scan["fingerprint"],
        "approval": approval,
        "approval_applies": applies,
        "rules_evaluated": scan["rules_evaluated"],
        "error": scan["error"],
        "message": message,
    }


def approve_staged(
    ttl: int = DEFAULT_APPROVAL_TTL,
    repo_path: Optional[str] = None,
    now: Optional[float] = None,
) -> dict:
    """
    Stamp the CURRENT staged content: reviewed by a human, may pass ONE commit.

    The stamp is the same record the ``--approve`` CLI flag writes, so the UI and
    the hook share one decision: once the staged content is stamped the hook no
    longer blocks, the stamp is spent by that commit and any later edit changes
    the fingerprint and is reviewed again.

    Args:
        ttl: Seconds the stamp stays usable.
        repo_path: Repository to inspect (``None`` = current directory).
        now: Current epoch seconds (injectable for tests).

    Returns:
        dict: The status after stamping (see :func:`staged_status`).
    """
    scan = scan_staged(repo_path)
    if scan["error"] or not scan["available"] or not scan["staged"]:
        return staged_status(repo_path, now)
    if not scan["blocking"]:
        # Nothing to stamp: the staged content already commits without asking.
        return staged_status(repo_path, now)
    if not scan["fingerprint"]:
        status = staged_status(repo_path, now)
        status["state"] = STATE_UNAVAILABLE
        status["success"] = False
        status["error"] = "could not fingerprint the staged files"
        status["message"] = f"CISO: {status['error']}."
        return status
    try:
        record_approval(scan["blocking"], scan["fingerprint"], ttl, repo_path)
    except (OSError, subprocess.CalledProcessError) as ex:
        status = staged_status(repo_path, now)
        status["state"] = STATE_UNAVAILABLE
        status["success"] = False
        status["error"] = f"could not record the approval ({ex})"
        status["message"] = f"CISO: {status['error']}."
        return status
    return staged_status(repo_path, now)


def revoke_staged(
    repo_path: Optional[str] = None,
    now: Optional[float] = None,
) -> dict:
    """
    Drop the stamp of the staged content (the ``--revoke`` CLI flag).

    Args:
        repo_path: Repository to inspect (``None`` = current directory).
        now: Current epoch seconds (injectable for tests).

    Returns:
        dict: The status after revoking, plus ``revoked``.
    """
    try:
        removed = clear_approval(repo_path)
    except (OSError, subprocess.CalledProcessError):
        removed = False
    status = staged_status(repo_path, now)
    status["revoked"] = bool(removed)
    return status


def main(argv: Optional[list] = None) -> int:
    """Scan the staged changes and decide whether the commit may proceed.

    None of the flags changes what is detected — they only record the decision
    a human already took:

    ``--approve``   approve the EXACT staged content for one commit,
    ``--revoke``    drop a pending approval,
    ``--status``    print the pending approval,
    ``--ttl N``     approval lifetime in seconds (default 1800).

    Args:
        argv: Command line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        int: One of :data:`EXIT_OK`, :data:`EXIT_BLOCKED`, :data:`EXIT_UNAVAILABLE`.
    """
    args = list(argv if argv is not None else sys.argv[1:])

    if "--revoke" in args:
        try:
            removed = clear_approval()
        except (OSError, subprocess.CalledProcessError):
            removed = False
        print(
            "CISO: pending approval revoked."
            if removed
            else "CISO: there is no pending approval."
        )
        return EXIT_OK

    if "--status" in args:
        try:
            record = read_approval()
        except (OSError, subprocess.CalledProcessError):
            record = None
        if not record:
            print("CISO: no pending approval.")
            return EXIT_OK
        remaining = int(float(record.get("expires_at", 0) or 0) - time.time())
        print(
            f"CISO: approval pending for ONE commit — {record.get('findings', 0)} "
            f"finding(s) in {', '.join(record.get('paths', []))} "
            f"(rules: {', '.join(record.get('rules', []))}), "
            f"expires in {max(remaining, 0)}s."
        )
        return EXIT_OK

    try:
        from codx.junior.security.ciso import gate
        from codx.junior.security.ciso import policy as ciso_policy
        from codx.junior.security.ciso.models import SecurityCategory, SecurityDomain
    except Exception as ex:  # pragma: no cover - depends on the environment
        print(f"CISO: the secret scanner is not importable ({ex})", file=sys.stderr)
        return EXIT_UNAVAILABLE

    try:
        patch = staged_diff()
    except (OSError, subprocess.CalledProcessError) as ex:
        print(f"CISO: could not read the staged diff ({ex})", file=sys.stderr)
        return EXIT_UNAVAILABLE

    if not patch.strip():
        if "--approve" in args:
            print("CISO: nothing is staged; there is nothing to approve.")
        return EXIT_OK

    context_cache: Dict[str, Optional[str]] = {}

    def context_for(path: str) -> Optional[str]:
        if path not in context_cache:
            context_cache[path] = staged_content(path)
        return context_cache[path]

    scanned = gate.guard_diff(patch, context_provider=context_for)
    findings = relevant_findings(scanned.findings)
    if not findings:
        record_decision([], "allow")
        if "--approve" in args:
            print("CISO: no finding in the staged changes; no approval is needed.")
        return EXIT_OK

    # Re-evaluate the ladder on the findings that survive the filter: keeping
    # the original decision would block on a rule the filter just dropped.
    blocking = blocking_findings(findings, SecurityCategory)
    others = len(findings) - len(blocking)
    if not blocking:
        record_decision(findings, "warn")
        print(
            f"CISO: {len(findings)} finding(s) in the staged diff, none at "
            f"blocking severity in a protected family; nothing blocks."
        )
        return EXIT_OK

    try:
        fingerprint = index_fingerprint(blocking)
    except (OSError, subprocess.CalledProcessError) as ex:
        print(f"CISO: could not fingerprint the staged files ({ex})", file=sys.stderr)
        return EXIT_UNAVAILABLE

    if "--approve" in args:
        record = record_approval(blocking, fingerprint, _parse_ttl(args))
        record_decision(blocking, "allow", extra={"approved": True})
        print(
            f"CISO: approved {record['findings']} blocking finding(s) for ONE commit."
            "\n  rules: " + ", ".join(record["rules"])
            + "\n  files: " + ", ".join(record["paths"])
            + f"\n  fingerprint: {fingerprint[:16]}…"
            + "\n  The approval is spent by the next commit that uses it and stops "
            "applying the moment the staged content changes, so later edits are "
            "reviewed again. Nothing is exempt by path."
        )
        return EXIT_OK

    if consume_approval(fingerprint):
        record_decision(blocking, "allow", extra={"approved": True})
        print(
            f"CISO: this exact staged content was approved for one commit "
            f"({len(blocking)} finding(s)); the approval is now spent."
        )
        return EXIT_OK

    policy = ciso_policy.resolve_policy(None)
    verdict = ciso_policy.evaluate(
        blocking,
        domain=SecurityDomain.GIT_COMMIT,
        policy=policy,
        rules_evaluated=scanned.rules_evaluated,
        truncated=scanned.truncated,
    )

    record_decision(blocking, "block" if verdict.blocked else "warn")

    if others:
        print(
            f"CISO: {others} further finding(s) are below the blocking floor "
            "or outside the protected families; they are reported, not blocking."
        )
    print(
        ciso_policy.render_report(
            verdict,
            title="CISO pre-commit report",
            min_severity=policy.block_above,
        )
    )
    if verdict.blocked:
        print(
            "\nCISO: commit blocked. Remove the credential or malicious "
            "content, rotate any disclosed key and stage the fix.\n"
            "Inspect the staged changes with: git diff --cached\n"
            "If the finding is a reviewed quotation, fixture or justified "
            "exception, approve THIS content for one commit (no path is ever "
            "exempt):\n"
            "  PYTHONPATH=api python3 -m codx.junior.security.ciso.precommit --approve\n"
            "Any later edit to the same file changes the fingerprint and is "
            "reviewed again.\n"
            "The decision is recorded in the CISO view (Security → Activity).",
            file=sys.stderr,
        )
        return EXIT_BLOCKED
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv[1:]))
