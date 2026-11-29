"""
Development-mode control (``/api/dev/*``, see ``api/codx/junior/api/dev.py``).

A dev instance runs the checkout from a bind mount, so "applying a change" is a
process restart, not a deploy:

* the client is the **Vite dev server** (HMReloads source edits by itself; a
  restart is only needed after ``vite.config.ts`` / plugin changes),
* the API is **uvicorn without ``--reload``** (a shared checkout is written by
  other processes; reloading on every write would kill in-flight turns),
* the **background worker** owns the durable orchestration runtime.

The UI exposes this as a *Development* section in the main menu. Every action
is explicit and reports what it did: which supervisor programs were restarted
now, which ones were scheduled, and the ``git pull --ff-only`` output when the
caller asked for the latest changes of the current branch.

Nothing here is specific to DIND: it works for the host dev stack
(``dev-install-shared.sh``) and for the nested stack, because both run the same
``api`` / ``api-background`` / ``web`` supervisor programs.
"""

from __future__ import annotations

import logging
import os
import shlex
import shutil
import subprocess
import time
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

DEV_ENV = "CODX_JUNIOR_DEV"
PATH_ENV = "CODX_JUNIOR_PATH"
DEFAULT_PATH = "/home/codx-junior/codx-junior"

#: Supervisor program names, by role. The dev stack uses the short names; the
#: repo ``supervisor.conf`` (monolithic host deployment) uses the prefixed ones.
API_PROGRAMS = ("api", "codx-junior-api")
WEB_PROGRAMS = ("web", "codx-junior-client")
BACKGROUND_PROGRAMS = ("api-background", "codx-junior-api-background")

#: Delay before a restart that would kill the process answering the request.
#: The HTTP response is sent first, then this timer fires in a detached child.
RESTART_DELAY_SECONDS = 2.0
SUPERVISOR_TIMEOUT = 30
GIT_TIMEOUT = 30
OUTPUT_LIMIT = 2000

TARGETS = ("client", "api", "background", "all")


def _truthy(value: Optional[str]) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def is_dev_mode() -> bool:
    """True when this instance runs the checkout (``CODX_JUNIOR_DEV=1``)."""
    return _truthy(os.environ.get(DEV_ENV))


def source_path() -> str:
    """The checkout this instance runs (the app path)."""
    return os.environ.get(PATH_ENV) or DEFAULT_PATH


def _run(command: List[str], timeout: int) -> tuple:
    """Run a command, return ``(returncode, combined_output)``."""
    env = dict(os.environ)
    # Never block on an interactive credential prompt during a reload.
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    env.setdefault("GIT_ASKPASS", "/bin/true")
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
        output = (result.stderr or "") + (result.stdout or "")
        return result.returncode, output.strip()
    except FileNotFoundError:
        return 127, f"command not found: {command[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s: {' '.join(command)}"
    except Exception as ex:  # pragma: no cover - defensive
        return 1, str(ex)


def _git(path: str, *args: str, timeout: int = 20) -> tuple:
    """Run git against the checkout, tolerating a different file owner."""
    return _run(
        ["git", "-C", path, "-c", f"safe.directory={path}", *args],
        timeout=timeout,
    )


def _is_git_checkout(path: str) -> bool:
    return os.path.isdir(os.path.join(path, ".git")) or os.path.isfile(
        os.path.join(path, ".git")
    )


def git_info() -> Dict[str, object]:
    """Current branch, commit and working-tree state (best effort)."""
    path = source_path()
    info: Dict[str, object] = {
        "available": False,
        "path": path,
        "branch": "",
        "commit": "",
        "subject": "",
        "dirty": 0,
    }
    if not shutil.which("git") or not _is_git_checkout(path):
        return info

    rc, branch = _git(path, "rev-parse", "--abbrev-ref", "HEAD")
    if rc != 0:
        info["error"] = branch[0:OUTPUT_LIMIT]
        return info
    info["available"] = True
    info["branch"] = branch

    rc, commit = _git(path, "rev-parse", "--short", "HEAD")
    if rc == 0:
        info["commit"] = commit
    rc, subject = _git(path, "log", "-1", "--pretty=%s")
    if rc == 0:
        info["subject"] = subject[0:200]
    rc, status = _git(path, "status", "--porcelain")
    if rc == 0:
        info["dirty"] = len([line for line in status.splitlines() if line.strip()])
    return info


def pull_latest() -> Dict[str, object]:
    """``git pull --ff-only`` on the current branch (never a merge/force)."""
    path = source_path()
    if not shutil.which("git") or not _is_git_checkout(path):
        return {"ok": False, "output": f"not a git checkout: {path}"}
    rc, output = _git(path, "pull", "--ff-only", timeout=GIT_TIMEOUT)
    return {
        "ok": rc == 0,
        "output": output[-OUTPUT_LIMIT:] if output else "",
        "branch": (git_info() or {}).get("branch", ""),
    }


def supervisor_config() -> Optional[str]:
    """The supervisor config that owns the running programs, if any."""
    candidates = [
        "/etc/supervisord.conf",
        os.path.join(source_path(), "supervisor.conf"),
    ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return None


def _supervisorctl() -> Optional[str]:
    return shutil.which("supervisorctl")


def _supervisor_command(*args: str) -> Optional[List[str]]:
    ctl = _supervisorctl()
    if not ctl:
        return None
    config = supervisor_config()
    command = [ctl]
    if config:
        command += ["-c", config]
    return command + list(args)


def supervisor_status() -> Dict[str, str]:
    """``{program: state}`` for the supervisor programs (empty when none)."""
    command = _supervisor_command("status")
    if not command:
        return {}
    rc, output = _run(command, timeout=10)
    states = {
        "RUNNING",
        "STARTING",
        "STOPPED",
        "STOPPING",
        "BACKOFF",
        "FATAL",
        "EXITED",
        "UNKNOWN",
    }
    programs: Dict[str, str] = {}
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] in states:
            programs[parts[0]] = parts[1]
    return programs


