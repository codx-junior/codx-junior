#!/usr/bin/env bash
# =============================================================================
# scripts/clean_scratch.sh — keep build/test scratch OUT of a checkout
#
# WHY THIS EXISTS
#   A dev instance bind-mounts the checkout, and the host works in the same
#   folder. Every `pytest` run, every probe and every tool that drops a temp
#   file leaves it in the repo: tmp/, .tmp/, __pycache__/, .pytest_cache/,
#   .coverage, a coredump. They are gitignored, so `git status` stays clean and
#   nobody notices until the folder is 2 GB of noise in an editor, a backup or a
#   `du`. This script reports them and, with --apply, moves them to a sibling
#   folder outside the checkout (or deletes them with --delete).
#
# WHAT IS NEVER TOUCHED
#   .git, node_modules/ (installed dependencies), api/.venv/ (the venv the test
#   commands use), anything under .codx/ (runtime state: tasks, chats, logs) and
#   every tracked source file. Only known scratch names are candidates.
#
# Usage:
#   scripts/clean_scratch.sh [--root PATH] [--dest PATH] [--apply|--dry-run]
#                            [--delete] [--quiet]
#
#   --root PATH    checkout to inspect            (default: this repo)
#   --dest PATH    where scratch is moved to      (default: <root>/../codx-junior-scratch)
#   --apply        actually move/delete           (default: report only)
#   --delete       with --apply, delete instead of moving (not reversible)
#   --quiet        only the summary line
#
# Exit codes: 0 nothing to do or the action succeeded, 1 a move/delete failed,
# 2 bad usage.
#
# Examples:
#   scripts/clean_scratch.sh                     # what is there, with sizes
#   scripts/clean_scratch.sh --apply             # move it next to the repo
#   scripts/clean_scratch.sh --apply --delete    # delete it
# =============================================================================
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
ROOT="$(cd "${HERE}/.." && pwd -P)"
DEST=""
APPLY=0
DELETE=0
QUIET=0

die() { printf 'clean_scratch: %s\n' "$*" >&2; exit 2; }

while [[ $# -gt 0 ]]; do
    case "$1" in
        --root)   [[ -n "${2:-}" ]] || die "--root needs a value"; ROOT="$2"; shift 2 ;;
        --dest)   [[ -n "${2:-}" ]] || die "--dest needs a value"; DEST="$2"; shift 2 ;;
        --apply)  APPLY=1; shift ;;
        --dry-run) APPLY=0; shift ;;
        --delete) DELETE=1; APPLY=1; shift ;;
        --quiet)  QUIET=1; shift ;;
        -h|--help) sed -n '2,44p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) die "unknown option: $1 (see --help)" ;;
    esac
done

[[ -d "$ROOT" ]] || die "not a directory: $ROOT"
ROOT="$(cd "$ROOT" && pwd -P)"
case "$ROOT" in
    /|/home|/root|/usr|/etc|/var|/tmp) die "refusing to clean ${ROOT}" ;;
esac

DEST="${DEST:-$(dirname "$ROOT")/codx-junior-scratch}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TARGET="${DEST}/${STAMP}"

# Resolve DEST without requiring it to exist yet.
DEST_ABS="$(cd "$(dirname "$DEST")" 2>/dev/null && pwd -P || true)/$(basename "$DEST")"
case "${DEST_ABS}/" in
    "${ROOT}/"*) die "--dest must be OUTSIDE --root (${ROOT})" ;;
esac

# --- candidates ---------------------------------------------------------------
# Top-level names that are scratch by convention, then the per-directory caches
# one level down, then __pycache__ at any depth.
TOP_LEVEL=(tmp .tmp .pytest_cache .ruff_cache .mypy_cache .coverage coverage.xml core
           tmp_effort_probe.json)
# `tmp*-docker` is the socket-style name .NET/CLI tools leave behind; the pytest
# `pytest-of-<user>` trees are per-session test instances.
TOP_GLOBS=('pytest-of-*' 'tmp*-docker')
NESTED=('*/tmp' '*/.tmp' '*/.pytest_cache' '*/.ruff_cache' '*/.mypy_cache')

