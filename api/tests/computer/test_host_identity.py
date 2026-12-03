"""
Phase 2 of the identity rule: the API itself runs as the host identity.

These tests execute the REAL scripts (bash) and read the REAL deployment files,
because the failure they prevent is precisely "the layers disagree": the API
ran as root while the spaces and the host folders used another pair of numbers,
and every start paid a recursive chown (17 minutes for ``/app/vscodium-web``).
"""

import os
import shutil
import socket
import subprocess
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from codx.junior.computer import identity

ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)
SCRIPTS = os.path.join(ROOT, "scripts")
DEMO = os.path.join(ROOT, "codx-junior-installer", "demo")

IDENTITY_VARS = (
    "CODX_UID",
    "CODX_GID",
    "CODX_DEFAULT_UID",
    "CODX_DEFAULT_GID",
    "CODX_FIX_APPLY",
    "CODX_COMPUTER_UID",
    "CODX_COMPUTER_GID",
)

requires_root = pytest.mark.skipif(
    os.geteuid() != 0, reason="chown needs root (the API entrypoint runs as root)"
)


def _env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in IDENTITY_VARS}
    env.update({k: str(v) for k, v in extra.items()})
    return env


def _bash(code, **extra):
    return subprocess.run(
        ["bash", "-c", code], capture_output=True, text=True, env=_env(**extra)
    )


def _resolve(*paths, **extra):
    quoted = " ".join("'%s'" % p for p in paths)
    out = _bash(
        "source '%s/identity.sh'; codx_identity_resolve %s" % (SCRIPTS, quoted), **extra
    )
    assert out.returncode == 0, out.stderr
    uid, gid = out.stdout.split()
    return int(uid), int(gid)


def _read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as handle:
        return handle.read()


def _owned(tmp_path, uid, gid):
    path = tmp_path / ("owned_%s_%s" % (uid, gid))
    path.mkdir(exist_ok=True)
    os.chown(path, uid, gid)
    return str(path)


# ---------------------------------------------------------------------------
# the resolver (scripts/identity.sh — the bash mirror of identity.py)
# ---------------------------------------------------------------------------
def test_the_default_identity_is_the_standard_first_user(tmp_path):
    assert _resolve(str(tmp_path)) == (1000, 1000)


def test_an_explicit_identity_wins(tmp_path):
    assert _resolve(str(tmp_path), CODX_UID=1500, CODX_GID=1600) == (1500, 1600)


def test_a_missing_group_falls_back_to_the_default_one(tmp_path):
    """CODX_UID alone must not produce group 0."""
    assert _resolve(str(tmp_path), CODX_UID=1500) == (1500, 1000)


@requires_root
def test_the_folder_owner_does_not_decide_the_identity(tmp_path):
    """
    The standard is 1000:1000 for every image we run (Kasmweb kasm-user,
    LinuxServer PUID/PGID templates, vscode/dev, DSH harness).  A host whose
    folders belong to another uid is migrated to it instead.
    """
    assert _resolve(_owned(tmp_path, 1001, 1000)) == (1000, 1000)


@requires_root
def test_group_zero_is_never_propagated(tmp_path):
    assert _resolve(_owned(tmp_path, 1001, 0)) == (1000, 1000)
    assert _resolve(str(tmp_path), CODX_UID=1001, CODX_GID=0) == (1001, 1000)


def test_the_python_resolver_uses_the_container_identity(monkeypatch, tmp_path):
    """A root API inside the image reuses CODX_UID/CODX_GID from the container."""
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(identity.CONTAINER_UID_ENV, "1001")
    monkeypatch.setenv(identity.CONTAINER_GID_ENV, "1000")

    class _Root:
        environ = os.environ
        stat = staticmethod(os.stat)

        @staticmethod
        def getuid():
            return 0

        @staticmethod
        def getgid():
            return 0

    monkeypatch.setattr(identity, "os", _Root)
    assert identity.resolve_user([str(tmp_path)]) == (1001, 1000)

    # an explicit operator pin still wins over the container identity
    monkeypatch.setenv(identity.UID_ENV, "1500")
    assert identity.resolve_user([str(tmp_path)]) == (1500, 1000)