def _resolve(candidates: tuple, programs: Dict[str, str]) -> Optional[str]:
    for name in candidates:
        if name in programs:
            return name
    return None


def _restart_now(programs: List[str]) -> Dict[str, object]:
    command = _supervisor_command("restart", *programs)
    if not command:
        return {"ok": False, "output": "supervisorctl is not available"}
    rc, output = _run(command, timeout=SUPERVISOR_TIMEOUT)
    return {"ok": rc == 0, "output": output[-OUTPUT_LIMIT:] if output else ""}


def _restart_later(programs: List[str]) -> Dict[str, object]:
    """
    Restart programs after the response has been sent.

    ``api`` is the process answering this request: restarting it inline would
    cut the response. The child gets its own session so the supervisor's
    ``killasgroup`` does not take it down with the API.
    """
    command = _supervisor_command("restart", *programs)
    if not command:
        return {"ok": False, "output": "supervisorctl is not available"}
    script = (
        f"sleep {RESTART_DELAY_SECONDS}; exec "
        + " ".join(shlex.quote(part) for part in command)
    )
    try:
        subprocess.Popen(
            ["/bin/sh", "-c", script],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("dev reload: could not schedule %s: %s", programs, ex)
        return {"ok": False, "output": str(ex)}
    return {"ok": True, "output": ""}


def _plan(target: str, programs: Dict[str, str]) -> Dict[str, Optional[str]]:
    return {
        "client": _resolve(WEB_PROGRAMS, programs),
        "api": _resolve(API_PROGRAMS, programs),
        "background": _resolve(BACKGROUND_PROGRAMS, programs),
    }


def reload_target(target: str, with_git: bool = False) -> Dict[str, object]:
    """
    Restart the processes that make up the given target.

    Args:
        target: ``client`` (Vite), ``api`` (uvicorn), ``background`` (worker)
            or ``all`` (client + worker + API, latest branch first).
        with_git: run ``git pull --ff-only`` before restarting.

    Returns:
        A JSON-serialisable report: ``restarted`` (done inline), ``scheduled``
        (after the response), the git result and the current program states.
    """
    target = (target or "").strip().lower()
    if target not in TARGETS:
        raise ValueError(f"unknown target '{target}' (use {', '.join(TARGETS)})")
    if not is_dev_mode():
        raise ValueError("this instance is not running in development mode")

    programs = supervisor_status()
    if not programs:
        return {
            "ok": False,
            "target": target,
            "error": (
                "no supervisor programs found: the instance must run under "
                "supervisord (dev-install-shared.sh, the dev image or DIND)"
            ),
            "programs": {},
        }

    plan = _plan(target, programs)
    restarted: List[str] = []
    scheduled: List[str] = []
    output = ""
    git_result = None

    if with_git:
        git_result = pull_latest()
        output = str(git_result.get("output") or "")

    def restart_now(role: str) -> None:
        nonlocal output
        name = plan.get(role)
        if not name:
            available = ", ".join(sorted(programs)) or "none"
            raise RuntimeError(
                f"the {role} program is not running under supervisor (available: {available})"
            )
        result = _restart_now([name])
        if result.get("output"):
            chunk = str(result["output"])
            output = f"{output}\n{chunk}".strip() if output else chunk
        if not result.get("ok"):
            raise RuntimeError(str(result.get("output") or f"could not restart {name}"))
        restarted.append(name)

    try:
        if target == "client":
            restart_now("client")
        elif target == "background":
            restart_now("background")
        elif target == "api":
            name = plan.get("api")
            if not name:
                available = ", ".join(sorted(programs)) or "none"
                raise RuntimeError(
                    f"the api program is not running under supervisor (available: {available})"
                )
            # Killing the API inline would cut this response.
            result = _restart_later([name])
            if not result.get("ok"):
                raise RuntimeError(str(result.get("output") or "could not schedule the API restart"))
            scheduled.append(name)
        else:  # all
            names = [name for name in (plan.get("client"), plan.get("background"), plan.get("api")) if name]
            if not names:
                raise RuntimeError("none of the dev programs is running")
            result = _restart_later(names)
            if not result.get("ok"):
                raise RuntimeError(str(result.get("output") or "could not schedule the reload"))
            scheduled.extend(names)
    except RuntimeError as ex:
        return {
            "ok": False,
            "target": target,
            "error": str(ex),
            "restarted": restarted,
            "scheduled": scheduled,
            "git": git_result,
            "programs": supervisor_status(),
        }

    return {
        "ok": True,
        "target": target,
        "restarted": restarted,
        "scheduled": scheduled,
        "git": git_result,
        "output": output[-OUTPUT_LIMIT:] if output else "",
        "delay_seconds": RESTART_DELAY_SECONDS if scheduled else 0,
        "programs": programs,
    }


def dev_info() -> Dict[str, object]:
    """Everything the Development menu needs to render itself."""
    programs = supervisor_status()
    plan = _plan("all", programs)
    return {
        "dev": is_dev_mode(),
        "source": source_path(),
        "git": git_info(),
        "programs": programs,
        "targets": {
            "client": bool(plan.get("client")),
            "api": bool(plan.get("api")),
            "background": bool(plan.get("background")),
        },
        "supervisor": bool(_supervisorctl()),
        "server_time": time.time(),
    }
