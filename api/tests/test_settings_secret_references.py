"""Project settings can reference project secrets instead of storing values.

A credential setting (`git_username`, `git_access_token`, `github_token`) may
keep a *handle* instead of the value, so the secret lives in the project vault
and never in ``.codx/project.json``::

    git_username     = "{{secret:REPOSITORY_USER}}"
    git_access_token = "{{secret:REPOSITORY_TOKEN}}"

These tests pin the contract of that resolution:

* a literal value and the legacy ``${ENV_VAR}`` form keep working,
* ``{{secret:NAME}}`` resolves from the project vault and ``{{env:NAME}}`` from
  the runtime environment,
* a handle that cannot be resolved yields no credential at all, so the literal
  handle is never sent to a remote,
* the git engine signs its one-time authorization header with the configured
  repository user, falling back to the default token user.
"""

import base64
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet

from codx.junior.engine.git_engine import DEFAULT_TOKEN_USERNAME, GitEngine
from codx.junior.security.ciso import vault as secret_vault
from codx.junior.settings import CODXJuniorSettings, resolve_secret_references

TOKEN_VALUE = "ghp_project_secret_value"
USER_VALUE = "codx-repo-user"


@pytest.fixture
def project_vault(tmp_path, monkeypatch):
    """A project vault with REPOSITORY_USER / REPOSITORY_TOKEN stored."""
    monkeypatch.delenv(secret_vault.VAULT_DISABLE_ENV, raising=False)
    monkeypatch.setenv(secret_vault.VAULT_KEY_ENV, Fernet.generate_key().decode("ascii"))
    vault = secret_vault.SecretVault(str(tmp_path))
    assert vault.set_value("REPOSITORY_USER", USER_VALUE) is None
    assert vault.set_value("REPOSITORY_TOKEN", TOKEN_VALUE) is None
    return vault


def test_literal_and_env_var_values_still_resolve(tmp_path, monkeypatch):
    """Existing settings (literal or `${ENV_VAR}`) keep behaving as before."""
    monkeypatch.setenv("CODX_TEST_GIT_TOKEN", "ghp_from_environment")

    assert resolve_secret_references("ghp_literal_value", str(tmp_path)) == "ghp_literal_value"
    assert resolve_secret_references("${CODX_TEST_GIT_TOKEN}", str(tmp_path)) == "ghp_from_environment"
    assert resolve_secret_references("", str(tmp_path)) == ""
    assert resolve_secret_references(None, str(tmp_path)) == ""
    # An unset variable means "no credential", never the literal reference
    assert resolve_secret_references("${CODX_TEST_UNSET_TOKEN}", str(tmp_path)) == ""


def test_secret_and_env_handles_resolve(tmp_path, project_vault, monkeypatch):
    """`{{secret:NAME}}` reads the vault, `{{env:NAME}}` reads the environment."""
    monkeypatch.setenv("CODX_TEST_ENV_SECRET", "from-environment")

    assert resolve_secret_references("{{secret:REPOSITORY_TOKEN}}", str(tmp_path)) == TOKEN_VALUE
    assert resolve_secret_references("{{ secret : REPOSITORY_USER }}", str(tmp_path)) == USER_VALUE
    assert resolve_secret_references("{{env:CODX_TEST_ENV_SECRET}}", str(tmp_path)) == "from-environment"


def test_unresolved_handles_yield_no_credential(tmp_path, project_vault):
    """A declared-but-missing or unknown secret never becomes a literal value."""
    assert resolve_secret_references("{{secret:NOT_DECLARED}}", str(tmp_path)) == ""
    assert resolve_secret_references("{{env:CODX_TEST_UNSET_TOKEN}}", str(tmp_path)) == ""
    # A partially resolved credential is a broken one: drop the whole value
    assert resolve_secret_references(
        "{{secret:REPOSITORY_USER}}:{{secret:NOT_DECLARED}}", str(tmp_path)
    ) == ""


def test_project_settings_resolve_the_repository_handles(tmp_path, project_vault):
    """The project settings expose the resolved user and token."""
    settings = CODXJuniorSettings(
        project_name="secret-references",
        project_path=str(tmp_path),
        abs_project_path=str(tmp_path),
        git_username="{{secret:REPOSITORY_USER}}",
        git_access_token="{{secret:REPOSITORY_TOKEN}}",
    )

    assert settings.get_git_username() == USER_VALUE
    assert settings.get_git_access_token() == TOKEN_VALUE
    # The UI hint is built from the resolved value, never from the handle
    assert settings.masked_git_access_token().endswith("alue")


def test_token_header_uses_the_configured_repository_user(tmp_path, project_vault):
    """The one-time authorization header carries the vaulted user and token."""
    settings = CODXJuniorSettings(
        project_name="secret-references",
        project_path=str(tmp_path),
        abs_project_path=str(tmp_path),
        git_username="{{secret:REPOSITORY_USER}}",
        git_access_token="{{secret:REPOSITORY_TOKEN}}",
    )
    engine = GitEngine(session=SimpleNamespace(settings=settings))

    expected = base64.b64encode(f"{USER_VALUE}:{TOKEN_VALUE}".encode("utf-8")).decode("ascii")
    assert engine._token_args() == [
        "-c",
        f"http.extraheader=Authorization: Basic {expected}",
    ]


def test_token_header_falls_back_to_the_default_user(tmp_path, project_vault):
    """Without `git_username` the platform default user keeps working."""
    settings = CODXJuniorSettings(
        project_name="secret-references",
        project_path=str(tmp_path),
        abs_project_path=str(tmp_path),
        git_access_token="{{secret:REPOSITORY_TOKEN}}",
    )
    engine = GitEngine(session=SimpleNamespace(settings=settings))

    expected = base64.b64encode(
        f"{DEFAULT_TOKEN_USERNAME}:{TOKEN_VALUE}".encode("utf-8")
    ).decode("ascii")
    assert engine._token_args() == [
        "-c",
        f"http.extraheader=Authorization: Basic {expected}",
    ]
