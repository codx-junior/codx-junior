"""
QA gate: a source path is mapped to its tests instead of being handed to pytest.

A caller names the source it changed as often as it names the test. A source
file passed to pytest collects nothing, the run exits with code 5 ("no tests
ran") and the verdict blamed the change for a reason unrelated to it. The gate
now maps those paths to the tests that mention them, and refuses to execute a
suite when nothing maps — with a message that says so.

Run with: ``pytest tests/quality/test_qa_gate_paths.py``
"""

import os
import types

from codx.junior.quality.qa import gate
from codx.junior.quality.qa.gate import _resolve_run_paths, guard_tests
from codx.junior.quality.qa.models import QaAction, QaSuite
from codx.junior.quality.qa.models import TestRun as RunResult


def touch(project_path, *paths):
    """Create empty files so the mapping sees them on disk."""
    for path in paths:
        absolute = os.path.join(project_path, path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf8") as handle:
            handle.write("")


def settings_for(project_path):
    """Return the minimum settings a gate needs (no stored policy, no audit)."""
    return types.SimpleNamespace(
        settings={}, abs_project_path=str(project_path), codx_path=None
    )


def pytest_suite():
    """Return the detected pytest suite of the api folder."""
    return QaSuite(
        name="pytest:api",
        kind="pytest",
        command=["python", "-m", "pytest"],
        cwd="api",
        available=True,
    )


def test_a_source_path_runs_the_test_that_names_it(tmp_path):
    """`qa_run_tests(paths=["api/codx/wallet.py"])` runs `test_wallet.py`."""
    project_path = str(tmp_path)
    touch(project_path, "api/codx/wallet.py", "api/tests/test_wallet.py")

    run_paths, unmapped = _resolve_run_paths(project_path, ["api/codx/wallet.py"])

    assert run_paths == ["api/tests/test_wallet.py"]
    assert unmapped == []


def test_a_test_path_is_kept_as_selected(tmp_path):
    """A test the caller named is never re-mapped."""
    project_path = str(tmp_path)
    touch(project_path, "api/tests/test_wallet.py", "api/tests/test_wallet_store.py")

    run_paths, unmapped = _resolve_run_paths(project_path, ["api/tests/test_wallet.py"])

    assert run_paths == ["api/tests/test_wallet.py"]
    assert unmapped == []


def test_a_folder_is_kept_as_selected(tmp_path):
    """Folders are discovered by the suite, never expanded here."""
    project_path = str(tmp_path)
    touch(project_path, "api/tests/quality/test_a.py")

    assert _resolve_run_paths(project_path, ["api/tests/quality"]) == (
        ["api/tests/quality"],
        [],
    )


def test_a_source_without_a_test_is_reported_instead_of_run(tmp_path):
    """Nothing maps: the path is reported, not turned into a pytest exit 5."""
    project_path = str(tmp_path)
    touch(project_path, "api/codx/orphan.py")

    run_paths, unmapped = _resolve_run_paths(project_path, ["api/codx/orphan.py"])

    assert run_paths == []
    assert unmapped == ["api/codx/orphan.py"]


def test_a_file_the_suite_does_not_own_is_left_to_the_runner(tmp_path):
    """A shell script is not a source file: the runner keeps its own filter."""
    project_path = str(tmp_path)
    touch(project_path, "codx-junior-installer/tests/test_shell.sh")

    run_paths, unmapped = _resolve_run_paths(
        project_path, ["codx-junior-installer/tests/test_shell.sh"]
    )

    assert run_paths == ["codx-junior-installer/tests/test_shell.sh"]
    assert unmapped == []


def test_no_selection_means_the_whole_suite(tmp_path):
    """No paths: the gate keeps running the suite as a whole."""
    touch(str(tmp_path), "api/tests/test_a.py")

    assert _resolve_run_paths(str(tmp_path), None) == ([], [])


def test_guard_tests_does_not_execute_a_suite_for_an_unmapped_source(tmp_path, monkeypatch):
    """The run is skipped and said so, instead of dying with 'no tests ran'."""
    project_path = str(tmp_path)
    touch(project_path, "api/codx/orphan.py")
    suite = pytest_suite()
    monkeypatch.setattr(gate.discovery, "detect_suites", lambda *a, **k: [suite])
    monkeypatch.setattr(gate.discovery, "select_suite", lambda *a, **k: suite)

    def forbidden(*args, **kwargs):
        raise AssertionError("the suite must not be executed when nothing maps")

    monkeypatch.setattr(gate.runner, "run_suite", forbidden)

    verdict = guard_tests(settings_for(project_path), paths=["api/codx/orphan.py"])

    assert verdict.runs == []
    assert [finding.rule_id for finding in verdict.findings] == ["tests.no-mapped-test"]
    assert verdict.action == QaAction.ALLOW
    assert "nothing to run" in verdict.summary


def test_guard_tests_refuses_a_selection_the_suite_cannot_collect(tmp_path, monkeypatch):
    """A JS test mapped into a pytest run is refused, not answered with the whole suite."""
    project_path = str(tmp_path)
    touch(project_path, "client/src/api/modules/repo.js", "client/tests/repo.test.mjs")
    suite = pytest_suite()
    monkeypatch.setattr(gate.discovery, "detect_suites", lambda *a, **k: [suite])
    monkeypatch.setattr(gate.discovery, "select_suite", lambda *a, **k: suite)

    def forbidden(*args, **kwargs):
        raise AssertionError("a suite must not run when it collects none of the paths")

    monkeypatch.setattr(gate.runner, "run_suite", forbidden)

    verdict = guard_tests(
        settings_for(project_path), paths=["client/src/api/modules/repo.js"]
    )

    assert verdict.runs == []
    assert "tests.not-collectable" in [finding.rule_id for finding in verdict.findings]
    assert "cannot collect" in verdict.summary


def test_guard_tests_executes_the_tests_mapped_to_the_source(tmp_path, monkeypatch):
    """A source path reaches the suite as its test file."""
    project_path = str(tmp_path)
    touch(
        project_path,
        "api/codx/junior/sio/git_operations.py",
        "api/tests/test_git_operations_events.py",
    )
    suite = pytest_suite()
    monkeypatch.setattr(gate.discovery, "detect_suites", lambda *a, **k: [suite])
    monkeypatch.setattr(gate.discovery, "select_suite", lambda *a, **k: suite)

    seen = {}

    def fake_run(suite, project_path, paths=None, **kwargs):
        seen["paths"] = list(paths or [])
        return RunResult(suite=suite.name, command=["pytest"], total=1, passed=1)

    monkeypatch.setattr(gate.runner, "run_suite", fake_run)

    verdict = guard_tests(
        settings_for(project_path), paths=["api/codx/junior/sio/git_operations.py"]
    )

    assert seen["paths"] == ["api/tests/test_git_operations_events.py"]
    assert verdict.action == QaAction.ALLOW
    assert verdict.runs and verdict.runs[0].passed == 1