def test_the_python_resolver_reports_the_same_pair_as_the_shell(monkeypatch, tmp_path):
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(identity.CONTAINER_UID_ENV, "1500")
    monkeypatch.setenv(identity.CONTAINER_GID_ENV, "1600")

    class _Root:
        environ = os.environ
        stat = staticmethod(os.stat)

        @staticmethod
        def getuid():
            return 0

        @staticmethod
        def getgid():
            return 0

    monkeypatch.setattr(identity, "os", _Root)
    assert identity.resolve_user([str(tmp_path)]) == _resolve(
        str(tmp_path), CODX_UID=1500, CODX_GID=1600
    )


# ---------------------------------------------------------------------------
# the migration script (scripts/fix_permissions.sh)
# ---------------------------------------------------------------------------
@requires_root
def test_the_migration_is_a_dry_run_by_default(tmp_path):
    target = _owned(tmp_path, 0, 0)
    out = _bash("bash '%s/fix_permissions.sh' '%s'" % (SCRIPTS, target))
    assert out.returncode == 0, out.stderr
    assert "dry 1000:1000" in out.stdout
    assert os.stat(target).st_uid == 0, "a dry run must not chown anything"


@requires_root
def test_the_migration_applies_and_is_idempotent(tmp_path):
    target = _owned(tmp_path, 0, 0)
    out = _bash("bash '%s/fix_permissions.sh' --apply '%s'" % (SCRIPTS, target))
    assert out.returncode == 0, out.stderr
    assert "chown 1000:1000" in out.stdout
    assert os.stat(target).st_uid == 1000 and os.stat(target).st_gid == 1000

    again = _bash("bash '%s/fix_permissions.sh' --apply '%s'" % (SCRIPTS, target))
    assert "ok 1000:1000" in again.stdout
    assert "chown " not in again.stdout, "a correct tree costs one stat(), no chown"


# ---------------------------------------------------------------------------
# the deployment files that have to agree
# ---------------------------------------------------------------------------
def test_the_entrypoint_drops_root_and_never_reowns_the_image():
    entrypoint = _read(DEMO, "entrypoint.sh")
    assert "setpriv" in entrypoint and "--reuid" in entrypoint
    assert "identity.sh" in entrypoint, "one resolver, not a second opinion"
    assert "CODX_RUN_AS_ROOT" not in entrypoint, "root is never a runtime mode"
    assert "codx_identity_claim" in entrypoint, "the folders are claimed on every start"
    assert "API_VENV" not in entrypoint, "the venv is never re-owned at start"
    claim_call = entrypoint.split("codx_identity_claim", 1)[1]
    assert "/app" not in claim_call, "the image tree stays root-owned and read-only"


# ---------------------------------------------------------------------------
# the start script claims the data folders (recursive chown to 1000:1000)
# ---------------------------------------------------------------------------
@requires_root
def test_the_start_script_claims_the_projects_folder_recursively(tmp_path):
    projects = tmp_path / "projects"
    nested = projects / "demo" / "src"
    nested.mkdir(parents=True)
    (nested / "file.txt").write_text("x", encoding="utf-8")
    os.chown(projects, 0, 0)
    os.chown(nested, 0, 0)

    out = _bash("source '%s/identity.sh'; codx_identity_claim '%s'" % (SCRIPTS, projects))
    assert out.returncode == 0, out.stderr
    assert "chown 1000:1000" in out.stdout
    for path in (projects, projects / "demo", nested, nested / "file.txt"):
        st = os.stat(path)
        assert (st.st_uid, st.st_gid) == (1000, 1000), "%s was not claimed" % (path,)

    again = _bash("source '%s/identity.sh'; codx_identity_claim '%s'" % (SCRIPTS, projects))
    assert "ok 1000:1000" in again.stdout
    assert "chown " not in again.stdout, "a correct tree costs one stat(), no chown"


