"""Project-scoped secrets: usable like a global one, and stronger than it.

The contract under test:

* a ``global`` secret (``~/.codx-junior/secrets``) resolves inside EVERY
  project, exactly like one declared by the project itself;
* a ``project`` secret lives in ``<project>/.codx/secrets`` and is invisible to
  any other project;
* when both stores declare the same name the PROJECT declaration wins -- its
  value AND its grants are the ones that resolve, and the settings UI shows a
  single (project) row instead of two;
* the two stores stay independent: writing one never touches the other, and a
  project declaration left ``pending`` does not hide a working global value.

Run with::

    cd api && pytest tests/security/test_secrets_scope.py -q
"""

import json
import types

import pytest
from fastapi import HTTPException

from codx.junior.api import secrets as api_secrets
from codx.junior.security.ciso import vault as secret_vault
from codx.junior.security.ciso.models import CisoPolicy, SecretPolicy

NAME = "REGISTRY_PASSWORD"
OTHER = "GLOBAL_ONLY_TOKEN"
GLOBAL_VALUE = "global-value-1234"  # deliberately not secret-shaped
PROJECT_VALUE = "project-value-5678"


def _policy(**overrides) -> CisoPolicy:
    """Return a policy whose ``secrets`` block is *overrides*."""
    return CisoPolicy(secrets=SecretPolicy(**overrides))


def _make_project(root, name):
    """Create a directory that project discovery (and the vault) recognises."""
    project = root / name
    (project / ".codx").mkdir(parents=True, exist_ok=True)
    (project / ".codx" / "project.json").write_text("{}", encoding="utf-8")
    return project


def _isolate(monkeypatch, tmp_path) -> None:
    """Keep the key file and the global store inside *tmp_path*."""
    monkeypatch.delenv(secret_vault.VAULT_KEY_ENV, raising=False)
    monkeypatch.setenv(secret_vault.VAULT_KEY_FILE_ENV, str(tmp_path / "keys" / "vault.key"))
    monkeypatch.setenv(secret_vault.GLOBAL_SECRETS_ENV, str(tmp_path / "global"))


def _global_vault(project, policy=None) -> secret_vault.SecretVault:
    """Return the machine-wide vault, independent of any project."""
    return secret_vault.SecretVault(str(project), policy or _policy(),
                                    scope=secret_vault.SCOPE_GLOBAL)


def _project_vault(project, policy=None) -> secret_vault.SecretVault:
    """Return the vault of *project* (reads project scope, then global)."""
    return secret_vault.SecretVault(str(project), policy or _policy())


# ---------------------------------------------------------------------------
# Vault level
# ---------------------------------------------------------------------------


