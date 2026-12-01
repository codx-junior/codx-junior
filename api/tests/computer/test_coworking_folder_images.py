"""Folder → coworking image: inspect, recipe, build and live-changes run."""

import json
import os

import pytest

from codx.junior.computer.custom_images import CoworkingImageLibrary
from codx.junior.computer.folder_images import (
    CreateFolderImageRequest,
    DockerResult,
    FolderImageBuilder,
    render_dockerfile,
    scan_folder,
)


class FakeRunner:
    """Records the docker command lines and replies with a canned result."""

    def __init__(self, returncode=0, output="Successfully built abc"):
        self.returncode = returncode
        self.output = output
        self.calls = []

    def __call__(self, args, timeout=None):
        self.calls.append(list(args))
        return DockerResult(returncode=self.returncode, output=self.output)


class FakeSession:
    id = "sess-1"
    vnc_url = "https://host/coworking/sess-1/"


class FakeManager:
    def __init__(self):
        self.calls = []

    def create_session(self, **kwargs):
        self.calls.append(kwargs)
        return FakeSession()


def _project(tmp_path):
    """A project with a static `website` folder and a Node `app` folder."""
    root = tmp_path / "project"
    (root / "website").mkdir(parents=True)
    (root / "website" / "index.html").write_text("<h1>hi</h1>", encoding="utf-8")
    (root / "website" / "style.css").write_text("body{}", encoding="utf-8")
    node = root / "app"
    node.mkdir()
    (node / "package.json").write_text(
        json.dumps({"scripts": {"dev": "vite"}, "devDependencies": {"vite": "^5"}}),
        encoding="utf-8",
    )
    own = root / "own"
    own.mkdir()
    (own / "Dockerfile").write_text("FROM alpine:3.20\nCMD ['true']\n", encoding="utf-8")
    (own / "main.go").write_text("package main", encoding="utf-8")
    return root


def _library(tmp_path):
    return CoworkingImageLibrary(str(tmp_path / "codx"), project_id="p1", project_name="P1")


def test_scan_detects_static_node_and_own_dockerfile(tmp_path):
    root = _project(tmp_path)

    static = scan_folder(str(root / "website"), "website")
    assert static.exists is True
    assert static.kind == "static"
    assert static.port == 80
    assert static.mount_path == "/usr/share/nginx/html"
    assert static.has_dockerfile is False
    assert "index.html" in static.files

    node = scan_folder(str(root / "app"), "app")
    assert node.kind == "node"
    assert node.port == 5173
    assert node.start_command == "npm run dev"
    assert node.mount_path == "/app"

    own = scan_folder(str(root / "own"), "own")
    assert own.kind == "docker"
    assert own.has_dockerfile is True
    assert own.dockerfile.endswith("Dockerfile")

    missing = scan_folder(str(root / "nope"), "nope")
    assert missing.exists is False
    assert missing.kind == "generic"


def test_render_dockerfile_copies_the_folder_and_exposes_the_port(tmp_path):
    root = _project(tmp_path)
    scan = scan_folder(str(root / "website"), "website")

    content = render_dockerfile(scan, "Website", "website", "test the site")

    assert "FROM ${BASE_IMAGE}" in content
    assert "ARG BASE_IMAGE=nginx:alpine" in content
    assert "COPY . /usr/share/nginx/html/" in content
    assert "EXPOSE 80" in content
    assert "org.opencontainers.image.source=\"codx-junior:coworking/website\"" in content


def test_prepare_writes_the_definition_and_keeps_the_folder_recipe(tmp_path):
    root = _project(tmp_path)
    library = _library(tmp_path)
    builder = FolderImageBuilder(library, str(root), runner=FakeRunner())

    item, scan = builder.prepare(
        CreateFolderImageRequest(folder="website", prompt="Create an image from the website folder so I can test")
    )

    assert scan.kind == "static"
    assert item.source == "folder"
    assert item.context_folder == "website"
    assert item.live_mount is True
    assert item.live_mount_path == "/usr/share/nginx/html"
    assert item.status == "draft"
    assert item.docker_image() == f"codx-coworking/{item.slug}:latest"

    folder = library.folder_path(item.id)
    dockerfile = os.path.join(folder, "Dockerfile")
    assert os.path.isfile(dockerfile)
    with open(dockerfile, encoding="utf-8") as handle:
        assert "COPY . /usr/share/nginx/html/" in handle.read()
    assert os.path.isfile(os.path.join(folder, "README.md"))

    # The manifest is the source of truth: the context/folder flags persist.
    stored = library.get(item.id)
    assert stored.context_folder == "website"
    assert stored.live_mount is True

    # A folder that ships its own recipe is reused verbatim, never rewritten.
    own_item, own_scan = builder.prepare(CreateFolderImageRequest(folder="own", name="Own recipe"))
    assert own_scan.kind == "docker"
    with open(os.path.join(library.folder_path(own_item.id), "Dockerfile"), encoding="utf-8") as handle:
        assert handle.read().startswith("FROM alpine:3.20")


def test_prepare_refuses_paths_outside_the_project(tmp_path):
    root = _project(tmp_path)
    library = _library(tmp_path)
    builder = FolderImageBuilder(library, str(root), runner=FakeRunner())

    with pytest.raises(ValueError):
        builder.prepare(CreateFolderImageRequest(folder="../escape"))
    with pytest.raises(ValueError):
        builder.prepare(CreateFolderImageRequest(folder=str(root / "website")))


