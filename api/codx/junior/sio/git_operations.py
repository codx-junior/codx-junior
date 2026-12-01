"""
Long git operations delivered over Socket.IO events instead of REST.

Why this module exists
----------------------

A remote sync (``fetch`` / ``pull`` / ``push``), a commit message generation or
a merge on a big repository easily runs longer than the HTTP hops in front of
the API (browser, Traefik, the socket.io polling transport). Those requests used
to answer *after* the work was done, so the connection was cut before the answer
and the Git view reported a timeout for an operation that had actually
succeeded — leaving the user with a stale view and no idea whether to retry.

The request/response pair below replaces the blocking REST answer for those
operations:

* the client emits ``codx-junior-git-operation`` with a ``request_id``,
* the handler runs the operation **off** the ASGI event loop (``SIO_POOL``,
  see ``sio.sio_api_endpoint``) and answers immediately,
* the result travels back as ``codx-junior-git-operation-response``, correlated
  by ``request_id``, so nothing waits on an HTTP connection.

The REST endpoints stay untouched and are still the fallback (and the source of
truth for the read operations): this module only *moves* the long writes.

Response contract::

    {"request_id": "...", "operation": "push", "ok": true,
     "result": {"success": true, ...}}

    {"request_id": "...", "operation": "push", "ok": false,
     "error": "Permission denied",
     "detail": {"requires_credentials": true, "remote": "origin",
                "operation": "push", "message": "Permission denied"}}

``detail`` mirrors the REST body (``HTTPException.detail``), so the client maps a
socket failure exactly like the 400 of the HTTP endpoint — the credential dialog
included.

Made with ❤️ by codx-junior
"""

import inspect
import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple

from codx.junior.engine import commit_log
from codx.junior.engine.git_commit_message import (
    COMMIT_MESSAGE_MAX_DIFF_CHARS,
)

logger = logging.getLogger(__name__)

#: Client -> server: run an operation (payload ``request_id``, ``operation``,
#: ``params``).
GIT_OPERATION_REQUEST_EVENT = "codx-junior-git-operation"
#: Server -> client: the result of one operation (correlated by ``request_id``).
GIT_OPERATION_RESPONSE_EVENT = "codx-junior-git-operation-response"

#: Message used when an operation ends without a usable result.
GIT_OPERATION_FALLBACK_ERROR = "Git operation failed"


def _flag(params: dict, key: str, default: bool = False) -> bool:
    """
    Read a boolean parameter sent by the client.

    The view may send a boolean, its ``0``/``1`` shorthand or the string form of
    either (a value round-tripped through a query string), so every spelling is
    accepted instead of trusting ``bool(value)`` — which turns the string
    ``"false"`` into ``True``.

    Args:
        params: Operation parameters.
        key: Parameter name.
        default: Value when the parameter is missing or null.

    Returns:
        The parsed boolean.
    """
    value = params.get(key)
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _credential(params: dict) -> Optional[Dict[str, str]]:
    """
    Build the one-shot credential understood by the git engine.

    The values come from the socket payload only and are used for that single
    git command: nothing is stored, logged or written anywhere (see
    ``RemoteCredentialsRequest.to_credential`` in ``api/git.py``, which this
    mirrors).

    Args:
        params: Operation parameters.

    Returns:
        ``{"username", "password", "token"}`` or ``None`` when no credential was
        supplied.
    """
    raw = params.get("credential") or {}
    if not isinstance(raw, dict):
        return None
    credential = {
        "username": str(raw.get("username") or "").strip(),
        "password": str(raw.get("password") or "").strip(),
        "token": str(raw.get("token") or "").strip(),
    }
    if not any(credential.values()):
        return None
    return credential


