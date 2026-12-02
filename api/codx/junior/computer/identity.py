"""
The single ``(uid, gid)`` identity shared by the API and every coworking space.

A coworking space writes two kinds of places: its own image trees (``/app``,
``/config``, ``/home/abc``) and the **shared project folders** bind mounted from
the host.  When the numbers differ between the layers someone has to ``chown``
in between, and that is where the minutes go:

* the API runs as **root**, so it creates files nobody else can write;
* LinuxServer images run their app as ``abc`` remapped to ``PUID``/``PGID``;
* Kasmweb images are built for uid ``1000`` and ignore ``PUID``;
* a DSH harness hard-codes ``1000:1000`` and refuses anything else;
* the host's project folder belongs to the human, ``1001:1000`` on this machine.

Measured on the live deployment (``docker exec computer_59cce0ff stat``)::

    abc            -> uid=1001 gid=1000          (PUID/PGID of the project owner)
    /app/vscodium-web -> 0:0 in the image, 1001:1000 after one start

Because the image ships ``root:root`` the s6 init script's
``lsiown -R abc:abc /app/vscodium-web`` matches nothing and re-owns the whole
tree **on every start** — an overlayfs copy-up of 326 MB, 17 minutes here.

The rule this module encodes: **one pair of numbers, resolved once, propagated
everywhere** — the container user (``PUID``/``PGID``, ``--user``), the image
build (baked ownership) and the warm derivative's name.  The resolution order
is:

1. ``CODX_COMPUTER_UID``/``CODX_COMPUTER_GID`` (an operator pinning a host);
2. the owner of the project folder — the human who owns the bind mounts;
3. ``1000:1000``, the uid of the first user on a standard Linux host and the
   value Kasmweb and the DSH harnesses expect.

``1000:1000`` is therefore the product default and only a *different* host owner
moves it.  The group ``0`` is never propagated: a container running with the
root group can write files it has no business writing.
"""

from __future__ import annotations

import os
from typing import Iterable, Optional, Tuple

#: Default identity: uid/gid of the first user on a normal Linux host, and the
#: value Kasmweb images and the DSH harnesses are built around.
DEFAULT_UID = 1000
DEFAULT_GID = 1000

#: Pin the identity of this host (useful when the project folder is not owned
#: by the human that will use the spaces, e.g. a NAS mount).
UID_ENV = "CODX_COMPUTER_UID"
GID_ENV = "CODX_COMPUTER_GID"

#: Kasmweb images run KasmVNC as uid 1000; the images that can be re-identified
#: keep that uid and only share the project group.
KASM_UID_ENV = "CODX_COMPUTER_KASM_UID"

#: Image provider whose images are built around a fixed uid.
KASM_PROVIDER = "kasmweb"


def _env_int(name: str) -> Optional[int]:
    """Read a non-negative integer from *name* (``None`` when unset/invalid)."""
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if value >= 0 else None


def safe_gid(gid: Optional[int]) -> int:
    """Never hand the root group to a container (it writes everywhere)."""
    if gid is None or gid <= 0:
        return DEFAULT_GID
    return int(gid)


def project_owner(paths: Iterable[Optional[str]]) -> Optional[Tuple[int, int]]:
    """
    Return the ``(uid, gid)`` owning the first project folder not owned by root.

    The API image runs as root, so ``os.getuid()`` cannot identify the human:
    the folders bind mounted from the host can.
    """
    for candidate in paths:
        if not candidate:
            continue
        try:
            stat = os.stat(candidate)
        except OSError:
            continue
        if stat.st_uid != 0:
            return stat.st_uid, safe_gid(stat.st_gid)
    return None


def resolve_user(paths: Iterable[Optional[str]] = ()) -> Tuple[int, int]:
    """
    Return the ``(uid, gid)`` the containers of this host must run as.

    Args:
        paths: Project folders inspected for their owner, in priority order
            (only used when the API itself runs as root).
    """
    env_uid = _env_int(UID_ENV)
    env_gid = _env_int(GID_ENV)
    if env_uid is not None:
        return env_uid, safe_gid(env_gid) if env_gid is not None else DEFAULT_GID

    uid, gid = os.getuid(), os.getgid()
    if uid != 0:
        # The API runs as the human: its own numbers are the truth.
        return uid, env_gid if env_gid is not None else safe_gid(gid)

    owner = project_owner(paths)
    if owner:
        return owner[0], env_gid if env_gid is not None else owner[1]
    return DEFAULT_UID, env_gid if env_gid is not None else DEFAULT_GID


def is_kasm(provider: Optional[str]) -> bool:
    """True for the Kasmweb provider (fixed uid 1000, ignores ``PUID``)."""
    return (provider or "").strip().lower() == KASM_PROVIDER


def container_user(
    provider: Optional[str], identity: Optional[Tuple[int, int]] = None
) -> Tuple[int, int]:
    """
    Return the ``(uid, gid)`` the container of *provider* runs as.

    LinuxServer images accept any identity through ``PUID``/``PGID``; Kasmweb
    images are built around uid 1000, so they keep that uid (overridable with
    ``CODX_COMPUTER_KASM_UID``) and reuse the project group so shared folders
    stay writable.
    """
    uid, gid = identity or (DEFAULT_UID, DEFAULT_GID)
    if is_kasm(provider):
        kasm_uid = _env_int(KASM_UID_ENV)
        return (kasm_uid if kasm_uid is not None else DEFAULT_UID), gid
    return uid, gid
