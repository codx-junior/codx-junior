"""
One ``(uid, gid)`` for the API, the images and every coworking space.

Measured on the live deployment::

    abc                  -> uid=1001 gid=1000        (PUID/PGID)
    /app/vscodium-web    -> 0:0 in the image, 1001:1000 after one start

The image ships ``root:root`` while the container runs as ``PUID``, so every
start re-owns the whole ``/app`` tree (17 minutes here).  Bake the *runtime*
numbers into the derivative and the traversal disappears — but only if every
layer agrees on the numbers, which is what these tests pin down.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from codx.junior.computer import identity


class _FakeOS:
    """Stand-in for ``os`` so the process identity can be faked in tests."""

    environ = os.environ
    stat = staticmethod(os.stat)

    def __init__(self, uid, gid):
        self._uid = uid
        self._gid = gid

    def getuid(self):
        return self._uid

    def getgid(self):
        return self._gid


def _owned(tmp_path, uid=1001, gid=1000):
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    os.chown(project, uid, gid)
    return str(project)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in (
        identity.UID_ENV,
        identity.GID_ENV,
        identity.KASM_UID_ENV,
        identity.CONTAINER_UID_ENV,
        identity.CONTAINER_GID_ENV,
    ):
        monkeypatch.delenv(name, raising=False)
    yield


def test_the_default_identity_is_the_standard_first_user(monkeypatch, tmp_path):
    """Nothing to learn from the host: 1000:1000, the DSH/Kasm convention."""
    monkeypatch.setattr(identity, "os", _FakeOS(0, 0))
    assert identity.resolve_user(()) == (1000, 1000)
    assert identity.resolve_user([str(tmp_path / "missing")]) == (1000, 1000)


def test_the_standard_identity_wins_over_the_project_owner(monkeypatch, tmp_path):
    """
    1000:1000 is what Kasmweb, the LinuxServer templates, the vscode/dev images
    and the DSH harness are built for.  A host whose folders belong to another
    uid is migrated to it, not the other way round (measured here: 1001).
    """
    monkeypatch.setattr(identity, "os", _FakeOS(0, 0))
    assert identity.resolve_user([_owned(tmp_path, 1001, 1000)]) == (1000, 1000)
    assert identity.project_owner([_owned(tmp_path, 1001, 1000)]) == (1001, 1000)


def test_the_root_group_is_never_propagated(monkeypatch, tmp_path):
    """Neither a folder nor a pin may start a container in group 0."""
    monkeypatch.setattr(identity, "os", _FakeOS(0, 0))
    assert identity.resolve_user([_owned(tmp_path, 1001, 0)]) == (1000, 1000)
    monkeypatch.setenv(identity.UID_ENV, "1001")
    monkeypatch.setenv(identity.GID_ENV, "0")
    assert identity.resolve_user([_owned(tmp_path, 1001, 0)]) == (1001, 1000)
    assert identity.safe_gid(0) == 1000
    assert identity.safe_gid(None) == 1000


def test_an_operator_can_pin_the_identity_of_a_host(monkeypatch, tmp_path):
    monkeypatch.setattr(identity, "os", _FakeOS(0, 0))
    monkeypatch.setenv(identity.UID_ENV, "1500")
    monkeypatch.setenv(identity.GID_ENV, "1600")
    assert identity.resolve_user([_owned(tmp_path, 1001, 1000)]) == (1500, 1600)
    # a pinned uid without a gid still never yields the root group
    monkeypatch.delenv(identity.GID_ENV)
    assert identity.resolve_user([_owned(tmp_path, 1001, 1000)]) == (1500, 1000)


def test_a_non_root_api_uses_its_own_numbers(monkeypatch, tmp_path):
    """When the API is not root, its process identity is the truth."""
    monkeypatch.setattr(identity, "os", _FakeOS(1001, 1000))
    assert identity.resolve_user([_owned(tmp_path, 4321, 4321)]) == (1001, 1000)


def test_an_invalid_pin_is_ignored(monkeypatch, tmp_path):
    monkeypatch.setattr(identity, "os", _FakeOS(0, 0))
    monkeypatch.setenv(identity.UID_ENV, "not-a-number")
    assert identity.resolve_user([_owned(tmp_path, 1001, 1000)]) == (1000, 1000)


def test_linuxserver_follows_the_identity():
    assert identity.container_user("linuxserver", (1001, 1000)) == (1001, 1000)
    assert identity.container_user(None, (1001, 1000)) == (1001, 1000)


def test_kasm_keeps_its_uid_and_shares_the_project_group(monkeypatch):
    """Kasmweb ignores PUID: it keeps 1000 and reuses the project group."""
    assert identity.is_kasm("KasmWeb")
    assert identity.container_user("kasmweb", (1001, 1000)) == (1000, 1000)
    monkeypatch.setenv(identity.KASM_UID_ENV, "1005")
    assert identity.container_user("kasmweb", (1001, 1000)) == (1005, 1000)