def _text(params: dict, key: str) -> Optional[str]:
    """Return a trimmed string parameter, or ``None`` when it is empty."""
    value = params.get(key)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _paths(params: dict) -> list:
    """
    Read the ``paths`` parameter as a list of non-empty strings.

    The client may send one path, a list of paths or nothing at all ("every
    change"), so a bare string is wrapped instead of being iterated character
    by character.

    Args:
        params: Operation parameters.

    Returns:
        List of the trimmed, non-empty paths.
    """
    value = params.get("paths")
    if value in (None, ""):
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [str(path).strip() for path in value if str(path).strip()]

# -----------------------------------------------------------------------------
# Operation handlers (same engine calls as the REST routes in api/git.py)
# -----------------------------------------------------------------------------


def _fetch(engine, params: dict) -> dict:
    """``POST /git/repo/fetch``."""
    return engine.fetch_remote(
        remote=_text(params, "remote") or "origin",
        prune=_flag(params, "prune", True),
        credential=_credential(params),
    )


def _pull(engine, params: dict) -> dict:
    """``POST /git/repo/pull``."""
    return engine.pull_remote(
        remote=_text(params, "remote") or "origin",
        branch=_text(params, "branch"),
        credential=_credential(params),
    )


def _push(engine, params: dict) -> dict:
    """``POST /git/repo/push``."""
    return engine.push_remote(
        remote=_text(params, "remote") or "origin",
        branch=_text(params, "branch"),
        set_upstream=_flag(params, "set_upstream", True),
        credential=_credential(params),
    )


def _commit_message(engine, params: dict):
    """``POST /git/repo/commit/message`` (an ``async`` engine call)."""
    max_diff_chars = params.get("max_diff_chars")
    return engine.generate_commit_message(
        hint=_text(params, "hint"),
        include_body=_flag(params, "include_body", True),
        max_diff_chars=(
            int(max_diff_chars)
            if max_diff_chars not in (None, "")
            else COMMIT_MESSAGE_MAX_DIFF_CHARS
        ),
    )


def _commit(engine, params: dict) -> dict:
    """``POST /git/repo/commit`` (recorded in the project commit log).

    Every attempt is stored by ``engine/commit_log.py`` (started before git
    runs, finished with its sha or its error), so the history keeps the commits
    triggered from the UI even when the user left the repository view — and the
    attempt is identifiable in the log while the socket result is in flight.
    """
    session = getattr(engine, "session", None)
    return commit_log.record_commit(
        engine,
        message=str(params.get("message") or ""),
        stage_all=_flag(params, "stage_all", True),
        allow_empty=_flag(params, "allow_empty", False),
        no_verify=_flag(params, "skip_ciso", False),
        user=commit_log.user_name(getattr(session, "user", None)),
        source="socket",
    )


def _merge(engine, params: dict) -> dict:
    """``POST /git/repo/merge``."""
    # ``commit`` is the compatibility alias of ``no_commit``; ``None`` keeps the
    # engine default ("create the merge commit").
    commit = params.get("commit")
    return engine.merge_branches(
        from_branch=_text(params, "from_branch") or "",
        to_branch=_text(params, "to_branch"),
        message=str(params.get("message") or ""),
        delete_branch=_flag(params, "delete_branch", False),
        no_commit=_flag(params, "no_commit", False),
        squash=_flag(params, "squash", False),
        delete_worktree=_flag(params, "delete_worktree", False),
        commit=None if commit is None else _flag(params, "commit", True),
        keep_conflicts=_flag(params, "keep_conflicts", True),
    )


def _rebase(engine, params: dict) -> dict:
    """``POST /git/repo/rebase``."""
    return engine.rebase_branch(
        onto_branch=_text(params, "onto_branch") or "",
        branch=_text(params, "branch"),
        keep_conflicts=_flag(params, "keep_conflicts", True),
    )


def _create_branch(engine, params: dict) -> dict:
    """``POST /git/repo/branch``."""
    return engine.create_branch(
        branch=_text(params, "branch") or "",
        from_branch=_text(params, "from_branch"),
        checkout=_flag(params, "checkout", False),
    )


