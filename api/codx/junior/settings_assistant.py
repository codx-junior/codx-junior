"""
Approval-gated settings assistant.

The assistant can talk about the configuration *and* change it, but never on its
own: a change the model asks for is a **proposal**. The tool the model calls
(``settings_propose``) writes a pending change to disk; nothing lands in the
settings until the human clicks *Apply* in the settings assistant panel, which
calls ``POST /api/settings-assistant/changes/{id}/apply``.

Two scopes are supported:
    * ``global``  — GlobalSettings (AI models, prompts, efforts, presets, users…)
    * ``project`` — the project's ``CODXJuniorSettings``

A change addresses settings through dotted paths (``ai_models.default``,
``git.branch``), so a proposal is a small, reviewable patch instead of a whole
settings document. What is stored is the PATCH (``entries``), never a copy of
the settings: a copy carries every credential of the installation (provider API
keys, login tokens, the session secret) into a plain JSON file that lives in the
project and can be committed. ``apply_change`` replays the patch on the live
settings, which is also stricter than storing the document — the human approves
the diff, and the apply lands on the settings that exist at that moment.

Made with ❤️ by codx-junior
"""

import copy
import importlib
import inspect
import json
import logging
import os
import re
import types
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple, Union, get_args, get_origin

logger = logging.getLogger(__name__)

SCOPE_GLOBAL = "global"
SCOPE_PROJECT = "project"

# How many proposals are kept on disk. Old ones are dropped first: a pending
# change is meant to be reviewed right away, not archived.
MAX_PENDING = 50

STORE_DIR = os.path.join(".codx", "settings_assistant")
STORE_FILE = "pending.json"

# Keys of a project settings document that are never patchable from a proposal:
# they identify the project, so a wrong path could retarget the save.
PROJECT_PROTECTED_KEYS = ("project_id",)

MAX_SNAPSHOT_CHARS = 12000

# Value written in place of a credential. Credentials are never persisted in the
# proposal store: the store is a plain, reviewable file inside the project.
REDACTED = "***redacted***"

# Whole key names that hold a credential.
SECRET_KEY_NAMES = (
    "api_key",
    "apikey",
    "token",
    "password",
    "passwd",
    "secret",
)

# Suffixes of a key that holds a credential (``github_token``, ``client_secret``).
SECRET_KEY_SUFFIXES = (
    "_api_key",
    "_token",
    "_password",
    "_passwd",
    "_secret",
    "_private_key",
    "_access_key",
)


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------

def _settings_root(settings) -> str:
    """Return the real path of the project root that owns the proposal store."""
    root = ""
    if settings is not None:
        root = (
            getattr(settings, "abs_project_path", "")
            or getattr(settings, "project_path", "")
            or ""
        )
    return os.path.realpath(root or os.getcwd())


def _store_path(settings) -> str:
    """Absolute path of the JSON file holding the pending changes."""
    return os.path.join(_settings_root(settings), STORE_DIR, STORE_FILE)


def _load(settings) -> List[dict]:
    """Read the pending changes. A missing/corrupt file is an empty list."""
    path = _store_path(settings)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else []
    except FileNotFoundError:
        return []
    except Exception as ex:  # pragma: no cover - defensive
        logger.warning("settings_assistant: cannot read %s: %s", path, ex)
        return []


# ---------------------------------------------------------------------------
# Credentials
# ---------------------------------------------------------------------------

def _normalize_key(key: Any) -> str:
    """Normalize a settings key to ``snake_case`` so names can be compared."""
    return re.sub(r"[^a-z0-9]+", "_", str(key or "").strip().lower()).strip("_")


def is_credential_key(key: Any) -> bool:
    """
    Whether a settings key holds a credential (API key, token, password…).

    Matching is on the WHOLE name or on a suffix, so a compound setting such as
    ``token_limit_rules`` (a list of rules) is not mistaken for a ``token``.
    """
    name = _normalize_key(key)
    if not name:
        return False
    if name in SECRET_KEY_NAMES:
        return True
    return any(name.endswith(suffix) for suffix in SECRET_KEY_SUFFIXES)


def _last_path_key(path: Any) -> str:
    """Last segment of a path (``ai_providers.0.api_key`` → ``api_key``)."""
    segments = _path_segments(path)
    return str(segments[-1][1]) if segments else ""


def redact_entry_value(path: Any, value: Any) -> Any:
    """Hide the credential value of an entry: ``before`` is display only."""
    if isinstance(value, (dict, list)) or not is_credential_key(_last_path_key(path)):
        return value
    if isinstance(value, str) and value.strip():
        return REDACTED
    return value


