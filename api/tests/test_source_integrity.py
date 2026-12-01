"""Guard the API source tree against corrupt (joined) lines.

A previous editing pass welded two lines together, producing::

    from pydantic import BaseModel, Field, validator, model_validatorfrom typing import Optional

and::

    \"\"\"Return the Docker image that runs *session*.\"\"\"        if session.image:

Both were ``SyntaxError``s, so ``import codx.junior.tools`` failed and the whole
pytest suite could not even be collected. ``python3 -m compileall api/codx`` now
passes; this test keeps it that way.

The two checks are deterministic and free of false positives on healthy code:
``ast.parse`` for every module, and a tokenizer pass that reports a statement
keyword appearing on the same line, right after a string that starts that line
(the docstring shape above). The glued-identifier shape is always a syntax
error, so ``ast.parse`` already covers it.
"""
from __future__ import annotations

import ast
import io
import pathlib
import tokenize

SOURCE_ROOT = pathlib.Path(__file__).resolve().parents[1] / "codx"

# Keywords that cannot follow a string literal that opens its own line.
STATEMENT_KEYWORDS = {
    "from",
    "import",
    "def",
    "class",
    "return",
    "if",
    "elif",
    "else",
    "except",
    "finally",
    "while",
    "with",
    "raise",
    "assert",
    "pass",
    "try",
    "del",
    "global",
    "yield",
}


def python_files():
    return sorted(p for p in SOURCE_ROOT.rglob("*.py") if "__pycache__" not in p.parts)


def strings_followed_by_statements(text: str):
    """Return ``(line_number, keyword)`` for a statement keyword glued to a string.

    A join keeps the string that opened its line and leaves the padding of both
    original lines between it and the keyword, so the gap of two or more spaces
    is what distinguishes a glued docstring from the healthy ternary
    ``"a" if flag else "b"`` (single space).
    """
    found = []
    lines = text.splitlines()
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError):
        return found
    for previous, current in zip(tokens, tokens[1:]):
        if previous.type != tokenize.STRING:
            continue
        if current.type != tokenize.NAME or current.string not in STATEMENT_KEYWORDS:
            continue
        row, column = previous.start
        same_line = current.start[0] == previous.end[0]
        gap = current.start[1] - previous.end[1]
        if same_line and gap >= 2 and rows_start_line(lines, row, column):
            found.append((current.start[0], current.string))
    return found


def rows_start_line(lines, row: int, column: int) -> bool:
    if row < 1 or row > len(lines):
        return False
    return lines[row - 1][:column].strip() == ""


def test_the_source_tree_is_not_empty():
    files = python_files()
    assert len(files) > 100, f"only {len(files)} modules found under {SOURCE_ROOT}"


def test_every_module_parses():
    """A joined line in a module breaks ``import`` for every dependent test."""
    broken = []
    for path in python_files():
        try:
            ast.parse(path.read_text(encoding="utf-8", errors="replace"), filename=str(path))
        except SyntaxError as ex:
            broken.append(f"{path.relative_to(SOURCE_ROOT)}:{ex.lineno}: {ex.msg}")
    assert broken == [], "modules with a SyntaxError:\n" + "\n".join(broken)


def test_no_statement_is_glued_to_a_string():
    corrupt = []
    for path in python_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        for number, keyword in strings_followed_by_statements(text):
            corrupt.append(f"{path.relative_to(SOURCE_ROOT)}:{number}: {keyword!r}")
    assert corrupt == [], "joined lines:\n" + "\n".join(corrupt)


def test_a_glued_keyword_is_a_syntax_error():
    """Proof the parse check catches the shape that broke the tree."""
    joined = (
        "from pydantic import BaseModel, validator, model_validatorfrom typing import Optional\n"
    )
    try:
        ast.parse(joined)
    except SyntaxError:
        pass
    else:  # pragma: no cover - the guard itself failed
        raise AssertionError("a glued 'from' must not parse")


def test_a_glued_docstring_is_reported():
    docstring = '    """Return the image."""        if session.image:\n'
    assert strings_followed_by_statements(docstring) == [(1, "if")]


def test_healthy_code_is_never_reported():
    healthy = (
        "import os\n"
        "from typing import Optional\n"
        "def pick(session, flag):\n"
        "    \"\"\"Docstring.\"\"\"\n"
        "    value = \"a\" if flag else \"b\"\n"
        "    names = [\"x\" for _ in range(2)]\n"
        "    moved_from = date_from = None\n"
        "    label = f\"{moved_from} \" + \"ok\"\n"
        "    return session.image if session else value\n"
        "class SubclassMixin(PerformTransform):\n"
        "    \"\"\"Multi\n    line docstring.\n    \"\"\"\n"
    )
    assert strings_followed_by_statements(healthy) == []
    ast.parse(healthy)