def _checkout_branch(engine, params: dict) -> dict:
    """``POST /git/repo/branch/checkout``."""
    return engine.checkout_branch(branch=_text(params, "branch") or "")


def _delete_branch(engine, params: dict) -> dict:
    """``DELETE /git/repo/branch``."""
    return engine.delete_branch(
        branch=_text(params, "branch") or "",
        force=_flag(params, "force", True),
    )


def _stage(engine, params: dict) -> dict:
    """``POST /git/repo/stage``."""
    return engine.stage_files(_paths(params))


def _unstage(engine, params: dict) -> dict:
    """``POST /git/repo/unstage``."""
    return engine.unstage_files(_paths(params))


def _discard(engine, params: dict) -> dict:
    """``POST /git/repo/discard``."""
    return engine.discard_files(
        _paths(params), include_staged=_flag(params, "include_staged", True)
    )


def _validate(engine, params: dict):
    """``POST /git/repo/validate`` (an ``async`` engine call)."""
    max_diff_chars = params.get("max_diff_chars")
    return engine.validate_changes(
        profiles=list(params.get("profiles") or []),
        source=_text(params, "source") or "local",
        from_branch=_text(params, "from_branch"),
        to_branch=_text(params, "to_branch"),
        paths=_paths(params) or None,
        staged_only=_flag(params, "staged", True),
        instructions=str(params.get("instructions") or ""),
        max_diff_chars=(
            int(max_diff_chars) if max_diff_chars not in (None, "") else None
        ),
    )

@dataclass(frozen=True)
class GitOperationSpec:
    """One operation reachable over the socket event transport."""

    #: Callable ``(engine, params) -> result dict`` (it may be ``async``).
    handler: Callable[[Any, dict], Any]
    #: True for operations than can be rejected by the remote (fetch/pull/push):
    #: a failure is then reported as a credential request when the remote asked.
    remote: bool = False
    #: Parameters that must carry a value, checked before the engine is called.
    required: Tuple[str, ...] = ()
    #: Message used when the engine fails without a usable error, mirroring the
    #: wording of the REST endpoint (``api/git.py``).
    fallback_message: str = GIT_OPERATION_FALLBACK_ERROR


#: Operations accepted by ``codx-junior-git-operation``.
#:
#: Only the operations that outlive an HTTP request live here — the remote
#: syncs, the writes that run git hooks and the AI work (commit message, change
#: validation). The plain reads stay on their REST endpoint.
OPERATIONS: Dict[str, GitOperationSpec] = {
    "fetch": GitOperationSpec(handler=_fetch, remote=True),
    "pull": GitOperationSpec(handler=_pull, remote=True),
    "push": GitOperationSpec(handler=_push, remote=True),
    "commit_message": GitOperationSpec(handler=_commit_message),
    "commit": GitOperationSpec(handler=_commit, required=("message",)),
    "merge": GitOperationSpec(handler=_merge, required=("from_branch",)),
    "rebase": GitOperationSpec(handler=_rebase, required=("onto_branch",)),
    "create_branch": GitOperationSpec(handler=_create_branch, required=("branch",)),
    "checkout_branch": GitOperationSpec(
        handler=_checkout_branch, required=("branch",)
    ),
    "delete_branch": GitOperationSpec(handler=_delete_branch, required=("branch",)),
    "stage": GitOperationSpec(handler=_stage),
    "unstage": GitOperationSpec(handler=_unstage),
    "discard": GitOperationSpec(handler=_discard),
    "validate": GitOperationSpec(
        handler=_validate, fallback_message="Validation failed"
    ),
}


def supported_operations() -> Tuple[str, ...]:
    """Return the operation names accepted over the event transport."""
    return tuple(OPERATIONS.keys())


def _error_message(result: dict, fallback: str = GIT_OPERATION_FALLBACK_ERROR) -> str:
    """Join the ``errors`` of a failed engine result into one message."""
    errors = [error for error in (result.get("errors") or []) if error]
    return "; ".join(str(error) for error in errors) or fallback


