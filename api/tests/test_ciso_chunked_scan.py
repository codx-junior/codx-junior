"""CISO always scans staged/modified files; a full scan runs in chunks.

Two rules are locked here:

* the changed-files scan (the badge in the repository tree) has **no file cap**:
  every staged and every modified file is inspected, however long the list is;
* a **full** scan (project audit, ``security_audit`` tool, CISO scan view)
  covers the whole tree too, but reads it in chunks so progress and
  cancellation stay responsive instead of one unbounded pass.

The fake credential is assembled at runtime so this file carries no literal
secret (the pre-commit gate scans the tests too).
"""

import subprocess

import pytest

from codx.junior.security.ciso import audit as ciso_audit
from codx.junior.security.ciso import changes, scanner


#: Synthetic AWS-looking credential, assembled so the source has no literal key.
FAKE_KEY = "AKIA" + "Z7QW4RTY9PLK3MNB"


def _project(root, files):
    """Write *files* (``{name: content}``) into *root* and return it."""
    for name, content in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    return root


def _git(repo, *args):
    """Run one git command inside *repo* (no shell)."""
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def project(tmp_path):
    """A small project: two clean files and two carrying a credential."""
    return _project(
        tmp_path,
        {
            "a_clean.py": "print('a')\n",
            "b_secret.py": f'key = "{FAKE_KEY}"\n',
            "c_clean.py": "print('c')\n",
            "d_secret.py": f'other = "{FAKE_KEY}"\n',
            "e_clean.py": "print('e')\n",
        },
    )


def test_a_full_scan_is_not_capped_and_reports_its_chunks(project):
    """Every file is read, chunk by chunk, and the summary says how many."""
    verdict = scanner.scan_project(str(project), max_files=None, chunk_size=2)

    assert "5 file(s) scanned" in verdict.summary
    assert "in 3 chunk(s)" in verdict.summary
    flagged = {finding.path for finding in verdict.findings}
    assert {"b_secret.py", "d_secret.py"} <= flagged


def test_a_chunk_size_never_hides_files_beyond_it(project):
    """The chunk size is a page size, not a limit."""
    chunked = scanner.scan_project(str(project), max_files=None, chunk_size=1)
    single = scanner.scan_project(str(project), max_files=None)

    assert len(chunked.findings) == len(single.findings)
    assert "5 file(s) scanned" in chunked.summary
    assert "chunk" not in single.summary


def test_iter_project_files_lists_everything_without_a_cap(project):
    """``max_files=None`` lists the whole tree; an int still bounds a preview."""
    assert len(scanner.iter_project_files(str(project), max_files=None)) == 5
    assert len(scanner.iter_project_files(str(project), max_files=2)) == 2


def test_the_audit_scans_the_whole_tree_in_chunks(project):
    """``audit.scan`` returns every target and finds the last file's credential."""
    verdict, targets = ciso_audit.scan(
        ["."], project_path=str(project), chunk_size=2
    )

    assert len(targets) == 5
    assert {"b_secret.py", "d_secret.py"} <= {f.path for f in verdict.findings}


def test_collect_targets_has_no_default_budget(project):
    """A folder is expanded completely unless a budget is asked for."""
    targets = ciso_audit.collect_targets(["."], project_path=str(project))
    bounded = ciso_audit.collect_targets(["."], project_path=str(project), max_files=1)

    assert len(targets) == 5
    assert len(bounded) == 1


def test_every_staged_and_modified_file_is_scanned(tmp_path):
    """No cap on the changed-files scan: the badge covers the whole list."""
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "qa@example.com")
    _git(tmp_path, "config", "user.name", "QA")
    (tmp_path / "seed.py").write_text("print('seed')\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "initial")

    # 210 modified files, the credential only in the one sorted last.
    for index in range(210):
        (tmp_path / f"mod_{index:03d}.py").write_text(f"value = {index}\n")
    (tmp_path / "zz_last.py").write_text(f'key = "{FAKE_KEY}"\n')

    result = changes.scan_changed_files(str(tmp_path))

    assert result["truncated"] is False
    assert result["scanned"] == 211
    assert "zz_last.py" in result["files"]
    assert FAKE_KEY not in str(result)


def test_the_service_and_the_audit_tool_run_full_scans_in_chunks():
    """The runtime paths must pass the budget as a chunk size, not as a cap."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    service_source = (root / "codx/junior/security/ciso/service.py").read_text()
    assert "chunk_size=record.max_files" in service_source
    assert "max_files=None,\n                domain=domain," in service_source

    tool_source = (root / "codx/junior/tools/ciso_tools.py").read_text()
    assert "chunk_size=max_files" in tool_source
    assert "max_files=None," in tool_source
