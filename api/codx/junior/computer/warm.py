"""
Warm derivatives of the LinuxServer web-app images used as coworking spaces.

A LinuxServer image re-owns its whole application tree on **every** container
start, from ``/etc/s6-overlay/s6-rc.d/init-<app>/run``::

    echo "setting permissions::app"
    lsiown -R abc:abc /app/vscodium-web

``lsiown -R`` is a recursive chown: pure inode walking over ~326 MB and tens of
thousands of files.  On a fast local disk it is a few seconds; on the storage
codx-junior usually runs on it is the entire boot.  Measured on the live
machine (``docker logs -t computer_59cce0ff``)::

    12:56:40.530  setting permissions::app
    13:13:38.971  [custom-init] No custom files found, skipping...   -> 17m 13s

Nothing else in that boot costs anything: ``Server bound to 0.0.0.0:8000``
appears a second later.  And because s6 re-runs the init script, the same 17
minutes are paid again every time the container is started — which is why a
"coworking space" felt like it needed a coffee break instead of opening
instantly.

The fix is a derived image built **once per host and per identity**:

* the build bakes the ownership of ``/app`` for the numbers the container will
  actually run as (``PUID``/``PGID``, see :mod:`codx.junior.computer.identity`)
  — LinuxServer ships ``root:root``, so without this the baked tree never
  matches the remapped ``abc``;
* the init script's ``lsiown -R`` is replaced by ``lsiown-if-needed``, which
  compares the ownership of the tree root **numerically** with the identity
  that will run and skips the recursive chown when it already matches.

Docker never rewrites the ownership of a read-only layer, so once ``/app`` is
``abc:abc`` in the image it stays that way and the traversal disappears from
every subsequent start.  The remaining boot is the application itself (~1 s for
VSCodium's server), i.e. the space opens almost instantly.

The module never blocks a start: when the warmed image does not exist yet the
original image is used unchanged and the build runs in a background thread, so
the first space pays the old cost once while every later one is fast.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Callable, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

#: Namespace of the warmed derivatives (they are local-only, never published).
WARM_IMAGE_PREFIX = "codx-coworking/warm/"

#: Where LinuxServer keeps the s6 init scripts, one folder per service.
S6_RC_GLOB = "/etc/s6-overlay/s6-rc.d/*/run"

#: Helper installed in the warmed image; the init script calls it instead of
#: the unconditional recursive chown.
HELPER_PATH = "/usr/local/bin/lsiown-if-needed"

#: Env flag: ``0`` disables the warmed images (useful to reproduce a slow boot).
WARM_ENV_FLAG = "CODX_COMPUTER_WARM_IMAGES"

#: How long a single docker call may take.  A build of a 300 MB image on a slow
#: disk is minutes, an ``image inspect`` is milliseconds.
BUILD_TIMEOUT_SECONDS = int(os.environ.get("CODX_COMPUTER_WARM_BUILD_TIMEOUT", "1800"))
_INSPECT_TIMEOUT_SECONDS = 30

Runner = Callable[[List[str]], "subprocess.CompletedProcess"]

_lock = threading.Lock()
_building: Set[str] = set()
#: ``ref -> built?`` — a positive answer never expires (an image does not
#: disappear), a negative one is re-checked after a minute so a finished build
#: is picked up without restarting the API.
_exists: Dict[str, bool] = {}
_exists_at: Dict[str, float] = {}
_EXISTS_TTL_SECONDS = 60


# ---------------------------------------------------------------------------
# Detection and naming
# ---------------------------------------------------------------------------
_WARM_TAG_RE = re.compile(r"^codx-coworking/warm/")


def split_image(image: str) -> tuple:
    """Split ``repo[:tag]`` ignoring a digest; returns ``(repo, tag)``."""
    value = (image or "").strip()
    if "@" in value:
        value = value.split("@", 1)[0]
    last_colon = value.rfind(":")
    if last_colon > value.rfind("/"):
        return value[:last_colon], value[last_colon + 1:]
    return value, "latest"


def is_linuxserver_image(image: str) -> bool:
    """True for a LinuxServer.io image reference (their s6 init scripts)."""
    repo, _tag = split_image(image)
    repo = repo.lower()
    return repo.startswith("lscr.io/linuxserver/") or repo.startswith("linuxserver/")


def needs_warm_image(image: str) -> bool:
    """
    Tell whether *image* is a LinuxServer image that can be warmed.

    An already warmed derivative (``codx-coworking/warm/...``) or any other
    image is returned untouched by :func:`warm_image_for`.
    """
    image = (image or "").strip()
    if not image or _WARM_TAG_RE.match(image.lower()):
        return False
    return is_linuxserver_image(image)


def warm_slug(image: str) -> str:
    """Docker-safe slug for the derivative of *image*."""
    repo, tag = split_image(image)
    name = repo.split("/")[-1]
    name = re.sub(r"[^a-z0-9_.-]+", "-", name.lower()).strip("-.")
    tag = re.sub(r"[^A-Za-z0-9_.-]+", "-", tag).strip("-.") or "latest"
    return f"{name}-{tag}"


def warm_image_ref(image: str, uid: int = 0, gid: int = 0) -> str:
    """
    Reference of the warmed derivative of *image* for the identity *uid*:*gid*.

    The ownership is baked into the layers, so a derivative belongs to one
    identity: the reference carries it (``...-u1001g1000``) and a host that
    changes its identity gets a fresh build instead of a silently wrong tree.
    """
    slug = warm_slug(image)
    if uid and gid:
        slug = f"{slug}-u{int(uid)}g{int(gid)}"
    return f"{WARM_IMAGE_PREFIX}{slug}:latest"


def warm_enabled(enabled: Optional[bool] = None) -> bool:
    """Warmed images are on unless the flag turns them off."""
    if enabled is not None:
        return bool(enabled)
    raw = (os.environ.get(WARM_ENV_FLAG) or "").strip().lower()
    return raw not in {"0", "false", "no", "off"}


# ---------------------------------------------------------------------------
# The image recipe
# ---------------------------------------------------------------------------
def helper_script() -> str:
    """The fast replacement for the unconditional recursive chown."""
    return """#!/usr/bin/env bash