@requires_root
def test_a_nested_owner_the_top_level_did_not_reveal_is_repaired(tmp_path):
    """The projects root can be right while a project inside is still root's."""
    projects = tmp_path / "projects"
    stray = projects / "demo"
    stray.mkdir(parents=True)
    os.chown(projects, 1000, 1000)
    os.chown(stray, 0, 0)

    out = _bash("source '%s/identity.sh'; codx_identity_claim '%s'" % (SCRIPTS, projects))
    assert "deep 1000:1000" in out.stdout, out.stderr
    assert (os.stat(stray).st_uid, os.stat(stray).st_gid) == (1000, 1000)


def test_the_runtime_identity_can_only_sudo_to_fix_ownership():
    out = _bash("source '%s/identity.sh'; codx_identity_sudoers codx-junior" % SCRIPTS)
    rule = out.stdout
    assert "NOPASSWD" in rule
    assert "ALL=(root) NOPASSWD: /usr/bin/chown" in rule
    assert "(root) ALL" not in rule, "no general root escalation"
    assert "!requiretty" in rule
    assert "/usr/local/bin/codx-fix-permissions" in rule


def test_a_non_root_start_escalates_through_sudo(tmp_path):
    """Started with --user, the start script still claims the folders."""
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "id").write_text("#!/bin/sh\necho 1000\n", encoding="utf-8")
    (fake / "sudo").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    for name in ("id", "sudo"):
        os.chmod(fake / name, 0o755)
    out = _bash(
        "export PATH='%s':$PATH; source '%s/identity.sh'; codx_identity_sudo"
        % (fake, SCRIPTS)
    )
    assert out.stdout.strip() == "sudo -n", out.stderr


def test_the_image_grants_the_escalation_and_its_wrapper():
    dockerfile = _read(DEMO, "Dockerfile")
    assert "sudo \\" in dockerfile, "sudo is what makes the late repair possible"
    assert "/usr/local/bin/codx-fix-permissions" in dockerfile
    assert "/etc/sudoers.d" in dockerfile
    assert "CODX_RUN_AS_ROOT" not in dockerfile, "root is not a runtime mode"


def test_the_image_creates_the_identity_and_can_drop_privileges():
    dockerfile = _read(DEMO, "Dockerfile")
    assert "ARG CODX_UID=1000" in dockerfile and "ARG CODX_GID=1000" in dockerfile
    assert "useradd --uid" in dockerfile
    assert "setpriv --version" in dockerfile, "the entrypoint needs setpriv in the image"
    # The ARG stays a build default; it is deliberately NOT an ENV, because an
    # ENV is an explicit pin in the resolver and would shadow the host folders
    # (see test_the_image_does_not_bake_the_identity_as_an_env).
    # created after the venv: changing the identity must not rebuild torch/TeX
    assert dockerfile.index("ARG CODX_UID") > dockerfile.index("install \"browser-use")


def test_the_entrypoint_is_executable_in_the_checkout():
    # The image chmods it, but the dev stack copies/mounts it from the checkout:
    # a 644 entrypoint makes tini fail with EACCES and the container never boots.
    path = os.path.join(DEMO, "entrypoint.sh")
    assert os.access(path, os.X_OK), "entrypoint.sh must be executable in the repo"


def test_the_entrypoint_claims_the_folders_the_api_writes():
    entrypoint = _read(DEMO, "entrypoint.sh")
    claimed = entrypoint.split("CLAIM_PATHS=(", 1)[1].split(")", 1)[0]
    # Root-owned by the image, written by the API once root is dropped.
    assert "CODX_JUNIOR_PROJECTS_PATH" in claimed, "the projects folder is claimed"
    assert "CODX_JUNIOR_RUNTIME_PATH" in claimed
    assert "PYTHONPYCACHEPREFIX" in claimed
    assert "/app" not in claimed, "the image tree stays root-owned and read-only"
    assert "CODX_JUNIOR_RUNTIME_PATH" in entrypoint.split("mkdir -p", 1)[1]
    dockerfile = _read(DEMO, "Dockerfile")
    assert "/home/codx-junior/.pycache" in dockerfile
    assert "/home/codx-junior/.codx-junior-runtime" in dockerfile


