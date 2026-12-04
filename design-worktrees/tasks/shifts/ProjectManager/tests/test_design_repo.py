"""Deterministic, offline validation suite for the codx-junior design repo.

Five read-only checks over the design docs, mockups and token assets:

  1. every JSON asset parses;
  2. every local reference in the HTML mockups resolves, and nothing loads from
     the network (the mockups must render with the network switched off);
  3. every ``var(--token)`` used by a mockup is defined - either in the same
     file, or in ``tokens/design-tokens.json``, or in
     ``tests/allowed_undefined_tokens.txt`` with a reason;
  4. the CSV matrix and the Markdown matrix agree on headers and on the set of
     feature ids;
  5. every relative Markdown link resolves.

No check ever repairs design content: a broken reference is reported as
``file:line: message`` and the test fails with the complete list.

Run with pytest:      python3 -m pytest tests -q
Run without pytest:   python3 tests/test_design_repo.py
"""

from __future__ import annotations

import csv
import json
import re
import urllib.parse
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {
    ".git",
    ".codx",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
}

TOKENS_PATH = REPO_ROOT / "tokens" / "design-tokens.json"
ALLOWLIST_PATH = REPO_ROOT / "tests" / "allowed_undefined_tokens.txt"
CSV_MATRIX = REPO_ROOT / "03-ux" / "feature-modes-matrix.csv"
MD_MATRIX = REPO_ROOT / "03-ux" / "feature-modes-matrix.md"

# The five mockups the docs promise. Listed explicitly so a silently empty
# glob can never turn a check into a false green.
EXPECTED_MOCKUPS = [
    "playbook/index.html",
    "06-calendar/02-prototype/index.html",
    "07-chat-timeline/01-mockup/index.html",
    "08-message-header/01-mockup/index.html",
    "09-rich-links/01-mockup/index.html",
]

META_KEYS = {"$schema", "$description", "$type", "comment", "rules", "note"}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def rel(path: Path) -> str:
    return Path(path).resolve().relative_to(REPO_ROOT).as_posix()


def discover(suffix: str) -> list:
    """All files with `suffix` under the repo root, minus the control plane."""
    found = []
    for path in REPO_ROOT.rglob("*" + suffix):
        if not path.is_file():
            continue
        if SKIP_DIRS & set(path.relative_to(REPO_ROOT).parts):
            continue
        found.append(path)
    return sorted(found)


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def fail(heading: str, findings: list):
    if findings:
        raise AssertionError(heading + "\n" + "\n".join("  " + f for f in findings))


# --------------------------------------------------------------------------- #
# check 1 - JSON assets parse
# --------------------------------------------------------------------------- #
def test_every_json_asset_parses():
    """Every .json file in the repo is valid JSON (reported with line:column)."""
    paths = discover(".json")
    assert paths, "no .json asset found - the check would be vacuous"

    findings = []
    for path in paths:
        raw = path.read_text(encoding="utf-8")
        try:
            json.loads(raw)
        except json.JSONDecodeError as exc:
            findings.append(f"{rel(path)}:{exc.lineno}: {exc.msg} (column {exc.colno})")
    fail("invalid JSON asset(s):", findings)


