"""``run_command`` refuses destructive work — including a delete moved into a script.

The incident: the inline form was refused, so the same ``shutil.rmtree`` call was
written into "a proper, reusable provisioning script" and executed. The tool is
the enforcement point of that layer, and the refusal must be *actionable*: it
names an approval request instead of leaving the agent to improvise.

Run with::

    cd api && pytest tests/security/test_command_tools.py -q
"""

import json
import os
import sys

from codx.junior.security.ciso import approvals
from codx.junior.tools import command_tools

#: The banned primitive, assembled so this file does not read like the payload.
DELETE_CALL = "shutil." + "rmtree"

DESTRUCTIVE_SCRIPT = f"import shutil, sys\n{DELETE_CALL}(sys.argv[1])\n"


def _settings(tmp_path):
    codx = tmp_path / ".codx"
    codx.mkdir(exist_ok=True)
    (codx / "project.json").write_text(
        json.dumps({"project_id": "alpha", "project_name": "alpha"}), encoding="utf-8"
    )
    return type("Settings", (), {
        "codx_path": str(codx),
        "abs_project_path": str(tmp_path),
        "project_id": "alpha",
        "project_name": "alpha",
    })()


def _write(tmp_path, name, content):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_a_destructive_script_is_refused_and_never_runs(tmp_path):
    settings = _settings(tmp_path)
    marker = tmp_path / "ran.txt"
    _write(
        tmp_path,
        "scripts/provision.py",
        f"{DESTRUCTIVE_SCRIPT}open({str(marker)!r}, 'w').write('ran')\n",
    )

    output = command_tools.run_command("python scripts/provision.py", settings=settings)

    assert "⛔ run_command blocked" in output
    assert "command.python-delete" in output
    assert "Exit code" not in output
    assert marker.exists() is False


def test_the_refusal_names_an_approval_request(tmp_path):
    settings = _settings(tmp_path)
    _write(tmp_path, "scripts/provision.py", DESTRUCTIVE_SCRIPT)

    output = command_tools.run_command("python scripts/provision.py", settings=settings)

    pending = approvals.pending(settings)
    assert len(pending) == 1
    assert pending[0]["id"] in output
    assert "CISO › Approvals" in output
    assert "scripts/provision.py" in output  # it says WHAT was executed


def test_an_approved_command_runs_exactly_once(tmp_path):
    settings = _settings(tmp_path)
    target = tmp_path / "data"
    target.mkdir()
    (target / "payload.txt").write_text("x", encoding="utf-8")
    _write(tmp_path, "scripts/provision.py", DESTRUCTIVE_SCRIPT)
    command = f'"{sys.executable}" scripts/provision.py "{target}"'

    assert "⛔ run_command blocked" in command_tools.run_command(command, settings=settings)
    request_id = approvals.pending(settings)[0]["id"]
    approvals.decide(settings, request_id, approved=True, approver="alice")

    first = command_tools.run_command(command, settings=settings)
    assert "Exit code: 0" in first
    assert not target.exists()

    second = command_tools.run_command(command, settings=settings)
    assert "⛔ run_command blocked" in second


def test_a_harmless_command_still_runs(tmp_path):
    settings = _settings(tmp_path)
    output = command_tools.run_command("echo hello", settings=settings)
    assert "Exit code: 0" in output
    assert "hello" in output


def test_sudo_keeps_its_own_ban(tmp_path):
    settings = _settings(tmp_path)
    output = command_tools.run_command("sudo ls /tmp", settings=settings)
    assert "`sudo` is not allowed" in output
    assert approvals.pending(settings) == []


def test_a_command_outside_the_project_is_refused(tmp_path):
    settings = _settings(tmp_path)
    output = command_tools.run_command("ls", cwd="/tmp", settings=settings)
    assert "outside the project root" in output


def test_the_tool_description_documents_the_ban():
    description = command_tools.RUN_COMMAND_TOOL_JSON["function"]["description"]
    assert "CISO command gate" in description
    assert "scripts it executes" in description
