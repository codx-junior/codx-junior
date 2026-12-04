"""The QA runner must resolve the selection against the suite directory.

Regression guard for the false green: the `pytest:api` suite runs with
``cwd="api"`` while callers name tests project-root-relative
(``api/tests/x.py``), and a bare ``python -m pytest`` collects whatever pytest
decides from that directory. Both defects let a change be reported green while
nothing was executed, so they are pinned here: the command names the test
folder, and every selection path is translated (or refused) explicitly.
"""

from codx.junior.quality.qa.discovery import _pytest_suite
from codx.junior.quality.qa.models import QaSuite
from codx.junior.quality.qa.runner import build_command, selection_paths


def _project(tmp_path):
    """Create ``<tmp>/api`` with one test file and return ``(root, api)``."""
    api = tmp_path / "api"
    tests = api / "tests" / "security"
    tests.mkdir(parents=True)
    (tests / "test_secrets.py").write_text(
        "def test_ok():\n    assert True\n", encoding="utf-8"
    )
    (api / "pyproject.toml").write_text('[project]\nname = "api"\n', encoding="utf-8")
    return tmp_path, api


def _suite() -> QaSuite:
    """Return the nested suite as `detect_suites` builds it for ``api/``."""
    return QaSuite(
        name="pytest:api",
        kind="pytest",
        command=["python", "-m", "pytest"],
        cwd="api",
    )


def test_project_relative_selection_becomes_suite_relative(tmp_path):
    project, _ = _project(tmp_path)

    argv, error = build_command(
        str(project), _suite(), paths=["api/tests/security/test_secrets.py"]
    )

    assert error is None
    assert argv == ["python", "-m", "pytest", "tests/security/test_secrets.py"]


def test_suite_relative_selection_is_accepted_too(tmp_path):
    project, _ = _project(tmp_path)

    argv, error = build_command(
        str(project), _suite(), paths=["tests/security/test_secrets.py"]
    )

    assert error is None
    assert argv[-1] == "tests/security/test_secrets.py"


def test_selection_outside_the_suite_is_dropped_with_a_reason(tmp_path):
    project, _ = _project(tmp_path)
    wiki = project / "wiki"
    wiki.mkdir()
    (wiki / "test_ui.spec.js").write_text("// ui\n", encoding="utf-8")

    selected, dropped = selection_paths(
        str(project), _suite(), ["wiki/test_ui.spec.js"]
    )

    assert selected == []
    assert len(dropped) == 1
    assert "outside the suite directory" in dropped[0]


def test_missing_selection_is_dropped_with_a_reason(tmp_path):
    project, _ = _project(tmp_path)

    selected, dropped = selection_paths(str(project), _suite(), ["api/tests/gone.py"])

    assert selected == []
    assert len(dropped) == 1
    assert "not found" in dropped[0]


def test_pytest_suite_names_the_test_folder_explicitly(tmp_path):
    project, api = _project(tmp_path)

    suite = _pytest_suite(str(project), str(api))

    assert suite is not None
    assert suite.name == "pytest:api"
    assert suite.cwd == "api"
    assert suite.command[-1] == "tests"


def test_pytest_suite_without_a_test_folder_keeps_the_bare_command(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "root"\n', encoding="utf-8"
    )

    suite = _pytest_suite(str(tmp_path), str(tmp_path))

    assert suite is not None
    assert suite.command[1:] == ["-m", "pytest"]