def _save(settings, items: List[dict]) -> None:
    """Persist the pending changes atomically."""
    path = _store_path(settings)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(items[-MAX_PENDING:], handle, indent=2, default=str)
        os.replace(tmp, path)
    except Exception as ex:  # pragma: no cover - defensive
        logger.warning("settings_assistant: cannot write %s: %s", path, ex)


# ---------------------------------------------------------------------------
# Documents (the live settings, as plain dicts)
# ---------------------------------------------------------------------------

def normalize_scope(scope: Any) -> str:
    """Map a user/model supplied scope onto ``global`` or ``project``."""
    value = str(scope or SCOPE_GLOBAL).strip().lower()
    if value in ("project", "proyecto", "proj", "local"):
        return SCOPE_PROJECT
    return SCOPE_GLOBAL


def _global_document() -> dict:
    """Return the current GlobalSettings as a plain dict."""
    from codx.junior.global_settings import read_global_settings

    data = read_global_settings()
    return copy.deepcopy(data.dict() if hasattr(data, "dict") else dict(data or {}))


def _project_document(settings) -> dict:
    """Return the current project settings as a plain dict."""
    if settings is None:
        return {}
    data = settings.dict() if hasattr(settings, "dict") else dict(settings or {})
    return copy.deepcopy({k: v for k, v in data.items() if not str(k).startswith("$")})


def settings_document(settings, scope: Any = SCOPE_GLOBAL) -> dict:
    """Return the settings document of ``scope`` for the given project."""
    if normalize_scope(scope) == SCOPE_PROJECT:
        return _project_document(settings)
    return _global_document()


# ---------------------------------------------------------------------------
# Dotted paths
# ---------------------------------------------------------------------------

#: Marker returned by ``_select_entry`` when no list entry matches.
_MISSING = object()

#: A ``[ ... ]`` selector inside a settings path.
_BRACKETS = re.compile(r"\[([^\]]*)\]")
_CANONICAL_INT = re.compile(r"^-?\d+$")


def _split_path(text: str) -> List[str]:
    """Split a path on ``.``, but never inside ``[ ... ]``.

    A selector value may contain a dot (``ai_models[name=gpt-4.1]``), so a plain
    ``str.split(".")`` would corrupt it.
    """
    chunks: List[str] = []
    current: List[str] = []
    depth = 0
    for char in text:
        if char == "[":
            depth += 1
        elif char == "]":
            depth = max(0, depth - 1)
        if char == "." and depth == 0:
            chunks.append("".join(current))
            current = []
        else:
            current.append(char)
    chunks.append("".join(current))
    return chunks


def _path_segments(path: Any) -> List[tuple]:
    """
    Turn a settings path into segments the readers below can follow.

    Accepted syntax (all of them address the same value)::

        features.voice                            nested keys
        ai_models.0.name                          list index, dotted
        ai_providers[0].price_list                list index, brackets
        ai_providers[name=Deepseek].price_list    list entry selected by field

    Returns:
        list: ``("key", name)`` / ``("index", int)`` / ``("select", field, value)``.
    """
    text = str(path or "").strip()
    if not text:
        return []
    segments: List[tuple] = []
    for chunk in _split_path(text):
        chunk = chunk.strip()
        if not chunk:
            continue
        match = _BRACKETS.search(chunk)
        head = (chunk[: match.start()] if match else chunk).strip()
        if head:
            segments.append(("key", head.strip("'\"")))
        for expr in _BRACKETS.findall(chunk):
            expr = expr.strip()
            if not expr:
                continue
            if _CANONICAL_INT.match(expr):
                segments.append(("index", int(expr)))
            elif "=" in expr:
                field, _, value = expr.partition("=")
                segments.append(
                    (
                        "select",
                        field.strip().strip("'\""),
                        value.strip().strip("'\""),
                    )
                )
            else:
                segments.append(("key", expr.strip("'\"")))
    return segments


def _select_entry(current: Any, field: str, value: Any):
    """Return the first dict of ``current`` whose ``field`` equals ``value``."""
    if not isinstance(current, list):
        return _MISSING
    for entry in current:
        if isinstance(entry, dict) and str(entry.get(field)) == str(value):
            return entry
    return _MISSING


def _list_index(current: Any, key: Any, path: str) -> int:
    """Turn a path segment into a list index, or explain why it is not one."""
    try:
        index = int(key)
    except (TypeError, ValueError):
        raise ValueError(
            "Path '%s' points into a list but '%s' is not an index." % (path, key)
        )
    if not -len(current) <= index < len(current):
        raise IndexError(
            "Path '%s' points to index %d of a list with %d entries."
            % (path, index, len(current))
        )
    return index


