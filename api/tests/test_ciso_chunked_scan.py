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
from codx.junior.security.ciso.models import SecurityCategory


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


# ---------------------------------------------------------------------------
# The diff gate: staged and modified content is chunked, never cut
# ---------------------------------------------------------------------------
def _diff_with(lines):
    """Build a one-file unified diff carrying *lines* as added lines."""
    body = "\n".join("+" + line for line in lines)
    return (
        "diff --git a/config.py b/config.py\n"
        "--- a/config.py\n"
        "+++ b/config.py\n"
        "@@ -0,0 +1,%d @@\n%s\n" % (len(lines), body)
    )


def _added_lines(count, tail):
    """Return *count* harmless added lines followed by *tail*."""
    lines = [f"value_{index} = {index}" for index in range(count)]
    lines.append(tail)
    return lines


def test_a_diff_is_scanned_in_chunks_and_nothing_past_a_chunk_is_lost():
    """A credential on the last added line is found, however small the chunk."""
    patch = _diff_with(_added_lines(400, f'key = "{FAKE_KEY}"'))

    verdict = scanner.scan_diff(patch, chunk_size=500)

    assert verdict.truncated is False
    assert "chunk(s)" in verdict.summary
    secrets_found = [
        finding
        for finding in verdict.findings
        if finding.category == SecurityCategory.SECRET
    ]
    assert secrets_found, "the credential past the first chunk must be reported"
    assert secrets_found[0].line == 401


def test_the_default_chunk_size_never_truncates_the_diff(monkeypatch):
    """The size limit is a page size: lowering it still covers the whole diff."""
    monkeypatch.setattr(scanner, "DIFF_CHUNK_CHARS", 200)
    patch = _diff_with(_added_lines(200, f'key = "{FAKE_KEY}"'))

    verdict = scanner.scan_diff(patch)

    assert verdict.truncated is False
    assert any(finding.line == 201 for finding in verdict.findings)


def test_the_chunk_overlap_does_not_duplicate_findings():
    """Overlapping chunks report each finding exactly once."""
    patch = _diff_with(_added_lines(120, f'key = "{FAKE_KEY}"'))

    chunked = scanner.scan_diff(patch, chunk_size=200)
    single = scanner.scan_diff(patch, chunk_size=10_000_000)

    assert len(chunked.findings) == len(single.findings)


def test_a_chunked_diff_scan_stops_when_cancelled():
    """A long diff is cancellable between chunks."""
    patch = _diff_with(_added_lines(300, "value = 1"))

    with pytest.raises(scanner.ScanCancelled):
        scanner.scan_diff(patch, chunk_size=100, should_cancel=lambda: True)


def test_the_scan_service_passes_the_diff_through_the_chunked_scanner():
    """The CISO scan view scans the diff in chunks with progress/cancellation."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    source = (root / "codx/junior/security/ciso/service.py").read_text()

    assert "scanner.scan_diff(" in source
    assert "chunk_size=record.max_files," in source
    assert "should_cancel=self._should_cancel," in source
