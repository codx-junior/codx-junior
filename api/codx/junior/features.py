"""
Feature preset resolution (``CODX_JUNIOR_ACTIVE_FEATURES`` + admin override).

The application image always contains every feature. What a given installation
*exposes* is a **preset**: a named list of feature ids (see
``docs/product/v0.0.1-feature-matrix.md`` and ``codx-junior-installer/install.sh``).
Presets gate functions, links and views on the client, so switching one changes
the surface of the whole product without a rebuild.

Resolution order
----------------
1. an explicit ``value`` passed by the caller (tests, tooling);
2. the **admin preset** saved in Global Settings (section ``feature_preset``),
   edited in *Global Settings → Feature presets*;
3. ``CODX_JUNIOR_ACTIVE_FEATURES``, written by the installer;
4. ``all`` (also what an **unset** variable means, so an instance created
   before presets existed keeps today's product).

Supported values
----------------
``all``
    Every feature (development and CI).
``core``
    The 0.0.1 public release: the project workspace loop only. The company
    surfaces (and therefore the first-run company wizard) are hidden.
``custom``
    The exact ids an admin ticked in the maintenance panel.
``<id>[,<id>...]``
    An explicit subset. ``core``/``all`` may be mixed in
    (``core,mcp`` expands the core ids plus MCP).

The manifest lives next to this module (``features.json``), copied from the
public contract at build time. Unknown ids never enable a feature: a typo is
ignored and logged instead of silently opening a hidden surface.
"""

import hashlib
import json
import logging
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

logger = logging.getLogger(__name__)

FEATURES_ENV = "CODX_JUNIOR_ACTIVE_FEATURES"
PROFILE_ALL = "all"
PROFILE_CORE = "core"
PROFILE_CUSTOM = "custom"
# Pseudo-preset: drop the admin override and follow the installer again.
PROFILE_INSTALL = "install"

# The admin override is one GlobalSettings section: versioned, exported with
# the rest of the settings and preserved across container rebuilds.
SETTINGS_SECTION = "feature_preset"
SOURCE_INSTALL = "install"
SOURCE_SETTINGS = "settings"

# Features that only exist INSIDE the company shell. Exposing one of them is
# what makes the installation company-first (company home, its board, its
# files/spaces and the assistant).
#
# ``company-security`` is deliberately NOT part of this set: the CISO view is a
# project-scoped security surface (``/ciso`` in the workspace rail) and is
# perfectly usable with the company shell hidden, so it must not drag the whole
# company product in. That is what allows a *custom* preset with every feature
# but the company shell ("all features, no company view").
COMPANY_SHELL_FEATURES = frozenset(
    {
        "company-business",
        "company-tickets",
        "company-assistant",
        "company-files",
    }
)

_MANIFEST_PATH = Path(__file__).with_name("features.json")
_MANIFEST_LOCK = threading.RLock()
_MANIFEST: Dict[str, Any] = {}
_MANIFEST_HASH = ""

# Human text of the presets the product ships with. A profile defined only in
# the manifest still shows up; it just uses its id as the name.
_PRESET_TEXT: Dict[str, Tuple[str, str]] = {
    PROFILE_INSTALL: (
        "Installation default",
        "Follow what the installer wrote in CODX_JUNIOR_ACTIVE_FEATURES.",
    ),
    PROFILE_CORE: (
        "Core (0.0.1 workspace)",
        "The project workspace loop only: chats, tasks, files, git review and settings. The company OS and its wizard stay hidden.",
    ),
    PROFILE_ALL: (
        "All (full product)",
        "Every feature of the image, advanced and in-development surfaces included.",
    ),
    PROFILE_CUSTOM: (
        "Custom",
        "Expose exactly the feature ids ticked below. Unknown ids are dropped.",
    ),
}


def _load_manifest() -> Dict[str, Any]:
    """Load and cache the feature manifest (never raises after the first call)."""
    global _MANIFEST, _MANIFEST_HASH
    with _MANIFEST_LOCK:
        if _MANIFEST:
            return _MANIFEST
        try:
            raw = _MANIFEST_PATH.read_bytes()
            _MANIFEST_HASH = hashlib.sha256(raw).hexdigest()
            _MANIFEST = json.loads(raw.decode("utf-8"))
        except Exception as ex:  # a missing manifest must not take the API down
            logger.error("Features: cannot read %s: %s", _MANIFEST_PATH, ex)
            _MANIFEST = {"version": "0.0.1", "profiles": {"core": [], "all": "*"}, "features": []}
            _MANIFEST_HASH = ""
        return _MANIFEST