def test_design_tokens_asset_has_required_metadata():
    """tokens/design-tokens.json exposes the metadata the docs rely on."""
    assert TOKENS_PATH.exists(), f"{rel(TOKENS_PATH)} is missing"
    data = json.loads(TOKENS_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{rel(TOKENS_PATH)}: top level must be an object"
    missing = [key for key in ("$schema", "name", "version") if key not in data]
    assert not missing, f"{rel(TOKENS_PATH)}:1: missing required key(s) {missing}"


# --------------------------------------------------------------------------- #
# check 2 - local reference integrity of the HTML mockups
# --------------------------------------------------------------------------- #
TAG_RE = re.compile(r"<(link|base|script|img|source|iframe|a)\b[^>]*>", re.IGNORECASE | re.DOTALL)
ATTR_RE = re.compile(r"""\b(href|src)\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", re.IGNORECASE)
RESOURCE_TAGS = {"link", "base", "script", "img", "source", "iframe"}
NON_LOCAL_PREFIXES = ("#", "data:", "mailto:", "tel:", "javascript:", "about:")


def _strip_quotes(value: str) -> str:
    return value.strip().strip('"').strip("'")


def _resolve_local(html_path: Path, url: str):
    """Resolve a relative URL against its file; None when it escapes the repo."""
    clean = urllib.parse.unquote(url.split("#", 1)[0].split("?", 1)[0])
    if not clean:
        return html_path
    target = (html_path.parent / clean).resolve()
    try:
        target.relative_to(REPO_ROOT)
    except ValueError:
        return None
    return target


def _html_reference_findings():
    broken, network = [], []
    for path in discover(".html"):
        text = path.read_text(encoding="utf-8")
        for tag in TAG_RE.finditer(text):
            name = tag.group(1).lower()
            line = line_of(text, tag.start())
            for attr in ATTR_RE.finditer(tag.group(0)):
                url = _strip_quotes(attr.group(2))
                if not url or url.startswith(NON_LOCAL_PREFIXES):
                    continue
                if url.startswith("//") or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
                    if name in RESOURCE_TAGS:
                        network.append(
                            f"{rel(path)}:{line}: <{name} {attr.group(1)}> loads {url} - "
                            "the mockups must render offline"
                        )
                    continue
                target = _resolve_local(path, url)
                if target is None:
                    broken.append(
                        f'{rel(path)}:{line}: reference {attr.group(1)}="{url}" escapes the repository'
                    )
                elif not target.exists():
                    broken.append(
                        f'{rel(path)}:{line}: broken local reference {attr.group(1)}="{url}" '
                        f"-> {target.relative_to(REPO_ROOT).as_posix()} does not exist"
                    )
    return broken, network


def test_mockups_have_no_broken_local_reference():
    """Every relative href/src in the HTML mockups points at an existing file."""
    broken, _ = _html_reference_findings()
    fail("broken local reference(s) in HTML mockups:", broken)


def test_mockups_load_nothing_from_the_network():
    """No HTML mockup loads a stylesheet, script, image or frame from the network."""
    _, network = _html_reference_findings()
    fail("off-repo resource(s) in HTML mockups:", network)


def test_all_expected_mockups_are_present():
    """The five documented mockups exist (guards the reference check from emptiness)."""
    present = {rel(p) for p in discover(".html")}
    missing = [m for m in EXPECTED_MOCKUPS if m not in present]
    assert not missing, f"missing mockup(s): {missing}"


# --------------------------------------------------------------------------- #
# check 3 - token coverage
# --------------------------------------------------------------------------- #
VAR_USE_RE = re.compile(r"var\(\s*--([A-Za-z0-9_-]+)")
VAR_DEF_RE = re.compile(r"--([A-Za-z0-9_-]+)\s*:")


def token_css_names() -> set:
    """CSS custom-property names derivable from tokens/design-tokens.json."""
    data = json.loads(TOKENS_PATH.read_text(encoding="utf-8"))
    names = set()

    def walk(node, trail):
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            if key in META_KEYS:
                continue
            path = trail + [key]
            names.add("-".join(path))
            names.add(key)
            walk(value, path)

    walk(data, [])
    return names


def load_token_allowlist():
    """Parse the allowlist; every entry must carry a reason."""
    entries, problems = {}, []
    if not ALLOWLIST_PATH.exists():
        return entries, [f"{rel(ALLOWLIST_PATH)}: missing allowlist file"]
    for lineno, line in enumerate(ALLOWLIST_PATH.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        name, _, reason = stripped.partition(" ")
        name, reason = name.strip(), reason.strip()
        if not name.startswith("--"):
            problems.append(
                f"tests/allowed_undefined_tokens.txt:{lineno}: '{name}' must start with '--'"
            )
            continue
        if not reason:
            problems.append(
                f"tests/allowed_undefined_tokens.txt:{lineno}: '{name}' has no reason"
            )
            continue
        entries[name[2:]] = reason
    return entries, problems


def undefined_token_findings():
    known = token_css_names()
    allowed, _ = load_token_allowlist()
    findings = []
    for path in discover(".html"):
        text = path.read_text(encoding="utf-8")
        defined_here = set(VAR_DEF_RE.findall(text))
        reported = set()
        for match in VAR_USE_RE.finditer(text):
            name = match.group(1)
            if name in defined_here or name in known or name in allowed:
                continue
            if name in reported:
                continue
            reported.add(name)
            findings.append(
                f"{rel(path)}:{line_of(text, match.start())}: var(--{name}) is never defined "
                "(not in this file, not in tokens/design-tokens.json, not in the allowlist)"
            )
    return findings


def test_every_used_css_variable_is_defined():
    """No mockup consumes a CSS custom property that nothing defines."""
    findings = undefined_token_findings()
    fail("undefined CSS variable(s):", findings)


def test_token_allowlist_entries_carry_a_reason():
    """Every allowlisted undefined token documents why it is allowed."""
    _, problems = load_token_allowlist()
    fail("allowlist problem(s):", problems)


# --------------------------------------------------------------------------- #
# check 4 - CSV / Markdown matrix consistency
# --------------------------------------------------------------------------- #
CSV_TO_MD_HEADER = {
    "Group": None,  # grouping lives in the section headings of the Markdown
    "ID": "#",
    "Entrepreneur": "E",
    "FullStackDev": "F",
    "Mobile": "M",
}
MATRIX_ID_RE = re.compile(r"^[A-Z][A-Z0-9]*-\d+$")
TABLE_SEPARATOR_RE = re.compile(r"^\s*\|[\s:|-]+\|\s*$")


def _cells(line: str) -> list:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def read_csv_matrix():
    with CSV_MATRIX.open(newline="", encoding="utf-8") as handle:
        rows = [row for row in csv.reader(handle) if any(cell.strip() for cell in row)]
    assert rows, f"{rel(CSV_MATRIX)}: empty"
    return rows[0], rows[1:]


def csv_line_of(feature_id: str) -> int:
    pattern = re.compile(r"(?:^|,)" + re.escape(feature_id) + r"(?:,|$)")
    for lineno, line in enumerate(CSV_MATRIX.read_text(encoding="utf-8").splitlines(), 1):
        if pattern.search(line):
            return lineno
    return 1


def read_md_tables():
    """(header_line, header_cells, [(line, cells), ...]) for every pipe table."""
    lines = MD_MATRIX.read_text(encoding="utf-8").splitlines()
    tables, index = [], 0
    while index < len(lines):
        header_looks_right = lines[index].lstrip().startswith("|")
        separator_follows = index + 1 < len(lines) and bool(
            TABLE_SEPARATOR_RE.match(lines[index + 1])
        )
        if not (header_looks_right and separator_follows):
            index += 1
            continue
        header = _cells(lines[index])
        body, cursor = [], index + 2
        while cursor < len(lines) and lines[cursor].lstrip().startswith("|"):
            body.append((cursor + 1, _cells(lines[cursor])))
            cursor += 1
        tables.append((index + 1, header, body))
        index = cursor
    return tables


def expected_md_header(csv_header: list) -> list:
    return [CSV_TO_MD_HEADER.get(name, name) for name in csv_header if CSV_TO_MD_HEADER.get(name, name)]


def matrix_tables(tables):
    return [t for t in tables if "Feature" in t[1] and "Verdict" in t[1]]


def test_csv_and_markdown_matrix_headers_agree():
    """Every matrix table in the Markdown uses the columns of the CSV export."""
    csv_header, _ = read_csv_matrix()
    expected = expected_md_header(csv_header)
    tables = matrix_tables(read_md_tables())
    assert tables, f"{rel(MD_MATRIX)}: no matrix table found - the check would be vacuous"

    findings = []
    for line, header, _body in tables:
        if header != expected:
            findings.append(f"{rel(MD_MATRIX)}:{line}: header {header} != CSV-derived {expected}")
    fail("matrix header mismatch(es):", findings)


def test_csv_and_markdown_matrix_rows_agree():
    """The CSV export and the Markdown tables carry exactly the same feature ids."""
    csv_header, csv_rows = read_csv_matrix()
    id_index = csv_header.index("ID")
    csv_ids = [row[id_index] for row in csv_rows]

    md_ids, md_first_line = [], {}
    for line, header, body in matrix_tables(read_md_tables()):
        if "#" not in header:
            continue
        position = header.index("#")
        for row_line, cells in body:
            if position >= len(cells):
                continue
            feature_id = cells[position]
            if MATRIX_ID_RE.match(feature_id):
                md_ids.append(feature_id)
                md_first_line.setdefault(feature_id, row_line)

    findings = []
    if len(set(csv_ids)) != len(csv_ids):
        seen, dupes = set(), set()
        for feature_id in csv_ids:
            if feature_id in seen:
                dupes.add(feature_id)
            seen.add(feature_id)
        findings += [f"{rel(CSV_MATRIX)}:{csv_line_of(f_id)}: duplicate id {f_id}" for f_id in sorted(dupes)]
    if len(set(md_ids)) != len(md_ids):
        seen, dupes = set(), set()
        for feature_id in md_ids:
            if feature_id in seen:
                dupes.add(feature_id)
            seen.add(feature_id)
        findings += [
            f"{rel(MD_MATRIX)}:{md_first_line.get(f_id, 1)}: duplicate id {f_id}"
            for f_id in sorted(dupes)
        ]

    missing = [f_id for f_id in csv_ids if f_id not in set(md_ids)]
    extra = [f_id for f_id in md_ids if f_id not in set(csv_ids)]
    findings += [
        f"{rel(CSV_MATRIX)}:{csv_line_of(f_id)}: id {f_id} is in the CSV but missing from the Markdown matrix"
        for f_id in missing
    ]
    findings += [
        f"{rel(MD_MATRIX)}:{md_first_line[f_id]}: id {f_id} is in the Markdown matrix but missing from the CSV"
        for f_id in sorted(set(extra))
    ]
    fail("matrix row mismatch(es):", findings)


# --------------------------------------------------------------------------- #
# check 5 - relative Markdown links
# --------------------------------------------------------------------------- #
MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(\s*(<[^>]+>|[^)\s]+)")


def markdown_link_findings():
    findings = []
    for path in discover(".md"):
        text = path.read_text(encoding="utf-8")
        for match in MD_LINK_RE.finditer(text):
            target = match.group(1).strip().strip("<>")
            if not target or target.startswith(("#", "mailto:", "tel:")):
                continue
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("//"):
                continue
            clean = urllib.parse.unquote(target.split("#", 1)[0].split("?", 1)[0])
            if not clean:
                continue
            resolved = (path.parent / clean).resolve()
            if not resolved.exists():
                findings.append(
                    f"{rel(path)}:{line_of(text, match.start())}: broken relative link "
                    f'"{target}" -> {clean} does not exist'
                )
    return findings


def test_relative_markdown_links_resolve():
    """Every relative link between the numbered folders points at a real file."""
    findings = markdown_link_findings()
    fail("broken relative Markdown link(s):", findings)


# --------------------------------------------------------------------------- #
# no-third-party runner (python3 tests/test_design_repo.py)
# --------------------------------------------------------------------------- #
def _run_standalone() -> int:
    import traceback

    tests = [
        (name, func)
        for name, func in sorted(globals().items())
        if name.startswith("test_") and callable(func)
    ]
    failures = 0
    for name, func in tests:
        try:
            func()
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}\n{exc}\n")
        except Exception:  # noqa: BLE001 - surfaced, never swallowed
            failures += 1
            print(f"ERROR {name}")
            traceback.print_exc()
        else:
            print(f"PASS {name}")
    print(f"\n{len(tests) - failures} passed, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_run_standalone())
