"""Agent-facing secret inventory: ``secrets_list`` must show the SCOPE.

A project secret and a global one with the same name are two different rows in
two different stores, and the resolver prefers the project one. The model reads
this table to decide which handle it can use, so the scope has to be in it --
without ever exposing a value.

Run with::

    cd api && pytest tests/security/test_ciso_tools.py -q
"""

import os

import pytest

from codx.junior.security.ciso import vault as secret_vault
from codx.junior.tools import ciso_tools

NAME = "REGISTRY_PASSWORD"
OTHER = "GLOBAL_ONLY_TOKEN"
GLOBAL_VALUE = "global-value-1234"  # deliberately not secret-shaped
PROJECT_VALUE = "project-value-5678"


def _make_project(root, name):
    """Create a directory that project discovery (and the vault) recognises."""
    project = root / name
    (project / ".codx").mkdir(parents=True, exist_ok=True)
    (project / ".codx" / "project.json").write_text("{}", encoding="utf-8")
    return project


def _settings(project):
    """Minimal project settings: only what the vault and the tool read."""
    return type("Settings", (), {
        "project_id": "alpha",
        "project_name": "alpha",
        "abs_project_path": str(project),
    })()


@pytest.fixture()
def stores(monkeypatch, tmp_path):
    """A project store with one shadowing secret and a global-only one."""
    monkeypatch.delenv(secret_vault.VAULT_KEY_ENV, raising=False)
    monkeypatch.setenv(secret_vault.VAULT_KEY_FILE_ENV, str(tmp_path / "keys" / "vault.key"))
    monkeypatch.setenv(secret_vault.GLOBAL_SECRETS_ENV, str(tmp_path / "global"))
    project = _make_project(tmp_path, "alpha")
    project_vault = secret_vault.SecretVault(str(project))
    global_vault = secret_vault.SecretVault(str(project), scope=secret_vault.SCOPE_GLOBAL)
    assert project_vault.set_value(NAME, PROJECT_VALUE, allow_tools=["execute_command"]) is None
    assert global_vault.set_value(NAME, GLOBAL_VALUE, allow_tools=["execute_command"]) is None
    assert global_vault.set_value(OTHER, GLOBAL_VALUE, allow_tools=["execute_command"]) is None
    return _settings(project)


def test_secrets_list_shows_the_scope_of_every_secret(stores):
    rendered = ciso_tools.secrets_list(settings=stores).user_response
    assert "| Name | Scope | Source | Status |" in rendered
    # The project declaration shadows the global one: exactly one row for NAME.
    assert f"| `{NAME}` | project |" in rendered
    assert f"| `{NAME}` | global |" not in rendered
    # A name only the machine store declares stays usable and is shown as global.
    assert f"| `{OTHER}` | global |" in rendered


def test_secrets_list_never_prints_a_value(stores):
    response = ciso_tools.secrets_list(settings=stores)
    assert PROJECT_VALUE not in response.user_response
    assert PROJECT_VALUE not in response.llm_response
    assert GLOBAL_VALUE not in response.user_response
    assert GLOBAL_VALUE not in response.llm_response


def test_secrets_list_documents_the_project_precedence(stores):
    rendered = ciso_tools.secrets_list(settings=stores).user_response
    assert "PROJECT declaration wins" in rendered
