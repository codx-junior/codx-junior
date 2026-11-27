"""
Global personal access tokens: no owner, no project binding, profiles decide.

A PAT is a machine credential for the OpenAI-compatible API. It must NOT be
tied to a user account and it must NOT be tied to a project: what it may reach
is its scopes plus the profiles it grants, and the ``model`` field of the chat
request selects one of those profiles.

Run with::

    cd api && pytest tests/test_global_pat_tokens.py -q
"""

import importlib.util
import sys
import types
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from codx.junior.security import pat


_MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "codx"
    / "junior"
    / "api"
    / "chatGPTLikeApi.py"
)
_spec = importlib.util.spec_from_file_location("public_api_global_under_test", _MODULE_PATH)
public_api = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(public_api)


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


def _profile(name, active=True, protected=True, description=""):
    return types.SimpleNamespace(
        name=name,
        description=description,
        api_settings=types.SimpleNamespace(active=active, model_name=None),
        guardrails=types.SimpleNamespace(enabled=protected),
    )


def _project(project_id, project_name):
    return types.SimpleNamespace(project_id=project_id, project_name=project_name)


PROJECTS = {
    "p1": _project("p1", "crm"),
    "p2": _project("p2", "docs"),
}

PROFILES = {
    "p1": [_profile("support"), _profile("coder"), _profile("hidden", active=False)],
    "p2": [_profile("coder"), _profile("writer")],
}


@pytest.fixture()
def store(tmp_path):
    return pat.PATStore(path=str(tmp_path / "pat_tokens.json"))


@pytest.fixture()
def no_user_lookup(monkeypatch):
    """A global token must never need the user catalogue."""

    class _Manager:
        def find_user(self, username=None):
            raise AssertionError("a global token must not look up a user")

    fake = types.ModuleType("codx.junior.security.user_management")
    fake.UserSecurityManager = _Manager
    monkeypatch.setitem(sys.modules, "codx.junior.security.user_management", fake)


@pytest.fixture()
def fake_catalogue(monkeypatch):
    """Fake project + profile catalogues so no real project is touched."""
    discover = types.ModuleType("codx.junior.project.project_discover")
    discover.find_all_projects = lambda force=False: dict(PROJECTS)
    discover.find_project_by_id = lambda project_id=None: PROJECTS.get(str(project_id))
    monkeypatch.setitem(sys.modules, "codx.junior.project.project_discover", discover)

    class _ProfileManager:
        def __init__(self, settings=None):
            self.settings = settings

        def list_all_profiles(self):
            return list(PROFILES.get(self.settings.project_id, []))

    profiles_module = types.ModuleType("codx.junior.profiles.profile_manager")
    profiles_module.ProfileManager = _ProfileManager
    monkeypatch.setitem(sys.modules, "codx.junior.profiles.profile_manager", profiles_module)


@pytest.fixture()
def global_token(store, monkeypatch):
    monkeypatch.setattr(pat, "PATStore", lambda *args, **kwargs: store)
    token, record = store.create(
        name="n8n",
        scopes=[pat.SCOPE_CHAT, pat.SCOPE_MODELS],
        profiles=["support", "coder"],
    )
    return token, record


# ---------------------------------------------------------------------------
# Store: a token belongs to nobody
# ---------------------------------------------------------------------------


def test_token_is_global_and_only_the_digest_is_stored(store):
    token, record = store.create(name="n8n", scopes=[pat.SCOPE_CHAT], profiles=["coder"])

    assert record.is_global() is True
    assert record.username == ""
    assert record.project_id is None
    assert record.profiles == ["coder"]
    assert record.token_hash == pat.token_digest(token)
    assert token not in str(store._load())  # the clear value never lands on disk

    verified, reason = store.verify_with_reason(token)
    assert reason == ""
    assert verified.id == record.id


def test_global_token_with_chat_scope_needs_no_project(store):
    # Before the change this raised "a project_id is required ...".
    token, record = store.create(scopes=[pat.SCOPE_CHAT], profiles=["support"])
    assert store.verify(token) is not None
    assert record.is_global() is True


