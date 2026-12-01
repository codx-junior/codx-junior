"""Tests for the knowledge change detector.

The background check used to walk every project every few seconds and, when the
index was empty, treated every file as new but then discarded all of them
because they were older than the one-hour "recent change" window. The index
stayed empty and the same full walk repeated forever. These tests pin the two
properties that stop that loop:

* a file outside the index is indexed even when it is old,
* an unchanged indexed file costs a ``stat`` and nothing else.
"""

import os
import time
from types import SimpleNamespace

import pytest

from langchain_core.documents import Document

# ``knowledge_loader`` is imported by the engine package; importing the engine
# first keeps the package import order identical to the application.
import codx.junior.engine  # noqa: F401
from codx.junior.knowledge.knowledge_loader import KnowledgeLoader


@pytest.fixture()
def loader(tmp_path):
    return KnowledgeLoader(SimpleNamespace(abs_project_path=str(tmp_path)))


def _old_file(tmp_path, name="module.py", age_seconds=3600):
    path = tmp_path / name
    path.write_text("print('hello')\n", encoding="utf-8")
    old = time.time() - age_seconds
    os.utime(path, (old, old))
    return str(path)


def _entry(path, mtime_ns=None, md5=""):
    return Document(
        page_content="",
        metadata={
            "source": path,
            "last_update": int(time.time()),
            "file_mtime_ns": os.stat(path).st_mtime_ns if mtime_ns is None else mtime_ns,
            "file_md5": md5,
        },
    )


def test_an_old_file_outside_the_index_is_new(loader, tmp_path):
    """The per-file 1 hour window only applies to already indexed files."""
    path = _old_file(tmp_path)
    assert loader.should_index_doc(path, None, {}) is True


def test_an_unchanged_indexed_file_is_not_read_again(loader, tmp_path):
    path = _old_file(tmp_path)
    assert loader.should_index_doc(path, None, {path: _entry(path)}) is False


def test_a_changed_indexed_file_is_detected(loader, tmp_path):
    path = _old_file(tmp_path)
    entry = _entry(path)
    # The file changed after the entry was written (the mtime differs and the
    # index timestamp is older than the new mtime).
    os.utime(path, (time.time() - 1800, time.time() - 1800))
    entry.metadata["last_update"] = int(time.time()) - 4000
    assert loader.should_index_doc(path, None, {path: entry}) is True


def test_a_recently_written_file_is_reported(loader, tmp_path):
    """The loader reports the difference; the quiet window lives in the caller."""
    path = _old_file(tmp_path, age_seconds=30)
    assert loader.should_index_doc(path, None, {}) is True


def test_oversized_and_empty_files_are_skipped(loader, tmp_path):
    empty = tmp_path / "empty.py"
    empty.write_text("", encoding="utf-8")
    os.utime(empty, (time.time() - 3600, time.time() - 3600))

    huge = tmp_path / "huge.py"
    huge.write_text("x" * (51 * 1024), encoding="utf-8")
    os.utime(huge, (time.time() - 3600, time.time() - 3600))

    assert loader.should_index_doc(str(empty), None, {}) is False
    assert loader.should_index_doc(str(huge), None, {}) is False


def test_a_list_of_sources_keeps_full_reload_semantics(loader, tmp_path):
    """``reload()`` passes a list and intentionally reads every file."""
    path = _old_file(tmp_path)
    assert loader.should_index_doc(path, None, [path]) is True


def test_validation_never_reindexes(loader, tmp_path):
    """``clean_deleted_documents`` only asks whether the file still exists."""
    path = _old_file(tmp_path)
    assert loader.is_valid_file(path) is True
    assert loader.is_valid_file(str(tmp_path / "missing.py")) is False


def test_is_valid_file_accepts_document_entries(loader, tmp_path):
    """
    A source-map entry is a Document. It used to be indexed with ``[...]`` and
    raised ``TypeError`` as soon as the index had one source.
    """
    path = _old_file(tmp_path)
    entry = _entry(path)

    # No exception, and the unchanged entry is not scheduled again.
    assert loader.is_valid_file(
        path, current_sources={path: entry}
    ) is False
    assert loader.is_valid_file(
        path, current_sources_and_updates={path: entry}
    ) is False


def test_legacy_entry_without_mtime_falls_back_to_last_update(loader, tmp_path):
    path = _old_file(tmp_path)
    indexed_after_the_write = Document(
        page_content="",
        metadata={"source": path, "last_update": int(time.time())},
    )
    assert loader.should_index_doc(path, None, {path: indexed_after_the_write}) is False

    written_after_the_index = Document(
        page_content="",
        metadata={"source": path, "last_update": int(time.time()) - 7200},
    )
    assert loader.should_index_doc(path, None, {path: written_after_the_index}) is True
