"""
Channels REST API — the backend of the Messenger channel section.

A channel is a Messenger conversation (a ``Chat`` with ``mode='channel'``). Next
to its messages it shows ONE section with the summary and the resources pinned
to it, and it can start a meeting. This router is that section:

    GET    /api/channels/{chat_id}                    – summary + resources
    POST   /api/channels/{chat_id}/resources           – pin a resource
    DELETE /api/channels/{chat_id}/resources/{id}      – unlink a resource
    POST   /api/channels/{chat_id}/summary             – write/refresh summary
    POST   /api/channels/{chat_id}/meet                – start a meeting here

The endpoints are thin adapters over
:class:`codx.junior.channels.manager.ChannelManager` and
:func:`codx.junior.channels.meetings.start_channel_meeting`: the same code the
``channel_summary`` / ``channel_resources`` / ``channel_meeting`` tools use, so
the UI and the assistant can never drift apart.

File IO (chat read/write) runs in the thread pool, exactly like the chat
router does, so a slow disk never blocks the event loop.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from codx.junior.channels.jobs import ChannelJobManager, decide_background
from codx.junior.channels.manager import ChannelError, ChannelManager
from codx.junior.channels.meetings import start_channel_meeting
from codx.junior.security.user_management import get_optional_authenticated_user

from . import require_role_feature

logger = logging.getLogger(__name__)

# The channel section belongs to the ``teams`` feature: the role of the account
# decides whether it may use it (an external collaborator may, a role without
# ``teams`` may not). The gate is optional because these endpoints read the user
# optionally today: it restricts an authenticated account and leaves an
# anonymous caller exactly as it was.
router = APIRouter(
    prefix="/channels",
    tags=["channels"],
    dependencies=[Depends(require_role_feature("teams", optional=True))],
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _session(request: Request) -> Any:
    """Return the request project session (``None`` outside a project)."""
    return getattr(request.state, "codx_junior_session", None)


def _resolve_channel_manager(request: Request, chat_id: str):
    """
    Return ``(ChannelManager, chat)`` for *chat_id*.

    Prefers the project session injected by the ``codx_path`` middleware, and
    falls back to scanning the known projects by chat id so a client that only
    knows the channel id still reaches it.
    """
    session = _session(request)
    chat_manager = None
    settings = None
    if session is not None:
        chat_manager = session.get_chat_manager()
        settings = getattr(session, "settings", None)
    else:  # pragma: no cover - normally the middleware always injects a session
        try:
            from codx.junior.chat_manager import ChatManager
            from codx.junior.project.project_discover import find_all_projects

            for candidate in find_all_projects().values():
                manager = ChatManager(settings=candidate)
                if manager.find_by_id(chat_id) is not None:
                    chat_manager, settings = manager, candidate
                    break
        except Exception as ex:  # noqa: BLE001 - never break the endpoint
            logger.warning("channels: could not locate chat '%s': %s", chat_id, ex)

    manager = ChannelManager(chat_manager, settings=settings)
    chat = manager.get(chat_id)
    if chat is None:
        raise ChannelError(f"Chat '{chat_id}' not found")
    return manager, chat


def _actor(request: Request) -> str:
    """Username behind the request (``user`` when unauthenticated)."""
    user = get_optional_authenticated_user(request)
    return str(getattr(user, "username", "") or "user")


def _error(ex: Exception, status_code: int = 400) -> Dict[str, Any]:
    """Return a JSON error payload (the client shows ``error``)."""
    logger.warning("channels API: %s", ex)
    return {"success": False, "error": str(ex), "status_code": status_code}


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.get("/{chat_id}")
async def get_channel(chat_id: str, request: Request):
    """
    Return the channel section: summary (with its provenance) + pinned
    resources + the kinds the client can offer.

    An automatic summary is regenerated when the channel has none; a summary
    written by the assistant or a user is never replaced here (``stale`` tells
    the client that the conversation moved on).
    """
    try:
        manager, chat = _resolve_channel_manager(request, chat_id)
        payload = await run_in_threadpool(manager.payload, chat)
        return {"success": True, **payload}
    except ChannelError as ex:
        return _error(ex, 404)
    except Exception as ex:  # noqa: BLE001 - defensive: the panel must not 500
        logger.exception("get_channel failed: %s", ex)
        return _error(ex, 500)


@router.post("/{chat_id}/resources")
async def link_channel_resource(chat_id: str, request: Request):
    """
    Pin a resource to the channel.

    Expected JSON payload::

        {"kind": "file|url|chat|task|board|calendar|meet|computer|workspace",
         "target": "src/main.py | https://… | <chat id> | <event id> …",
         "title": "optional label", "description": "optional note"}

    Pinning the same ``(kind, target)`` twice updates the existing entry.
    """
    try:
        data = await request.json()
        manager, chat = _resolve_channel_manager(request, chat_id)
        resource = await run_in_threadpool(
            manager.link,
            chat,
            data.get("kind") or data.get("type") or "url",
            data.get("target") or data.get("url") or data.get("path") or "",
            title=str(data.get("title") or ""),
            description=str(data.get("description") or ""),
            added_by=_actor(request),
        )
        return {"success": True, "resource": resource.to_payload(), **manager.payload(chat)}
    except ChannelError as ex:
        return _error(ex)
    except Exception as ex:  # noqa: BLE001
        logger.exception("link_channel_resource failed: %s", ex)
        return _error(ex, 500)


@router.delete("/{chat_id}/resources/{resource_id}")
async def unlink_channel_resource(chat_id: str, resource_id: str, request: Request):
    """Unlink a resource from the channel (its id or target)."""
    try:
        manager, chat = _resolve_channel_manager(request, chat_id)
        removed = await run_in_threadpool(manager.unlink, chat, resource_id)
        return {
            "success": True,
            "removed": removed.to_payload(),
            **manager.payload(chat),
        }
    except ChannelError as ex:
        return _error(ex, 404)
    except Exception as ex:  # noqa: BLE001
        logger.exception("unlink_channel_resource failed: %s", ex)
        return _error(ex, 500)


@router.post("/{chat_id}/summary")
async def update_channel_summary(chat_id: str, request: Request):
    """
    Write or regenerate the channel summary.

    Expected JSON payload::

        {"action": "set" | "refresh", "text": "...", "force": false}

    ``set`` stores what a person wrote (``source='user'``); ``refresh``
    regenerates the automatic summary and only replaces a written one when
    ``force`` is true.
    """
    try:
        data = await request.json()
        action = str(data.get("action") or ("refresh" if data.get("force") else "set"))
        manager, chat = _resolve_channel_manager(request, chat_id)
        if action == "refresh":
            summary = await run_in_threadpool(
                manager.refresh, chat, force=bool(data.get("force"))
            )
        else:
            summary = await run_in_threadpool(
                manager.set_summary,
                chat,
                data.get("text", ""),
                source="user",
                author=_actor(request),
            )
        return {"success": True, "summary": summary, **manager.payload(chat, refresh=False)}
    except ChannelError as ex:
        return _error(ex)
    except Exception as ex:  # noqa: BLE001
        logger.exception("update_channel_summary failed: %s", ex)
        return _error(ex, 500)


@router.post("/{chat_id}/meet")
async def start_channel_meet(chat_id: str, request: Request):
    """
    Start a meeting from the channel.

    Expected JSON payload (all optional)::

        {"name": "...", "agenda": "...",
         "profiles": ["reviewer"], "users": ["alice"],
         "create_chat": true}

    The meeting inherits the channel (``source='channel'``,
    ``channel_id``/``channel_name``) and invites the channel members unless the
    caller names them explicitly.
    """
    try:
        try:
            data = await request.json()
        except Exception:  # noqa: BLE001 - an empty body is a valid request
            data = {}
        manager, chat = _resolve_channel_manager(request, chat_id)
        result = await start_channel_meeting(
            _session(request),
            chat,
            name=str(data.get("name") or ""),
            agenda=data.get("agenda") or "",
            profiles=data.get("profiles"),
            users=data.get("users"),
            create_chat=bool(data.get("create_chat", True)),
        )
        return {"success": True, **result}
    except ChannelError as ex:
        return _error(ex, 404)
    except ValueError as ex:
        return _error(ex)
    except Exception as ex:  # noqa: BLE001
        logger.exception("start_channel_meet failed: %s", ex)
        return _error(ex, 500)


# ---------------------------------------------------------------------------
# Background delegation of long requests
# ---------------------------------------------------------------------------
def _job_manager(request: Request, chat_id: str):
    """Return ``(ChannelJobManager, chat)`` for the channel *chat_id*."""
    manager, chat = _resolve_channel_manager(request, chat_id)
    return (
        ChannelJobManager(manager.chat_manager, settings=manager.settings),
        chat,
    )


@router.post("/{chat_id}/dispatch")
async def dispatch_channel_request(request: Request, chat_id: str):
    """
    Decide whether a channel request is answered in line or delegated.

    A channel is a group conversation: a long request used to block every
    member behind it. This endpoint runs the heuristic of
    :func:`codx.junior.channels.jobs.decide_background` and, when the request
    is long, creates a background task plus an INDICATOR message in the
    channel (it carries the job id and its status).

    Expected JSON payload::

        {"message": "Refactoriza el módulo de auth y ejecuta los tests",
         "force": false}          # optional: true = background, false = inline

    Returns:
        ``{"success": true, "mode": "inline"|"background",
        "decision": {...}, "job": {...}|null}``

    The caller MUST send the message to the channel when ``mode='inline'``
    and MUST NOT start a turn when ``mode='background'`` (the delegated task
    answers, the channel only shows the card).
    """
    try:
        try:
            data = await request.json()
        except Exception:  # noqa: BLE001 - the message may come in the query
            data = {}
        message = str(
            data.get("message")
            or data.get("prompt")
            or request.query_params.get("message")
            or ""
        ).strip()
        if not message:
            return _error(ValueError("'message' is required"))

        manager, chat = await run_in_threadpool(_job_manager, request, chat_id)
        decision = decide_background(message)
        force = data.get("force")
        mode, job = await run_in_threadpool(
            manager.submit,
            chat,
            message,
            user=_actor(request),
            decision=decision,
            force=force if isinstance(force, bool) else None,
        )
        return {
            "success": True,
            "mode": mode,
            "decision": decision.to_payload(),
            "job": job.to_payload() if job else None,
        }
    except ChannelError as ex:
        return _error(ex, 404)
    except ValueError as ex:
        return _error(ex)
    except Exception as ex:  # noqa: BLE001
        logger.exception("dispatch_channel_request failed: %s", ex)
        return _error(ex, 500)


@router.get("/{chat_id}/jobs")
async def list_channel_jobs(request: Request, chat_id: str):
    """
    Background delegations of a channel, newest first.

    Each entry carries its ``id`` (the identifier shown in the channel), its
    ``status`` (``queued``/``running``/``done``/``error``), the ``task_id`` of
    the delegated chat and the ``result`` once it finished.
    """
    try:
        manager, _chat = await run_in_threadpool(_job_manager, request, chat_id)
        jobs = await run_in_threadpool(manager.jobs, chat_id)
        return {"success": True, "jobs": [job.to_payload() for job in jobs]}
    except ChannelError as ex:
        return _error(ex, 404)
    except Exception as ex:  # noqa: BLE001
        logger.exception("list_channel_jobs failed: %s", ex)
        return _error(ex, 500)


@router.get("/{chat_id}/jobs/{job_id}")
async def get_channel_job(request: Request, chat_id: str, job_id: str):
    """One background delegation of the channel, with its result and answer."""
    try:
        manager, _chat = await run_in_threadpool(_job_manager, request, chat_id)
        job = await run_in_threadpool(manager.job, chat_id, job_id)
        if job is None:
            return _error(ChannelError(f"Job '{job_id}' not found"), 404)
        return {"success": True, "job": job.to_payload()}
    except ChannelError as ex:
        return _error(ex, 404)
    except Exception as ex:  # noqa: BLE001
        logger.exception("get_channel_job failed: %s", ex)
        return _error(ex, 500)