# lsiown-if-needed: the fast path of a recursive chown.
#
# LinuxServer's init scripts re-own the whole application tree on every start
# ("lsiown -R abc:abc /app/<app>"), which is a full inode walk: 17 minutes on
# the storage this platform runs on.  The warmed image already carries the
# right ownership and Docker never rewrites a read-only layer, so a check of
# the tree root is enough to skip the traversal.
set -u
target="${!#}"          # last argument: the path being chowned
# The identity that will actually run: LinuxServer remaps ``abc`` to
# PUID/PGID, so the comparison must be numeric — comparing the names is what
# made the first version useless (image baked ``abc`` = 911, runtime abc =
# PUID = 1001, every start re-owned 326 MB again).
want_uid="${PUID:-$(id -u abc 2>/dev/null || echo 0)}"
want_gid="${PGID:-$(id -g abc 2>/dev/null || echo 0)}"
if [ -d "$target" ] && [ "$(stat -c '%u:%g' "$target" 2>/dev/null)" = "$want_uid:$want_gid" ]; then
    exit 0
fi
exec lsiown "$@"
"""


def warm_dockerfile(image: str, uid: int = 0, gid: int = 0) -> str:
    """
    Dockerfile of the warmed derivative of *image* for the identity *uid*:*gid*.

    LinuxServer ships ``/app`` owned by ``root:root``; the s6 init script then
    re-owns it to ``abc`` (i.e. to ``PUID``/``PGID``) on every start, which
    copies the whole tree up into the container layer.  Baking the *runtime*
    numbers here makes that chown a no-op, which is what the helper then skips.
    Without an identity the image's own ``abc`` is used.
    """
    owner = f"{int(uid)}:{int(gid)}" if uid and gid else "abc:abc"
    return f"""# Generated by codx.junior.computer.warm — do not edit.
# Ownership of the application tree is baked in for the identity that will run
# ({owner}) and the per-start recursive chown is replaced by a check.
FROM {image}

