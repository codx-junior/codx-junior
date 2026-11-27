"""
OpenAI-compatible chat API served on top of codx-junior profiles.

Design
------
* **Credential**: an installation-wide personal access token (PAT), see
  :mod:`codx.junior.security.api_tokens`. It is not a user session and it is not
  owned by a user: it authorises an installation-wide set of profiles.
* **Routing unit**: the profile. The client sends the profile name in the
  OpenAI ``model`` field, so any OpenAI client (``openai`` SDK, LangChain,
  n8n, LibreChat, a IDE plugin) works with an unchanged base URL::

      OPENAI_BASE_URL=http://<codx-junior>/api
      OPENAI_API_KEY=cxj_pat_...
      model=<profile>            # or <project>/<profile>, or the profile's
                                 # api_settings.model_name

* **Conversation recovery**: a conversation IS the chat codx-junior already
  persists. ``POST /v1/chat/completions`` returns ``conversation_id`` and
  accepts it back; ``GET /v1/conversations/{conversation_id}`` returns the
  stored transcript.

  We deliberately do NOT implement the full OpenAI *Conversations API*
  (``POST /v1/conversations``, item objects with truncation/streaming): the
  endpoint that matters is "resume where I left off", and echoing the
  ``conversation_id`` (or reading it back with the GET above) does exactly
  that with every client that already speaks chat-completions. The GET answer
  follows the Conversations API shape (``object``, ``created_at``,
  ``metadata``, ``data`` items) so it can be consumed by the same clients
  without a second protocol.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

logger = logging.getLogger(__name__)


class OpenAIApiError(Exception):
    """An error the router renders as an OpenAI-shaped JSON body."""

    def __init__(
        self,
        message: str,
        *,
        status: int = 400,
        code: str = "invalid_request_error",
        type: str = "invalid_request_error",
    ) -> None:
        super().__init__(message)
        self.message = str(message)
        self.status = int(status)
        self.code = code
        self.type = type


@dataclass
class ProfileRoute:
    """A concrete ``<project>/<profile>`` a request can be routed to."""

    model: str
    project_name: str
    project_id: str
    profile_name: str
    settings: Any


# ---------------------------------------------------------------------------
# Collaborators (injectable: the tests never touch the filesystem or FastAPI)
# ---------------------------------------------------------------------------
def _token_store(store: Any = None) -> Any:
    if store is not None:
        return store
    from codx.junior.security import api_tokens

    return api_tokens


def _projects(project_lister: Any = None) -> Dict[str, Any]:
    if project_lister is not None:
        return project_lister() or {}
    from codx.junior.project.project_discover import find_all_projects

    return find_all_projects() or {}


def _profiles(settings: Any, profile_lister: Any = None) -> List[Any]:
    if profile_lister is not None:
        return profile_lister(settings) or []
    from codx.junior.profiles.profile_manager import ProfileManager

    try:
        return ProfileManager(settings=settings).list_all_profiles() or []
    except Exception as ex:  # pragma: no cover - defensive
        logger.warning(
            "OpenAI API: cannot list the profiles of %s: %s",
            getattr(settings, "project_name", "?"),
            ex,
        )
        return []


def _session(settings: Any, session_factory: Any = None) -> Any:
    if session_factory is not None:
        return session_factory(settings)
    from codx.junior.engine import CODXJuniorSession

    return CODXJuniorSession(settings=settings)


def _project_key(settings: Any) -> str:
    return str(
        getattr(settings, "project_id", "")
        or getattr(settings, "project_name", "")
        or id(settings)
    )


# ---------------------------------------------------------------------------
# Profiles <-> models
# ---------------------------------------------------------------------------
def profile_model_id(project: Any, profile: Any) -> str:
    """
    Return the model id a client uses for *profile*.

    The profile's ``api_settings.model_name`` wins when set (that is the name
    the admin chose to publish); otherwise ``<project>/<profile>``.
    """
    api_settings = getattr(profile, "api_settings", None)
    model_name = getattr(api_settings, "model_name", None) if api_settings is not None else None
    if model_name:
        return str(model_name)
    project_name = str(getattr(project, "project_name", "") or "")
    profile_name = str(getattr(profile, "name", "") or "")
    return f"{project_name}/{profile_name}" if project_name else profile_name


def profile_is_exposed(profile: Any) -> bool:
    """Return True when the profile is published through the API."""
    api_settings = getattr(profile, "api_settings", None)
    return bool(api_settings is not None and getattr(api_settings, "active", False))


def token_allows(token: Any, project: Any, profile: Any) -> bool:
    """
    Return True when *token* may use *profile*.

    An explicit grant in ``token.profiles`` wins over ``api_settings.active``
    (the admin named that profile on purpose). An empty list or ``["*"]``
    delegates to ``api_settings.active``: only profiles already published
    through the API.
    """
    names = profile_model_names(token)
    if not names or "*" in names:
        return profile_is_exposed(profile)
    keys = {
        str(getattr(profile, "name", "") or ""),
        str(profile_model_id(project, profile) or ""),
        f"{getattr(project, 'project_name', '')}/{getattr(profile, 'name', '')}",
    }
    keys.discard("")
    return bool(keys & names)


def profile_model_names(token: Any) -> set:
    """Return the normalised profile grants of a token."""
    return {
        str(profile).strip()
        for profile in (getattr(token, "profiles", None) or [])
        if str(profile).strip()
    }


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
def authorize(secret: str, *, store: Any = None) -> Any:
    """
    Resolve the bearer secret to its token record.

    Raises:
        OpenAIApiError: 401 when the token is unknown, disabled or expired.
    """
    token = _token_store(store).find_token(secret)
    if token is None:
        raise OpenAIApiError(
            "Invalid or expired API token: send 'Authorization: Bearer <token>'.",
            status=401,
            code="invalid_api_key",
            type="authentication_error",
        )
    return token


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------
def allowed_routes(
    token: Any,
    *,
    project_lister: Any = None,
    profile_lister: Any = None,
) -> List[ProfileRoute]:
    """Return the profiles (as routes) the token is allowed to use."""
    routes: List[ProfileRoute] = []
    seen = set()
    for project in _projects(project_lister).values():
        for profile in _profiles(project, profile_lister):
            if not token_allows(token, project, profile):
                continue
            model = profile_model_id(project, profile)
            if not model or model in seen:
                continue
            seen.add(model)
            routes.append(
                ProfileRoute(
                    model=model,
                    project_name=str(getattr(project, "project_name", "") or ""),
                    project_id=str(getattr(project, "project_id", "") or ""),
                    profile_name=str(getattr(profile, "name", "") or ""),
                    settings=project,
                )
            )
    return routes


def resolve_route(
    token: Any,
    model: Any,
    *,
    project_lister: Any = None,
    profile_lister: Any = None,
) -> ProfileRoute:
    """
    Resolve the request's ``model`` field into the profile that serves it.

    ``model`` may be the model id (``api_settings.model_name`` or
    ``<project>/<profile>``), ``<project>/<profile>`` or the bare profile name.

    Raises:
        OpenAIApiError: 400 when ``model`` is missing, 404 when the token does
            not grant it.
    """
    wanted = str(model or "").strip()
    if not wanted:
        raise OpenAIApiError(
            "Field 'model' is required: send the profile name (see GET /v1/models).",
            status=400,
            code="model_required",
        )
    routes = allowed_routes(
        token, project_lister=project_lister, profile_lister=profile_lister
    )
    for route in routes:
        if route.model == wanted:
            return route
    for route in routes:
        if route.profile_name == wanted:
            return route
        if f"{route.project_name}/{route.profile_name}" == wanted:
            return route
    raise OpenAIApiError(
        f"Profile '{wanted}' is not available for this token. See GET /v1/models.",
        status=404,
        code="model_not_found",
    )


def list_models(
    secret: str,
    *,
    store: Any = None,
    project_lister: Any = None,
    profile_lister: Any = None,
) -> Dict[str, Any]:
    """Return the OpenAI model list: the profiles this token can reach."""
    token = authorize(secret, store=store)
    data = [
        {
            "id": route.model,
            "object": "model",
            "created": 0,
            "owned_by": route.project_name or "codx-junior",
        }
        for route in allowed_routes(
            token, project_lister=project_lister, profile_lister=profile_lister
        )
    ]
    return {"object": "list", "data": data}


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------
def content_text(content: Any) -> str:
    """Flatten an OpenAI message ``content`` (string or parts) into text."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text")
                if not isinstance(text, str) and isinstance(item.get("content"), str):
                    text = item["content"]
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(part for part in parts if part)
    return str(content)


