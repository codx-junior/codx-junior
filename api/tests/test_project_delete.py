"""
Deleting a project: the control plane goes, the code stays, the catalogue drops it.

The settings screen offers a "Delete project" section. For it to be honest the
backend must:

* remove the project control plane (``<project>/.codx``: chats, boards,
  profiles, knowledge, ``project.json``),
* leave the code of the project untouched on disk,
* drop the project from the discovery cache, because that cache is what
  ``GET /api/projects`` answers — without it the deleted project kept being
  listed (and rendered) until the next full scan or a restart,
* refuse a ``codx_path`` that is not a control plane folder, so a misconfigured
  project can never delete its own code.

Run with::

    cd api && pytest tests/test_project_delete.py -q
"""

import os

import pytest

import codx.junior.engine.session as session_module
import codx.junior.project.project_discover as discovery
from codx.junior.engine.session import CODXJuniorSession
from codx.junior.settings import CODXJuniorSettings


def _make_project(root):
    """Create ``<root>/app`` with a ``.codx`` control plane; return its settings."""
    project_path = root / "app"
    codx_path = project_path / ".codx"
    (codx_path / "chats").mkdir(parents=True)
    (codx_path / "project.json").write_text("{}", encoding="utf-8")
    (codx_path / "chats" / "c1.json").write_text("{}", encoding="utf-8")
    (project_path / "main.py").write_text("print('hi')\n", encoding="utf-8")
    return CODXJuniorSettings(
        project_id="p1",
        project_name="app",
        abs_project_path=str(project_path),
        codx_path=str(codx_path),
    )


def _session(settings):
    """A session whose constructor side effects are not needed by delete_project."""
    session = CODXJuniorSession.__new__(CODXJuniorSession)
    session.settings = settings
    return session


@pytest.fixture
def events(monkeypatch):
    """Capture the collection event and the snapshot removal of the session."""
    captured = {"events": [], "removed": []}
    monkeypatch.setattr(
        session_module,
        "emit_collection_event",
        lambda *args, **kwargs: captured["events"].append((args, kwargs)),
    )
    monkeypatch.setattr(
        session_module,
        "remove_project_snapshot",
        lambda project_id: captured["removed"].append(project_id),
    )
    return captured


def test_delete_project_removes_the_control_plane_and_keeps_the_code(tmp_path, events):
    settings = _make_project(tmp_path)

    result = _session(settings).delete_project()

    assert not os.path.isdir(settings.codx_path), "the control plane is removed"
    assert os.path.isfile(os.path.join(settings.abs_project_path, "main.py")), (
        "the code of the project must never be deleted"
    )
    assert result == {
        "ok": 1,
        "project_id": "p1",
        "project_name": "app",
        "codx_path": settings.codx_path,
    }
    assert events["removed"] == ["p1"], "the catalogue drops the project"
    (args, _kwargs) = events["events"][0]
    assert args[0] == "projects" and args[1] == "deleted"
    assert args[2] == {"project_id": "p1", "project_name": "app"}


def test_delete_project_refuses_a_path_that_is_not_a_control_plane(tmp_path, events):
    settings = _make_project(tmp_path)
    settings.codx_path = settings.abs_project_path

    with pytest.raises(ValueError):
        _session(settings).delete_project()

    assert os.path.isdir(os.path.join(settings.abs_project_path, "main.py").rsplit("/", 1)[0])
    assert os.path.isfile(os.path.join(settings.abs_project_path, "main.py"))
    assert events["removed"] == []


def test_delete_project_refuses_an_empty_or_missing_folder(tmp_path, events):
    settings = _make_project(tmp_path)
    settings.codx_path = ""

    with pytest.raises(ValueError):
        _session(settings).delete_project()

    settings.codx_path = str(tmp_path / "missing" / ".codx")
    with pytest.raises(ValueError):
        _session(settings).delete_project()

    assert events["events"] == []


def test_remove_project_snapshot_drops_one_project_from_the_catalogue(monkeypatch):
    other = CODXJuniorSettings(project_id="p2", project_name="other")
    monkeypatch.setattr(discovery, "_ALL_PROJECTS", {"p1": object(), "p2": other})

    assert discovery.remove_project_snapshot("p1") is True
    assert list(discovery._ALL_PROJECTS) == ["p2"], "only the deleted project leaves"
    assert discovery.remove_project_snapshot("p1") is False, "already gone"
    assert discovery.remove_project_snapshot("") is False


def test_remove_project_snapshot_is_safe_before_the_first_scan(monkeypatch):
    monkeypatch.setattr(discovery, "_ALL_PROJECTS", None)
    assert discovery.remove_project_snapshot("p1") is False
