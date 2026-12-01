"""Request models of the browser/computer sessions API.

The live-view transport belongs to the request: the catalog can only guess it
from the image reference, so an image built locally (a coworking image built
from a project folder, a private web app) states it at creation *and* when an
existing session replaces its image.
"""

from codx.junior.api.browser_models import (
    BrowserSessionCreateRequest,
    BrowserSessionUpdateRequest,
)

LIVE_VIEW_FIELDS = ("live_view", "live_port", "live_scheme", "strip_prefix")


def test_create_request_declares_the_live_view_transport():
    fields = BrowserSessionCreateRequest.model_fields
    for name in LIVE_VIEW_FIELDS:
        assert name in fields, f"BrowserSessionCreateRequest must declare {name}"
        assert fields[name].default is None, f"{name} must stay optional"

    request = BrowserSessionCreateRequest(
        name="website",
        image="codx-coworking/website:latest",
        image_provider="custom",
        live_view="web",
        live_port=8080,
        live_scheme="http",
        strip_prefix=True,
    )
    assert request.image == "codx-coworking/website:latest"
    assert request.live_view == "web"
    assert request.live_port == 8080
    assert request.live_scheme == "http"
    assert request.strip_prefix is True


def test_update_request_can_replace_the_image_and_its_transport():
    fields = BrowserSessionUpdateRequest.model_fields
    for name in LIVE_VIEW_FIELDS:
        assert name in fields, f"BrowserSessionUpdateRequest must declare {name}"
        assert fields[name].default is None, f"{name} must stay optional"

    update = BrowserSessionUpdateRequest(
        image="codx-coworking/website:latest", live_view="web", live_port=8080
    )
    assert update.live_view == "web"
    assert update.live_port == 8080
    assert update.strip_prefix is None

    # Only the edited fields travel: an unrelated rename keeps the transport.
    rename = BrowserSessionUpdateRequest(name="renamed")
    assert rename.model_dump(exclude_unset=True) == {"name": "renamed"}