def incoming_pairs(messages: Any) -> List[Tuple[str, str]]:
    """
    Normalise the request ``messages`` into ``(role, content)`` pairs.

    Raises:
        OpenAIApiError: 400 when a message is not an object.
    """
    if not isinstance(messages, list):
        raise OpenAIApiError(
            "Field 'messages' must be a list of {role, content} objects.",
            status=400,
            code="messages_required",
        )
    pairs: List[Tuple[str, str]] = []
    for message in messages:
        if not isinstance(message, dict):
            raise OpenAIApiError(
                "Every entry of 'messages' must be an object with role and content.",
                status=400,
                code="invalid_messages",
            )
        pairs.append(
            (str(message.get("role") or "user"), content_text(message.get("content")))
        )
    return pairs


def stored_pairs(chat: Any) -> List[Tuple[str, str]]:
    """Return the ``(role, content)`` pairs already persisted in a chat."""
    return [
        (str(getattr(message, "role", "") or ""), content_text(getattr(message, "content", "")))
        for message in (getattr(chat, "messages", None) or [])
    ]


def pending_pairs(
    stored: List[Tuple[str, str]], incoming: List[Tuple[str, str]]
) -> List[Tuple[str, str]]:
    """
    Return the messages of *incoming* that are not stored yet.

    Clients send the whole history on every call, so the stored tail and the
    incoming head are aligned by the longest overlap. A client that sends only
    the new message has no overlap and everything is appended.
    """
    if not stored:
        return list(incoming)
    overlap = 0
    for size in range(min(len(stored), len(incoming)), 0, -1):
        if stored[len(stored) - size:] == incoming[:size]:
            overlap = size
            break
    return list(incoming[overlap:])


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------
def find_conversation(
    conversation_id: str,
    token: Any,
    *,
    project_lister: Any = None,
    profile_lister: Any = None,
    session_factory: Any = None,
    prefer: Any = None,
) -> Tuple[Optional[Any], Optional[ProfileRoute]]:
    """
    Load a persisted conversation (a chat) among the projects the token allows.

    The project of the requested model is searched first, then the rest of the
    token's projects. A chat outside the token's projects is invisible.
    """
    wanted = str(conversation_id or "").strip()
    if not wanted:
        return None, None
    routes = allowed_routes(
        token, project_lister=project_lister, profile_lister=profile_lister
    )
    preferred_key = _project_key(prefer) if prefer is not None else ""
    ordered = sorted(
        routes, key=lambda route: 0 if _project_key(route.settings) == preferred_key else 1
    )
    visited = set()
    for route in ordered:
        key = _project_key(route.settings)
        if key in visited:
            continue
        visited.add(key)
        try:
            session = _session(route.settings, session_factory)
            chat = session.get_chat_manager().find_by_id(wanted)
        except Exception as ex:  # pragma: no cover - defensive
            logger.warning("OpenAI API: cannot load chat %s: %s", wanted, ex)
            continue
        if chat is not None:
            return chat, route
    return None, None