def read_path(document: Any, path: Optional[str]):
    """
    Follow a settings ``path`` inside ``document``.

    Returns:
        tuple: ``(found, value)``. Indexes are accepted for lists
        (``available_models.0.name`` and ``ai_providers[0].price_list``).
    """
    current = document
    for segment in _path_segments(path):
        kind = segment[0]
        if kind == "select":
            current = _select_entry(current, segment[1], segment[2])
            if current is _MISSING:
                return False, None
            continue
        if kind == "index":
            if not isinstance(current, list):
                return False, None
            index = segment[1]
            if not -len(current) <= index < len(current):
                return False, None
            current = current[index]
            continue
        key = segment[1]
        if isinstance(current, dict):
            if key not in current:
                return False, None
            current = current[key]
        elif isinstance(current, list):
            try:
                index = int(key)
            except (TypeError, ValueError):
                return False, None
            if not -len(current) <= index < len(current):
                return False, None
            current = current[index]
        else:
            return False, None
    return True, current


def write_path(document: dict, path: Optional[str], value: Any) -> dict:
    """
    Set ``value`` at the dotted ``path`` of ``document`` and return the document.

    With an empty path the whole document is replaced, which is how a proposal
    can rewrite the settings object as a block. List entries are addressed the
    same way ``read_path`` reads them (``ai_providers[0].price_list``,
    ``ai_providers[name=Deepseek].price_list``).

    Raises:
        IndexError: the path selects a list entry that does not exist.
        ValueError: the path cannot be resolved (wrong container, dead selector).
            A path that does not address a real field is never written as a
            phantom key: the settings model would silently drop it on save.
    """
    segments = _path_segments(path)
    if not segments:
        if not isinstance(value, dict):
            raise ValueError(
                "A change without a path must carry the whole settings object."
            )
        return copy.deepcopy(value)

    label = str(path or "").strip()
    current = document
    for segment in segments[:-1]:
        current = _resolve_child(current, segment, label, create=True)

    leaf = segments[-1]
    if leaf[0] == "select":
        if not isinstance(current, list):
            raise ValueError("Path '%s' selects an entry of something not a list." % label)
        for index, entry in enumerate(current):
            if isinstance(entry, dict) and str(entry.get(leaf[1])) == str(leaf[2]):
                current[index] = value
                return document
        raise ValueError(
            "Path '%s' matches no entry with %s=%s." % (label, leaf[1], leaf[2])
        )
    if leaf[0] == "index":
        if not isinstance(current, list):
            raise ValueError("Path '%s' indexes something not a list." % label)
        current[_list_index(current, leaf[1], label)] = value
        return document

    key = leaf[1]
    if isinstance(current, list):
        current[_list_index(current, key, label)] = value
    elif isinstance(current, dict):
        current[key] = value
    else:
        raise ValueError("Path '%s' cannot be set on a %s." % (label, type(current).__name__))
    return document


def _resolve_child(current: Any, segment: tuple, path: str, create: bool):
    """Return the container one segment below ``current`` (see ``_path_segments``)."""
    kind = segment[0]
    if kind == "select":
        entry = _select_entry(current, segment[1], segment[2])
        if entry is _MISSING:
            raise ValueError(
                "Path '%s' matches no entry with %s=%s." % (path, segment[1], segment[2])
            )
        return entry
    if kind == "index":
        if not isinstance(current, list):
            raise ValueError("Path '%s' indexes something not a list." % path)
        return current[_list_index(current, segment[1], path)]

    key = segment[1]
    if isinstance(current, list):
        return current[_list_index(current, key, path)]
    if not isinstance(current, dict):
        raise ValueError("Path '%s' cannot descend into a %s." % (path, type(current).__name__))
    if key not in current:
        if not create:
            raise KeyError(key)
        current[key] = {}
    return current[key]


# ---------------------------------------------------------------------------
# Snapshot for the model / the panel
# ---------------------------------------------------------------------------

def _describe(value: Any) -> str:
    """One-line description of a settings value (size, not content)."""
    if isinstance(value, dict):
        return "object(%d keys)" % len(value)
    if isinstance(value, list):
        return "list(%d items)" % len(value)
    return type(value).__name__


def describe_document(document: dict) -> List[dict]:
    """Describe the top-level keys of a settings document."""
    return [
        {"name": str(key), "type": _describe(value)}
        for key, value in (document or {}).items()
    ]


