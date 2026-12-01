"""AI provider API keys live in the Secrets vault, not in the settings files.

The contract under test:

* writing the ``ai_providers`` section with a raw key stores the value in the
  machine-wide vault and persists ``{{secret:<ProviderName>Key}}`` instead;
* writing it again is idempotent: a handle is never re-stored and a placeholder
  never reaches the vault;
* ``get_provider_settings`` resolves the handle when the connection is built, so
  rotating the secret needs no settings edit;
* a handle whose secret is missing resolves to ``""`` -- a literal handle must
  never be sent to a provider as a bearer token;
* a legacy raw key still resolves (an install that was never re-saved);
* ``PUT /api/secrets/provider-key`` stores the key and returns the handle only.

Run with::

    cd api && pytest tests/security/test_provider_keys.py -q
"""

import types

import pytest

from codx.junior import global_settings as gs
from codx.junior import provider_secrets
from codx.junior.api import secrets as api_secrets
from codx.junior.model.model import AIProvider, GlobalSettings
from codx.junior.security.ciso import vault as secret_vault

RAW_KEY = "sk-unit-test-0001"  # deliberately not secret-shaped
ROTATED_KEY = "sk-unit-test-0002"
PROVIDER = "DeepSeek"
HANDLE = "{{secret:DeepSeekKey}}"
URL = "https://api.deepseek.com/v1"


@pytest.fixture
def isolated(monkeypatch, tmp_path):
    """Keep the settings folder, the vault key and the global store in tmp_path."""
    monkeypatch.setenv("CODX_JUNIOR_CONFIG_FOLDER", str(tmp_path / "config"))
    monkeypatch.delenv(secret_vault.VAULT_KEY_ENV, raising=False)
    monkeypatch.setenv(secret_vault.VAULT_KEY_FILE_ENV, str(tmp_path / "keys" / "vault.key"))
    monkeypatch.setenv(secret_vault.GLOBAL_SECRETS_ENV, str(tmp_path / "global-secrets"))
    # A manager reading the isolated folder, whatever the process cached earlier.
    monkeypatch.setattr(gs, "get_manager", lambda: gs.GlobalSettingsManager())
    # No environment fallback may answer for the provider under test.
    for env_name in ("CODX_JUNIOR_AI_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(env_name, raising=False)
    gs.invalidate_global_settings_cache()
    yield tmp_path
    gs.invalidate_global_settings_cache()


def _global_vault():
    """Return the machine-wide vault the provider keys are written to."""
    return secret_vault.SecretVault(None, None, scope=secret_vault.SCOPE_GLOBAL)


def _provider(api_key, name=PROVIDER):
    """Build the provider row as the settings UI saves it."""
    return AIProvider(name=name, provider="openai", api_url=URL, api_key=api_key)


def _section(api_key, name=PROVIDER):
    """Build the raw ``ai_providers`` payload the settings API receives."""
    return [dict(name=name, provider="openai", api_url=URL, api_key=api_key)]


def _vault_value(name="DeepSeekKey"):
    """Return the stored value of *name* (``None`` when absent)."""
    value, error = _global_vault().get_value(secret_vault.SOURCE_VAULT, name)
    return None if error is not None else value


def test_secret_name_is_the_provider_name_plus_key():
    assert provider_secrets.provider_secret_name(PROVIDER) == "DeepSeekKey"
    assert provider_secrets.provider_secret_handle(PROVIDER) == HANDLE
    # A name the vault would reject is normalised instead of stored broken.
    assert provider_secrets.provider_secret_name("my provider!") == "my_providerKey"
    assert provider_secrets.provider_secret_name("9router") == "provider_9routerKey"


def test_saving_a_provider_moves_the_key_into_the_vault(isolated):
    gs.write_settings_section("ai_providers", _section(RAW_KEY))

    stored = gs.get_manager().read_section_raw("ai_providers")
    assert stored[0]["api_key"] == HANDLE
    assert _vault_value() == RAW_KEY

    # The plaintext key never lands in the settings file.
    section_file = gs.get_manager().settings_dir / "ai_providers.json"
    assert RAW_KEY not in section_file.read_text(encoding="utf-8")


def test_writing_the_section_again_keeps_the_handle_and_rotates_the_secret(isolated):
    gs.write_settings_section("ai_providers", _section(RAW_KEY))

    # Saving the form again, this time already holding the handle: nothing to do.
    second = _section(HANDLE)
    gs.write_settings_section("ai_providers", second)
    assert second[0]["api_key"] == HANDLE
    assert _vault_value() == RAW_KEY

    # A new key typed in the form replaces the vault entry, not the JSON.
    gs.write_settings_section("ai_providers", _section(ROTATED_KEY))
    assert _vault_value() == ROTATED_KEY
    assert gs.get_manager().read_section_raw("ai_providers")[0]["api_key"] == HANDLE


def test_placeholder_and_env_reference_never_reach_the_vault(isolated):
    gs.write_settings_section("ai_providers", _section("sk-REPLACE-ME"))
    assert gs.get_manager().read_section_raw("ai_providers")[0]["api_key"] == "sk-REPLACE-ME"
    assert _global_vault().load_meta(secret_vault.SCOPE_GLOBAL) == {}

    gs.write_settings_section("ai_providers", _section("${DEEPSEEK_API_KEY}"))
    assert not _global_vault().load_meta(secret_vault.SCOPE_GLOBAL)


def test_provider_connection_resolves_the_secret(isolated):
    assert provider_secrets.store_provider_api_key(PROVIDER, RAW_KEY) == HANDLE

    resolved = gs.get_provider_settings(
        PROVIDER, global_settings=GlobalSettings(ai_providers=[_provider(HANDLE)])
    )
    assert resolved.api_key == RAW_KEY


def test_missing_secret_never_becomes_a_bearer_token(isolated):
    """An unresolvable handle must not be sent to the provider as-is."""
    resolved = gs.get_provider_settings(
        PROVIDER, global_settings=GlobalSettings(ai_providers=[_provider(HANDLE)])
    )
    assert resolved.api_key == ""


def test_legacy_raw_key_still_resolves(isolated):
    """An install that never re-saved the section keeps working."""
    resolved = gs.get_provider_settings(
        PROVIDER, global_settings=GlobalSettings(ai_providers=[_provider(RAW_KEY)])
    )
    assert resolved.api_key == RAW_KEY


def test_provider_key_endpoint_stores_the_key_and_returns_the_handle(isolated):
    admin = types.SimpleNamespace(role="admin", username="tester")

    body = api_secrets.save_provider_key(
        api_secrets.ProviderKeyPayload(provider=PROVIDER, api_key=RAW_KEY), admin
    )

    assert body["handle"] == HANDLE
    assert body["name"] == "DeepSeekKey"
    assert body["scope"] == secret_vault.SCOPE_GLOBAL
    assert body["status"] == "ready"
    assert RAW_KEY not in str(body)
    assert _vault_value() == RAW_KEY


def test_provider_key_endpoint_is_admin_only(isolated):
    user = types.SimpleNamespace(role="user", username="someone")

    with pytest.raises(Exception) as failure:
        api_secrets.save_provider_key(
            api_secrets.ProviderKeyPayload(provider=PROVIDER, api_key=RAW_KEY), user
        )

    assert getattr(failure.value, "status_code", None) == 403
    assert _vault_value() is None