def manifest() -> Dict[str, Any]:
    """Return a copy of the manifest (safe for callers to mutate)."""
    return json.loads(json.dumps(_load_manifest()))


def _feature_ids(manifest_data: Dict[str, Any]) -> List[str]:
    """Every known feature id, in manifest order."""
    return [
        str(item.get("id"))
        for item in manifest_data.get("features", [])
        if item.get("id")
    ]


def _core_ids(manifest_data: Dict[str, Any]) -> List[str]:
    """The ids of the ``core`` profile, in manifest order."""
    core = (manifest_data.get("profiles") or {}).get(PROFILE_CORE) or []
    return [str(item) for item in core if item]


def _unique(values: Iterable[str]) -> List[str]:
    """Deduplicate while keeping the first occurrence."""
    seen = set()
    result = []
    for value in values:
        key = str(value)
        if key and key not in seen:
            seen.add(key)
            result.append(key)
    return result


def _resolve_tokens(tokens: Iterable[str], manifest_data: Dict[str, Any]) -> List[str]:
    """
    Expand preset names and feature ids into an ordered list of known ids.

    ``all``/``core`` may be mixed with explicit ids. Unknown ids are logged and
    dropped: a typo must never open a surface the preset does not contain.
    """
    all_ids = _feature_ids(manifest_data)
    core_ids = _core_ids(manifest_data)
    known = set(all_ids)
    resolved: List[str] = []
    for item in tokens:
        if item == PROFILE_ALL:
            resolved.extend(all_ids)
        elif item == PROFILE_CORE:
            resolved.extend(core_ids)
        elif item in known:
            resolved.append(item)
        else:
            logger.warning("Features: ignoring unknown id %r", item)
    return _unique(resolved)


def _settings_preset() -> Optional[Dict[str, Any]]:
    """
    The admin preset saved in Global Settings, or ``None`` when there is none.

    Read through ``read_global_settings()`` (memoised for a couple of seconds and
    invalidated by every writer), so switching a preset in the UI takes effect on
    the next request instead of on the next restart. Any failure here leaves the
    install-time profile in charge rather than guessing a surface.
    """
    try:
        from codx.junior import global_settings as global_settings_module

        settings = global_settings_module.read_global_settings()
    except Exception as ex:  # settings are optional for this module
        logger.warning("Features: cannot read the Global Settings preset: %s", ex)
        return None

    preset = getattr(settings, "feature_preset", None)
    profile = str(getattr(preset, "profile", "") or "").strip().lower()
    if not profile or profile == PROFILE_INSTALL:
        return None
    ids = [
        str(item).strip().lower()
        for item in (getattr(preset, "features", None) or [])
        if str(item or "").strip()
    ]
    return {"profile": profile, "features": ids}


def _write_settings_section(section: str, data: Any) -> None:
    """Persist one GlobalSettings section (kept as a seam for the tests)."""
    from codx.junior import global_settings as global_settings_module

    global_settings_module.write_settings_section(section, data)


def resolve_profile(value: Any = None) -> Tuple[str, List[str]]:
    """
    Resolve the preset this installation runs.

    Args:
        value: Raw profile string. When ``None`` the admin preset in Global
            Settings is honoured first, then ``CODX_JUNIOR_ACTIVE_FEATURES``.

    Returns:
        ``(profile, active_ids)`` where ``profile`` is ``all``, ``core`` or
        ``custom``. Unknown ids are ignored.
    """
    data = _load_manifest()
    all_ids = _feature_ids(data)

    if value is None:
        override = _settings_preset()
        if override:
            profile = override["profile"]
            if profile == PROFILE_ALL:
                return PROFILE_ALL, list(all_ids)
            if profile == PROFILE_CORE:
                return PROFILE_CORE, _unique(_core_ids(data))
            return PROFILE_CUSTOM, _resolve_tokens(override["features"], data)
        raw = os.environ.get(FEATURES_ENV, "")
    else:
        raw = value

    raw = str(raw or "").strip()
    if not raw:
        return PROFILE_ALL, list(all_ids)

    lowered = raw.lower()
    if lowered == PROFILE_ALL:
        return PROFILE_ALL, list(all_ids)
    if lowered == PROFILE_CORE:
        return PROFILE_CORE, _unique(_core_ids(data))

    requested = [item.strip().lower() for item in lowered.split(",") if item.strip()]
    return PROFILE_CUSTOM, _resolve_tokens(requested, data)