def test_the_dev_image_does_not_inherit_the_published_entrypoint():
    # :dev is built FROM a published :latest, whose baked entrypoint may predate
    # the identity work. A dev rebuild must carry the checkout's entrypoint.
    dev = _read(DEMO, "Dockerfile.dev")
    assert (
        "COPY codx-junior-installer/demo/entrypoint.sh "
        "/usr/local/bin/codx-junior-entrypoint.sh"
    ) in dev, "the dev build must not inherit the published entrypoint"


def test_nginx_writes_only_where_the_identity_can():
    nginx = _read(DEMO, "nginx.conf")
    assert "pid /tmp/codx-junior/nginx.pid;" in nginx
    assert "/run/nginx.pid" not in nginx, "/run is root-owned tmpfs"
    for temp in ("body", "proxy", "fastcgi", "uwsgi", "scgi"):
        assert "temp_path /tmp/codx-junior/%s;" % temp in nginx


def test_the_compose_file_passes_the_identity():
    import yaml

    compose = yaml.safe_load(
        _read(ROOT, "codx-junior-installer", "runtime", "docker-compose.yaml")
    )
    env = compose["services"]["codx-junior"]["environment"]
    assert env["CODX_UID"] == "${CODX_UID:-1000}"
    assert env["CODX_GID"] == "${CODX_GID:-1000}"


def test_the_installer_uses_the_standard_identity():
    installer = _read(ROOT, "codx-junior-installer", "install.sh")
    assert "host_identity()" in installer
    assert '"CODX_UID=$(identity_uid)"' in installer
    assert 'set_env_var CODX_UID "$(identity_uid)"' in installer
    assert 'chown "$(identity_uid):$(identity_gid)"' in installer
    # the default is the stack standard, not the folder owner
    assert "printf '%s %s\\n' 1000 1000" in installer


def test_no_layer_derives_the_identity_from_the_folder_owner():
    """One rule everywhere: pin, else 1000:1000, and migrate the folders."""
    entrypoint = _read(DEMO, "entrypoint.sh")
    assert "owner of the mounted folders" not in entrypoint
    installer = _read(ROOT, "codx-junior-installer", "install.sh")
    start = installer.index("host_identity() {")
    body = installer[start:installer.index("identity_uid() {", start)]
    assert "stat -c '%u'" not in body


# ---------------------------------------------------------------------------
# the web server really starts as a non-root user
# ---------------------------------------------------------------------------
@requires_root
@pytest.mark.skipif(
    not os.path.exists("/usr/sbin/nginx") and not subprocess.run(
        ["bash", "-c", "command -v nginx"], capture_output=True
    ).stdout,
    reason="nginx is not installed here",
)
def test_the_web_server_starts_as_a_non_root_user(tmp_path):
    """
    Measured: nginx refuses to start as a non-root user while its pid and temp
    paths live in /run and /var/lib/nginx (root owned). The shipped config puts
    them under the runtime folder, so this is the regression guard.
    """
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    # pytest's tmp_path parents are root-only (0700): nginx as uid 1000 cannot
    # even open the config. Use a private /tmp folder with the container layout:
    # traversable, and the runtime folder owned by the identity.
    base = tempfile.mkdtemp(prefix="cxj-nginx-")
    os.chmod(base, 0o755)
    run = os.path.join(base, "run")
    os.makedirs(run)
    os.chown(run, 1000, 1000)

    config = _read(DEMO, "nginx.conf")
    config = config.replace("/tmp/codx-junior", str(run)).replace(
        "/var/log/codx-junior-supervisor", str(run)
    )
    config = config.replace("listen 19981;", "listen %d;" % port)
    conf = os.path.join(run, "nginx.conf")
    with open(conf, "w", encoding="utf-8") as handle:
        handle.write(config)
    os.chmod(conf, 0o644)
    started = subprocess.run(
        [
            "setpriv",
            "--reuid=1000",
            "--regid=1000",
            "--clear-groups",
            "nginx",
            "-c",
            str(conf),
        ],
        capture_output=True,
        text=True,
    )
    try:
        assert started.returncode == 0, started.stderr
        assert os.stat(os.path.join(run, "nginx.pid")).st_uid == 1000
        body = subprocess.run(
            ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "http://127.0.0.1:%d/" % port],
            capture_output=True,
            text=True,
        ).stdout
        assert body.startswith(("2", "3", "4")), "nginx did not answer as uid 1000"
    finally:
        subprocess.run(
            ["setpriv", "--reuid=1000", "--regid=1000", "--clear-groups",
             "nginx", "-c", str(conf), "-s", "stop"],
            capture_output=True,
        )
        shutil.rmtree(base, ignore_errors=True)