def test_global_secret_is_usable_from_a_project_that_never_declared_it(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    project = _make_project(tmp_path, "alpha")
    assert _global_vault(project).set_value(
        NAME, GLOBAL_VALUE, allow_tools=["execute_command"]
    ) is None

    vault = _project_vault(project)
    # Different stores: the global one lives outside the project.
    assert vault.directory != _global_vault(project).directory
    value, error = vault.get_value(secret_vault.SOURCE_VAULT, NAME)
    assert error is None
    assert value == GLOBAL_VALUE
    # Listed as a global row, and resolvable for a tool with the grant.
    assert [(meta.name, meta.scope) for meta in vault.list("all")] == [(NAME, "global")]
    resolved = vault.resolve(NAME, tool="execute_command", step_id="s1",
                             sink=secret_vault.SINK_ENV, source=secret_vault.SOURCE_VAULT)
    assert resolved.value == GLOBAL_VALUE


def test_project_secret_is_invisible_to_another_project(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    alpha = _make_project(tmp_path, "alpha")
    beta = _make_project(tmp_path, "beta")
    assert _project_vault(alpha).set_value(
        NAME, PROJECT_VALUE, allow_tools=["execute_command"]
    ) is None

    value, error = _project_vault(beta).get_value(secret_vault.SOURCE_VAULT, NAME)
    assert value is None
    assert error.code == "missing"
    assert _project_vault(beta).list("all") == []


def test_project_secret_shadows_the_global_one_with_the_same_name(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    project = _make_project(tmp_path, "alpha")
    global_vault = _global_vault(project)
    assert global_vault.set_value(NAME, GLOBAL_VALUE, allow_tools=["execute_command"]) is None
    assert _project_vault(project).set_value(
        NAME, PROJECT_VALUE, allow_tools=["execute_command"]
    ) is None

    vault = _project_vault(project)
    # The project value wins for the handle...
    assert vault.get_value(secret_vault.SOURCE_VAULT, NAME) == (PROJECT_VALUE, None)
    # ...while the global store keeps its own value untouched.
    assert global_vault.get_value(secret_vault.SOURCE_VAULT, NAME) == (GLOBAL_VALUE, None)
    # One row only, and it is the project one: no duplicated/shadowed entry.
    assert [(meta.name, meta.scope) for meta in vault.list("all")] == [(NAME, "project")]
    assert vault.resolve(NAME, tool="execute_command", step_id="s1",
                         sink=secret_vault.SINK_ENV,
                         source=secret_vault.SOURCE_VAULT).value == PROJECT_VALUE


def test_project_declaration_also_wins_on_the_grants(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    project = _make_project(tmp_path, "alpha")
    assert _global_vault(project).set_value(
        NAME, GLOBAL_VALUE, allow_tools=["execute_command", "fetch_webpage"]
    ) is None
    assert _project_vault(project).set_value(
        NAME, PROJECT_VALUE, allow_tools=["execute_command"]
    ) is None

    vault = _project_vault(project)
    denied = vault.resolve(NAME, tool="fetch_webpage", step_id="s2",
                           sink=secret_vault.SINK_ENV, source=secret_vault.SOURCE_VAULT)
    assert isinstance(denied, secret_vault.SecretError)
    assert denied.code == "denied_tool"
    granted = vault.resolve(NAME, tool="execute_command", step_id="s3",
                            sink=secret_vault.SINK_ENV, source=secret_vault.SOURCE_VAULT)
    assert granted.value == PROJECT_VALUE


def test_pending_project_declaration_does_not_hide_the_global_value(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    project = _make_project(tmp_path, "alpha")
    assert _global_vault(project).set_value(
        NAME, GLOBAL_VALUE, allow_tools=["execute_command"]
    ) is None

    vault = _project_vault(project)
    vault.request(NAME, chat_id="c1", reason="needed by the deploy job")
    # No project value yet, so the project keeps working with the global one.
    assert vault.get_value(secret_vault.SOURCE_VAULT, NAME) == (GLOBAL_VALUE, None)


# ---------------------------------------------------------------------------
# API level (``/api/secrets``)
# ---------------------------------------------------------------------------


def _settings_for(project, policy, monkeypatch):
    """Fake project settings plus the discovery snapshot the router reads."""
    settings = types.SimpleNamespace(
        project_id="alpha",
        project_name="alpha",
        abs_project_path=str(project),
    )
    monkeypatch.setattr(api_secrets, "resolve_policy", lambda _settings: policy)
    monkeypatch.setattr(api_secrets, "get_all_projects_snapshot", lambda: {"alpha": settings})
    return settings


def test_api_lists_a_single_project_row_and_drops_the_shadowed_global(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    project = _make_project(tmp_path, "alpha")
    policy = _policy()
    settings = _settings_for(project, policy, monkeypatch)
    session = types.SimpleNamespace(settings=settings)
    admin = types.SimpleNamespace(role="admin", username="ops")

    global_vault = _global_vault(project, policy)
    assert global_vault.set_value(OTHER, GLOBAL_VALUE, allow_tools=["execute_command"]) is None
    assert global_vault.set_value(NAME, GLOBAL_VALUE, allow_tools=["execute_command"]) is None

    saved = api_secrets.save_secret(
        api_secrets.SecretPayload(
            name=NAME, value=PROJECT_VALUE, scope="project",
            allow_tools=["execute_command"],
        ),
        session=session,
        user=admin,
    )
    assert saved["saved"] == [NAME]
    # Written to the project store, never to the machine-wide one.
    assert (project / ".codx" / "secrets" / "meta.json").is_file()
    assert global_vault.get_value(secret_vault.SOURCE_VAULT, NAME)[0] == GLOBAL_VALUE

    listing = api_secrets.list_secrets(session=session, scope="all", projects="")
    rows = {(row["name"], row["scope"]): row for row in listing["secrets"]}
    assert (NAME, "project") in rows
    assert (NAME, "global") not in rows  # shadowed by the project declaration
    assert (OTHER, "global") in rows  # a global-only name stays visible
    assert rows[(NAME, "project")]["project_id"] == "alpha"
    assert rows[(NAME, "project")]["status"] == "ready"
    # Values never travel through the API.
    assert PROJECT_VALUE not in json.dumps(listing)
    assert GLOBAL_VALUE not in json.dumps(listing)


def test_api_keeps_the_global_scope_admin_only(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    project = _make_project(tmp_path, "alpha")
    settings = _settings_for(project, _policy(), monkeypatch)
    session = types.SimpleNamespace(settings=settings)

    with pytest.raises(HTTPException) as error:
        api_secrets.save_secret(
            api_secrets.SecretPayload(name=NAME, value=GLOBAL_VALUE, scope="global"),
            session=session,
            user=types.SimpleNamespace(role="user", username="dev"),
        )
    assert error.value.status_code == 403

    # A project secret needs no admin: editing the project settings is enough.
    saved = api_secrets.save_secret(
        api_secrets.SecretPayload(name=NAME, value=PROJECT_VALUE, scope="project",
                                  allow_tools=["execute_command"]),
        session=session,
        user=types.SimpleNamespace(role="user", username="dev"),
    )
    assert saved["saved"] == [NAME]
    assert _project_vault(project).get_value(secret_vault.SOURCE_VAULT, NAME)[0] == PROJECT_VALUE


def test_api_delete_removes_only_the_project_copy(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    project = _make_project(tmp_path, "alpha")
    policy = _policy()
    settings = _settings_for(project, policy, monkeypatch)
    session = types.SimpleNamespace(settings=settings)
    admin = types.SimpleNamespace(role="admin", username="ops")

    global_vault = _global_vault(project, policy)
    assert global_vault.set_value(NAME, GLOBAL_VALUE, allow_tools=["execute_command"]) is None
    assert api_secrets.save_secret(
        api_secrets.SecretPayload(name=NAME, value=PROJECT_VALUE, scope="project",
                                  allow_tools=["execute_command"]),
        session=session, user=admin,
    )["saved"] == [NAME]

    deleted = api_secrets.delete_secret(NAME, session=session, user=admin,
                                        scope="project", project_id="")
    # No project id given means "the project of this session".
    assert (deleted["deleted"], deleted["scope"]) == (NAME, "project")
    # The project override is gone, so the global value is what resolves again.
    assert _project_vault(project).get_value(secret_vault.SOURCE_VAULT, NAME) == (
        GLOBAL_VALUE, None
    )
