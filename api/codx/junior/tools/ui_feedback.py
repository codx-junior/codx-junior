"""Closing the loop of ``ui_action``: what the browser reports back.

``ui_action`` (see ``ui_tools.py``) only publishes an *intent*: the backend owns
no DOM and no router, so the client that shows the conversation is the one that
opens the screen, presses the element or rings it. That channel is one-way, and
a one-way channel has two blind spots:

* the assistant cannot know whether the target existed, so it cannot tell
  "I highlighted the cubes icon" from "I highlighted nothing", and
* the backend cannot know which ``[data-ui]`` anchors the live screen declares,
  so every element target would be a guess (visible text).

The client therefore answers: after applying an action it emits
``codx-junior-ui-action-result`` (``client/src/utils/uiAutomation.js`` ->
``reportUiActionResult``) with the outcome, the screen it landed on and the
anchors that screen declares. This module keeps those reports:

* ``_results`` — the last :data:`MAX_RESULTS` outcomes per chat. Read by the
  ``ui_state`` tool so the model can verify or retry what it dispatched.
* ``_anchors`` — anchors learned per project. Published by ``ui_map`` so the
  next ``highlight``/``click`` names a real anchor instead of guessing.

Memory only, on purpose: a report describes one browser session, it is useless
after a restart, and it must never grow on disk. Both stores are bounded.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

#: Socket event the web client emits after applying an action. Keep in sync with
#: ``client/src/utils/uiAutomation.js`` (``UI_ACTION_RESULT_EVENT``).
UI_ACTION_RESULT_EVENT = "codx-junior-ui-action-result"

#: Outcomes kept per chat.
MAX_RESULTS = 20

#: Anchors kept per project.
MAX_ANCHORS = 200

_lock = threading.Lock()
_results: Dict[str, List[Dict[str, Any]]] = {}
_anchors: Dict[str, Dict[str, Dict[str, Any]]] = {}


def _key(value: Any) -> str:
    """Normalized string used as a registry key (never ``None``)."""
    return str(value if value is not None else "").strip()


def _now() -> float:
    return time.time()


def reset_ui_feedback() -> None:
    """Drop every report (tests, and a project reset)."""
    with _lock:
        _results.clear()
        _anchors.clear()


def _normalize_anchor(raw: Any) -> Optional[Dict[str, str]]:
    """Accept ``"name"`` or ``{"name", "label", "tag"}`` from the client."""
    if isinstance(raw, str):
        name = raw.strip()
        return {"name": name, "label": "", "tag": ""} if name else None
    if not isinstance(raw, dict):
        return None
    name = _key(raw.get("name") or raw.get("anchor") or raw.get("data_ui"))
    if not name:
        return None
    return {
        "name": name,
        "label": _key(raw.get("label"))[:80],
        "tag": _key(raw.get("tag")),
    }


def record_ui_action_result(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Store one report coming from the browser and return it normalized.

    Args:
        payload: The socket payload emitted by the client. Unknown keys are
            ignored and every value is coerced, because the payload crosses the
            network from a browser this process does not control.

    Returns:
        The normalized report that was stored.
    """
    data = payload if isinstance(payload, dict) else {}
    screen = data.get("screen") if isinstance(data.get("screen"), dict) else {}
    anchors = [
        anchor
        for anchor in (_normalize_anchor(raw) for raw in (data.get("anchors") or []))
        if anchor
    ]
    report: Dict[str, Any] = {
        "action": _key(data.get("action")).lower(),
        "target": _key(data.get("target")),
        "ok": bool(data.get("ok")),
        "missing": bool(data.get("missing")),
        "message": _key(data.get("message"))[:300],
        "screen": {
            "path": _key(screen.get("path")),
            "title": _key(screen.get("title")),
        },
        "anchors": anchors,
        "ts": data.get("ts") or _now(),
    }
    chat_key = _key(data.get("chat_id"))
    project_key = _key(data.get("codx_path"))

    with _lock:
        bucket = _results.setdefault(chat_key, [])
        bucket.append(report)
        del bucket[:-MAX_RESULTS]

        store = _anchors.setdefault(project_key, {})
        for anchor in anchors:
            entry = store.get(anchor["name"]) or {"name": anchor["name"], "count": 0}
            entry.update({key: value for key, value in anchor.items() if value})
            entry["count"] = int(entry.get("count") or 0) + 1
            entry["screen"] = report["screen"]["path"]
            entry["ts"] = report["ts"]
            store[anchor["name"]] = entry
        if len(store) > MAX_ANCHORS:
            # Oldest (least recently seen) anchors go first: the `count` keeps
            # the ones the screen really uses at the top of `ui_map`.
            excess = len(store) - MAX_ANCHORS
            for entry in sorted(store.values(), key=lambda item: item.get("ts") or 0)[:excess]:
                store.pop(entry["name"], None)

    logger.debug(
        "ui_action result from the client: %s %s ok=%s missing=%s (%s anchors)",
        report["action"],
        report["target"],
        report["ok"],
        report["missing"],
        len(anchors),
    )
    return report


def last_ui_action_results(chat_id: Optional[str] = None, limit: int = 5) -> List[Dict[str, Any]]:
    """Most recent reports for a chat, newest last."""
    size = max(1, int(limit or 5))
    with _lock:
        bucket = list(_results.get(_key(chat_id), []))
    return bucket[-size:]


def last_ui_action_result(chat_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The last report for a chat, or ``None`` when the client never answered."""
    results = last_ui_action_results(chat_id, limit=1)
    return results[0] if results else None


def learned_anchors(codx_path: Optional[str] = None, limit: int = MAX_ANCHORS) -> List[Dict[str, Any]]:
    """Anchors reported by the client, most used first.

    The exact project wins; when it has nothing yet every project is consulted,
    because the same screen can be reported with a different spelling of the
    path (a symlink, a trailing slash) and an empty catalogue would make the
    assistant guess again.
    """
    size = max(1, int(limit or MAX_ANCHORS))
    with _lock:
        store = dict(_anchors.get(_key(codx_path), {}))
        if not store:
            for other in _anchors.values():
                for name, entry in other.items():
                    previous = store.get(name)
                    if previous is None:
                        store[name] = dict(entry)
                    else:
                        merged = dict(previous)
                        merged["count"] = int(previous.get("count") or 0) + int(
                            entry.get("count") or 0
                        )
                        merged["ts"] = max(previous.get("ts") or 0, entry.get("ts") or 0)
                        store[name] = merged
    ordered = sorted(
        store.values(),
        key=lambda entry: (-int(entry.get("count") or 0), str(entry.get("name") or "")),
    )
    return ordered[:size]