def install_profile() -> Tuple[str, List[str]]:
    """
    The preset the installer wrote, ignoring any admin override.

    This is what the maintenance panel shows as *Installation default* and what
    an admin falls back to when they clear their selection.
    """
    return resolve_profile(os.environ.get(FEATURES_ENV, "") or PROFILE_ALL)


def source() -> str:
    """``settings`` when an admin preset is in charge, else ``install``."""
    return SOURCE_SETTINGS if _settings_preset() else SOURCE_INSTALL


def active_features() -> List[str]:
    """Ids exposed by this installation."""
    return resolve_profile()[1]


def profile_name() -> str:
    """The resolved profile name (``all``, ``core`` or ``custom``)."""
    return resolve_profile()[0]


def is_active(feature_id: str) -> bool:
    """Whether *feature_id* is exposed by this installation."""
    return str(feature_id or "").strip().lower() in set(active_features())


def company_enabled() -> bool:
    """
    Whether the company shell (and its first-run wizard) is exposed.

    The shell is switched on by :data:`COMPANY_SHELL_FEATURES`, the features
    that only make sense inside the company product. The 0.0.1 ``core`` profile
    contains none of them, so a default install starts in the project
    workspace. ``all`` and any custom set that opts into a company panel get the
    company-first shell, while a custom set that keeps e.g. ``company-security``
    (the CISO view) stays in the workspace shell.
    """
    return bool(COMPANY_SHELL_FEATURES & set(active_features()))


def company_wizard_enabled() -> bool:
    """The company wizard is only meaningful when the company shell is on."""
    return company_enabled() and is_active("onboarding")


def hidden_features() -> List[str]:
    """Every known feature that this installation does not expose."""
    active = set(active_features())
    return [feature for feature in _feature_ids(_load_manifest()) if feature not in active]


def manifest_hash() -> str:
    """Stable hash of the manifest the runtime resolved against."""
    _load_manifest()
    return _MANIFEST_HASH


def presets() -> List[Dict[str, Any]]:
    """
    Every preset an admin can switch to, ready for the maintenance panel.

    It contains the *installation default*, every profile declared in the
    manifest (``core``, ``all`` and any extra list) and ``custom``. Exactly one
    entry is flagged ``selected``.
    """
    data = _load_manifest()
    resolved, _active = resolve_profile()
    selected = PROFILE_INSTALL if source() == SOURCE_INSTALL else resolved
    install_name, install_ids = install_profile()

    result: List[Dict[str, Any]] = []
    for preset_id, count in ((PROFILE_INSTALL, len(install_ids)),):
        name, description = _PRESET_TEXT[PROFILE_INSTALL]
        result.append({
            "id": preset_id,
            "name": name,
            "description": f"{description} (currently {install_name}).",
            "features": count,
            "selected": selected == preset_id,
            "requires_features": False,
        })

    for raw_name, value in (data.get("profiles") or {}).items():
        preset_id = str(raw_name).strip().lower()
        if preset_id in (PROFILE_INSTALL, PROFILE_CUSTOM):
            continue
        if value == "*":
            features = _feature_ids(data)
        else:
            features = _unique([
                str(item).strip().lower() for item in (value or []) if str(item or "").strip()
            ])
        name, description = _PRESET_TEXT.get(preset_id, (preset_id, "Preset declared by the feature manifest."))
        result.append({
            "id": preset_id,
            "name": name,
            "description": description,
            "features": len(features),
            "selected": selected == preset_id,
            "requires_features": False,
        })

    name, description = _PRESET_TEXT[PROFILE_CUSTOM]
    result.append({
        "id": PROFILE_CUSTOM,
        "name": name,
        "description": description,
        "features": len(_active) if selected == PROFILE_CUSTOM else 0,
        "selected": selected == PROFILE_CUSTOM,
        "requires_features": True,
    })
    return result


