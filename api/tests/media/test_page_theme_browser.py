"""Runtime proof of the page theme: the palettes really paint and switch.

The provider tests read the markup; this one opens the rendered page in a real
headless Chromium and checks the promises a reader can see: the operating system
decides the first paint, the header toggle flips and remembers the choice, and
paper is always light.

Skipped (never failed) when Playwright or its browser is not installed, so the
offline suite stays runnable everywhere.
"""

import pytest

from codx.junior.media.providers.html_page import render_page_html

playwright_api = pytest.importorskip(
    "playwright.sync_api", reason="playwright is optional: the markup tests cover the rest"
)

SCRIPT = {
    "title": "Dark and light",
    "subtitle": "theme check",
    "kicker": "PROJECT REPORT",
    "sections": [
        {
            "kind": "kpis",
            "title": "KPIs",
            "items": [{"label": "Delivered", "value": 191, "unit": "cards"}],
        },
        {"kind": "bars", "title": "Cost", "items": [["text", 1], ["page", 4]]},
    ],
}

DARK = "rgb(15, 18, 32)"
LIGHT = "rgb(255, 255, 255)"
TOGGLE = "[data-cxj-theme-toggle]"


def _page_url(tmp_path) -> str:
    path = tmp_path / "report.html"
    path.write_bytes(render_page_html(SCRIPT))
    return "file://" + str(path)


def _bg(page) -> str:
    return page.evaluate("getComputedStyle(document.body).backgroundColor")


def test_the_report_is_dark_or_light_with_the_reader_and_prints_light(tmp_path):
    url = _page_url(tmp_path)
    try:
        with playwright_api.sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                # 1. nobody has clicked yet: the system setting decides
                light = browser.new_context(color_scheme="light").new_page()
                light.goto(url)
                assert _bg(light) == LIGHT
                assert light.evaluate(
                    "document.documentElement.getAttribute('data-cxj-theme')"
                ) == "light"

                dark = browser.new_context(color_scheme="dark").new_page()
                dark.goto(url)
                assert _bg(dark) == DARK
                assert dark.evaluate(
                    "document.documentElement.getAttribute('data-cxj-theme')"
                ) == "dark"

                # 2. the toggle exists only once upgraded, flips and remembers
                assert light.evaluate(f"document.querySelector('{TOGGLE}').hidden") is False
                light.click(TOGGLE)
                assert _bg(light) == DARK
                assert light.evaluate("localStorage.getItem('cxj.theme')") == "dark"
                light.reload()
                assert _bg(light) == DARK

                # 3. paper is light whatever the reader picked
                light.emulate_media(media="print", color_scheme="dark")
                assert _bg(light) == LIGHT
                assert light.evaluate(
                    f"getComputedStyle(document.querySelector('{TOGGLE}')).display"
                ) == "none"
            finally:
                browser.close()
    except Exception as ex:  # noqa: BLE001 - a missing browser is a skip, not a failure
        if "Executable doesn't exist" in str(ex) or "playwright install" in str(ex):
            pytest.skip(f"chromium is not installed for playwright: {ex}")
        raise
