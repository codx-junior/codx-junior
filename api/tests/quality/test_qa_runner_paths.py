"""
QA runner: only the paths a suite can actually collect reach its command.

`qa_review_changes` maps the changed files to the tests that name them and runs
the suite restricted to those tests. That selection can name files the suite
does not own (``codx-junior-installer/tests/test_shell.sh`` in a pytest run) or
files that no longer exist (a deleted test). Handed to the command, they make
the suite die before executing a single test — pytest answers
``file or directory not found`` and exits with code 4 — so the gate reported the
change as broken for a file the suite never owned.

``runner._collectable_paths`` drops them, keeping the tests the suite can
collect. These tests pin that filtering.

Run with: ``pytest tests/quality/test_qa_runner_paths.py``
"""

import os

from codx.junior.quality.qa.models import QaSuite
from codx.junior.quality.qa.runner import build_command, run_suite


def pytest_suite(cwd="api"):
    """Return the detected pytest suite of a folder."""
    return QaSuite(
        name=f"pytest:{cwd}",
        kind="pytest",
        command=["python", "-m", "pytest"],
        cwd=cwd,
        available=True,
    )


def npm_suite(cwd="client"):
    """Return the detected npm suite of a folder."""
    return QaSuite(
        name=f"npm:{cwd}",
        kind="npm",
        command=["npm", "test", "--silent"],
        cwd=cwd,
        available=True,
    )


def touch(project_path, *paths):
    """Create empty files / folders so the filter sees them on disk."""
    for path in paths:
        absolute = os.path.join(project_path, path)
        os.makedirs(os.path.dirname(absolute), exist_ok=True)
        with open(absolute, "w", encoding="utf8") as handle:
            handle.write("")


def test_a_shell_test_never_reaches_pytest(tmp_path):
    """The installer shell test is not collectable by pytest."""
    project_path = str(tmp_path)
    touch(
        project_path,
        "api/tests/test_git_view.py",
        "codx-junior-installer/tests/test_shell.sh",
    )

    argv, error = build_command(
        project_path,
        pytest_suite(),
        paths=[
            "api/tests/test_git_view.py",
            "codx-junior-installer/tests/test_shell.sh",
        ],
    )

    assert error is None
    # Paths are relative to the suite cwd (`api`).
    assert argv == ["python", "-m", "pytest", "tests/test_git_view.py"]


def test_a_deleted_test_is_dropped_instead_of_breaking_the_run(tmp_path):
    """A path that is no longer on disk cannot be collected either."""
    project_path = str(tmp_path)
    touch(project_path, "api/tests/test_kept.py")

    argv, _ = build_command(
        project_path,
        pytest_suite(),
        paths=["api/tests/test_gone.py", "api/tests/test_kept.py"],
    )

    assert argv == ["python", "-m", "pytest", "tests/test_kept.py"]


def test_each_suite_kind_keeps_its_own_files(tmp_path):
    """An npm suite collects TypeScript, not Python."""
    project_path = str(tmp_path)
    touch(project_path, "client/tests/a.test.ts", "api/tests/test_a.py")

    argv, _ = build_command(
        project_path,
        npm_suite(),
        paths=["client/tests/a.test.ts", "api/tests/test_a.py"],
    )

    assert argv == ["npm", "test", "--silent", "tests/a.test.ts"]


def test_a_folder_is_always_kept(tmp_path):
    """Folders are discovered by the suite, whatever their name."""
    project_path = str(tmp_path)
    touch(project_path, "api/tests/quality/test_a.py")

    argv, _ = build_command(project_path, pytest_suite(), paths=["api/tests/quality"])

    assert argv == ["python", "-m", "pytest", "tests/quality"]


def test_an_unknown_kind_keeps_every_existing_file(tmp_path):
    """A custom suite declares its own command: only missing paths are dropped."""
    project_path = str(tmp_path)
    touch(project_path, "scripts/check.sh")
    suite = QaSuite(name="custom:lint", kind="custom", command=["make", "lint"])

    argv, _ = build_command(
        project_path, suite, paths=["scripts/check.sh", "scripts/missing.sh"]
    )

    assert argv == ["make", "lint", "scripts/check.sh"]


def test_the_suite_runs_whole_when_nothing_is_collectable(tmp_path):
    """Nothing left to restrict means "run the suite", never "no command"."""
    project_path = str(tmp_path)
    touch(project_path, "codx-junior-installer/tests/test_shell.sh")

    argv, error = build_command(
        project_path, pytest_suite(), paths=["codx-junior-installer/tests/test_shell.sh"]
    )

    assert error is None
    assert argv == ["python", "-m", "pytest"]


def test_pytest_exit_code_5_explains_that_no_test_was_collected(tmp_path, monkeypatch):
    """Exit code 5 means "no tests collected": say it instead of blaming the change."""
    project_path = str(tmp_path)
    touch(project_path, "api/tests/test_kept.py")

    class Completed:
        returncode = 5
        stdout = "============================= 5 warnings in 0.10s =============================="
        stderr = ""

    monkeypatch.setattr(
        "codx.junior.quality.qa.runner.subprocess.run", lambda *a, **k: Completed()
    )

    run = run_suite(pytest_suite(), project_path, paths=["api/tests/test_kept.py"])

    assert run.ok is False
    assert "collected no test" in run.error
    assert "exited with code 5" not in run.error