def _chat_epoch(chat: Any, *, default: Optional[int] = None) -> int:
    for attribute in ("updated", "created", "created_at"):
        value = getattr(chat, attribute, None)
        if value is None:
            continue
        if isinstance(value, (int, float)):
            return int(value)
        parsed = getattr(value, "timestamp", None)
        if callable(parsed):
            try:
                return int(parsed())
            except Exception:  # pragma: no cover - defensive
                continue
    return int(default if default is not None else time.time())


def conversation_payload(chat: Any, route: ProfileRoute) -> Dict[str, Any]:
    """Render a persisted chat as an OpenAI conversation (with its items)."""
    created = _chat_epoch(chat)
    messages = []
    items = []
    for index, message in enumerate(getattr(chat, "messages", None) or []):
        role = str(getattr(message, "role", "") or "user")
        text = content_text(getattr(message, "content", ""))
        messages.append({"role": role, "content": text})
        items.append(
            {
                "id": str(
                    getattr(message, "doc_id", "")
                    or getattr(message, "id", "")
                    or f"{chat.id}-{index}"
                ),
                "object": "conversation.item",
                "type": "message",
                "role": role,
                "content": [
                    {
                        "type": "output_text" if role == "assistant" else "input_text",
                        "text": text,
                    }
                ],
            }
        )
    return {
        "id": str(getattr(chat, "id", "") or ""),
        "object": "conversation",
        "created_at": created,
        "metadata": {
            "title": str(getattr(chat, "name", "") or ""),
            "model": route.model,
            "project": route.project_name,
            "profile": route.profile_name,
        },
        "model": route.model,
        "messages": messages,
        "data": items,
    }


