"""Regression test for the cached browser screenshot.

Every capture used to fail silently with ``Image screenshot capture failed:
name 'base64' is not defined`` because ``runtime.py`` encoded the PNG/JPEG bytes
without importing ``base64``. The exception was caught and logged at debug
level, so the model kept receiving ``screenshot: ""`` with no visible error.

This drives the real ``_refresh_image`` path with a fake page and asserts the
data URI the model depends on.
"""

import asyncio
import base64
import time

from codx.junior.browser.runtime import IMAGE_VERSION_SCRIPT, BrowserRuntime

SCREENSHOT_BYTES = b"\xff\xd8\xff\xe0fake-jpeg-bytes"


class _Page:
    url = "https://example.test/"

    async def title(self):
        return "Example"

    async def evaluate(self, script):
        if script == IMAGE_VERSION_SCRIPT:
            return 7
        return "hello from the active tab"

    async def screenshot(self, type="jpeg", quality=55):
        assert type == "jpeg"
        assert quality < 100, "the cached image must stay small"
        return SCREENSHOT_BYTES


class _Context:
    def __init__(self, page):
        self.pages = [page]


class _Browser:
    def __init__(self, page):
        self.page = page
        self.context = _Context(page)

    def is_alive(self):
        return True


def _bare_runtime(browser):
    """Build a BrowserRuntime without touching Playwright or a real browser."""
    runtime = object.__new__(BrowserRuntime)
    runtime._browser = browser
    runtime._closed = False
    runtime._lock = asyncio.Lock()
    runtime._image_tabs = {}
    runtime._image_at = 0.0
    runtime._connected_at = time.monotonic()
    runtime._connects = 1
    return runtime


def test_refresh_image_caches_a_decodable_data_uri():
    page = _Page()
    browser = _Browser(page)
    runtime = _bare_runtime(browser)

    asyncio.run(runtime._refresh_image(browser))

    entry = next(iter(runtime._image_tabs.values()))
    data_uri = entry["screenshot"]
    assert data_uri.startswith("data:image/jpeg;base64,"), (
        "a capture failure leaves this empty; check the runtime import and the "
        f"debug log, got {data_uri[:40]!r}"
    )
    assert base64.b64decode(data_uri.split(",", 1)[1]) == SCREENSHOT_BYTES
    assert entry["text"] == "hello from the active tab"

    # The model-facing payload and the tool shortcut must both expose it.
    assert runtime.image()["tabs"][0]["screenshot"] == data_uri
    assert runtime.cached_screenshot() == data_uri