def build_response(
    request_id: Optional[str] = None,
    operation: Optional[str] = None,
    result: dict = None,
    error: Optional[str] = None,
    detail: Any = None,
) -> dict:
    """
    Build the payload of ``codx-junior-git-operation-response``.

    A response is **always** emitted, whatever happened: the client waits for it
    (the socket acknowledgement is only informational), so an operation that
    cannot run must answer with ``ok=false`` instead of staying silent.

    Args:
        request_id: Id of the request being answered (echoed back).
        operation: Operation name.
        result: Engine result when the operation succeeded.
        error: Error message when it failed.
        detail: REST-like detail (a string, or the machine readable
            ``requires_credentials`` dict). Falls back to ``error``.

    Returns:
        Dict with ``request_id``, ``operation``, ``ok`` and either ``result`` or
        ``error`` + ``detail``.
    """
    response = {
        "request_id": request_id,
        "operation": operation,
        "ok": error is None,
    }
    if error is None:
        response["result"] = result
    else:
        response["error"] = error
        response["detail"] = error if detail is None else detail
    return response


def _failure_detail(result: dict, operation: str, spec: GitOperationSpec) -> Any:
    """
    Build the ``detail`` of a failed operation, mirroring ``api/git.py``.

    A remote operation rejected for its credentials answers the same machine
    readable payload as ``_ensure_remote_success`` (``requires_credentials``),
    so the client can open the credential dialog and retry once.

    Args:
        result: Engine result.
        operation: Operation name.
        spec: Specification of the operation.

    Returns:
        The credential request dict, or the joined error message.
    """
    message = _error_message(result, spec.fallback_message)
    if spec.remote and result.get("requires_credentials"):
        return {
            "requires_credentials": True,
            "remote": result.get("remote") or "origin",
            "operation": result.get("operation") or operation,
            "message": message,
        }
    return message


async def run_git_operation(
    engine,
    operation: str,
    request_id: Optional[str] = None,
    params: dict = None,
) -> dict:
    """
    Run one git operation and return its response payload (never raises).

    Args:
        engine: Git engine built for the project session
            (``GitConflictEngine(session=...)``).
        operation: Operation name (see :data:`OPERATIONS`).
        request_id: Id echoed back in the response.
        params: Operation parameters.

    Returns:
        Response payload built by :func:`build_response`.

    Example:
        >>> asyncio.run(run_git_operation(engine, "push", "req-1"))
        {'request_id': 'req-1', 'operation': 'push', 'ok': True,
         'result': {'success': True, ...}}
    """
    params = params if isinstance(params, dict) else {}
    spec = OPERATIONS.get(str(operation or ""))
    if not spec:
        return build_response(
            request_id,
            operation,
            error=(
                f"Unsupported git operation: {operation!r}. "
                f"Use one of: {', '.join(supported_operations())}."
            ),
        )

    missing = [name for name in spec.required if not _text(params, name)]
    if missing:
        return build_response(
            request_id,
            operation,
            error="Missing required parameter(s): " + ", ".join(missing),
        )

    if engine is None:
        return build_response(
            request_id,
            operation,
            error="A project session is required to run git operations",
        )

    try:
        result = spec.handler(engine, params)
        if inspect.isawaitable(result):
            result = await result
    except Exception as ex:
        logger.exception("Error running git operation over SIO: %s", operation)
        return build_response(request_id, operation, error=str(ex))

    if not isinstance(result, dict):
        # DEFENSIVE: an engine that answers a bare value still gets a result.
        result = {"success": True, "result": result}

    # A stopped merge / rebase is not a failure: the client needs the conflict
    # state to offer manual or AI resolution (same as the REST routes).
    if result.get("success") or result.get("conflicted"):
        return build_response(request_id, operation, result=result)

    return build_response(
        request_id,
        operation,
        error=_error_message(result, spec.fallback_message),
        detail=_failure_detail(result, operation, spec),
    )