def test_public_view_never_leaks_the_digest(store):
    _, record = store.create(profiles=["coder"])
    data = record.public_dict()
    assert "token_hash" not in data
    assert data["username"] == ""


# ---------------------------------------------------------------------------
# Authentication: no user involved
# ---------------------------------------------------------------------------


def test_global_token_authenticates_without_a_user(global_token, no_user_lookup):
    token, _record = global_token
    request = types.SimpleNamespace(headers={"authorization": f"Bearer {token}"})

    principal = pat.get_pat_principal(request, required_scopes=[pat.SCOPE_CHAT])

    assert principal.user is None
    assert principal.username == ""
    assert principal.token.is_global() is True


def test_scope_is_still_enforced(global_token, no_user_lookup):
    token, _record = global_token
    request = types.SimpleNamespace(headers={"authorization": f"Bearer {token}"})

    with pytest.raises(Exception) as error:
        pat.get_pat_principal(request, required_scopes=[pat.SCOPE_PROFILES])
    assert getattr(error.value, "status_code", None) == 403


# ---------------------------------------------------------------------------
# Routing: profiles are the limit, not the project
# ---------------------------------------------------------------------------


def test_candidate_projects_is_every_project_for_a_global_token(global_token, fake_catalogue):
    token, _record = global_token
    principal = pat.get_pat_principal(
        types.SimpleNamespace(headers={"authorization": f"Bearer {token}"})
    )

    projects = public_api._candidate_projects(principal)

    assert [project.project_name for project in projects] == ["crm", "docs"]


@pytest.mark.asyncio
async def test_available_models_are_the_granted_profiles(global_token, fake_catalogue):
    token, _record = global_token
    principal = pat.get_pat_principal(
        types.SimpleNamespace(headers={"authorization": f"Bearer {token}"})
    )

    entries = await public_api._available_entries(principal)

    # `support` only exists in crm, `coder` exists in both projects, `writer`
    # is not granted and `hidden` is not exposed.
    assert sorted(entry[2]["codx"]["profile"] for entry in entries) == [
        "coder",
        "coder",
        "support",
    ]


def test_model_field_routes_to_a_profile_of_another_project(
    global_token, fake_catalogue
):
    token, _record = global_token
    principal = pat.get_pat_principal(
        types.SimpleNamespace(headers={"authorization": f"Bearer {token}"})
    )
    entries = [
        (PROJECTS["p2"], PROFILES["p2"][1], public_api._entry(PROJECTS["p2"], PROFILES["p2"][1]))
    ]

    project, profile, _entry = public_api._resolve_entry(entries, "docs/writer")

    assert project.project_id == "p2"
    assert profile.name == "writer"


def test_ungranted_model_is_not_resolvable(global_token, fake_catalogue):
    token, _record = global_token
    principal = pat.get_pat_principal(
        types.SimpleNamespace(headers={"authorization": f"Bearer {token}"})
    )
    entries = [
        (PROJECTS["p1"], PROFILES["p1"][0], public_api._entry(PROJECTS["p1"], PROFILES["p1"][0]))
    ]

    assert public_api._resolve_entry(entries, "writer") is None


# ---------------------------------------------------------------------------
# HTTP surface
# ---------------------------------------------------------------------------


def test_models_endpoint_serves_the_token_grants(global_token, fake_catalogue, no_user_lookup):
    token, _record = global_token
    app = FastAPI()
    app.include_router(public_api.router)
    client = TestClient(app)

    response = client.get(
        "/v1/models", headers={"authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    models = response.json()["data"]
    assert sorted(model["codx"]["profile"] for model in models) == [
        "coder",
        "coder",
        "support",
    ]


def test_models_endpoint_requires_the_token(fake_catalogue):
    app = FastAPI()
    app.include_router(public_api.router)
    client = TestClient(app)

    response = client.get("/v1/models")

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "missing_credentials"
