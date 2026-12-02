"""The project settings save endpoint must never answer 500.

Two rules are protected here, both reported as the same symptom by the user:
"Request failed with status code 500" and then "Project Settings could not be
displayed" because the view reloads the settings right after the save.

1. A payload the model rejects is a CLIENT error: 422 naming the field, not a
   500 produced by the raw pydantic/attribute error.
2. Once ``project.json`` is on disk the request succeeded. Any failure while
   refreshing caches or while reading the settings back must not turn that
   success into a 500.
"""

import asyncio
import json
import os
import shutil
import tempfile
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from codx.junior import app as app_module
from codx.junior.events import collection_events
from codx.junior.settings import CODXJuniorSettings


class FakeRequest:
    """Minimal ``Request``: the endpoint only uses ``json()`` and ``state``."""

    def __init__(self, payload):
        self._payload = payload
        # No ``codx_junior_session``: ``api_settings_check`` raises HTTPException,
        # which is exactly the read-back failure the endpoint must survive.
        self.state = SimpleNamespace()

    async def json(self):
        return self._payload


@pytest.fixture()
def project_payload():
    """A saveable payload that points at a throw-away project on disk."""
    tmp = tempfile.mkdtemp(prefix="codx-settings-save-")
    codx_path = os.path.join(tmp, ".codx")
    project_path = os.path.join(tmp, "project")
    os.makedirs(codx_path)
    os.makedirs(project_path)
    payload = {
        "project_id": str(uuid.uuid4()),
        "project_name": "settings-save-test",
        "project_path": project_path,
        "abs_project_path": project_path,
        "codx_path": codx_path,
        "project_dependencies": "",
        "read_project_dependencies": "",
        "read_write_project_dependencies": "",
    }
    yield payload
    shutil.rmtree(tmp, ignore_errors=True)


def _explode(*_args, **_kwargs):
    raise RuntimeError("side effect exploded")


def test_save_succeeds_even_when_every_side_effect_fails(project_payload, monkeypatch):
    """A persisted save stays a 200: the failure of a side effect is not the save."""
    # Project catalogue refresh and the collection event are the two steps that
    # run after the write; both used to be able to turn the request into a 500.
    monkeypatch.setattr(app_module, "find_all_projects", _explode)
    monkeypatch.setattr(app_module, "emit_collection_event", _explode)

    result = asyncio.run(app_module.api_save_settings(FakeRequest(project_payload)))

    saved_file = os.path.join(project_payload["codx_path"], "project.json")
    assert os.path.isfile(saved_file), "the settings are written before the side effects run"
    with open(saved_file) as handle:
        written = json.load(handle)
    assert written["project_name"] == "settings-save-test"
    assert isinstance(result, CODXJuniorSettings), "the saved settings are returned"
    assert result.project_name == "settings-save-test"


def test_the_collection_event_helpers_are_imported():
    """Regression: the endpoint used these names without importing them.

    `api_save_settings` calls `emit_collection_event(COLLECTION_PROJECTS,
    ACTION_UPSERTED, ...)`; while the names were missing from the module the call
    raised `NameError` AFTER `project.json` was written, so every settings save
    answered 500 with "Error saving project settings".
    """
    assert app_module.COLLECTION_PROJECTS == collection_events.COLLECTION_PROJECTS
    assert app_module.ACTION_UPSERTED == collection_events.ACTION_UPSERTED
    assert callable(app_module.emit_collection_event)


def test_save_announces_the_project_in_the_projects_collection(project_payload, monkeypatch):
    """A save announces the project so every client refreshes its list."""
    calls = []
    monkeypatch.setattr(app_module, "find_all_projects", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        app_module,
        "emit_collection_event",
        lambda collection, action, item, **kwargs: calls.append((collection, action, item)),
    )

    asyncio.run(app_module.api_save_settings(FakeRequest(project_payload)))

    assert calls, "the saved project is announced to the clients"
    collection, action, item = calls[0]
    assert collection == collection_events.COLLECTION_PROJECTS
    assert action == collection_events.ACTION_UPSERTED
    assert item["project_name"] == "settings-save-test"


def test_save_without_a_project_session_does_not_500(project_payload):
    """The read-back needs a session; a project-less request must not fail the save."""
    result = asyncio.run(app_module.api_save_settings(FakeRequest(project_payload)))
    assert isinstance(result, CODXJuniorSettings)
    assert os.path.isfile(os.path.join(project_payload["codx_path"], "project.json"))


@pytest.mark.parametrize(
    "field,value",
    [
        # A dependency list sent as an array is the realistic bad payload: the
        # editors keep the setting as a comma separated string.
        ("project_dependencies", ["docs", "design"]),
        ("read_project_dependencies", ["docs"]),
        ("project_wiki", "not-a-boolean"),
    ],
)
def test_invalid_payload_is_a_422_naming_the_field(project_payload, field, value):
    project_payload[field] = value

    with pytest.raises(HTTPException) as error:
        asyncio.run(app_module.api_save_settings(FakeRequest(project_payload)))

    assert error.value.status_code == 422, "a rejected payload is a client error"
    assert field in str(error.value.detail), "the message names the offending setting"
