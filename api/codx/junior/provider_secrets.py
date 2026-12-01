"""AI provider API keys live in the Secrets vault, never in the settings files.

``ai_providers`` keeps a *handle* -- ``{{secret:<ProviderName>Key}}`` -- so the
credential never reaches ``settings/ai_providers.json``, never travels through the
settings API and never ends up in an exported configuration. The value is
resolved only when a connection is built
(:func:`codx.junior.global_settings.get_provider_settings`), so rotating a key is
a single write to the vault and needs no settings edit.

Three entry points:

``store_provider_api_key``   hand over the raw key of a provider: it goes into
    the machine-wide vault as ``<ProviderName>Key`` and the handle is returned
    (``PUT /api/secrets/provider-key`` and the provider form use this).
``hide_api_key``             normalise one stored value: a raw key is moved to
    the vault and replaced by its handle, while a handle / placeholder / empty
    value is left alone, so writing the settings twice is safe and idempotent.
``resolve_provider_api_key`` read the stored value back, at connection time.

Made with ❤️ by codx-junior
"""

import logging
import os
import re
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

#: Suffix appended to the provider name to build its secret name:
#: ``DeepSeek`` -> ``DeepSeekKey``.
SECRET_SUFFIX = "Key"

#: Characters a secret name cannot contain (same alphabet as
#: ``vault.HANDLE_PATTERN``): anything else is folded to ``_``.
_UNSAFE_NAME = re.compile(r"[^A-Za-z0-9_.:@\-]+")

#: Values that are obviously not a key: they must never be written to the vault.
_NOT_A_KEY = {
    "",
    "none",
    "null",
    "undefined",
    "nil",
    "changeme",
    "placeholder",
    "apikey",
    "api_key",
}


class SecretStorageError(Exception):
    """The vault could not store the key (unavailable, refused, no key file)."""


def provider_secret_name(provider_name: Any) -> str:
    """Return the secret name that holds *provider_name*'s API key.

    ``DeepSeek`` -> ``DeepSeekKey``. A name the vault would reject is normalised
    instead of returned as-is, because a handle whose name fails the vault
    pattern would silently never resolve.
    """
    raw = str(provider_name or "").strip()
    cleaned = _UNSAFE_NAME.sub("_", raw).strip("_")
    if not cleaned:
        cleaned = "provider"
    elif not (cleaned[0].isalpha() or cleaned[0] == "_"):
        cleaned = f"provider_{cleaned}"
    return f"{cleaned}{SECRET_SUFFIX}"


def provider_secret_handle(provider_name: Any) -> str:
    """Return the handle to store in the provider settings for *provider_name*."""
    return "{{secret:%s}}" % provider_secret_name(provider_name)


def _handle_pattern():
    """Return the vault handle pattern (imported lazily: keeps this module light)."""
    from codx.junior.security.ciso import vault as ciso_vault
    return ciso_vault.HANDLE_PATTERN


def _vault(project_path: Optional[str] = None):
    """Return a vault that WRITES to the machine-wide store and reads it first.

    Provider settings are global, so their keys live in
    ``~/.codx-junior/secrets`` (``CODX_JUNIOR_SECRETS_FOLDER``). Reading goes
    global first and then the project store, so a project may still override an
    inherited provider key.
    """
    from codx.junior.security.ciso import vault as ciso_vault
    return ciso_vault.SecretVault(project_path, None, scope=ciso_vault.SCOPE_GLOBAL)


def is_secret_handle(value: Any) -> bool:
    """Tell whether *value* is a ``{{secret:...}}`` / ``{{env:...}}`` handle."""
    text = str(value or "").strip()
    if not text:
        return False
    return bool(_handle_pattern().search(text))


