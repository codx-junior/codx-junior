"""The pre-commit gate must leave a trace the CISO view can show.

A blocked commit used to live only on the terminal: the hook printed the report
and exited non-zero, while the CISO view — which renders the ``ciso_verdict``
entries of the audit journal — kept showing nothing for commits. The user could
not see *which* rule and *which* file were refusing the commit.

These tests drive the real hook (:func:`precommit.main`) over a real repository
and then read the journal exactly as ``Security → Activity`` does. Nothing about
a credential is asserted beyond its absence: only the rule, the path and the
decision.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

API_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if API_ROOT not in sys.path:  # pragma: no cover - direct script execution
    sys.path.insert(0, API_ROOT)

from codx.junior.harness import audit  # noqa: E402
from codx.junior.security.ciso import precommit  # noqa: E402
from codx.junior.security.ciso import service  # noqa: E402

#: A credential that the scanner recognises but that is not a real one.
GITHUB_PAT = "github_pat_" + ("A" * 60)


class FakeSettings:
    """Minimal stand-in for ``CODXJuniorSettings`` (no pydantic import)."""

    def __init__(self, project_path: str) -> None:
        self.abs_project_path = project_path
        self.codx_path = os.path.join(project_path, ".codx")
        self.project_name = "precommit-audit"
        self.project_id = "project-1"
        self.ciso_policy = None
        self.settings: dict = {}

    def get_project_settings_file(self) -> str:
        return os.path.join(self.codx_path, "project.json")


def write(path: str, content: str) -> None:
    """Write a text file, creating its parent folders."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)


def init_repository(root: str) -> None:
    """Create a minimal git repository without ``git init``.

    ``git init`` chmods its own config; some container overlays return ENOSYS
    for chmod, which would make this test fail for an environmental reason.
    """
    git_dir = os.path.join(root, ".git")
    os.makedirs(os.path.join(git_dir, "objects"), exist_ok=True)
    os.makedirs(os.path.join(git_dir, "refs", "heads"), exist_ok=True)
    write(os.path.join(git_dir, "HEAD"), "ref: refs/heads/main\n")
    write(
        os.path.join(git_dir, "config"),
        "[core]\n"
        "\trepositoryformatversion = 0\n"
        "\tfilemode = false\n"
        "\tbare = false\n"
        "\tlogallrefupdates = true\n",
    )


def project_with_codx(tmp_path) -> str:
    """Return a git repository that also is a codx-junior project."""
    root = os.path.join(str(tmp_path), "project")
    os.makedirs(root)
    init_repository(root)
    os.makedirs(os.path.join(root, ".codx"))
    return root


def stage(root: str, relative: str, content: str, monkeypatch) -> None:
    """Stage *content* at *relative* and run the hook from the repository."""
    write(os.path.join(root, relative), content)
    subprocess.run(
        ["git", "add", relative], cwd=root, check=True, capture_output=True
    )
    monkeypatch.chdir(root)


def journal_entries(root: str) -> list:
    """Read the ``ciso_verdict`` entries of the project journal (oldest first)."""
    path = audit.audit_path(os.path.join(root, ".codx"))
    if not os.path.exists(path):
        return []
    entries = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            entries.append(json.loads(line))
    return [entry for entry in entries if entry.get("event") == "ciso_verdict"]


def test_a_blocked_commit_is_recorded_for_the_ciso_view(tmp_path, monkeypatch):
    """The hook writes the block where the CISO view reads it."""
    root = project_with_codx(tmp_path)
    stage(root, "config.py", f'GITHUB_TOKEN = "{GITHUB_PAT}"\n', monkeypatch)

    assert precommit.main([]) == precommit.EXIT_BLOCKED

    entries = journal_entries(root)
    assert len(entries) == 1
    entry = entries[0]
    assert entry["domain"] == "git_commit"
    assert entry["action"] == "block"
    assert entry["blocked"] is True
    assert entry["source"] == "precommit"
    assert entry["highest_severity"] in ("high", "critical")
    assert entry["subject"] == "config.py"
    assert [finding["path"] for finding in entry["findings"]] == ["config.py"]
    assert entry["findings"][0]["rule"]
    # The report stores where and what, never the credential itself.
    assert GITHUB_PAT not in json.dumps(entry)


def test_the_ciso_activity_panel_lists_the_blocked_commit(tmp_path, monkeypatch):
    """End to end: the payload behind Security → Activity carries the findings."""
    root = project_with_codx(tmp_path)
    stage(root, "config.py", f'GITHUB_TOKEN = "{GITHUB_PAT}"\n', monkeypatch)
    precommit.main([])

    payload = service.activity(FakeSettings(root))

    assert payload["stats"]["blocked"] == 1
    assert payload["stats"]["domains"]["git_commit"] == 1
    entry = payload["entries"][0]
    assert entry["domain"] == "git_commit"
    assert entry["blocked"] is True
    assert entry["findings"], "the finding must survive into the panel payload"
    assert entry["findings"][0]["path"] == "config.py"
    assert entry["findings"][0]["rule"]


def test_a_clean_commit_is_recorded_as_allowed(tmp_path, monkeypatch):
    """An inspected commit is a decision too: the journal shows it passed."""
    root = project_with_codx(tmp_path)
    stage(
        root,
        "config.py",
        'import os\nGITHUB_TOKEN = os.environ["GITHUB_TOKEN"]\n',
        monkeypatch,
    )

    assert precommit.main([]) == precommit.EXIT_OK

    entries = journal_entries(root)
    assert [entry["action"] for entry in entries] == ["allow"]
    assert entries[0]["blocked"] is False
    assert entries[0]["findings"] == []


def test_a_repository_without_codx_is_left_untouched(tmp_path, monkeypatch):
    """A plain git repository must not gain a data plane folder."""
    root = os.path.join(str(tmp_path), "plain")
    os.makedirs(root)
    init_repository(root)
    stage(root, "config.py", f'GITHUB_TOKEN = "{GITHUB_PAT}"\n', monkeypatch)

    assert precommit.main([]) == precommit.EXIT_BLOCKED
    assert not os.path.exists(os.path.join(root, ".codx"))


def test_record_decision_is_best_effort(tmp_path):
    """Recording never raises: the gate cannot fail because of its own trail."""
    assert precommit.record_decision([], "allow", repo_path=str(tmp_path)) is None
