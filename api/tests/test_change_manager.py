"""Tests for the project change selection.

The background loop used to pass every file of an empty index through the
"only files modified in the last hour" filter. Old files were therefore never
indexed, the index stayed empty, and the next cycle repeated the whole walk.
The selection now separates *new* files (index them at any age) from *updated*
files (only after they are quiet).
"""

import asyncio
import os
import sys
import time
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

import codx.junior.engine  # noqa: F401 - keeps the package import order
from codx.junior.changes import change_manager as change_manager_module
from codx.junior.changes.change_manager import ChangeManager


class _FakeDB:
    def __init__(self, sources):
        self._sources = sources

    def get_all_sources(self):
        return self._sources


class _FakeKnowledge:
    def __init__(self, sources, new_files):
        self._db = _FakeDB(sources)
        self._new_files = new_files
        self.reloaded = []
        self.cleaned = False

    def get_db(self):
        return self._db

    def detect_changes(self, current_sources):
        return list(self._new_files), current_sources

    def clean_deleted_documents(self):
        self.cleaned = True

    async def reload_path(self, path):
        self.reloaded.append(path)
        return 1


class _FakeMentions:
    def __init__(self):
        self.checked = []

    async def check_file_for_mentions(self, file_path):
        self.checked.append(file_path)
        return False


class _FakeAudio:
    def is_valid_media_file(self, file_path):
        return False


class _FakeEvents:
    def __init__(self):
        self.events = []

    def send_knowled_event(self, **kwargs):
        self.events.append(kwargs)


def _touch(path, age_seconds):
    path.write_text("content\n", encoding="utf-8")
    stamp = time.time() - age_seconds
    os.utime(path, (stamp, stamp))
    return str(path)


def _manager(sources, new_files, process=None):
    manager = ChangeManager.__new__(ChangeManager)
    manager.settings = SimpleNamespace(
        project_id="project",
        project_name="demo",
        codx_path="/projects/demo/.codx",
        watching=True,
        project_wiki=False,
    )
    manager.knowledge = _FakeKnowledge(sources, new_files)
    manager.mention_manager = _FakeMentions()
    manager.audio_manager = _FakeAudio()
    manager.event_manager = _FakeEvents()
    if process is not None:
        manager.process_project_change = process
    return manager


def test_old_new_files_are_selected_and_recent_updated_files_are_quieted(tmp_path):
    old_new = _touch(tmp_path / "old_new.py", 2 * 3600)
    recent = _touch(tmp_path / "recent.py", 20 * 60)
    recent_new = _touch(tmp_path / "recent_new.py", 30)
    old_updated = _touch(tmp_path / "old_updated.py", 2 * 3600)

    entry = Document(
        page_content="",
        metadata={"source": recent, "last_update": int(time.time())},
    )
    sources = {
        recent: entry,
        old_updated: Document(
            page_content="",
            metadata={"source": old_updated, "last_update": int(time.time())},
        ),
    }

    seen = []

    async def process(file_path):
        seen.append(file_path)
        return True

    manager = _manager(
        sources=sources,
        new_files=[old_new, recent, recent_new, old_updated],
        process=process,
    )

    indexed = asyncio.run(manager.process_project_changes())

    assert old_new in seen, "a file outside the index must be indexed even when old"
    assert recent in seen, "a quiet updated indexed file is still processed"
    assert recent_new not in seen, "a file that may still be written waits"
    assert old_updated not in seen, "an old update waits for the quiet window"
    assert manager.knowledge.cleaned is True
    assert indexed == 2
    assert recent_new in manager.mention_manager.checked


def test_mentions_are_limited_to_the_mention_window(tmp_path):
    recent = _touch(tmp_path / "recent.py", 30)
    old = _touch(tmp_path / "old.py", 2 * 3600)

    manager = _manager(sources={}, new_files=[recent, old], process=None)
    manager.process_project_change = lambda file_path: _indexed()

    manager.knowledge._new_files = [recent, old]
    asyncio.run(manager.process_project_changes())

    assert manager.mention_manager.checked == [recent]


async def _indexed():
    return True


def test_process_project_change_awaits_reload_path(tmp_path, monkeypatch):
    path = _touch(tmp_path / "file.py", 30)

    manager = _manager(sources={}, new_files=[])
    # The lazy imports inside process_project_change must not touch the real
    # atlas/tools when the test has no AI stack.
    curator = SimpleNamespace(schedule_atlas_refresh=lambda *a, **k: None)
    project_tools = SimpleNamespace(invalidate_project_files_cache=lambda *a, **k: None)
    monkeypatch.setitem(sys.modules, "codx.junior.atlas.curator", curator)
    monkeypatch.setitem(sys.modules, "codx.junior.tools.project_tools", project_tools)

    result = asyncio.run(manager.process_project_change(path))

    assert result is True
    assert manager.knowledge.reloaded == [path]
    assert manager.event_manager.events == [{"type": "loaded", "file_path": path}]


def test_empty_index_cache_is_per_project_and_expires(tmp_path, monkeypatch):
    path = _touch(tmp_path / "file.bin", 30)

    change_manager_module._mark_no_documents("project", path)
    assert change_manager_module._recently_produced_no_documents("project", path)
    assert not change_manager_module._recently_produced_no_documents("other", path)

    monkeypatch.setattr(change_manager_module, "EMPTY_INDEX_RETRY_SECONDS", 0)
    assert not change_manager_module._recently_produced_no_documents("project", path)
