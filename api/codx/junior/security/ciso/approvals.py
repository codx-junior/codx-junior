"""Recorded human approvals for the destructive operations the gate refuses.

Why this module exists
    Low-level destructive primitives — a recursive delete written inline or
    hidden inside a generated script — destroy data with no undo, so they are
    **banned by default**: the command gate blocks them and no model can talk
    its way past that. "Banned" is not enough on its own, though, because a real
    platform sometimes *does* need to remove something, and a ban with no door
    makes an agent improvise around the gate.

    The door is a human decision, and a human decision is worthless in a
    security report unless it is recorded. Every request, approval, denial and
    use is therefore appended to a ledger **and** to the harness audit journal
    (``ciso_approval`` entries), so the CISO view can answer:

    * what destructive operation was requested, by which chat/agent,
    * which finding blocked it,
    * who approved or denied it, and when,
    * whether the approval was actually used (it is good for one use only).

Properties that make the exception safe
    * **Only destruction can be approved.** A ``malicious``, ``exfiltration``,
      ``supply_chain`` or ``secret`` finding is never approvable: a recorded
      click does not make a reverse shell acceptable. Only
      ``dangerous_operation`` findings (the destructive/data-destroying family)
      have a door.
    * **Bound to the content.** The fingerprint covers the command line *and*
      the sha256 of every script it executes, so approving ``python x.py``
      cannot be replayed after ``x.py`` changes.
    * **One use.** Using an approval appends a ``use`` record; a second attempt
      asks again.
    * **Bounded lifetime.** An approval expires (15 minutes by default, 6 hours
      maximum), so a forgotten click cannot authorise a deletion tomorrow.
    * **Never raises.** Every function fails closed: an unreadable ledger means
      "no approval", never "allowed".

Storage
    ``<project>/.codx/ciso/approvals/approvals.jsonl`` — the generated data plane
    (``runtime.DATA_PLANE_ENTRIES``), so the ledger is never committed even
    though it records what the platform tried to do.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from codx.junior.runtime import data_dir
from codx.junior.security.ciso import policy as ciso_policy
from codx.junior.security.ciso.models import (
    CisoPolicy,
    SecurityCategory,
    SecurityVerdict,
    severity_rank,
)

logger = logging.getLogger(__name__)

#: Folder (inside the project data plane) holding the approval ledger.
APPROVALS_DIR_NAME = "ciso"
APPROVALS_SUBDIR = "approvals"

#: Append-only ledger file name.
LEDGER_FILE_NAME = "approvals.jsonl"

#: Audit event recorded for every approval transition.
AUDIT_EVENT = "ciso_approval"

#: Default and maximum lifetime of an approval, in seconds.
DEFAULT_TTL_SECONDS = 15 * 60
MAX_TTL_SECONDS = 6 * 60 * 60

#: Records replayed from the ledger (the newest ones win).
MAX_REPLAY_RECORDS = 5000

#: Requests returned by :func:`history` by default.
DEFAULT_HISTORY_LIMIT = 50

STATE_PENDING = "pending"
STATE_APPROVED = "approved"
STATE_DENIED = "denied"
STATE_USED = "used"
STATE_EXPIRED = "expired"

#: The only finding family a human may authorise. Everything else stays banned.
APPROVABLE_CATEGORIES = frozenset({SecurityCategory.DANGEROUS_OPERATION})


# -----------------------------------------------------------------------------
# Storage
# -----------------------------------------------------------------------------
def ledger_path(settings: Any) -> str:
    """Return the absolute path of the project approval ledger.

    Args:
        settings: Project settings (only ``codx_path`` is used).

    Returns:
        str: ``<data plane>/ciso/approvals/approvals.jsonl``. The parent folder
        is created on demand; ``""`` when the project has no ``codx_path``.
    """
    codx_path = str(getattr(settings, "codx_path", "") or "").strip()
    if not codx_path:
        return ""
    try:
        folder = data_dir(codx_path, APPROVALS_DIR_NAME, APPROVALS_SUBDIR)
    except Exception:  # pragma: no cover - defensive
        return ""
    return os.path.join(folder, LEDGER_FILE_NAME)


def _append(path: str, record: Dict[str, Any]) -> bool:
    """Append one JSON record to the ledger (never raises).

    Args:
        path: Ledger path (from :func:`ledger_path`).
        record: Record to append.

    Returns:
        bool: ``True`` when the record was written.
    """
    if not path:
        return False
    line = json.dumps(record, ensure_ascii=False, sort_keys=True, default=str)
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as ex:  # pragma: no cover - defensive
        logger.warning("CISO: could not write the approval ledger: %s", ex)
        return False
    return True


def _read(path: str) -> List[Dict[str, Any]]:
    """Read the ledger records (never raises).

    Args:
        path: Ledger path.

    Returns:
        List[Dict[str, Any]]: The parsed records, oldest first. A malformed line
        is skipped: a corrupt entry must never approve anything.
    """
    if not path:
        return []
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except OSError:
        return []
    records: List[Dict[str, Any]] = []
    for line in lines[-MAX_REPLAY_RECORDS:]:
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except (TypeError, ValueError):
            continue
        if isinstance(entry, dict):
            records.append(entry)
    return records


def _now() -> float:
    """Current epoch seconds (single place so tests can reason about it)."""
    return time.time()


def _iso(timestamp: float) -> str:
    """Return *timestamp* as an ISO-8601 UTC string."""
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def _state(
    records: List[Dict[str, Any]], now: Optional[float] = None
) -> Dict[str, Dict[str, Any]]:
    """Replay the ledger into the current state of every request.

    Args:
        records: Ledger records, oldest first.
        now: Current epoch seconds (injectable for tests).

    Returns:
        Dict[str, Dict[str, Any]]: ``{request_id: {..., "state": ...}}`` in
        insertion order.
    """
    now = _now() if now is None else now
    requests: Dict[str, Dict[str, Any]] = {}
    for record in records:
        request_id = str(record.get("id") or "")
        if not request_id:
            continue
        kind = str(record.get("record") or "")
        if kind == "request":
            requests[request_id] = {
                **record,
                "state": STATE_PENDING,
                "approver": None,
                "decided_at": None,
                "expires_at": None,
                "note": "",
                "used_at": None,
                "consumer": None,
            }
            continue
        current = requests.get(request_id)
        if current is None:
            continue
        if kind == "decision":
            approved = bool(record.get("approved"))
            current["state"] = STATE_APPROVED if approved else STATE_DENIED
            current["approver"] = record.get("approver")
            current["decided_at"] = record.get("decided_at")
            current["expires_at"] = record.get("expires_at")
            current["note"] = record.get("note") or ""
        elif kind == "use":
            current["state"] = STATE_USED
            current["used_at"] = record.get("used_at")
            current["consumer"] = record.get("consumer")
    for current in requests.values():
        expires_at = current.get("expires_at")
        if (
            current["state"] == STATE_APPROVED
            and expires_at is not None
            and float(expires_at) <= now
        ):
            current["state"] = STATE_EXPIRED
    return requests


# -----------------------------------------------------------------------------
# Fingerprint & approvability
# -----------------------------------------------------------------------------
def fingerprint(operation: Dict[str, Any]) -> str:
    """Return the stable fingerprint of an operation descriptor.

    Args:
        operation: Descriptor from
            :func:`codx.junior.security.ciso.execution.describe`.

    Returns:
        str: Hex sha256 over the canonical JSON of the descriptor.

    Example:
        >>> fingerprint({"kind": "command", "command": "python x.py", "scripts": []})[:8]
        '…'
    """
    payload = json.dumps(operation or {}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def deciding_findings(
    verdict: SecurityVerdict, policy: Optional[CisoPolicy] = None
) -> List[Any]:
    """Return the findings that produced the verdict.

    Args:
        verdict: Decision to inspect.
        policy: Effective policy (defaults when omitted).

    Returns:
        List[SecurityFinding]: The findings at or above the threshold that fired
        (``block_above`` for a block, ``approval_above`` for an approval).
    """
    policy = policy or CisoPolicy()
    threshold = policy.block_above if verdict.blocked else policy.approval_above
    floor = severity_rank(threshold)
    return [
        finding
        for finding in (verdict.findings or [])
        if severity_rank(finding.severity) >= floor
    ]


def approvable(verdict: SecurityVerdict, policy: Optional[CisoPolicy] = None) -> bool:
    """Return True when a human is allowed to authorise *verdict*.

    Only destruction has a door. A malicious payload, an exfiltration attempt, a
    supply-chain hook or a secret has no approval path: the answer stays "no",
    whoever clicks.

    Args:
        verdict: Decision returned by the gate.
        policy: Effective policy (defaults when omitted).

    Returns:
        bool: ``True`` when every deciding finding is a
        ``dangerous_operation`` finding.
    """
    if verdict.allowed and not verdict.requires_approval:
        return False
    deciding = deciding_findings(verdict, policy)
    if not deciding:
        return False
    return all(finding.category in APPROVABLE_CATEGORIES for finding in deciding)


def blocked_categories(
    verdict: SecurityVerdict, policy: Optional[CisoPolicy] = None
) -> List[str]:
    """Return the categories that keep *verdict* closed (empty when approvable)."""
    return sorted({
        finding.category.value for finding in deciding_findings(verdict, policy)
    })


# -----------------------------------------------------------------------------
# Lifecycle
# -----------------------------------------------------------------------------
def _audit(settings: Any, action: str, record: Dict[str, Any]) -> None:
    """Append the transition to the harness audit journal (best effort)."""
    codx_path = getattr(settings, "codx_path", None)
    if not codx_path:
        return
    try:
        from codx.junior.harness.audit import record_audit

        operation = record.get("operation") or {}
        scripts = [
            str(item.get("path") or "")
            for item in (operation.get("scripts") or [])
            if isinstance(item, dict)
        ]
        record_audit(
            codx_path,
            AUDIT_EVENT,
            action=action,
            request_id=record.get("id"),
            state=record.get("state"),
            command=operation.get("command"),
            scripts=scripts,
            rules=record.get("rules") or [],
            requested_by=record.get("requested_by") or None,
            approver=record.get("approver") or None,
            expires_at=record.get("expires_at"),
            note=record.get("note") or None,
        )
    except Exception as ex:  # pragma: no cover - audit must never break work
        logger.debug("CISO: could not record the approval audit entry: %s", ex)


def _public(record: Dict[str, Any]) -> Dict[str, Any]:
    """Return the API-safe view of one ledger record."""
    operation = record.get("operation") or {}
    return {
        "id": record.get("id"),
        "state": record.get("state"),
        "kind": operation.get("kind") or "command",
        "command": operation.get("command") or "",
        "scripts": [
            {"path": item.get("path"), "sha256": item.get("sha256")}
            for item in (operation.get("scripts") or [])
            if isinstance(item, dict)
        ],
        "fingerprint": record.get("fingerprint"),
        "rules": list(record.get("rules") or []),
        "categories": list(record.get("categories") or []),
        "findings": list(record.get("findings") or []),
        "requested_by": record.get("requested_by") or None,
        "created_at": record.get("created_at"),
        "created_at_iso": record.get("created_at_iso"),
        "approver": record.get("approver") or None,
        "decided_at": record.get("decided_at"),
        "expires_at": record.get("expires_at"),
        "note": record.get("note") or "",
        "used_at": record.get("used_at"),
        "consumer": record.get("consumer") or None,
    }


def request(
    settings: Any,
    operation: Dict[str, Any],
    verdict: SecurityVerdict,
    requested_by: str = "",
    policy: Optional[CisoPolicy] = None,
) -> Optional[Dict[str, Any]]:
    """Open (or reuse) an approval request for *operation*.

    Idempotent: asking twice for the same operation returns the request already
    pending instead of filing a second one, so a retrying agent cannot spam the
    queue.

    Args:
        settings: Project settings.
        operation: Descriptor from
            :func:`codx.junior.security.ciso.execution.describe`.
        verdict: The decision that blocked (or required approval for) it.
        requested_by: Who asked (profile, chat id, agent). Informational.
        policy: Effective policy (defaults when omitted).

    Returns:
        Optional[Dict[str, Any]]: The pending request, or ``None`` when this
        verdict has no approval path or the ledger cannot be written.
    """
    policy = policy or ciso_policy.resolve_policy(settings)
    if not approvable(verdict, policy):
        return None
    path = ledger_path(settings)
    if not path:
        return None
    operation_fingerprint = fingerprint(operation)
    now = _now()
    for current in _state(_read(path), now).values():
        if (
            current.get("fingerprint") == operation_fingerprint
            and current.get("state") == STATE_PENDING
        ):
            return _public(current)

    record = {
        "record": "request",
        "id": f"apr-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}",
        "fingerprint": operation_fingerprint,
        "operation": operation,
        "rules": sorted({finding.rule_id for finding in deciding_findings(verdict, policy)}),
        "categories": blocked_categories(verdict, policy),
        "findings": [
            {
                "rule": finding.rule_id,
                "severity": finding.severity.value,
                "category": finding.category.value,
                "path": finding.path,
                "line": finding.line,
            }
            for finding in deciding_findings(verdict, policy)[:10]
        ],
        "requested_by": requested_by or "",
        "created_at": now,
        "created_at_iso": _iso(now),
        "policy": {
            "block_above": policy.block_above.value,
            "approval_above": policy.approval_above.value,
        },
    }
    if not _append(path, record):
        return None
    pending = {
        **record,
        "state": STATE_PENDING,
        "approver": None,
        "decided_at": None,
        "expires_at": None,
        "used_at": None,
        "consumer": None,
        "note": "",
    }
    _audit(settings, "requested", pending)
    logger.info(
        "CISO approval requested: %s (%s)", record["id"], operation.get("command")
    )
    return _public(pending)


def decide(
    settings: Any,
    request_id: str,
    approved: bool,
    approver: str = "",
    ttl: Optional[int] = None,
    note: str = "",
) -> Dict[str, Any]:
    """Record the human decision on one pending request.

    Args:
        settings: Project settings.
        request_id: Id returned by :func:`request` (or listed as pending).
        approved: ``True`` approves a single use, ``False`` denies it.
        approver: Username of the human who decided (always recorded).
        ttl: Lifetime of an approval in seconds. Clamped to
            ``MAX_TTL_SECONDS``; ignored for a denial.
        note: Optional free-text justification from the approver.

    Returns:
        Dict[str, Any]: The request after the decision.

    Raises:
        ValueError: The request does not exist, or it was already decided.
    """
    path = ledger_path(settings)
    if not path:
        raise ValueError("the project has no codx_path: approvals cannot be stored")
    current = _state(_read(path), _now()).get(str(request_id))
    if current is None:
        raise ValueError(f"unknown approval request '{request_id}'")
    if current.get("state") != STATE_PENDING:
        raise ValueError(
            f"approval request '{request_id}' is already {current.get('state')}"
        )
    now = _now()
    lifetime = DEFAULT_TTL_SECONDS if ttl is None else int(ttl)
    lifetime = max(30, min(lifetime, MAX_TTL_SECONDS))
    record = {
        "record": "decision",
        "id": str(request_id),
        "approved": bool(approved),
        "approver": approver or "unknown",
        "decided_at": now,
        "expires_at": now + lifetime if approved else None,
        "note": note or "",
    }
    _append(path, record)
    decided = {
        **current,
        "state": STATE_APPROVED if approved else STATE_DENIED,
        "approver": record["approver"],
        "decided_at": record["decided_at"],
        "expires_at": record["expires_at"],
        "note": record["note"],
    }
    _audit(settings, "approved" if approved else "denied", decided)
    logger.warning(
        "CISO approval %s %s by %s",
        request_id,
        "granted" if approved else "denied",
        record["approver"],
    )
    return _public(decided)


def consume(
    settings: Any,
    operation: Dict[str, Any],
    verdict: SecurityVerdict,
    consumer: str = "",
    policy: Optional[CisoPolicy] = None,
) -> Optional[Dict[str, Any]]:
    """Spend a live approval that matches *operation* exactly.

    Called by the tool right before it runs a refused command. The approval is
    spent by the call: a second identical attempt asks a human again.

    Args:
        settings: Project settings.
        operation: Descriptor of the operation about to run.
        verdict: The decision that refused it (used to check approvability).
        consumer: Tool or process spending the approval.
        policy: Effective policy (defaults when omitted).

    Returns:
        Optional[Dict[str, Any]]: The approval that authorised the operation, or
        ``None`` when there is none live for this exact content.
    """
    policy = policy or ciso_policy.resolve_policy(settings)
    if not approvable(verdict, policy):
        return None
    path = ledger_path(settings)
    if not path:
        return None
    operation_fingerprint = fingerprint(operation)
    now = _now()
    for current in _state(_read(path), now).values():
        if (
            current.get("fingerprint") == operation_fingerprint
            and current.get("state") == STATE_APPROVED
        ):
            _append(
                path,
                {
                    "record": "use",
                    "id": current.get("id"),
                    "consumer": consumer or "",
                    "used_at": now,
                },
            )
            used = {
                **current,
                "state": STATE_USED,
                "used_at": now,
                "consumer": consumer or "",
            }
            _audit(settings, "used", used)
            logger.warning(
                "CISO approval %s used by %s for %r",
                current.get("id"),
                consumer,
                (operation or {}).get("command"),
            )
            return _public(used)
    return None


def get(settings: Any, request_id: str) -> Optional[Dict[str, Any]]:
    """Return one request by id (or ``None``)."""
    current = _state(_read(ledger_path(settings)), _now()).get(str(request_id))
    return _public(current) if current else None


def pending(settings: Any) -> List[Dict[str, Any]]:
    """Return the requests waiting for a human, newest first."""
    states = _state(_read(ledger_path(settings)), _now())
    items = [
        _public(record)
        for record in states.values()
        if record.get("state") == STATE_PENDING
    ]
    return list(reversed(items))


def history(settings: Any, limit: int = DEFAULT_HISTORY_LIMIT) -> List[Dict[str, Any]]:
    """Return the decided requests, newest first.

    Args:
        settings: Project settings.
        limit: Maximum number of records returned.

    Returns:
        List[Dict[str, Any]]: The recent decisions (approved, denied, used,
        expired).
    """
    states = _state(_read(ledger_path(settings)), _now())
    items = [
        _public(record)
        for record in states.values()
        if record.get("state") != STATE_PENDING
    ]
    return list(reversed(items))[: max(1, int(limit or DEFAULT_HISTORY_LIMIT))]


def summary(settings: Any) -> Dict[str, Any]:
    """Return the approval posture for the CISO overview and reports.

    Args:
        settings: Project settings.

    Returns:
        Dict[str, Any]: Counts per state, the pending requests and the most
        recent decisions.
    """
    states = list(_state(_read(ledger_path(settings)), _now()).values())
    counts = {
        STATE_PENDING: 0,
        STATE_APPROVED: 0,
        STATE_DENIED: 0,
        STATE_USED: 0,
        STATE_EXPIRED: 0,
    }
    for record in states:
        state = str(record.get("state") or STATE_PENDING)
        counts[state] = counts.get(state, 0) + 1
    return {
        "counts": counts,
        "pending": [
            _public(record)
            for record in reversed(
                [r for r in states if r.get("state") == STATE_PENDING]
            )
        ][:20],
        "recent": [
            _public(record)
            for record in reversed(
                [r for r in states if r.get("state") != STATE_PENDING]
            )
        ][:20],
    }


__all__ = [
    "APPROVABLE_CATEGORIES",
    "AUDIT_EVENT",
    "DEFAULT_TTL_SECONDS",
    "MAX_TTL_SECONDS",
    "STATE_APPROVED",
    "STATE_DENIED",
    "STATE_EXPIRED",
    "STATE_PENDING",
    "STATE_USED",
    "approvable",
    "blocked_categories",
    "consume",
    "decide",
    "deciding_findings",
    "fingerprint",
    "get",
    "history",
    "ledger_path",
    "pending",
    "request",
    "summary",
]
