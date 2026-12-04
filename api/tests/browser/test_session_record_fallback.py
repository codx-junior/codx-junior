"""
Session records survive a folder the API cannot write.

Reported twice: a sandbox / vscodium space was created, the container was up, and
CoWorking showed nothing — because the record that makes a machine visible could
not be written. The Docker daemon creates the bind sources of a container
(``/config``, ``computer_agent.py``) with its own uid when it does not see them,
which leaves ``<sessions>/<id>`` root-owned; ``_save_session_file`` then raised
PermissionError and every later update (status, ``live_ready``, the promotion of
a web IDE) was lost with it.

The contract:
  1. a record the session folder rejects is kept in the sessions root, and
     ``list_sessions`` reads it from there (once, even if both shapes exist);
  2. the join heartbeat uses the manager it resolved: it referenced an undefined
     ``browser_manager``, so every web-IDE heartbeat answered 500 and the IDE was
     never promoted out of "preparing".
"""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

from codx.junior.browser.browser_manager import BrowserManager
from codx.junior.browser.model import BrowserSession

SESSION_ID = "5a5a5a5a-1111-2222-3333-444455556666"


def _bare_manager(tmp_path: Path) -> BrowserManager:
    """A manager with only the state the record layer needs."""
    manager = BrowserManager.__new__(BrowserManager)
    manager.sessions_path = str(tmp_path)
    manager._sessions_signature = None
    manager._sessions_list = []
    # Lifecycle collaborators a record-only test must not reach.
    manager.docker_manager = SimpleNamespace(stop_container=lambda *a, **k: None)
    manager.log_activity = lambda *a, **k: None
    manager.forget_runtime = lambda *a, **k: None
    return manager


def _session() -> BrowserSession:
    session = BrowserSession(name="vscodium")
    session.id = SESSION_ID
    return session


def test_the_record_lands_in_the_sessions_root_when_the_folder_rejects_it(
    tmp_path, monkeypatch
):
    manager = _bare_manager(tmp_path)
    session = _session()
    folder = Path(tmp_path, session.id)
    folder.mkdir()

    real_write = manager._write_session_file

    def only_root(target_session, file_path):
        if Path(file_path).parent == folder:
            raise PermissionError(13, "Permission denied", str(file_path))
        return real_write(target_session, file_path)

    monkeypatch.setattr(manager, "_write_session_file", only_root)
    manager._save_session_file(session)

    assert not Path(manager._session_file_path(session.id)).exists()
    assert Path(manager._session_record_fallback_path(session.id)).is_file()
    # The machine stays visible in CoWorking.
    assert [item.id for item in manager.list_sessions()] == [session.id]


def test_one_session_is_listed_once_even_with_both_record_shapes(tmp_path):
    manager = _bare_manager(tmp_path)
    session = _session()
    Path(tmp_path, session.id).mkdir()
    manager._save_session_file(session)
    manager._write_session_file(session, manager._session_record_fallback_path(session.id))

    listed = manager.list_sessions()

    assert [item.id for item in listed] == [session.id]


def test_a_deleted_session_takes_its_root_record_away(tmp_path):
    manager = _bare_manager(tmp_path)
    session = _session()
    Path(tmp_path, session.id).mkdir()
    manager._write_session_file(session, manager._session_record_fallback_path(session.id))

    manager.delete_session(session.id)

    assert not Path(manager._session_record_fallback_path(session.id)).exists()


def test_the_join_heartbeat_uses_the_manager_it_resolved():
    """``browser_manager`` was never bound: every web-IDE join answered 500."""
    source = (
        Path(__file__).resolve().parents[2]
        / "codx"
        / "junior"
        / "api"
        / "computer.py"
    )
    tree = ast.parse(source.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "join_computer_session":
            used = {
                name.id
                for name in ast.walk(node)
                if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Load)
            }
            assert "browser_manager" not in used, "undefined name in the join heartbeat"
            assert "manager" in used
            return
    raise AssertionError("join_computer_session not found")
