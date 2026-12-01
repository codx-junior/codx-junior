"""
Harness session events — the session list is pushed, never polled.

Harness mode renders a live tree of the project's sessions (phase, timings,
cost, preview). Those values change on the server, at moments only the server
knows: a session is created, a follow-up is queued, a turn starts and finishes,
sessions are archived.

Polling ``GET /harness/sessions`` every few seconds answered that question with
a request per open tab for every idle interval. This module is the push side of
the same information: ONE Socket.IO event announces that the collection of
sessions changed, and the payload carries the affected session summary when the
change concerns a single session::

    {
      "action": "created" | "updated" | "removed" | "changed",
      "session": { "session_id": "…", "phase": "running", ... },   # when known
      "session_ids": ["…"],                                        # removed
      "codx_path": "/projects/acme/.codx",
      "project_id": "3f1c…",
      "source": "harness_sessions",
      "ts": 1712345678
    }

The client (``client/src/store/harness.js`` → ``onSessionsEvent``) patches its
cached list in place, so the common transitions cost **no request at all**. A
``changed`` action without a session is the escape hatch: it carries no state
and the client answers it with ONE debounced list request.

Design notes
------------
* **Broadcast, never targeted.** :class:`~codx.junior.sio.session_channel.SessionChannel`
  appends to ``EVENT_QUEUE``, which the background thread emits with
  ``sio.emit(event, data)`` — no ``sid`` — so every client (another tab,
  another user, the desktop shell) follows the same list.
* **Best effort, never raises.** Emitting happens *after* the write succeeded.
  A lost notification degrades to a stale row until the next load and must never
  turn a successful write into an error.
* **Called from the service, not the routers.** ``HarnessSessionService`` is the
  choke point shared by the REST API, the scheduled turns and the merge action,
  so every path announces the same way.

Diagram
-------
```mermaid
flowchart LR
    Service[HarnessSessionService] --> Emit[emit_session_event]
    Emit --> Queue[SessionChannel EVENT_QUEUE]
    Queue --> Sio[socket.io broadcast]
    Sio --> Client[store/harness.js onSessionsEvent]
    Client --> Store[Cached session list patched in place]
```

Made with ❤️ by codx-junior
"""

import logging
import time
from typing import Any, Dict, Iterable, Optional

logger = logging.getLogger(__name__)

# Socket.IO event the harness store subscribes to. Keep in sync with
# `client/src/store/harness.js` (HARNESS_SESSIONS_EVENT).
SESSION_EVENT = "codx-junior-harness-sessions"

# A session was created (the sidebar adds the row).
SESSION_ACTION_CREATED = "created"
# The session row changed: a turn started/finished (phase), a follow-up was
# queued, timings and cost moved. The payload carries the new summary.
SESSION_ACTION_UPDATED = "updated"
# Sessions left the list (archived). The payload carries their ids.
SESSION_ACTION_REMOVED = "removed"
# Coarse change: something in the collection changed but no summary is shipped.
# Clients answer it with ONE debounced list request.
SESSION_ACTION_CHANGED = "changed"

ACTIONS = frozenset({
    SESSION_ACTION_CREATED,
    SESSION_ACTION_UPDATED,
    SESSION_ACTION_REMOVED,
    SESSION_ACTION_CHANGED,
})


def session_event_payload(
    action: str,
    session: Optional[Dict[str, Any]] = None,
    session_ids: Optional[Iterable[str]] = None,
    settings: Any = None,
    codx_path: Optional[str] = None,
    project_id: Optional[str] = None,
    source: str = "harness_sessions",
) -> Dict[str, Any]:
    """
    Build the payload of a harness session event.

    Args:
        action: One of :data:`ACTIONS`.
        session: Summary of the affected session (see
            :meth:`~codx.junior.harness.sessions.HarnessSessionService.summary`).
        session_ids: Ids that left the list (``removed``).
        settings: Optional project settings used to fill ``codx_path`` and
            ``project_id``, so a caller can emit with a single argument.
        codx_path: Overrides the ``codx_path`` taken from *settings*.
        project_id: Overrides the ``project_id`` taken from *settings*.
        source: Who emitted the event (diagnostics only).

    Returns:
        The payload dict, ready to be sent as the event data.

    Example:
        >>> session_event_payload(
        ...     SESSION_ACTION_CREATED, {"session_id": "abc"},
        ...     settings=settings,
        ... )['action']
        'created'
    """
    if action not in ACTIONS:
        logger.debug("Harness session event with an unknown action '%s'", action)

    if settings is not None:
        codx_path = codx_path or getattr(settings, "codx_path", None)
        project_id = project_id or getattr(settings, "project_id", None)

    payload: Dict[str, Any] = {
        "action": action,
        "source": source,
        "ts": int(time.time()),
    }
    if codx_path:
        payload["codx_path"] = codx_path
    if project_id:
        payload["project_id"] = project_id
    if session:
        payload["session"] = session
        payload["session_id"] = session.get("session_id")
    ids = [str(item) for item in (session_ids or []) if str(item or "").strip()]
    if ids:
        payload["session_ids"] = ids
    return payload


def emit_session_event(
    action: str,
    session: Optional[Dict[str, Any]] = None,
    session_ids: Optional[Iterable[str]] = None,
    settings: Any = None,
    codx_path: Optional[str] = None,
    project_id: Optional[str] = None,
    source: str = "harness_sessions",
) -> bool:
    """
    Tell every connected client that the harness session list changed.

    Call it **after** the write succeeded, from the service that owns the
    storage, so every write path (REST, scheduled turns, background worker) is
    covered by a single call site.

    Args:
        action: What happened (see :data:`ACTIONS`).
        session: Summary of the affected session, when there is only one.
        session_ids: Ids that left the list.
        settings: Optional project settings used to scope the event.
        codx_path: Overrides the ``codx_path`` taken from *settings*.
        project_id: Overrides the ``project_id`` taken from *settings*.
        source: Who emitted the event.

    Returns:
        ``True`` when the event was queued, ``False`` when it could not be sent
        (the caller never needs to look at it: emitting is best effort).
    """
    try:
        payload = session_event_payload(
            action=action,
            session=session,
            session_ids=session_ids,
            settings=settings,
            codx_path=codx_path,
            project_id=project_id,
            source=source,
        )
        # Imported here: the socket layer starts its emitting thread on import,
        # so keeping it lazy avoids turning this module into an import-cycle
        # source for the managers that use it.
        from codx.junior.sio.session_channel import SessionChannel
        from codx.junior.sio.sio import sio

        # No sid: the session list is global state, broadcast to every client.
        SessionChannel(sio=sio).send_event(SESSION_EVENT, payload)
        logger.debug(
            "Harness session event: %s %s", action, payload.get("session_id") or payload.get("session_ids")
        )
        return True
    except Exception as ex:  # never break a completed write
        logger.warning("Could not emit harness session event %s: %s", action, ex)
        return False

# Made with ❤️ by codx-junior