def get_conversation(
    secret: str,
    conversation_id: str,
    *,
    store: Any = None,
    project_lister: Any = None,
    profile_lister: Any = None,
    session_factory: Any = None,
) -> Dict[str, Any]:
    """
    Recover a previous conversation by id.

    Raises:
        OpenAIApiError: 404 when the conversation does not exist in any project
            the token is allowed to use.
    """
    token = authorize(secret, store=store)
    chat, route = find_conversation(
        conversation_id,
        token,
        project_lister=project_lister,
        profile_lister=profile_lister,
        session_factory=session_factory,
    )
    if chat is None:
        raise OpenAIApiError(
            f"Conversation '{conversation_id}' was not found.",
            status=404,
            code="conversation_not_found",
        )
    return conversation_payload(chat, route)


# ---------------------------------------------------------------------------
# Chat completion
# ---------------------------------------------------------------------------
def _new_chat(route: ProfileRoute, body: Dict[str, Any]) -> Any:
    from codx.junior.db import Chat

    metadata = body.get("metadata") if isinstance(body.get("metadata"), dict) else {}
    title = str((metadata or {}).get("title") or "").strip()
    chat = Chat(
        name=title or f"{route.model} conversation",
        profiles=[route.profile_name],
        messages=[],
    )
    return chat


def _rough_tokens(text: str) -> int:
    return max(1, len(text or "") // 4) if text else 0


def completion_payload(
    route: ProfileRoute, chat: Any, *, now: Optional[int] = None
) -> Dict[str, Any]:
    """Render the chat's last assistant message as an OpenAI chat completion."""
    messages = list(getattr(chat, "messages", None) or [])
    reply = ""
    for message in reversed(messages):
        if str(getattr(message, "role", "") or "") == "assistant":
            reply = content_text(getattr(message, "content", ""))
            break
    prompt_tokens = sum(
        _rough_tokens(content_text(getattr(message, "content", "")))
        for message in messages
        if str(getattr(message, "role", "") or "") != "assistant"
    )
    completion_tokens = _rough_tokens(reply)
    total_tokens = prompt_tokens + completion_tokens
    return {
        "id": f"chatcmpl-{getattr(chat, 'id', '') or ''}",
        "object": "chat.completion",
        "created": int(now if now is not None else time.time()),
        "model": route.model,
        "conversation_id": str(getattr(chat, "id", "") or ""),
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": reply,
                    "refusal": None,
                    "annotations": [],
                },
                "logprobs": None,
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
        },
    }


async def chat_completion(
    secret: str,
    body: Any,
    *,
    store: Any = None,
    project_lister: Any = None,
    profile_lister: Any = None,
    session_factory: Any = None,
    now: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Serve one ``POST /v1/chat/completions``.

    The profile named in ``model`` (and granted by the token) serves the turn.
    ``conversation_id`` continues an existing conversation: the stored chat is
    reloaded, only the messages that are not persisted yet are appended, and
    the same id comes back in the answer.

    Raises:
        OpenAIApiError: 400/401/404 for invalid input, credentials or models and
            409 when the conversation belongs to another project than the model.
    """
    token = authorize(secret, store=store)
    if not isinstance(body, dict):
        raise OpenAIApiError(
            "The request body must be a JSON object.", status=400, code="invalid_request"
        )
    route = resolve_route(
        token,
        body.get("model"),
        project_lister=project_lister,
        profile_lister=profile_lister,
    )
    incoming = incoming_pairs(body.get("messages"))
    if not incoming:
        raise OpenAIApiError(
            "Field 'messages' must be a non-empty list.", status=400, code="messages_required"
        )

    conversation_id = str(
        body.get("conversation_id") or body.get("conversationId") or ""
    ).strip()

    chat = None
    if conversation_id:
        chat, chat_route = find_conversation(
            conversation_id,
            token,
            project_lister=project_lister,
            profile_lister=profile_lister,
            session_factory=session_factory,
            prefer=route.settings,
        )
        if chat is None:
            raise OpenAIApiError(
                f"Conversation '{conversation_id}' was not found.",
                status=404,
                code="conversation_not_found",
            )
        if _project_key(chat_route.settings) != _project_key(route.settings):
            raise OpenAIApiError(
                f"Conversation '{conversation_id}' belongs to project "
                f"'{chat_route.project_name}', not to '{route.project_name}'.",
                status=409,
                code="conversation_project_mismatch",
            )
    if chat is None:
        chat = _new_chat(route, body)
    chat.profiles = [route.profile_name]

    from codx.junior.db import Message

    for role, content in pending_pairs(stored_pairs(chat), incoming):
        chat.messages.append(Message(role=role, content=content))

    session = _session(route.settings, session_factory)
    await session.chat_with_project(chat=chat)
    return completion_payload(route, chat, now=now)


# Made with ❤️ by codx-junior
