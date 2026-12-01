"""Frontend automation: let the assistant drive the UI the user is looking at.

The backend cannot click inside the browser — it owns no DOM and no router.
So the tool does not act: it publishes an *intent* on the Socket.IO channel the
web client already listens to (``codx-junior-ui-action``) and the client that is
showing the conversation applies it (``client/src/utils/uiAutomation.js``):

    ui_action(action="navigate", target="files")            → openFileExplorer
    ui_action(action="highlight", target="project-folder-icon",
              reason="This is the cubes icon")              → ring + label

Why an event and not a REST callback: the answer that requested the action is
still streaming to that same client, and the client is the only component that
knows its router state, its open panels and whether it is the screen that should
react. Actions carry ``chat_id`` and ``codx_path`` so every other tab (other
chat, other project) ignores them.

The channel is ONE-WAY *per call*: the tool reports what it dispatched, it never
claims the element was found. The client does answer, just not in this call —
after applying an action it emits ``codx-junior-ui-action-result`` and
``ui_feedback.py`` keeps that report, so ``ui_state`` can tell the next round
whether the target existed and which ``[data-ui]`` anchors the screen declares
(``ui_map`` publishes them).
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from .model import ToolResponse
from .ui_feedback import (
    UI_ACTION_RESULT_EVENT,
    last_ui_action_results,
    learned_anchors,
)

logger = logging.getLogger(__name__)

#: Socket event the web client applies. Keep in sync with
#: ``client/src/utils/uiAutomation.js`` (``UI_ACTION_EVENT``).
UI_ACTION_EVENT = "codx-junior-ui-action"

#: Actions the client knows how to apply.
UI_ACTIONS = (
    "map",
    "navigate",
    "click",
    "highlight",
    "fill",
    "scroll",
)

#: Apps the client can open, taken from ``client/src/config/apps.js``. The
#: `openApp` helper resolves the app to a route or to a desktop panel, so the
#: model names the app and never builds a URL.
UI_DESTINATIONS: Dict[str, str] = {
    "home": "Home",
    "chat": "Chat",
    "messenger": "Messenger",
    "task-list": "Tasks table",
    "tasks": "Task board",
    "planning": "Planning",
    "calendar": "Calendar",
    "meet": "Meet",
    "file-explorer": "File Explorer",
    "git-view": "Repository",
    "infra": "Infrastructure",
    "browser-sessions": "Computer Sessions",
    "workspaces": "Workspaces",
    "team": "Team",
    "projects": "Projects",
    "settings": "Project Settings",
    "global-settings": "Global Settings",
    "knowledge": "Knowledge",
    "docs": "Docs",
    "wiki": "Wiki",
    "metrics": "Metrics",
    "analytics": "Analytics",
    "log-viewer": "Logs",
    "api-monitoring": "API monitoring",
    "ciso": "CISO",
    "harness-mode": "Harness mode",
}

#: Natural-language spellings the model (or the user) uses for an app.
UI_DESTINATION_ALIASES: Dict[str, str] = {
    "files": "file-explorer",
    "file browser": "file-explorer",
    "file explorer": "file-explorer",
    "explorer": "file-explorer",
    "board": "tasks",
    "kanban": "tasks",
    "tasks": "tasks",
    "repo": "git-view",
    "repository": "git-view",
    "git": "git-view",
    "browsers": "browser-sessions",
    "computers": "browser-sessions",
    "computer sessions": "browser-sessions",
    "chats": "chat",
    "conversations": "chat",
    "logs": "log-viewer",
    "docker": "infra",
    "containers": "infra",
    "workspace": "workspaces",
    "teams": "team",
    "settings": "settings",
    "meeting": "meet",
    "meetings": "meet",
}

UI_ACTION_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": "ui_action",
        "description": (
            "Drive the web UI the user is looking at: open a screen, click an "
            "element or highlight it while you explain it. Use it for requests "
            "like 'open the file browser', 'show me where the cubes icon is' or "
            "'click Save'. The action is applied by the client that shows this "
            "conversation, after your answer — the channel is ONE-WAY, you "
            "cannot read the UI back, so never claim you saw the element. Call "
            "with action='map' first to discover the app keys and the anchor "
            "rules."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": list(UI_ACTIONS),
                    "description": (
                        "'navigate' opens an app/screen, 'click' presses an "
                        "element, 'highlight' rings an element so the user sees "
                        "it, 'fill' writes a value in a field, 'scroll' brings an "
                        "element into view, 'map' returns the catalogue of "
                        "destinations and anchors without touching the UI."
                    ),
                },
                "target": {
                    "type": "string",
                    "description": (
                        "For 'navigate': an app key from the map ('file-explorer', "
                        "'tasks', 'infra'...) or one of its aliases ('files', "
                        "'board'), or an absolute path ('/<project>/files'). For "
                        "the element actions: the `data-ui` anchor name "
                        "('project-folder-icon'), a CSS selector "
                        "('.file-row > button'), or the visible text of the "
                        "element ('Save')."
                    ),
                },
                "value": {
                    "type": "string",
                    "description": "Text written in the field, 'fill' only.",
                },
                "reason": {
                    "type": "string",
                    "description": (
                        "One short sentence shown next to the highlight, e.g. "
                        "'This cubes icon marks a folder that already is a "
                        "codx-junior project'."
                    ),
                },
                "expect": {
                    "type": "string",
                    "description": (
                        "Optional: what should appear once the action is applied. "
                        "Used for the report, nothing is verified."
                    ),
                },
            },
            "required": ["action"],
        },
    },
}


UI_STATE_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": "ui_state",
        "description": (
            "Read what the browser reported after your last ui_action: whether "
            "the target existed, which screen the action landed on, and which "
            "`data-ui` anchors that screen declares. Actions are applied after "
            "the answer finishes, so the report lands in a LATER round: use it "
            "to verify a click/highlight or to pick a real anchor before "
            "retrying instead of guessing a name."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "How many recent reports to read (default 5).",
                },
            },
            "required": [],
        },
    },
}


def ui_map(codx_path: Optional[str] = None) -> Dict[str, Any]:
    """Catalogue of what the client can be asked to do (no UI side effect).

    ``anchors`` is not static: the backend cannot enumerate the ``data-ui``
    attributes of a screen it does not render. The client reports them with
    every action result (see ``ui_feedback.py``), so after the first action on a
    screen the catalogue names the anchors that really exist there.
    """
    anchors = learned_anchors(codx_path)
    return {
        "actions": list(UI_ACTIONS),
        "destinations": [
            {"app": key, "title": title, "aliases": sorted(
                alias for alias, app in UI_DESTINATION_ALIASES.items() if app == key
            )}
            for key, title in UI_DESTINATIONS.items()
        ],
        "anchor_rules": [
            "data-ui attribute name (e.g. project-folder-icon)",
            "CSS selector (e.g. .file-row > button)",
            "visible text of a button/link (e.g. Save)",
        ],
        "anchors": anchors,
        "anchors_source": (
            "reported by the browser after a previous action; empty until the "
            "client answers once"
        ),
        "notes": [
            "The application happens in the browser of the user, after the answer.",
            "Never state that an element was found: call ui_state in a later "
            "round to read the result the client reported.",
            "After 'navigate', element actions retry for a few seconds so a "
            "screen can mount.",
        ],
    }


def _normalize(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def resolve_destination(target: Any) -> Optional[str]:
    """Return the app key for an app key, a title or an alias, else ``None``."""
    key = _normalize(target)
    if not key:
        return None
    if key in UI_DESTINATIONS:
        return key
    if key in UI_DESTINATION_ALIASES:
        return UI_DESTINATION_ALIASES[key]
    for app, title in UI_DESTINATIONS.items():
        if _normalize(title) == key:
            return app
    return None


def _codx_path(settings: Any, session: Any = None) -> Optional[str]:
    """Best-effort project path, used to scope the action to this project."""
    for owner in (settings, getattr(session, "settings", None)):
        value = getattr(owner, "codx_path", None) if owner is not None else None
        if value:
            return str(value)
    return None


def _emit(payload: Dict[str, Any]) -> None:
    """Publish the action on the channel the web client listens to.

    Imported lazily: ``codx.junior.sio.sio`` pulls the engine in, and the tool
    module must stay importable from tests and from the registry without it.
    """
    from codx.junior.sio.session_channel import SessionChannel
    from codx.junior.sio.sio import sio

    SessionChannel(sio).send_event(UI_ACTION_EVENT, dict(payload))


def _dispatch(payload: Dict[str, Any], emitter=None) -> None:
    if emitter is not None:
        emitter(payload)
        return
    _emit(payload)


def _describe(action: str, target: str, value: str) -> str:
    if action == "navigate":
        return f"Opening {UI_DESTINATIONS.get(target, target)}."
    if action == "click":
        return f"Clicking {target}."
    if action == "highlight":
        return f"Pointing at {target}."
    if action == "fill":
        return f"Writing in {target}."
    if action == "scroll":
        return f"Scrolling to {target}."
    return f"{action} {target}".strip()


def ui_action(
    action: str,
    target: str = "",
    value: str = "",
    reason: str = "",
    expect: str = "",
    emitter=None,
    chat_id: Optional[str] = None,
    settings: Any = None,
    session: Any = None,
    **kwargs: Any,
) -> ToolResponse:
    """Dispatch one frontend action to the client showing this conversation.

    Args:
        action: One of :data:`UI_ACTIONS`.
        target: App key/alias/path (navigate) or anchor name/selector/text.
        value: Text written by ``fill``.
        reason: Short sentence painted next to the highlight.
        expect: Optional description of the expected outcome (informational).
        emitter: Test/DI hook; receives the payload instead of the socket.
        chat_id: Current chat id, injected by the agent runtime.
        settings: Project settings, injected by the runtime (``codx_path``).
        session: Project session, injected when available.

    Returns:
        A :class:`ToolResponse` with a user-facing line and a JSON body.
    """
    action_key = _normalize(action)
    target = str(target or "").strip()
    value = str(value or "")
    reason = str(reason or "").strip()
    expect = str(expect or "").strip()

    if action_key == "map":
        catalogue = ui_map(_codx_path(settings, session))
        return ToolResponse(
            "Frontend automation map: "
            + ", ".join(item["app"] for item in catalogue["destinations"]),
            json.dumps({"ok": True, "action": "map", **catalogue}, ensure_ascii=False),
        )

    if action_key not in UI_ACTIONS:
        message = (
            f"Unknown ui_action '{action}'. Valid actions: {', '.join(UI_ACTIONS)}."
        )
        return ToolResponse(message, json.dumps({"ok": False, "error": message}))

    if not target:
        message = f"ui_action '{action_key}' needs a target."
        return ToolResponse(message, json.dumps({"ok": False, "error": message}))

    payload: Dict[str, Any] = {
        "action": action_key,
        "target": target,
        "value": value,
        "reason": reason,
        "expect": expect,
        "chat_id": str(chat_id) if chat_id else None,
        "codx_path": _codx_path(settings, session),
    }

    if action_key == "navigate":
        app_key = resolve_destination(target)
        if app_key:
            payload["kind"] = "app"
            payload["target"] = app_key
        elif target.startswith("/"):
            payload["kind"] = "path"
        else:
            known = ", ".join(sorted(UI_DESTINATIONS))
            message = (
                f"Cannot navigate to '{target}': unknown destination. Known apps: "
                f"{known}. Call ui_action(action='map') for the full catalogue."
            )
            return ToolResponse(message, json.dumps({"ok": False, "error": message}))

    try:
        _dispatch(payload, emitter=emitter)
    except Exception as ex:  # noqa: BLE001 - never break a turn on the channel
        logger.warning("ui_action: could not publish the action: %s", ex)
        message = f"I could not reach the UI, so nothing was shown: {ex}"
        return ToolResponse(message, json.dumps({"ok": False, "error": str(ex)}))

    summary = _describe(action_key, payload["target"], value)
    llm = {
        "ok": True,
        "dispatched": True,
        "action": action_key,
        "kind": payload.get("kind", "element"),
        "target": payload["target"],
        "value": value,
        "reason": reason,
        "expect": expect,
    }
    return ToolResponse(
        f"{summary} Your screen will show it as soon as this answer finishes.",
        json.dumps(llm, ensure_ascii=False),
    )


def ui_state(
    limit: int = 5,
    chat_id: Optional[str] = None,
    settings: Any = None,
    session: Any = None,
    **kwargs: Any,
) -> ToolResponse:
    """Read the outcome the browser reported for this chat's actions.

    The counterpart of :func:`ui_action`: the action is dispatched now and
    applied when the answer finishes, so its result is read here in a later
    round. It also returns the anchors the screens have declared, which is what
    makes an element target exact instead of a guess.

    Args:
        limit: How many recent reports to read (newest last).
        chat_id: Current chat id, injected by the agent runtime.
        settings: Project settings, injected by the runtime (``codx_path``).
        session: Project session, injected when available.

    Returns:
        A :class:`ToolResponse` with a user-facing line and a JSON body.
    """
    results = last_ui_action_results(chat_id, limit=limit)
    anchors = learned_anchors(_codx_path(settings, session))
    body = {
        "ok": True,
        "reported": bool(results),
        "results": results,
        "last": results[-1] if results else None,
        "anchors": anchors,
        "anchors_source": UI_ACTION_RESULT_EVENT,
    }
    if not results:
        message = (
            "The browser has not reported any ui_action yet. Actions are applied "
            "after the answer finishes, so the result of what you just dispatched "
            "only shows up in a later round."
        )
        return ToolResponse(message, json.dumps(body, ensure_ascii=False))

    last = results[-1]
    state = "found" if last["ok"] else "not found"
    where = last["screen"]["path"] or "the current screen"
    message = (
        f"Last ui_action: {last['action']} '{last['target']}' — target {state} "
        f"on {where}."
    )
    if not last["ok"] and anchors:
        message += " Anchors declared by that screen: " + ", ".join(
            anchor["name"] for anchor in anchors[:8]
        ) + "."
    return ToolResponse(message, json.dumps(body, ensure_ascii=False))