COPY lsiown-if-needed {HELPER_PATH}
RUN set -eux; \\
    chmod +x {HELPER_PATH}; \\
    for app in /app /app/*; do \\
        [ -d "$app" ] || continue; \\
        [ "$(stat -c '%u:%g' "$app")" = "{owner}" ] || chown -R {owner} "$app"; \\
    done; \\
    patched=0; \\
    for f in {S6_RC_GLOB}; do \\
        [ -f "$f" ] || continue; \\
        if grep -q '^lsiown -R abc:abc /app' "$f"; then \\
            sed -i -E 's|^lsiown -R abc:abc (/app/[^[:space:]]+)$|{HELPER_PATH} -R abc:abc \\1|' "$f"; \\
            patched=1; \\
        fi; \\
    done; \\
    test "$patched" = "1" || echo "codx-junior: no per-start /app chown found, nothing to speed up"
"""


# ---------------------------------------------------------------------------
# Docker access
# ---------------------------------------------------------------------------
def _docker(args: List[str], timeout: int = _INSPECT_TIMEOUT_SECONDS) -> "subprocess.CompletedProcess":
    """Run one ``docker`` command (tests inject their own runner)."""
    try:
        return subprocess.run(
            ["docker", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as ex:  # pragma: no cover - no daemon
        logger.warning("docker %s failed: %s", " ".join(args[:2]), ex)
        return subprocess.CompletedProcess(["docker", *args], 1, "", str(ex))


def warm_image_exists(
    image: str, uid: int = 0, gid: int = 0, runner: Optional[Runner] = None
) -> bool:
    """True when the warmed derivative is already built on this host."""
    run = runner or _docker
    ref = warm_image_ref(image, uid, gid)
    cached = _exists.get(ref)
    if cached and (cached is True or time.time() - _exists_at.get(ref, 0.0) < _EXISTS_TTL_SECONDS):
        return cached
    try:
        result = run(["image", "inspect", ref])
    except Exception as ex:  # pragma: no cover - defensive
        logger.debug("Cannot inspect %s: %s", ref, ex)
        return False
    found = getattr(result, "returncode", 1) == 0
    _exists[ref] = found
    _exists_at[ref] = time.time()
    return found


def build_warm_image(
    image: str, uid: int = 0, gid: int = 0, runner: Optional[Runner] = None
) -> Optional[str]:
    """
    Build the warmed derivative of *image* and return its reference.

    Returns ``None`` when the build fails: the caller keeps the original image,
    so a warming problem can never stop a coworking space from starting.
    """
    run = runner or _docker
    ref = warm_image_ref(image, uid, gid)
    dockerfile = warm_dockerfile(image, uid, gid)
    context = tempfile.mkdtemp(prefix="codx-warm-")
    try:
        with open(os.path.join(context, "Dockerfile"), "w", encoding="utf-8") as handle:
            handle.write(dockerfile)
        with open(os.path.join(context, "lsiown-if-needed"), "w", encoding="utf-8") as handle:
            handle.write(helper_script())
        logger.info("Building the warmed image %s from %s", ref, image)
        result = run(
            ["build", "-t", ref, "-f", os.path.join(context, "Dockerfile"), context]
        )
        if getattr(result, "returncode", 1) != 0:
            logger.warning(
                "Cannot build the warmed image %s: %s",
                ref,
                (getattr(result, "stderr", "") or getattr(result, "stdout", "") or "")[-800:],
            )
            return None
        logger.info("Warmed image ready: %s", ref)
        _exists[ref] = True
        _exists_at[ref] = time.time()
        return ref
    finally:
        shutil.rmtree(context, ignore_errors=True)


def schedule_warm_build(
    image: str, uid: int = 0, gid: int = 0, runner: Optional[Runner] = None
) -> None:
    """
    Build the warmed derivative in the background, once per image.

    A start never waits for the build: the first space uses the original image
    (slow, as before) while the derivative is prepared for every later start.
    """
    ref = warm_image_ref(image, uid, gid)
    with _lock:
        if ref in _building:
            return
        _building.add(ref)

    def _worker() -> None:
        try:
            build_warm_image(image, uid=uid, gid=gid, runner=runner)
        except Exception as ex:  # pragma: no cover - a warming bug is not a start failure
            logger.warning("Warming %s failed: %s", image, ex)
        finally:
            with _lock:
                _building.discard(ref)

    threading.Thread(target=_worker, name=f"warm-{warm_slug(image)}", daemon=True).start()


def warm_image_for(
    image: str,
    uid: int = 0,
    gid: int = 0,
    runner: Optional[Runner] = None,
    enabled: Optional[bool] = None,
) -> str:
    """
    Resolve the image a coworking space should actually run.

    Args:
        image: Upstream LinuxServer reference.
        uid: Identity the container will run as (``PUID``); the baked ownership
            of the derivative is built for it.
        gid: Group the container will run as (``PGID``).

    * not a LinuxServer image / warming disabled -> *image* unchanged;
    * warmed derivative already built -> its reference (instant start);
    * otherwise -> *image* unchanged and the derivative is built in background.
    """
    image = (image or "").strip()
    if not needs_warm_image(image) or not warm_enabled(enabled):
        return image
    if warm_image_exists(image, uid, gid, runner=runner):
        return warm_image_ref(image, uid, gid)
    schedule_warm_build(image, uid, gid, runner=runner)
    return image


def reset_state() -> None:
    """Forget the in-flight builds and the cached lookups (tests)."""
    with _lock:
        _building.clear()
        _exists.clear()
        _exists_at.clear()