# ---------------------------------------------------------------------------
# the resolved identity must be a NAMED user, not a bare number
# ---------------------------------------------------------------------------
def _fake_idtools(tmp_path, known_uid=None, known_gid=None):
    """A PATH with recording getent/groupadd/useradd, so the real bash runs."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    calls = tmp_path / "calls.log"
    script = '''#!/bin/bash
name="$(basename "$0")"
echo "${name} $*" >> "${CALLS}"
if [ "${name}" = "getent" ]; then
    if [ "$1" = "group" ] && [ -n "${KNOWN_GID}" ] && [ "$2" = "${KNOWN_GID}" ]; then
        echo "codx-junior:x:$2:"; exit 0
    fi
    if [ "$1" = "passwd" ] && [ -n "${KNOWN_UID}" ] && [ "$2" = "${KNOWN_UID}" ]; then
        echo "codx-junior:x:$2:1000::/home/codx-junior:/bin/bash"; exit 0
    fi
    exit 1
fi
exit 0
'''
    for tool in ("getent", "groupadd", "useradd"):
        path = bindir / tool
        path.write_text(script)
        path.chmod(0o755)
    return bindir, calls, {
        "CALLS": str(calls),
        "KNOWN_UID": str(known_uid or ""),
        "KNOWN_GID": str(known_gid or ""),
    }


def _ensure_passwd(tmp_path, known_uid=None, known_gid=None):
    bindir, calls, extra = _fake_idtools(tmp_path, known_uid, known_gid)
    out = _bash(
        "source '%s/identity.sh'; codx_identity_ensure_passwd 1001 1000" % SCRIPTS,
        PATH="%s:%s" % (bindir, os.environ.get("PATH", "")),
        **extra,
    )
    assert out.returncode == 0, out.stderr
    return out, calls.read_text()


def test_the_resolved_identity_is_registered_when_the_image_does_not_know_it(tmp_path):
    """
    Measured: the image creates the user for its BUILD-TIME CODX_UID (1000) while
    this host resolves 1001, so setpriv would drop to uid=1001(UNKNOWN) and git,
    ssh and `whoami` would misbehave. The entrypoint registers the real one.
    """
    out, log = _ensure_passwd(tmp_path)
    assert out.stdout.strip() == "codx-junior"
    assert "groupadd --gid 1000 codx-junior" in log
    assert "useradd --uid 1001 --gid 1000" in log


def test_an_identity_the_image_already_knows_is_not_duplicated(tmp_path):
    out, log = _ensure_passwd(tmp_path, known_uid=1001, known_gid=1000)
    assert out.stdout.strip() == "codx-junior"
    assert "useradd" not in log
    assert "groupadd" not in log


def test_the_entrypoint_registers_the_identity_before_dropping_root():
    entrypoint = _read(DEMO, "entrypoint.sh")
    assert "codx_identity_ensure_passwd" in entrypoint
    assert entrypoint.index("codx_identity_ensure_passwd") < entrypoint.index("exec setpriv")


def test_the_image_does_not_bake_the_identity_as_an_env():
    """
    An ENV is an explicit pin in the resolver (step 1): baking the build default
    1000 would shadow the owner of the host folders (1001 here) and put the API
    back on a different identity than the spaces and the files.
    """
    dockerfile = _read(DEMO, "Dockerfile")
    assert "ARG CODX_UID=1000" in dockerfile
    assert "ENV CODX_UID=" not in dockerfile
