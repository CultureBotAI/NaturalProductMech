"""Exercise keyboard navigation on the published text map, entirely offline."""

import os
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import pytest


@pytest.mark.parametrize("width", [390, 1280])
def test_back_to_text_map_result(width):
    playwright = pytest.importorskip("playwright.sync_api")
    site = Path(__file__).resolve().parents[1] / "pages"

    def serve(route):
        url = urlsplit(route.request.url)
        path = (site / unquote(url.path).lstrip("/")).resolve()
        if url.hostname != "map.invalid" or not path.is_relative_to(site) or not path.is_file():
            return route.abort()
        route.fulfill(path=path)

    with (
        playwright.sync_playwright() as engine,
        engine.chromium.launch(executable_path=os.environ.get("CHROME_BIN")) as browser,
    ):
        page = browser.new_page(viewport={"width": width, "height": 844})
        page.route("**/*", serve)
        page.goto("https://map.invalid/map.html?q=mycin&off=0")
        search = page.locator("#corpus-map-q")
        table = page.locator("#corpus-map-table")
        links = table.locator("tbody a")
        assert search.input_value() == "mycin"
        assert not table.evaluate("el => el.open")
        page.keyboard.press("Tab")
        playwright.expect(page.locator(".skip-link")).to_be_focused()

        search.fill("fatty acids")
        table.locator("summary").press("Enter")
        links.first.wait_for()
        count = links.count()
        # Tab through the scroll region and first result to a different record.
        for _ in range(3):
            page.keyboard.press("Tab")
        chosen = links.nth(1)
        playwright.expect(chosen).to_be_focused()
        target = urljoin(page.url, chosen.get_attribute("href"))
        page.keyboard.press("Enter")
        page.wait_for_url(target)
        page.go_back()
        assert search.input_value() == "fatty acids"
        playwright.expect(table).to_have_js_property("open", True, timeout=2000)
        playwright.expect(chosen).to_be_focused(timeout=2000)
        assert urljoin(page.url, chosen.get_attribute("href")) == target
        assert links.count() == count
        assert page.locator("#map-controls .legend").first.get_attribute("aria-pressed") == "false"

        # The same record still matches, but a new query has no chosen result.
        search.fill("fatty acid")
        page.goto(target)
        page.go_back()
        assert search.input_value() == "fatty acid"
        playwright.expect(links.first).to_be_visible()
        assert page.locator("#corpus-map-table a:focus").count() == 0

        # A URL shared with a new visitor carries filters only.
        shared = page.url
        page.goto(target)
        page.goto(shared)
        assert search.input_value() == "fatty acid"
        assert not table.evaluate("el => el.open")
        page.keyboard.press("Tab")
        playwright.expect(page.locator(".skip-link")).to_be_focused()
