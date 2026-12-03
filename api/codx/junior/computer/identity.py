"""
The single ``(uid, gid)`` identity shared by the API and every coworking space.

A coworking space writes two kinds of places: its own image trees (``/app``,
``/config``, ``/home/abc``) and the **shared project folders** bind mounted from
the host.  When the numbers differ between the layers someone has to ``chown``
in between, and that is where the minutes go:

* the API used to run as **root**, so it created files nobody else could write;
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
everywhere** — the API process, the container user (``PUID``/``PGID``,
``--user``), the image build (baked ownership) and the warm derivative's name.
The resolution order is:

1. ``CODX_COMPUTER_UID``/``CODX_COMPUTER_GID`` (an operator pinning a host);
2. ``CODX_UID``/``CODX_GID``, the identity the container was started with (the
   installer writes it, the image declares it, the spaces must reuse it);
3. the API's **own** process identity, when it is not root (after the phase-2
   drop this is already step 2);
4. ``1000:1000`` — the standard.

``1000:1000`` is the identity of the whole stack: the LinuxServer templates
(``PUID``/``PGID``), Kasmweb (``kasm-user``), the vscode/dev containers and the
DSH harness are all built for it, so it is the value codx-junior adopts rather
than one it negotiates.  The **owner of the host folders is deliberately not
consulted**: a host whose folders belong to another uid (1001 on this machine)
is migrated to 1000:1000 once (``scripts/fix_permissions.sh``) instead of
starting every container on a private number.  The group ``0`` is never
propagated: a container running with the root group can write files it has no
business writing.

``scripts/identity.sh`` implements the same rule in bash for the container
entrypoint and the migration script; both must stay in sync.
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

#: The identity the API container itself signs in with (image ``ENV``, written
#: by the installer into ``docker-compose.yaml``).  Once the entrypoint drops
#: root this IS the process identity; while running as root it tells the spaces
#: which numbers the host folders and the API files already use.
CONTAINER_UID_ENV = "CODX_UID"
CONTAINER_GID_ENV = "CODX_GID"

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

    Diagnostics only: it reports what the migration will re-own.  The identity
    is the stack standard (1000:1000), never the folder owner.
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
        paths: Accepted for API compatibility and used only as a diagnostic;
            the folder owner never decides the identity.
    """
    env_uid = _env_int(UID_ENV)
    env_gid = _env_int(GID_ENV)

    if env_uid is not None:
        return env_uid, safe_gid(env_gid) if env_gid is not None else DEFAULT_GID

    container_uid = _env_int(CONTAINER_UID_ENV)
    if container_uid is not None:
        container_gid = _env_int(CONTAINER_GID_ENV)
        return container_uid, safe_gid(
            env_gid if env_gid is not None else container_gid
        )

    uid, gid = os.getuid(), os.getgid()
    if uid != 0:
        # Phase 2: the API already runs as the identity the entrypoint chose.
        return uid, env_gid if env_gid is not None else safe_gid(gid)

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
