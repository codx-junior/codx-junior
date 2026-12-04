#!/usr/bin/env python3
"""
Verify the chat-modes inventory against the working tree.

The AS-IS report (``chat-modes-as-is-to-be.md``) makes claims about where the
chat-mode behaviour lives. Those claims are stored in
``chat-modes-inventory.json`` as ``path`` + ``line`` + ``expect`` triples, and
this script re-checks them: an evidence entry is OK when the expected text is
found within a small window around the recorded line (so an unrelated edit that
shifts the file does not fail the check, but a removed/renamed symbol does).

It also recomputes the static census (mode literal comparisons in the backend and
mode references in the client) and reports the drift against the baseline stored
in the inventory. Census drift is informational: the numbers change whenever the
code changes, the point is to see the direction (the migration goal is 0 literal
comparisons in ``api/``).

Usage (from the repository root)::

    python3 docs/transformation/verify_chat_modes_inventory.py

Exit code 0 when every evidence entry still matches, 1 otherwise.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

#: Directory drift tolerated around the recorded line.
LINE_WINDOW = 3

#: Regexes used by the census. ``api`` counts mode comparisons, ``client`` counts
#: references to the chat mode of an object.
CENSUS_PATTERNS = {
    "mode_literal_comparisons_backend": (
        "api/codx/junior",
        "*.py",
        re.compile(r"mode == |mode in \[|mode != "),
    ),
    "mode_references_client": (
        "client/src",
        "*",
        re.compile(r"chat\.mode|mode === '|mode == '"),
    ),
}


def _root() -> Path:
    """Return the repository root (the folder holding ``api/`` and ``client/``)."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "api").is_dir() and (parent / "client").is_dir():
            return parent
    return here.parents[2]


def _find(entry: dict, root: Path) -> tuple[bool, str, int]:
    """
    Locate the expected text of one evidence entry.

    Args:
        entry: ``{"path", "line", "expect"}``.
        root:  Repository root.

    Returns:
        ``(ok, detail, actual_line)``; ``actual_line`` is 0 when not found.
    """
    path = root / entry["path"]
    if not path.is_file():
        return False, f"file not found: {entry['path']}", 0

    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    expect = entry["expect"]
    line_no = int(entry.get("line") or 0)
    if not (1 <= line_no <= len(lines)):
        return False, f"line {line_no} outside file ({len(lines)} lines)", 0

    lo = max(1, line_no - LINE_WINDOW)
    hi = min(len(lines), line_no + LINE_WINDOW)
    for candidate in range(lo, hi + 1):
        if expect in lines[candidate - 1]:
            drift = candidate - line_no
            detail = "exact" if drift == 0 else f"line {candidate} (drift {drift:+d})"
            return True, detail, candidate

    return False, f"expected text not found near line {line_no}", 0


def _census(root: Path) -> dict:
    """Recompute the census counters from the working tree."""
    counts: dict = {}
    for name, (folder, suffix, pattern) in CENSUS_PATTERNS.items():
        base = root / folder
        total = 0
        for path in base.rglob(suffix):
            if not path.is_file() or path.suffix == ".pyc":
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            total += len(pattern.findall(text))
        counts[name] = total
    return counts


def main() -> int:
    """Run the verification and print the report."""
    root = _root()
    inventory_path = Path(__file__).resolve().parent / "chat-modes-inventory.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))

    evidence = inventory.get("evidence", [])
    failures = []
    print(f"root: {root}")
    print(f"inventory: {inventory_path.name}")
    print(f"modes: {len(inventory.get('modes', []))} | evidence: {len(evidence)}\n")

    for entry in evidence:
        ok, detail, _ = _find(entry, root)
        status = "OK  " if ok else "FAIL"
        print(f"[{status}] {entry['path']}:{entry.get('line')}  {entry.get('claim', '')}")
        if not ok:
            print(f"         -> {detail}")
            failures.append(entry)

    print("\ncensus:")
    baseline = inventory.get("census", {})
    current = _census(root)
    for name, value in current.items():
        base = baseline.get(name)
        delta = "" if base is None else f" (baseline {base}, {value - base:+d})"
        print(f"  {name}: {value}{delta}")

    unresolved = [m for m in inventory.get("modes", []) if not m.get("to_be")]
    if unresolved:
        print("\nmodes without a TO-BE target: " + ", ".join(m["id"] for m in unresolved))
        failures.extend(unresolved)

    total = len(evidence) + len(unresolved)
    print(f"\n{total - len(failures)}/{total} checks passed")
    if failures:
        print("FAILED — the report cites code that no longer matches the tree.")
        return 1
    print("OK — every claim in the report still matches the working tree.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
