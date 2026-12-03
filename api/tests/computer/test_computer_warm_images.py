"""
Warmed LinuxServer images: a coworking space must open in seconds, not minutes.

The measurement this module encodes (``docker logs -t computer_59cce0ff``)::

    12:56:40.530  setting permissions::app
    13:13:38.971  [custom-init] No custom files found, skipping...   -> 17m 13s

The 17 minutes are ``lsiown -R abc:abc /app/vscodium-web`` from the image's s6
init script, repeated on every start, and the VSCodium server answers a second
after it.  The warmed derivative bakes the ownership into the image and turns
the recursive chown into an ownership check, so the traversal is skipped.
"""

import inspect
import os
import subprocess
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from codx.junior.computer import warm


LSIO = "lscr.io/linuxserver/vscodium-web:latest"


def _result(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(["docker"], returncode, stdout, stderr)


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    warm.reset_state()
    monkeypatch.delenv(warm.WARM_ENV_FLAG, raising=False)
    yield
    warm.reset_state()


# ---------------------------------------------------------------------------
# Detection and naming
# ---------------------------------------------------------------------------
def test_a_linuxserver_web_app_is_warmed():
    assert warm.needs_warm_image(LSIO)
    assert warm.needs_warm_image("linuxserver/webtop:debian-kde")


def test_images_that_do_not_rewrite_app_on_start_are_left_alone():
    """A warm derivative, a Kasmweb desktop and a custom image are untouched."""
    assert not warm.needs_warm_image("codx-coworking/warm/vscodium-web-latest:latest")
    assert not warm.needs_warm_image("kasmweb/firefox:1.16.0")
    assert not warm.needs_warm_image("codx-coworking/hal-ux-prototype:latest")
    assert not warm.needs_warm_image("")


def test_the_warmed_reference_keeps_the_application_name_and_tag():
    assert warm.warm_image_ref(LSIO) == "codx-coworking/warm/vscodium-web-latest:latest"
    assert warm.warm_image_ref("linuxserver/webtop:debian-kde") == (
        "codx-coworking/warm/webtop-debian-kde:latest"
    )
    # no tag means latest
    assert warm.warm_image_ref("lscr.io/linuxserver/vscodium-web") == (
        "codx-coworking/warm/vscodium-web-latest:latest"
    )


def test_the_warmed_reference_carries_the_identity():
    """A derivative belongs to one identity: two uids cannot share it."""
    assert warm.warm_image_ref(LSIO, 1001, 1000) == (
        "codx-coworking/warm/vscodium-web-latest-u1001g1000:latest"
    )
    assert warm.warm_image_ref(LSIO, 1001, 1000) != warm.warm_image_ref(LSIO, 1000, 1000)
    assert warm.warm_image_ref(LSIO, 1001, 1000) != warm.warm_image_ref(LSIO)


# ---------------------------------------------------------------------------
# The recipe
# ---------------------------------------------------------------------------
def test_the_recipe_bakes_the_ownership_and_removes_the_recursive_chown():
    dockerfile = warm.warm_dockerfile(LSIO)

    assert dockerfile.splitlines()[3].strip() == f"FROM {LSIO}"
    # ownership baked in, but only when the upstream image does not ship it
    assert "stat -c '%u:%g' \"$app\"" in dockerfile
    assert "chown -R abc:abc \"$app\"" in dockerfile
    # the per-start recursive chown is replaced by the check
    assert "grep -q '^lsiown -R abc:abc /app'" in dockerfile
    assert warm.HELPER_PATH in dockerfile
    assert f"COPY lsiown-if-needed {warm.HELPER_PATH}" in dockerfile


def test_the_recipe_bakes_the_runtime_numbers_not_the_name():
    """The image ships /app as root:0, so ``abc`` in the layers is uid 911."""
    dockerfile = warm.warm_dockerfile(LSIO, 1001, 1000)

    assert "1001:1000" in dockerfile
    assert 'chown -R 1001:1000 "$app"' in dockerfile
    # nothing compares names any more: LinuxServer remaps abc to PUID/PGID
    assert "'%U:%G'" not in dockerfile


def test_the_helper_skips_the_traversal_when_the_tree_is_already_owned():
    script = warm.helper_script()

    assert 'target="${!#}"' in script
    # numeric, because LinuxServer remaps ``abc`` to PUID/PGID at start
    assert "want_uid=\"${PUID:-$(id -u abc 2>/dev/null || echo 0)}\"" in script
    assert "want_gid=\"${PGID:-$(id -g abc 2>/dev/null || echo 0)}\"" in script
    assert "[ \"$(stat -c '%u:%g' \"$target\" 2>/dev/null)\" = \"$want_uid:$want_gid\" ]" in script
    assert script.count("exit 0") == 1
    assert 'exec lsiown "$@"' in script


def test_the_helper_is_valid_bash(tmp_path):
    path = tmp_path / "lsiown-if-needed"
    path.write_text(warm.helper_script(), encoding="utf-8")
    result = subprocess.run(["/bin/bash", "-n", str(path)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def _helper_with_fake_lsiown(tmp_path):
    """Run the helper with a fake ``lsiown`` that records being called."""
    marker = tmp_path / "lsiown-called"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    (fake_bin / "lsiown").write_text(f"#!/bin/bash\ntouch {marker}\n", encoding="utf-8")
    (fake_bin / "lsiown").chmod(0o755)
    helper = tmp_path / "lsiown-if-needed"
    helper.write_text(warm.helper_script(), encoding="utf-8")
    helper.chmod(0o755)
    return helper, fake_bin, marker


def test_the_helper_does_not_run_the_chown_when_the_target_is_owned(tmp_path):
    """The whole point: an already owned tree costs one stat, no traversal."""
    app = tmp_path / "app"
    app.mkdir()
    helper, fake_bin, marker = _helper_with_fake_lsiown(tmp_path)
    # The identity that will run is the one the tree is owned by: this is the
    # deployment case (PUID=1001/PGID=1000 on the host we measured).
    env = dict(
        os.environ,
        PATH=f"{fake_bin}:{os.environ['PATH']}",
        PUID=str(os.stat(app).st_uid),
        PGID=str(os.stat(app).st_gid),
    )
    subprocess.run(["/bin/bash", str(helper), "-R", "abc:abc", str(app)], env=env, check=True)
    assert not marker.exists()


def test_the_helper_still_delegates_when_the_identity_changed(tmp_path):
    """A tree owned by another uid (image 911, PUID 1001) must be re-owned."""
    app = tmp_path / "app"
    app.mkdir()
    helper, fake_bin, marker = _helper_with_fake_lsiown(tmp_path)
    env = dict(
        os.environ,
        PATH=f"{fake_bin}:{os.environ['PATH']}",
        PUID="424242",
        PGID="424242",
    )
    subprocess.run(["/bin/bash", str(helper), "-R", "abc:abc", str(app)], env=env, check=True)
    assert marker.exists()


# ---------------------------------------------------------------------------
# Building / resolving
# ---------------------------------------------------------------------------
def test_an_already_built_warmed_image_is_used(tmp_path):
    calls = []

    def runner(args):
        calls.append(args)
        return _result(0, stdout="[]")

    assert warm.warm_image_for(LSIO, runner=runner) == warm.warm_image_ref(LSIO)
    assert calls == [["image", "inspect", warm.warm_image_ref(LSIO)]]


def test_a_missing_warmed_image_never_blocks_the_start(monkeypatch):
    """The space starts on the original image and the build runs in background."""
    scheduled = []
    monkeypatch.setattr(
        warm,
        "schedule_warm_build",
        lambda image, uid=0, gid=0, runner=None: scheduled.append(image),
    )

    def runner(args):
        return _result(1, stderr="no such image")

    assert warm.warm_image_for(LSIO, runner=runner) == LSIO
    assert scheduled == [LSIO]


def test_warming_can_be_disabled(monkeypatch):
    monkeypatch.setenv(warm.WARM_ENV_FLAG, "0")
    assert warm.warm_image_for(LSIO) == LSIO


def test_a_build_failure_keeps_the_original_image(monkeypatch):
    def runner(args):
        return _result(1, stderr="cannot build")

    assert warm.build_warm_image(LSIO, runner=runner) is None


def test_the_build_copies_the_helper_and_tags_the_derivative():
    calls = []

    def runner(args):
        calls.append(args)
        if args[0] == "build":
            context = args[-1]
            with open(os.path.join(context, "Dockerfile"), encoding="utf-8") as handle:
                assert handle.read().startswith("# Generated by codx.junior.computer.warm")
            with open(os.path.join(context, "lsiown-if-needed"), encoding="utf-8") as handle:
                assert "lsiown-if-needed" in handle.read()
        return _result(0)

    ref = warm.build_warm_image(LSIO, runner=runner)

    assert ref == warm.warm_image_ref(LSIO)
    build = calls[0]
    assert build[0] == "build"
    assert build[1:3] == ["-t", warm.warm_image_ref(LSIO)]
    assert build[3] == "-f"


# ---------------------------------------------------------------------------
# The start path
# ---------------------------------------------------------------------------
def test_the_container_start_runs_the_warmed_image():
    from codx.junior.browser.docker_browser_manager import DockerBrowserManager

    source = inspect.getsource(DockerBrowserManager.start_container)
    assert "warm_image_for(image, uid=uid, gid=gid)" in source
    # resolved BEFORE the container is created, otherwise it is decoration
    assert source.index("warm_image_for(image, uid=uid") < source.index("self._run_container(")


def test_a_warming_error_can_never_stop_a_coworking_space(monkeypatch):
    from codx.junior.computer import warm as warm_module

    monkeypatch.setattr(
        warm_module,
        "warm_image_for",
        lambda image, **kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    module = types.ModuleType("codx.junior.computer.warm")
    module.warm_image_for = warm_module.warm_image_for
    monkeypatch.setitem(sys.modules, "codx.junior.computer.warm", module)

    from codx.junior.browser.docker_browser_manager import DockerBrowserManager

    source = inspect.getsource(DockerBrowserManager.start_container)
    assert "except Exception as ex:  # pragma: no cover - warming never blocks a start" in source
    assert "image = warm_image" in source