def store_provider_api_key(provider_name: Any, api_key: Any,
                           description: str = "") -> str:
    """Store *api_key* in the machine-wide vault and return its handle.

    Args:
        provider_name: Provider name; the secret is named ``<ProviderName>Key``.
        api_key: The raw value typed by the operator. Never logged, never
            returned by an endpoint.
        description: Free text shown in Settings > Secrets.

    Returns:
        The handle to persist in the provider settings
        (``{{secret:<ProviderName>Key}}``).

    Raises:
        SecretStorageError: The value is empty or the vault refused it.
    """
    value = str(api_key or "").strip()
    if not value:
        raise SecretStorageError("The API key is empty.")
    name = provider_secret_name(provider_name)
    vault = _vault()
    error = vault.set_value(
        name,
        value,
        description=description or f"API key of the AI provider '{provider_name}'",
    )
    if error is not None:
        raise SecretStorageError(error.render())
    logger.info(
        "Provider '%s': the API key is stored in the Secrets vault as '%s'",
        provider_name,
        name,
    )
    return provider_secret_handle(provider_name)


def hide_api_key(provider_name: Any, api_key: Any,
                 is_placeholder: Optional[Callable[[Any], bool]] = None
                 ) -> Optional[str]:
    """Move *api_key* to the vault and return the handle to store instead.

    Args:
        provider_name: Provider name, used to build ``<ProviderName>Key``.
        api_key: The value currently stored in the provider settings.
        is_placeholder: Optional predicate (``is_placeholder_api_key``) marking
            values such as ``sk-REPLACE-ME`` that must not be stored.

    Returns:
        The handle when the value was moved to the vault, ``None`` when there is
        nothing to hide: empty value, handle already in place, environment
        reference or placeholder.
    """
    value = str(api_key or "").strip()
    if not value or is_secret_handle(value):
        return None
    if value.lower() in _NOT_A_KEY:
        return None
    if value.startswith("$"):
        # ``$VAR`` / ``${VAR}``: an environment reference, resolved elsewhere.
        return None
    if is_placeholder is not None and is_placeholder(value):
        return None
    try:
        return store_provider_api_key(provider_name, value)
    except SecretStorageError as ex:
        # Degrade, never fail a settings write: the raw value keeps working
        # through resolve_provider_api_key() until the vault is available.
        logger.warning(
            "Provider '%s': the API key stays in the settings because the "
            "Secrets vault is unavailable (%s)",
            provider_name,
            ex,
        )
        return None


def resolve_provider_api_key(stored_value: Any,
                             project_path: Optional[str] = None) -> str:
    """Resolve the ``api_key`` stored in the provider settings.

    * ``{{secret:NAME}}`` / ``{{env:NAME}}`` -- read from the vault (machine-wide
      first, then the project) HERE, when the connection is built, so rotating
      the secret needs no settings edit;
    * any other value -- ``${VAR}`` / ``$VAR`` expanded, the historical behaviour.

    A handle whose secret is unavailable yields ``""``: a literal
    ``{{secret:...}}`` must never be sent to a provider as a bearer token, and a
    partially resolved credential is a broken one.

    Args:
        stored_value: Value of ``AIProvider.api_key`` in the settings.
        project_path: Project root whose store is searched after the global one.

    Returns:
        The usable key, empty when nothing resolvable is configured.
    """
    raw = str(stored_value or "").strip()
    if not raw:
        return ""

    pattern = _handle_pattern()
    if pattern.search(raw):
        vault = _vault(project_path)
        unresolved = []

        def _replace(match) -> str:
            value, error = vault.get_value(match.group("source"), match.group("name"))
            if error is not None or not value:
                unresolved.append(match.group(0))
                return ""
            return value

        resolved = pattern.sub(_replace, raw).strip()
        if unresolved:
            logger.warning(
                "AI provider key references unusable secrets %s; the provider is "
                "treated as not configured (add the value in Settings > Secrets)",
                ", ".join(sorted(set(unresolved))),
            )
            return ""
        return resolved

    return os.path.expandvars(raw).strip()
