"""Per-file CISO severity of the files changed in the working tree.

The Git view lists the staged and not-staged files; these tests lock the map the
tree uses to paint a severity badge on them: which file is flagged, at what
level, in which group (``staged`` / ``worktree``) and with which rule — and that
the credential itself never travels with it.

The fake credential is built at runtime so this file carries no literal secret
(the pre-commit gate scans the tests too).
"""

import os
import subprocess

import pytest

from codx.junior.security.ciso import changes


#: Synthetic AWS-looking credential, assembled so the source has no literal key.
FAKE_KEY = "AKIA" + "Z7QW4RTY9PLK3MNB"


def _git(repo, *args):
    """Run one git command inside *repo* (no shell)."""
    subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path):
    """Create a real repository with one committed file."""
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "qa@example.com")
    _git(tmp_path, "config", "user.name", "QA")
    (tmp_path / "config.py").write_text("value = 'clean'\n")
    (tmp_path / "app.py").write_text("print('hello')\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "initial")
    return tmp_path


def test_a_staged_credential_is_reported_for_that_file(repo):
    """A token in the INDEX is flagged with its rule, never with its value."""
    (repo / "config.py").write_text(f'aws_access_key_id = "{FAKE_KEY}"\n')
    _git(repo, "add", "config.py")

    result = changes.scan_changed_files(str(repo))

    assert result["success"] is True
    assert result["staged"] == 1
    entry = result["files"]["config.py"]
    assert entry["severity"] in changes.REPORTED_SEVERITIES
    assert entry["severity"] in {"high", "critical"}
    assert entry["groups"] == ["staged"]
    assert entry["blocking"] is True
    assert entry["rules"]
    # Only the location and the rule are exposed.
    assert FAKE_KEY not in str(result)


def test_an_unstaged_file_is_reported_in_the_worktree_group(repo):
    """A file that is only edited on disk belongs to the `changes` group."""
    (repo / "app.py").write_text(f'key = "{FAKE_KEY}"\n')

    result = changes.scan_changed_files(str(repo))

    entry = result["files"]["app.py"]
    assert entry["groups"] == ["worktree"]
    assert entry["severity"] in {"high", "critical"}
    assert FAKE_KEY not in str(result)


def test_clean_changed_files_carry_no_entry(repo):
    """The tree must stay clean when nothing is finding-worthy."""
    (repo / "app.py").write_text("print('still fine')\n")

    result = changes.scan_changed_files(str(repo))

    assert result["files"] == {}
    assert result["scanned"] == 1
    assert result["error"] is None


def test_a_file_staged_and_edited_appears_in_both_groups(repo):
    """The index blob and the disk content are two different payloads."""
    (repo / "config.py").write_text("value = 'clean'\n")
    (repo / "config.py").write_text(f'key = "{FAKE_KEY}"\n')
    _git(repo, "add", "config.py")
    (repo / "config.py").write_text(f'key = "{FAKE_KEY}"\nother = 1\n')

    result = changes.scan_changed_files(str(repo))

    assert result["files"]["config.py"]["groups"] == ["staged", "worktree"]


def test_only_medium_and_above_are_reported(repo, monkeypatch):
    """A `low` finding is reported by the scanner but never painted in the tree."""
    from types import SimpleNamespace

    from codx.junior.security.ciso import precommit, scanner

    (repo / "app.py").write_text("print('touched')\n")
    monkeypatch.setattr(
        scanner,
        "collect_findings",
        lambda text, path=None, policy=None: (
            [
                SimpleNamespace(
                    rule_id="style.note",
                    severity="low",
                    category="configuration",
                    path=path,
                    line=1,
                )
            ],
            False,
        ),
    )
    monkeypatch.setattr(precommit, "relevant_findings", lambda findings: findings)
    monkeypatch.setattr(precommit, "blocking_findings", lambda findings, categories: [])

    result = changes.scan_changed_files(str(repo))

    assert result["files"] == {}


def test_a_directory_outside_git_does_not_raise(tmp_path):
    """The Git view may point at a plain folder: report nothing, never crash."""
    (tmp_path / "notes.py").write_text(f'key = "{FAKE_KEY}"\n')

    result = changes.scan_changed_files(str(tmp_path))

    assert result["success"] is True
    assert result["files"] == {}


def test_the_changed_paths_are_relative_to_the_repository_root(repo):
    """The tree keys files by repository-relative path, like `git status`."""
    (repo / "app.py").write_text(f'key = "{FAKE_KEY}"\n')

    groups = changes.changed_paths(str(repo))

    assert groups[changes.WORKTREE] == ["app.py"]
    assert groups[changes.STAGED] == []
    assert os.path.isabs(changes.repo_root(str(repo)))


def test_the_api_and_the_git_view_are_wired():
    """The route, the client module and the tree badge must stay connected."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    api_source = (root / "codx/junior/api/git.py").read_text()
    assert '@router.get("/git/repo/ciso/severity")' in api_source
    assert "ciso_changes.scan_changed_files(" in api_source

    client = root.parent / "client/src"
    module_source = (client / "api/modules/repo.js").read_text()
    assert "cisoSeverity()" in module_source
    assert "/api/git/repo/ciso/severity" in module_source

    view_source = (client / "components/repo/GitView.vue").read_text()
    assert "loadCisoSeverity()" in view_source
    assert "cisoSeverityFor(row.file.path)" in view_source
