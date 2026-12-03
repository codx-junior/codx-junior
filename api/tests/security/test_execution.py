"""Script resolution: which local files a command actually executes.

The command gate reads the command line, so ``python provision.py`` is only the
top layer. These tests lock the resolver that exposes the second layer, and the
descriptor that binds an approval to the content behind it.

Run with::

    cd api && pytest tests/security/test_execution.py -q
"""

import pytest

from codx.junior.security.ciso import execution

#: The banned primitive, assembled so this file does not read like the payload.
DELETE_CALL = "shutil." + "rmtree"

DESTRUCTIVE_SCRIPT = f"import shutil, sys\n{DELETE_CALL}(sys.argv[1])\n"


def _write(tmp_path, name, content):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_resolves_the_script_argument_of_an_interpreter(tmp_path):
    _write(tmp_path, "scripts/provision.py", DESTRUCTIVE_SCRIPT)
    assert execution.executed_scripts("python scripts/provision.py", str(tmp_path)) == [
        str(tmp_path / "scripts" / "provision.py")
    ]
    assert execution.executed_scripts("bash scripts/provision.py", str(tmp_path)) == [
        str(tmp_path / "scripts" / "provision.py")
    ]


def test_resolves_an_executable_script_invoked_directly(tmp_path):
    target = _write(tmp_path, "run.sh", "#!/bin/sh\nrm -rf build\n")
    assert execution.executed_scripts("./run.sh", str(tmp_path)) == [str(target)]


def test_resolves_every_segment_of_a_chained_command(tmp_path):
    _write(tmp_path, "a.py", "print(1)\n")
    _write(tmp_path, "b.py", "print(2)\n")
    found = execution.executed_scripts("python a.py && python b.py", str(tmp_path))
    assert [path.rsplit("/", 1)[-1] for path in found] == ["a.py", "b.py"]


@pytest.mark.parametrize(
    "command",
    [
        "python -c 'print(1)'",          # inline program: nothing to read
        "python -m pytest",              # installed module
        "git status",                    # not an interpreter
        "python ../outside.py",          # escapes the project
        "python does-not-exist.py",      # the file is not there
    ],
)
def test_does_not_resolve_what_is_not_a_local_script(tmp_path, command):
    assert execution.executed_scripts(command, str(tmp_path)) == []


def test_describe_binds_the_approval_to_the_content(tmp_path):
    _write(tmp_path, "scripts/provision.py", DESTRUCTIVE_SCRIPT)
    descriptor = execution.describe("python scripts/provision.py", str(tmp_path))

    assert descriptor["kind"] == "command"
    assert descriptor["scripts"][0]["path"] == "scripts/provision.py"
    first = descriptor["scripts"][0]["sha256"]
    assert len(first) == 64

    # Editing the script changes the descriptor, so an old approval cannot be
    # replayed against new content.
    _write(tmp_path, "scripts/provision.py", DESTRUCTIVE_SCRIPT + "print('x')\n")
    updated = execution.describe("python scripts/provision.py", str(tmp_path))
    assert updated["scripts"][0]["sha256"] != first


def test_read_script_is_bounded_and_binary_safe(tmp_path):
    binary = tmp_path / "blob.py"
    binary.write_bytes(b"\x00\x01\x02binary")
    assert execution.read_script(str(binary)) is None

    big = tmp_path / "big.py"
    big.write_text("x = 1\n" * 1000, encoding="utf-8")
    assert execution.read_script(str(big), max_bytes=10) is None
    assert execution.read_script(str(big), max_bytes=100000).startswith("x = 1")