def test_create_builds_the_image_and_runs_it_with_the_live_mount(tmp_path):
    root = _project(tmp_path)
    library = _library(tmp_path)
    runner = FakeRunner()
    builder = FolderImageBuilder(library, str(root), runner=runner)
    manager = FakeManager()

    result = builder.create(
        CreateFolderImageRequest(folder="website", prompt="Create an image from the website folder so I can test", run=True),
        manager,
        chat_id="chat-1",
    )

    assert result.ok is True
    assert result.built is True
    assert result.image_ref == f"codx-coworking/{result.image.slug}:latest"
    assert result.live_url == "https://host/coworking/sess-1/"

    definition_folder = library.folder_path(result.image_id)
    args = runner.calls[0]
    assert args[0] == "build"
    assert args[1:3] == ["-f", os.path.join(definition_folder, "Dockerfile")]
    assert args[3] == "-t"
    assert args[4] == result.image_ref
    assert args[5] == str(root / "website")

    stored = library.get(result.image_id)
    assert stored.status == "ready"
    assert stored.error is None

    call = manager.calls[0]
    assert call["image"] == result.image_ref
    assert call["kind"] == "linux"
    assert call["chat_id"] == "chat-1"
    assert call["share_folders"] == [
        {"folder": "website", "name": stored.name, "mount_path": "/usr/share/nginx/html"}
    ]


def test_build_failure_is_recorded_and_prevents_the_run(tmp_path):
    root = _project(tmp_path)
    library = _library(tmp_path)
    runner = FakeRunner(returncode=1, output="error: failed to solve")
    builder = FolderImageBuilder(library, str(root), runner=runner)
    manager = FakeManager()

    result = builder.create(CreateFolderImageRequest(folder="website", run=True), manager)

    assert result.ok is False
    assert "failed to solve" in result.log
    stored = library.get(result.image_id)
    assert stored.status == "error"
    assert "failed to solve" in (stored.error or "")
    assert manager.calls == []


def test_live_changes_off_disables_the_bind_mount(tmp_path):
    root = _project(tmp_path)
    library = _library(tmp_path)
    builder = FolderImageBuilder(library, str(root), runner=FakeRunner())

    result = builder.create(
        CreateFolderImageRequest(folder="website", live=False, run=False),
        FakeManager(),
    )

    assert result.image.live_mount is False
    assert builder.share_spec(result.image) is None


def test_coworking_image_sources_and_routes_include_the_folder_flow():
    from codx.junior.api.computer import router
    from codx.junior.computer.custom_images import SOURCES

    assert "folder" in SOURCES
    paths = [getattr(route, "path", "") for route in router.routes]
    assert "/computers/library/custom/from-folder" in paths
    assert "/computers/library/custom/{image_id}/build" in paths
    assert paths.index("/computers/library/custom/from-folder") < paths.index(
        "/computers/library/{item_id}"
    )


def test_folder_image_run_requests_the_web_live_view(tmp_path):
    """A folder image serves HTTP: the session is a web app, not a desktop."""
    root = _project(tmp_path)
    library = _library(tmp_path)
    builder = FolderImageBuilder(library, str(root), runner=FakeRunner())
    manager = FakeManager()

    result = builder.create(CreateFolderImageRequest(folder="website", run=True), manager)

    call = manager.calls[0]
    assert result.image.web_app is True
    assert call["live_view"] == "web"
    assert call["live_port"] == result.image.live_port
    assert call["strip_prefix"] is True


def test_create_session_accepts_the_live_view_override():
    """The run above is only possible if create_session takes the override."""
    import inspect

    from codx.junior.browser.browser_manager import BrowserManager

    params = inspect.signature(BrowserManager.create_session).parameters
    for name in ("live_view", "live_port", "live_scheme", "strip_prefix"):
        assert name in params, f"create_session must accept {name}"
    assert params["live_view"].default is None


def test_custom_image_web_run_gets_a_traefik_route_on_its_own_port(tmp_path, monkeypatch):
    """The docker run pins the app port and strips the public prefix."""
    from codx.junior.browser.docker_browser_manager import DockerBrowserManager
    from codx.junior.browser.model import BrowserSession

    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    manager = DockerBrowserManager(
        str(tmp_path),
        traefik_domain="example.test",
        project_id="project-1",
        project_root_path=str(project),
        project_name="proj",
    )
    monkeypatch.setattr(manager, "_ensure_image", lambda image=None: None)
    monkeypatch.setattr(manager, "_prepare_computer_agent", lambda sid: "/tmp/agent.py")
    session = BrowserSession(
        name="website",
        kind="linux",
        image="codx-coworking/website:latest",
        image_provider="custom",
        live_view="web",
        live_port=8080,
        live_scheme="http",
        strip_prefix=True,
        control="none",
    )
    session.id = "92345678-aaaa-bbbb-cccc-ddddeeeeffff"

    cmd = manager._build_web_app_run_command(
        session=session,
        container_name="coworking-website",
        profile_path=str(tmp_path / "profile"),
        path_prefix="/computer/sess/",
        router_name="coworking-sess",
    )
    joined = " ".join(cmd)

    # The app port of the folder (nginx 80 by default, the scan port) is the
    # Traefik backend, and the unknown image gets the prefix stripped.
    assert "loadbalancer.server.port=8080" in joined
    assert "stripprefix" in joined.lower()
    assert cmd[-1] == "codx-coworking/website:latest"