def settings_snapshot(
    settings,
    scope: Any = SCOPE_GLOBAL,
    section: Optional[str] = None,
    path: Optional[str] = None,
) -> str:
    """
    JSON snapshot of the settings, optionally narrowed to a section or a path.

    The output is capped: a chat context must not receive a whole settings file
    by accident, and the model can ask again for a specific path.
    """
    document = settings_document(settings, scope)
    if section:
        found, document = read_path(document, section)
        if not found:
            return json.dumps(
                {
                    "error": "Unknown section '%s'" % section,
                    "available": [item["name"] for item in describe_document(settings_document(settings, scope))],
                },
                indent=2,
            )
    if path:
        found, document = read_path(document, path)
        if not found:
            return json.dumps({"error": "Unknown settings path '%s'" % path}, indent=2)

    text = json.dumps(document, indent=2, default=str)
    if len(text) > MAX_SNAPSHOT_CHARS:
        text = text[:MAX_SNAPSHOT_CHARS] + "\n...[truncated]"
    return text


# ---------------------------------------------------------------------------
# Settings models and field documentation
# ---------------------------------------------------------------------------
#
# ``settings_read`` answers "what is the value now?". It cannot answer "which
# fields exist, of which type, with which default, and what does each one
# mean?" - that knowledge lives in the pydantic models of the API itself
# (``GlobalSettings`` in ``codx/junior/model/model.py``, ``CODXJuniorSettings`` in
# ``codx/junior/settings.py`` and every model they nest, such as ``AIModel`` or
# ``MCPServer``). The helpers below read those models and turn them into the
# field documentation the settings assistant needs to explain a setting or to
# propose a correct change instead of guessing a field name.

#: ``scope`` -> (class name, module) of the settings model of that scope.
SETTINGS_MODEL_PATHS = {
    SCOPE_GLOBAL: ("GlobalSettings", "codx.junior.model.model"),
    SCOPE_PROJECT: ("CODXJuniorSettings", "codx.junior.settings"),
}

#: API package root (``api/``); the schema reports repository relative paths.
PACKAGE_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

#: Guard rails: a settings model is a tree and some models reference each other.
MAX_SCHEMA_DEPTH = 4
MAX_SCHEMA_FIELDS = 400

#: Marker for "the field has no default" (``None`` is a valid default).
_MISSING = object()

_UNION_ORIGINS = {Union}
try:  # Python 3.10+ spells ``X | None`` with ``types.UnionType``
    _UNION_ORIGINS.add(types.UnionType)
except AttributeError:  # pragma: no cover - old interpreters
    pass


def settings_model(scope: Any = SCOPE_GLOBAL):
    """
    Return the pydantic model class that declares the settings of a scope.

    :param scope: ``global`` (installation) or ``project``.
    :return: The model class, or ``None`` when the API cannot import it.
    """
    name, module_name = SETTINGS_MODEL_PATHS[normalize_scope(scope)]
    try:
        module = importlib.import_module(module_name)
    except Exception:  # pragma: no cover - broken install only
        logger.exception("settings_assistant: cannot import %s", module_name)
        return None
    model = getattr(module, name, None)
    if model is None:  # pragma: no cover - renamed model
        logger.warning(
            "settings_assistant: model %s not found in %s", name, module_name
        )
    return model


def _model_fields(model) -> Dict[str, Any]:
    """Return the ``name -> field`` map of a pydantic model (v1 and v2)."""
    fields = getattr(model, "model_fields", None)
    if fields is None:  # pragma: no cover - pydantic v1
        fields = getattr(model, "__fields__", None)
    return dict(fields or {})


def _is_model(value: Any) -> bool:
    """True when ``value`` is a pydantic model class."""
    return isinstance(value, type) and (
        hasattr(value, "model_fields") or hasattr(value, "__fields__")
    )


def _type_label(annotation: Any) -> str:
    """Short readable label of a field annotation (no typing/module prefixes)."""
    if annotation is None or annotation is type(None):
        return "null"
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin in _UNION_ORIGINS:
        labels = [_type_label(arg) for arg in args]
        present = [label for label in labels if label != "null"]
        if "null" in labels and len(present) == 1:
            return "%s (optional)" % present[0]
        return " | ".join(labels)
    if origin is not None:
        name = getattr(origin, "__name__", None) or str(origin)
        return "%s[%s]" % (name, ", ".join(_type_label(arg) for arg in args))
    if isinstance(annotation, type):
        return annotation.__name__
    return str(annotation or "").replace("typing.", "")


def _nested_model(annotation: Any):
    """Return the pydantic model behind an annotation (lists and unions too)."""
    if _is_model(annotation):
        return annotation
    for arg in get_args(annotation):
        nested = _nested_model(arg)
        if nested is not None:
            return nested
    return None