def areas() -> List[Dict[str, Any]]:
    """The manifest features grouped by area, flagged with their current state."""
    data = _load_manifest()
    active = set(active_features())
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for item in data.get("features", []):
        feature_id = str(item.get("id") or "")
        if not feature_id:
            continue
        area = str(item.get("area") or "Other")
        grouped.setdefault(area, []).append({
            "id": feature_id,
            "name": str(item.get("name") or feature_id),
            "description": str(item.get("description") or ""),
            "enabled": feature_id in active,
            "shipped": bool(item.get("active")),
        })
    return [{"area": area, "features": features} for area, features in grouped.items()]


def catalog() -> Dict[str, Any]:
    """Full payload of the preset maintenance section (admin only)."""
    profile, active = resolve_profile()
    install_name, _install_ids = install_profile()
    return {
        "version": str(_load_manifest().get("version") or "0.0.1"),
        "profile": profile,
        "source": source(),
        "install_profile": install_name,
        "active": active,
        "presets": presets(),
        "areas": areas(),
        "environment_variable": FEATURES_ENV,
        "environment_value": os.environ.get(FEATURES_ENV, ""),
        "manifest_hash": manifest_hash(),
    }


def save_preset(
    profile: Any,
    features: Optional[Iterable[str]] = None,
    updated_by: str = "",
) -> Dict[str, Any]:
    """
    Switch the preset of this installation and persist it in Global Settings.

    Args:
        profile: ``install`` (clears the override and follows the installer),
            ``all``, ``core``, ``custom`` or any profile declared by the
            manifest.
        features: Ids kept when *profile* is ``custom``.
        updated_by: Username recorded with the change.

    Returns:
        The fresh :func:`catalog` after the switch.

    Raises:
        ValueError: Unknown profile, or a ``custom`` preset without a single
            known feature id (an empty surface is never persisted silently).
    """
    data = _load_manifest()
    known_profiles = {PROFILE_INSTALL, PROFILE_CUSTOM, PROFILE_ALL, PROFILE_CORE}
    known_profiles.update(str(name).strip().lower() for name in (data.get("profiles") or {}))
    requested = str(profile or "").strip().lower() or PROFILE_INSTALL
    if requested not in known_profiles:
        raise ValueError(
            f"Unknown feature preset {requested!r}. Known presets: {sorted(known_profiles)}"
        )

    payload: Dict[str, Any] = {
        "profile": "" if requested == PROFILE_INSTALL else requested,
        "features": [],
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "updated_by": str(updated_by or ""),
    }
    if requested == PROFILE_CUSTOM:
        tokens = [
            str(item).strip().lower() for item in (features or []) if str(item or "").strip()
        ]
        resolved = _resolve_tokens(tokens, data)
        if not resolved:
            raise ValueError("A custom feature preset needs at least one known feature id.")
        payload["features"] = resolved

    _write_settings_section(SETTINGS_SECTION, payload)
    logger.info(
        "Features: preset switched to %r (%d ids) by %r",
        payload["profile"] or PROFILE_INSTALL,
        len(payload["features"]),
        payload["updated_by"] or "unknown",
    )
    return catalog()


def describe() -> Dict[str, Any]:
    """Machine-readable payload for ``GET /api/features``."""
    data = _load_manifest()
    profile, active = resolve_profile()
    active_set = set(active)
    # Same rule the client reads: only the company shell features switch the
    # company-first product on (see COMPANY_SHELL_FEATURES).
    company = bool(COMPANY_SHELL_FEATURES & active_set)
    return {
        "version": str(data.get("version") or "0.0.1"),
        "profile": profile,
        "active": active,
        "hidden": [feature for feature in _feature_ids(data) if feature not in active_set],
        "company": company,
        "company_wizard": company and "onboarding" in active_set,
        "manifest_hash": manifest_hash(),
        # Where the resolved preset comes from: the admin panel or the installer.
        "source": source(),
        "install_profile": install_profile()[0],
    }