is_protected() {
    local rel="$1"
    case "/${rel}/" in
        */.git/*|*/node_modules/*|*/.venv/*|*/.codx/*|*/dev/node_modules/*) return 0 ;;
    esac
    return 1
}

CANDIDATES=()
add_candidate() {
    local rel="$1"
    [[ -n "$rel" ]] || return 0
    is_protected "$rel" && return 0
    [[ -e "${ROOT}/${rel}" || -L "${ROOT}/${rel}" ]] || return 0
    CANDIDATES+=("$rel")
}

for name in "${TOP_LEVEL[@]}"; do add_candidate "$name"; done
for glob in "${TOP_GLOBS[@]}"; do
    for path in "${ROOT}"/${glob}; do
        [[ -e "$path" ]] || continue
        add_candidate "${path#"${ROOT}"/}"
    done
done
for glob in "${NESTED[@]}"; do
    for path in "${ROOT}"/${glob}; do
        [[ -e "$path" ]] || continue
        add_candidate "${path#"${ROOT}"/}"
    done
done
# __pycache__ anywhere, but never inside a dependency tree.
while IFS= read -r path; do
    add_candidate "${path#"${ROOT}"/}"
done < <(find "$ROOT" -type d -name '__pycache__' \
            -not -path '*/.git/*' -not -path '*/node_modules/*' \
            -not -path '*/.venv/*' -not -path '*/.codx/*' 2>/dev/null)

# Drop a candidate that lives INSIDE another one: moving `tmp/` takes its
# `__pycache__` with it, and a later move of the child would fail (the parent is
# gone). Shortest path first, so the parent is always seen before its children.
PRUNED=()
while IFS= read -r rel; do
    [[ -n "$rel" ]] || continue
    nested=0
    for kept in "${PRUNED[@]+"${PRUNED[@]}"}"; do
        case "${rel}/" in "${kept}/"*) nested=1; break ;; esac
    done
    [[ "$nested" == "1" ]] || PRUNED+=("$rel")
done < <(printf '%s\n' "${CANDIDATES[@]+"${CANDIDATES[@]}"}" | awk '{ print length($0) "\t" $0 }' | sort -n | cut -f2-)
CANDIDATES=("${PRUNED[@]+"${PRUNED[@]}"}")

# --- report -------------------------------------------------------------------
size_kb() { du -sk "$1" 2>/dev/null | awk '{print $1}'; }
human() {
    if command -v numfmt >/dev/null 2>&1; then
        numfmt --to=iec --suffix=B --format='%.1f' "$(( $1 * 1024 ))" 2>/dev/null \
            || printf '%sK' "$1"
    else
        printf '%sK' "$1"
    fi
}

TOTAL_KB=0
FOUND=0
for rel in "${CANDIDATES[@]+"${CANDIDATES[@]}"}"; do
    kb="$(size_kb "${ROOT}/${rel}")"; kb="${kb:-0}"
    TOTAL_KB=$((TOTAL_KB + kb))
    FOUND=$((FOUND + 1))
    [[ "$QUIET" == "1" ]] && continue
    printf '  %-42s %s\n' "$rel" "$(human "$kb")"
done

if [[ "$FOUND" -eq 0 ]]; then
    printf 'clean_scratch: nothing to clean in %s\n' "$ROOT"
    exit 0
fi

if [[ "$APPLY" != "1" ]]; then
    printf '\nclean_scratch: %s item(s), %s in %s\n' "$FOUND" "$(human "$TOTAL_KB")" "$ROOT"
    printf 'clean_scratch: report only. Re-run with --apply to move them to %s\n' "$TARGET"
    exit 0
fi

if [[ "$DELETE" == "1" ]]; then
    printf '\nclean_scratch: deleting %s item(s), %s\n' "$FOUND" "$(human "$TOTAL_KB")"
else
    printf '\nclean_scratch: moving %s item(s), %s -> %s\n' "$FOUND" "$(human "$TOTAL_KB")" "$TARGET"
    mkdir -p "$TARGET" || die "cannot create ${TARGET}"
fi

FAILED=0
for rel in "${CANDIDATES[@]}"; do
    src="${ROOT}/${rel}"
    if [[ "$DELETE" == "1" ]]; then
        rm -rf -- "$src" 2>/dev/null || { printf '  FAILED to delete %s\n' "$rel" >&2; FAILED=$((FAILED + 1)); }
        continue
    fi
    dst="${TARGET}/${rel}"
    mkdir -p "$(dirname "$dst")" 2>/dev/null || true
    mv -- "$src" "$dst" 2>/dev/null \
        || { printf '  FAILED to move %s\n' "$rel" >&2; FAILED=$((FAILED + 1)); }
done

if [[ "$FAILED" -gt 0 ]]; then
    printf 'clean_scratch: %s item(s) could not be cleaned\n' "$FAILED" >&2
    exit 1
fi

if [[ "$DELETE" == "1" ]]; then
    printf 'clean_scratch: done, %s reclaimed\n' "$(human "$TOTAL_KB")"
else
    printf 'clean_scratch: done, %s is now outside the checkout\n' "$TARGET"
fi