def _field_required(field: Any) -> bool:
    """True when the field has no default and must be provided."""
    is_required = getattr(field, "is_required", None)
    if callable(is_required):
        try:
            return bool(is_required())
        except Exception:  # pragma: no cover - exotic FieldInfo
            return False
    return bool(getattr(field, "required", False))  # pragma: no cover - v1


def _is_undefined(value: Any) -> bool:
    """True for pydantic's ``PydanticUndefined`` sentinel."""
    return type(value).__name__ in ("PydanticUndefinedType", "UndefinedType")


def _field_default(field: Any) -> Any:
    """JSON friendly default of a field, or ``_MISSING`` when it has none."""
    if _field_required(field):
        return _MISSING
    default = getattr(field, "default", _MISSING)
    if default is _MISSING or _is_undefined(default):
        factory = getattr(field, "default_factory", None)
        if factory is None:
            return _MISSING
        try:
            default = factory()
        except Exception:  # pragma: no cover - a factory with side effects
            return "<computed>"
    try:
        json.dumps(default)
    except (TypeError, ValueError):
        return str(default)
    return default


def _field_description(field: Any, fallback: Optional[str] = None) -> Optional[str]:
    """Field description: ``Field(description=...)`` first, docstring second."""
    info = getattr(field, "field_info", field)  # pydantic v1 wraps the FieldInfo
    description = str(getattr(info, "description", "") or "").strip()
    return description or (fallback or None)


def _docstring_attributes(model) -> Dict[str, str]:
    """Read the ``Attributes:`` block of a model docstring (name -> text)."""
    attributes: Dict[str, str] = {}
    inside = False
    for line in (getattr(model, "__doc__", "") or "").splitlines():
        stripped = line.strip()
        if not inside:
            if stripped.lower().startswith(("attributes:", "args:", "arguments:")):
                inside = True
            continue
        if not stripped:
            continue
        match = re.match(r"^\s{4,}([A-Za-z_]\w*)\s*:\s*(.*)$", line)
        if not match:
            break
        attributes[match.group(1)] = match.group(2).strip()
    return attributes


def _docstring_summary(model) -> str:
    """First paragraph of a model docstring: what the model is for."""
    doc = (getattr(model, "__doc__", "") or "").strip()
    for block in [item.strip() for item in doc.split("\n\n") if item.strip()]:
        if block.lower().startswith(("attributes:", "args:", "arguments:")):
            continue
        return " ".join(line.strip() for line in block.splitlines())
    return ""


def _model_source(model) -> Tuple[str, int, List[str]]:
    """``(relative file, first line, source lines)`` of a pydantic model."""
    try:
        lines, start = inspect.getsourcelines(model)
        path = inspect.getsourcefile(model) or ""
    except (OSError, TypeError):  # pragma: no cover - compiled/exec'd models
        return "", 0, []
    try:
        relative = os.path.relpath(path, PACKAGE_ROOT)
    except ValueError:  # pragma: no cover - different drive on Windows
        relative = path
    return relative.replace(os.sep, "/"), start, list(lines)


def _field_source(model_source: Tuple[str, int, List[str]], field_name: str) -> dict:
    """
    Locate a field inside the source of its model.

    :return: ``{"source": "file:line", "comments": [...]}``; ``comments`` is the
        comment block written above the field, which the API files use as the
        field documentation for fields without a ``Field(description=...)``.
    """
    relative, start, lines = model_source
    pattern = re.compile(r"^\s+%s\s*:" % re.escape(field_name))
    for offset, line in enumerate(lines):
        if not pattern.match(line):
            continue
        comments: List[str] = []
        above = offset - 1
        while above >= 0 and lines[above].strip().startswith("#"):
            comments.insert(0, lines[above].strip().lstrip("#").strip())
            above -= 1
        return {
            "source": "%s:%d" % (relative, start + offset) if relative else "",
            "comments": [comment for comment in comments if comment][-8:],
        }
    return {"source": "", "comments": []}


