"""Live-view override on session creation and image replacement.

An image the catalog does not know (a coworking image built from a project
folder, a private web app) must be able to state its live view, so the app port
is proxied through Traefik and the site opens in a browser tab instead of
falling back to the screenshot stream. The same transport must travel when an
existing session replaces its image, otherwise the session keeps the previous
image's stream.
"""

import inspect
from pathlib import Path
from types import SimpleNamespace

from codx.junior.browser.browser_manager import BrowserManager
from codx.junior.browser.model import BrowserSession

LIVE_VIEW_FIELDS = ("live_view", "live_port", "live_scheme", "strip_prefix")


def _offline_manager(monkeypatch, session: BrowserSession) -> BrowserManager:
    """A manager wired to a single in-memory session (no Docker, no disk)."""
    manager = BrowserManager.__new__(BrowserManager)
    monkeypatch.setattr(manager, "get_session", lambda sid: session)
    monkeypatch.setattr(manager, "_save_session_file", lambda item: None)
    monkeypatch.setattr(manager, "log_activity", lambda *args, **kwargs: {})
    return manager


def test_create_session_accepts_the_live_view_override():
    params = inspect.signature(BrowserManager.create_session).parameters
    for name in LIVE_VIEW_FIELDS:
        assert name in params, f"create_session must accept {name}"
    # Optional: the catalog guess stays the default for known images.
    assert params["live_view"].default is None
    assert params["strip_prefix"].default is None


def test_session_request_models_carry_the_live_view_transport():
    """The transport travels in the request, so the replace path can switch."""
    from codx.junior.api.browser_models import (
        BrowserSessionCreateRequest,
        BrowserSessionUpdateRequest,
    )

    for model in (BrowserSessionCreateRequest, BrowserSessionUpdateRequest):
        fields = model.model_fields
        for name in LIVE_VIEW_FIELDS:
            assert name in fields, f"{model.__name__} must declare {name}"
            assert fields[name].default is None, f"{name} must stay optional"

    request = BrowserSessionCreateRequest(
        name="website",
        image="codx-coworking/website:latest",
        live_view="web",
        live_port=8080,
        strip_prefix=True,
    )
    assert request.live_view == "web"
    assert request.live_port == 8080
    assert request.strip_prefix is True

    update = BrowserSessionUpdateRequest(image="codx-coworking/website:latest", live_view="web")
    assert update.live_view == "web"
    assert update.live_port is None


def test_update_session_switches_an_existing_session_to_the_web_live_view(monkeypatch):
    session = BrowserSession(kind="browser", name="website", live_view="screenshot")
    manager = _offline_manager(monkeypatch, session)

    manager.update_session(
        session.id,
        advanced={"image": "codx-coworking/website:latest"},
        live_view="web",
        live_port=8080,
        live_scheme="http",
        strip_prefix=True,
    )

    assert session.image == "codx-coworking/website:latest"
    assert session.live_view == "web"
    assert session.live_port == 8080
    assert session.live_scheme == "http"
    assert session.strip_prefix is True
    # A 'web' live view is the application itself: no shared X11 screen.
    assert session.control == "none"
    assert session.capabilities == ["files", "shell"]


def test_replacing_the_image_keeps_an_unknown_custom_web_image(monkeypatch):
    """The catalog cannot judge a locally built image: never downgrade it."""
    session = BrowserSession(
        kind="browser",
        name="website",
        image="codx-coworking/old:latest",
        live_view="web",
        live_port=8080,
        strip_prefix=True,
        control="none",
    )
    manager = _offline_manager(monkeypatch, session)

    manager.update_session(session.id, advanced={"image": "codx-coworking/new:latest"})

    assert session.image == "codx-coworking/new:latest"
    assert session.live_view == "web"
    assert session.live_port == 8080
    assert session.strip_prefix is True


def test_replacing_the_image_with_a_catalog_image_follows_its_transport(monkeypatch):
    """A known image states its own transport, so the old one cannot linger."""
    session = BrowserSession(
        kind="browser",
        name="website",
        image="codx-coworking/website:latest",
        live_view="web",
        live_port=8080,
    )
    manager = _offline_manager(monkeypatch, session)
    monkeypatch.setattr(
        "codx.junior.computer.images.resolve_image",
        lambda image, **kwargs: SimpleNamespace(
            image="kasmweb/core-ubuntu-jammy:1.18.0",
            provider="kasmweb",
            live_view="kasmvnc",
            live_port=6901,
            live_scheme="https",
            strip_prefix=True,
        ),
    )

    manager.update_session(session.id, advanced={"image": "kasmweb/core-ubuntu-jammy:1.18.0"})

    assert session.image == "kasmweb/core-ubuntu-jammy:1.18.0"
    assert session.image_provider == "kasmweb"
    assert session.live_view == "kasmvnc"
    assert session.live_port == 6901
    assert session.live_scheme == "https"
    assert session.strip_prefix is True


def test_the_routes_forward_the_live_view_fields():
    """Create and update both read the fields, with no getattr fallback."""
    source = Path(__file__).resolve().parents[2] / "codx" / "junior" / "api" / "browser.py"
    text = source.read_text()
    assert 'getattr(req, "live_view"' not in text
    for name in LIVE_VIEW_FIELDS:
        assert text.count(f"{name}=req.{name}") == 2, f"{name} must reach both handlers"


def test_folder_image_run_passes_the_web_live_view(tmp_path, monkeypatch):
    """`FolderImageBuilder.run` -> create_session(web, own port, strip prefix)."""
    from codx.junior.browser.docker_browser_manager import DockerBrowserManager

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

    # The session a folder image creates: unknown image, web live view.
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

    # The app port is the Traefik backend, the prefix is stripped (the app
    # serves at "/") and the image is the last argument (no command override).
    assert "loadbalancer.server.port=8080" in joined
    assert "stripprefix" in joined.lower()
    assert cmd[-1] == "codx-coworking/website:latest"
