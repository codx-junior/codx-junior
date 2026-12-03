"""What a shell command will actually execute.

The command gate inspects the command **line**, and a command line is only the
top layer: ``python provision.py`` is clean, while ``provision.py`` may contain a
recursive delete. That is not a theoretical hole — it is how a real session got
around the gate: the inline form was refused, so the same destructive call was
moved into a "reusable provisioning script" and the script was executed.

This module resolves the second layer:

* :func:`executed_scripts` — the local files a command hands to an interpreter
  (``python x.py``, ``bash deploy.sh``, ``node tool.js``, ``./run.sh``);
* :func:`describe` — a stable descriptor of the operation (command + the sha256
  of every executed script) so an approval can be bound to *this exact* work and
  not to a command line whose script may change afterwards.

Only files that exist inside the project are returned: nothing is resolved
through ``$PATH`` and no directory is walked, so the check stays a handful of
``stat`` calls per command.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import hashlib
import os
import re
import shlex
from typing import Any, Dict, List, Optional

#: Interpreters whose first non-option argument is the script they execute.
SCRIPT_INTERPRETERS = frozenset({
    "bash", "sh", "zsh", "dash", "ksh", "fish", "ash",
    "node", "deno", "bun", "tsx", "ts-node",
    "ruby", "perl", "php", "pwsh", "powershell",
})

#: Interpreter prefixes that also match a versioned binary (``python3.12``).
SCRIPT_INTERPRETER_PREFIXES = ("python",)

#: Options that make the interpreter read the program from somewhere else.
INLINE_PROGRAM_OPTIONS = frozenset({
    "-c", "-m", "-e", "--eval", "-E", "-p", "-r", "--print",
})

#: Suffixes considered a script even when the command has no interpreter.
SCRIPT_SUFFIXES = (
    ".py", ".sh", ".bash", ".zsh", ".ksh", ".fish",
    ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php", ".ps1",
)

#: Command separators: each segment is one program invocation.
_SEGMENT_SPLIT = re.compile(r"\|\||&&|[|;\n]")

#: Environment-assignment prefix (``FOO=1 python x.py``).
_ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

#: A script larger than this is not read (a generated binary blob is not code).
MAX_SCRIPT_BYTES = 512 * 1024

#: Longest command excerpt kept in a descriptor.
MAX_COMMAND_CHARS = 400


def _segments(command: str) -> List[List[str]]:
    """Split *command* into tokenised program invocations.

    Args:
        command: Command line about to run.

    Returns:
        List[List[str]]: One token list per invocation. Segments that cannot be
        tokenised fall back to a whitespace split instead of being skipped.
    """
    segments: List[List[str]] = []
    for raw in _SEGMENT_SPLIT.split(command or ""):
        raw = (raw or "").strip()
        if not raw:
            continue
        try:
            tokens = shlex.split(raw, posix=True)
        except ValueError:
            tokens = raw.split()
        # Drop the leading environment assignments of the segment.
        index = 0
        while index < len(tokens) and _ENV_ASSIGNMENT.match(tokens[index]):
            index += 1
        tokens = tokens[index:]
        if tokens:
            segments.append(tokens)
    return segments


def _is_interpreter(program: str) -> bool:
    """Return True when *program* is a script interpreter."""
    name = os.path.basename(program or "")
    return name in SCRIPT_INTERPRETERS or name.startswith(
        SCRIPT_INTERPRETER_PREFIXES
    )


def _script_candidate(tokens: List[str]) -> Optional[str]:
    """Return the script argument of one invocation, if it has one.

    Args:
        tokens: Tokenised invocation (``["python", "provision.py", "--fast"]``).

    Returns:
        Optional[str]: The script path as written in the command, or ``None``
        when the invocation runs no local file (``python -c "..."``,
        ``python -m package``, ``pytest``, a bare binary…).
    """
    if not tokens:
        return None
    program = tokens[0]
    if _is_interpreter(program):
        for token in tokens[1:]:
            if token in INLINE_PROGRAM_OPTIONS:
                # The program comes from a string or an installed module.
                return None
            if token.startswith("-"):
                continue
            return token
        return None
    if program.startswith(("./", "../", "/")):
        return program
    return None


def _resolve(candidate: str, root: str) -> Optional[str]:
    """Resolve *candidate* inside *root* and return its real path.

    Args:
        candidate: Path as written in the command.
        root: Real path of the project root.

    Returns:
        Optional[str]: Absolute real path of an existing regular file inside
        ``root`` with a script suffix, or ``None``.
    """
    if not candidate or os.environ.get("CODX_JUNIOR_CISO_SKIP_SCRIPTS"):
        return None
    target = candidate if os.path.isabs(candidate) else os.path.join(root, candidate)
    target = os.path.realpath(target)
    if target != root and not target.startswith(root + os.sep):
        return None
    if not os.path.isfile(target):
        return None
    if not target.lower().endswith(SCRIPT_SUFFIXES):
        return None
    return target


def executed_scripts(command: str, root: str) -> List[str]:
    """Return the local script files *command* hands to an interpreter.

    Args:
        command: Command line about to run.
        root: Project root (real path). Nothing outside it is resolved.

    Returns:
        List[str]: Absolute real paths, de-duplicated and ordered.

    Example:
        >>> executed_scripts("python provision.py --fast", "/srv/app")  # doctest: +SKIP
        ['/srv/app/provision.py']
    """
    if not root:
        return []
    found: List[str] = []
    for tokens in _segments(command):
        path = _resolve(_script_candidate(tokens) or "", root)
        if path and path not in found:
            found.append(path)
    return found


def read_script(path: str, max_bytes: int = MAX_SCRIPT_BYTES) -> Optional[str]:
    """Read a script as text, bounded and binary safe.

    Args:
        path: Absolute path of the script.
        max_bytes: Maximum number of bytes read.

    Returns:
        Optional[str]: The source, or ``None`` when the file cannot be read, is
        binary, or is larger than *max_bytes*.
    """
    try:
        if os.path.getsize(path) > max_bytes:
            return None
        with open(path, "rb") as handle:
            raw = handle.read(max_bytes)
    except OSError:
        return None
    if b"\x00" in raw[:2048]:
        return None
    return raw.decode("utf-8", errors="replace")


def _fingerprint(path: str) -> str:
    """Return the sha256 of a file (``""`` when it cannot be read)."""
    try:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
    except OSError:
        return ""
    return digest.hexdigest()


def describe(command: str, root: Optional[str] = None) -> Dict[str, Any]:
    """Describe the operation a command performs, for an approval record.

    The descriptor binds a human decision to the *content* that will run: the
    approval covers this command line and these exact scripts. Editing a script
    afterwards changes the descriptor, so the approval no longer applies and the
    operation is reviewed again.

    Args:
        command: Command line about to run.
        root: Project root (real path).

    Returns:
        Dict[str, Any]: ``{"kind", "command", "scripts": [{"path", "sha256"}]}``
        with project-relative script paths.
    """
    root = root or ""
    scripts: List[Dict[str, str]] = []
    for path in executed_scripts(command, root):
        rel = os.path.relpath(path, root) if root else path
        scripts.append({"path": rel.replace("\\", "/"), "sha256": _fingerprint(path)})
    normalised = " ".join((command or "").split())[:MAX_COMMAND_CHARS]
    return {"kind": "command", "command": normalised, "scripts": scripts}


__all__ = [
    "MAX_SCRIPT_BYTES",
    "SCRIPT_INTERPRETERS",
    "describe",
    "executed_scripts",
    "read_script",
]