def describe_settings_fields(
    model, depth: int = 0, seen: Optional[set] = None
) -> List[dict]:
    """
    Describe the fields of a settings model, nested models included.

    Each entry carries the field name, its type, whether it is required, its
    default, its description (``Field(description=...)``, then the model
    docstring, then the comment written above the field in the API source) and
    the ``file:line`` where the field is declared. A field that nests another
    model also carries ``model``/``model_source``/``fields``.

    :param model: Pydantic model class to describe.
    :param depth: Current recursion depth (bounded by ``MAX_SCHEMA_DEPTH``).
    :param seen: Models already described on this branch (cycle protection).
    :return: One dict per field.
    """
    fields = _model_fields(model) if model is not None else {}
    if not fields or depth > MAX_SCHEMA_DEPTH:
        return []
    seen = set(seen or ())
    if model in seen:
        return []
    seen = seen | {model}

    attributes = _docstring_attributes(model)
    model_source = _model_source(model)
    described: List[dict] = []
    for name, field in list(fields.items())[:MAX_SCHEMA_FIELDS]:
        annotation = getattr(field, "annotation", None)
        if annotation is None:  # pragma: no cover - pydantic v1
            annotation = getattr(field, "outer_type_", None)
        location = _field_source(model_source, name)
        entry: Dict[str, Any] = {
            "name": name,
            "type": _type_label(annotation),
            "required": _field_required(field),
        }
        default = _field_default(field)
        if default is not _MISSING:
            entry["default"] = default
        description = _field_description(field, attributes.get(name))
        if description:
            entry["description"] = description
        elif location["comments"]:
            entry["description"] = " ".join(location["comments"])
        if location["source"]:
            entry["source"] = location["source"]
        nested = _nested_model(annotation)
        if nested is not None and depth < MAX_SCHEMA_DEPTH:
            entry["model"] = nested.__name__
            nested_source, nested_start, _lines = _model_source(nested)
            if nested_source:
                entry["model_source"] = "%s:%d" % (nested_source, nested_start)
            summary = _docstring_summary(nested)
            if summary:
                entry["model_documentation"] = summary
            entry["fields"] = describe_settings_fields(nested, depth + 1, seen)
        described.append(entry)
    return described


def _narrow_fields(fields: List[dict], parts: List[str]) -> Optional[List[dict]]:
    """Follow ``parts`` down the nested ``fields`` of a schema (None: not found)."""
    if not parts:
        return fields
    head, rest = parts[0], parts[1:]
    for entry in fields or []:
        if entry.get("name") != head:
            continue
        if not rest:
            return [entry]
        narrowed = _narrow_fields(entry.get("fields") or [], rest)
        if narrowed is None:
            return None
        entry = dict(entry)
        entry["fields"] = narrowed
        return [entry]
    return None


def settings_schema(
    scope: Any = SCOPE_GLOBAL,
    section: Optional[str] = None,
    path: Optional[str] = None,
) -> dict:
    """
    Field documentation of the settings model of a scope.

    :param scope: ``global`` (``GlobalSettings``) or ``project``
        (``CODXJuniorSettings``).
    :param section: Top-level field name to narrow the result to, e.g.
        ``ai_models`` or ``git``.
    :param path: Dotted path of nested field names, e.g.
        ``ai_models.tool_timeout_seconds`` (or ``tool_timeout_seconds`` together
        with ``section='ai_models'``).
    :return: ``{scope, model, source, documentation, fields, note}`` or a dict
        with an ``error`` (plus ``available`` for an unknown section).
    """
    normalized = normalize_scope(scope)
    model = settings_model(normalized)
    if model is None:
        return {"error": "The %s settings model is not available." % normalized}

    fields = describe_settings_fields(model)
    if section:
        name = str(section).strip()
        narrowed = [entry for entry in fields if entry.get("name") == name]
        if not narrowed:
            return {
                "scope": normalized,
                "error": "Unknown settings section '%s'" % name,
                "available": [entry.get("name") for entry in fields],
            }
        fields = narrowed
    if path:
        parts = [part for part in str(path).strip(".").split(".") if part.strip()]
        if not section and parts:
            head = parts.pop(0)
            matched = [entry for entry in fields if entry.get("name") == head]
            if not matched:
                return {
                    "scope": normalized,
                    "error": "Unknown settings section '%s'" % head,
                    "available": [entry.get("name") for entry in fields],
                }
            entry = matched[0]
            if parts:
                nested = _narrow_fields(entry.get("fields") or [], parts)
                if nested is None:
                    return {
                        "scope": normalized,
                        "error": "Unknown settings path '%s'" % path,
                    }
                entry = dict(entry)
                entry["fields"] = nested
            fields = [entry]
        elif parts:
            entry = dict(fields[0])
            nested = _narrow_fields(entry.get("fields") or [], parts)
            if nested is None:
                return {
                    "scope": normalized,
                    "error": "Unknown settings path '%s'" % path,
                }
            entry["fields"] = nested
            fields = [entry]

    source, start, _lines = _model_source(model)
    return {
        "scope": normalized,
        "model": model.__name__,
        "source": "%s:%d" % (source, start) if source else "",
        "documentation": _docstring_summary(model),
        "fields": fields,
        "note": (
            "Field documentation of the settings model: type, default and the "
            "meaning of every field. It does not carry the current values - read "
            "those with settings_read."
        ),
    }


# ---------------------------------------------------------------------------
# Proposals
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def create_change(
    settings,
    scope: Any = SCOPE_GLOBAL,
    changes: Optional[List[dict]] = None,
    reason: str = "",
    chat_id: Optional[str] = None,
    user: Any = None,
) -> dict:
    """
    Store a PROPOSAL for a settings change. Nothing is written to the settings.

    Args:
        settings: Project settings injected by the runtime.
        scope: ``global`` or ``project``.
        changes: List of ``{"path": "ai_models.default", "value": ..., "why": ""}``.
        reason: Human readable explanation shown with the approval buttons.
        chat_id: Chat that asked for the change (for auditing).
        user: User (object or name) that asked for it.

    Returns:
        dict: The stored proposal.
    """
    normalized = normalize_scope(scope)
    entries = [entry for entry in (changes or []) if isinstance(entry, dict)]
    if not entries:
        raise ValueError("A settings change needs at least one `path`/`value` entry.")

    before = settings_document(settings, normalized)
    after = copy.deepcopy(before)
    applied: List[dict] = []

    for entry in entries:
        path = str(entry.get("path") or "").strip()
        segments = _path_segments(path)
        head = segments[0][1] if segments else ""
        if normalized == SCOPE_PROJECT and str(head) in PROJECT_PROTECTED_KEYS:
            raise ValueError("`%s` cannot be changed by a proposal." % path)
        if "value" not in entry:
            raise ValueError("Change `%s` has no `value`." % (path or "(whole document)"))
        found, previous = read_path(after, path)
        after = write_path(after, path, copy.deepcopy(entry["value"]))
        applied.append(
            {
                "path": path,
                # The previous value is history: a credential there is hidden.
                "before": redact_entry_value(path, previous) if found else None,
                "after": copy.deepcopy(entry["value"]),
                "had_previous": found,
                "why": str(entry.get("why") or ""),
            }
        )

    change = {
        "id": "set-%s" % uuid.uuid4().hex[:12],
        "scope": normalized,
        "status": "pending",
        "reason": str(reason or ""),
        "created_at": _now(),
        "chat_id": chat_id,
        "user": getattr(user, "username", None) or str(user or ""),
        "entries": applied,
        # No ``document`` on purpose: it is a full copy of the settings and would
        # store every credential in a plain file. ``apply_change`` rebuilds it
        # from the live settings plus these entries.
    }

    items = _load(settings)
    items.append(change)
    _save(settings, items)
    logger.info(
        "settings_assistant: proposal %s (%s, %d change(s)) awaiting approval",
        change["id"], normalized, len(applied),
    )
    return change


def list_changes(settings, scope: Optional[Any] = None, status: str = "pending") -> List[dict]:
    """Return the stored proposals, newest last, filtered by scope/status."""
    wanted_scope = normalize_scope(scope) if scope else None
    result = []
    for item in _load(settings):
        if wanted_scope and item.get("scope") != wanted_scope:
            continue
        if status and item.get("status") != status:
            continue
        result.append(item)
    return result


def get_change(settings, change_id: str) -> Optional[dict]:
    """Return one stored proposal (any status) or ``None``."""
    for item in _load(settings):
        if item.get("id") == change_id:
            return item
    return None


def _apply_global(document: dict) -> dict:
    """
    Validate and persist a global settings document.

    Returns:
        dict: the document the settings model actually holds after saving, so
        the caller can verify that every approved path landed.
    """
    from codx.junior.global_settings import write_global_settings
    from codx.junior.model.model import GlobalSettings

    # Validation first: an invalid proposal never reaches the settings file.
    candidate = GlobalSettings(**document)
    write_global_settings(candidate)
    if hasattr(candidate, "model_dump"):
        return candidate.model_dump()
    return candidate.dict()


def _apply_project(settings, document: dict) -> dict:
    """
    Validate and persist a project settings document for THIS project.

    Returns:
        dict: the document the settings model actually holds after saving.
    """
    from codx.junior.settings import CODXJuniorSettings

    if settings is None:
        raise ValueError("No project selected: project settings cannot be applied.")
    expected = getattr(settings, "project_id", None)
    received = (document or {}).get("project_id")
    if expected and received and expected != received:
        raise ValueError(
            "The proposal targets project '%s', not the current project '%s'."
            % (received, expected)
        )
    clean = {k: v for k, v in (document or {}).items() if not str(k).startswith("$")}
    candidate = CODXJuniorSettings.from_json(clean)
    candidate.save_project()
    data = candidate.model_dump() if hasattr(candidate, "model_dump") else candidate.dict()
    return {k: v for k, v in (data or {}).items() if not str(k).startswith("$")}


def _verify_landed(change: dict, document: Any) -> None:
    """
    Fail loudly when an approved entry did not land in the saved settings.

    A path that addresses no real field used to be written as a phantom key and
    then dropped by the settings model: the panel reported "applied" while the
    value had never been stored. Comparing the approved value with the saved
    document turns that silent no-op into an error the panel can show.

    Args:
        change: the applied proposal.
        document: the settings document the model holds, or ``None`` when the
            writer cannot report it (a stubbed writer in a test): skipped.
    """
    if not isinstance(document, dict):
        return
    missing: List[str] = []
    for entry in change.get("entries") or []:
        path = str(entry.get("path") or "").strip()
        if not path or "after" not in entry:
            continue
        found, value = read_path(document, path)
        if not found or value != entry["after"]:
            missing.append(path)
    if missing:
        raise ValueError(
            "Proposal %s did not land: %s. The path addresses no settings field "
            "(check it with settings_schema) or the settings model dropped the "
            "value during validation." % (change.get("id"), ", ".join(missing))
        )

def _document_for_apply(settings, change: dict) -> dict:
    """
    Rebuild the candidate document: the LIVE settings plus the proposal entries.

    Replaying the patch (instead of writing a stored copy of the settings) keeps
    credentials out of the proposal file and applies the approved change on top
    of whatever the settings are at apply time.
    """
    document = settings_document(settings, change.get("scope"))
    for entry in change.get("entries") or []:
        path = str(entry.get("path") or "").strip()
        if not path or "after" not in entry:
            continue
        try:
            document = write_path(document, path, copy.deepcopy(entry["after"]))
        except (IndexError, KeyError, TypeError, ValueError) as ex:
            raise ValueError(
                "Proposal %s no longer applies to the current settings (%s): %s"
                % (change.get("id"), path, ex)
            )
    return document


def apply_change(settings, change_id: str, user: Any = None) -> dict:
    """
    Apply an approved proposal and mark it as applied.

    Raises:
        KeyError: the proposal does not exist.
        ValueError: it was already applied/discarded, or it is invalid.
    """
    items = _load(settings)
    change = next((item for item in items if item.get("id") == change_id), None)
    if change is None:
        raise KeyError(change_id)
    if change.get("status") != "pending":
        raise ValueError(
            "Change %s is already %s." % (change_id, change.get("status"))
        )

    # Legacy proposals stored a whole document: it names its target project, so
    # the guard still applies even though apply never writes that copy.
    stored = change.get("document") or {}
    expected_project = getattr(settings, "project_id", None)
    if (
        change.get("scope") == SCOPE_PROJECT
        and stored.get("project_id")
        and expected_project
        and stored["project_id"] != expected_project
    ):
        raise ValueError(
            "The proposal targets project '%s', not the current project '%s'."
            % (stored["project_id"], expected_project)
        )

    document = _document_for_apply(settings, change)
    if change.get("scope") == SCOPE_PROJECT:
        applied_document = _apply_project(settings, document)
    else:
        applied_document = _apply_global(document)
    # Never report "applied" for a value the settings model dropped on save.
    _verify_landed(change, applied_document)

    change["status"] = "applied"
    change["applied_at"] = _now()
    change["applied_by"] = getattr(user, "username", None) or str(user or "")
    _save(settings, items)
    logger.info("settings_assistant: applied %s by %s", change_id, change["applied_by"])
    return change


def discard_change(settings, change_id: str, user: Any = None) -> dict:
    """Reject a proposal without touching the settings."""
    items = _load(settings)
    change = next((item for item in items if item.get("id") == change_id), None)
    if change is None:
        raise KeyError(change_id)
    if change.get("status") != "pending":
        raise ValueError(
            "Change %s is already %s." % (change_id, change.get("status"))
        )
    change["status"] = "discarded"
    change["discarded_at"] = _now()
    change["discarded_by"] = getattr(user, "username", None) or str(user or "")
    _save(settings, items)
    return change


def render_change(change: dict) -> str:
    """Human/model readable summary of a proposal."""
    lines = [
        "Proposal %s (%s) — %s" % (
            change.get("id"),
            change.get("scope"),
            change.get("status"),
        )
    ]
    if change.get("reason"):
        lines.append("Reason: %s" % change["reason"])
    for entry in change.get("entries") or []:
        lines.append(
            "  • %s: %s → %s" % (
                entry.get("path") or "(whole settings)",
                json.dumps(entry.get("before"), default=str),
                json.dumps(entry.get("after"), default=str),
            )
        )
    lines.append(
        "The user must approve it in the settings assistant panel "
        "(Apply / Discard): the settings are NOT modified yet."
    )
    return "\n".join(lines)
