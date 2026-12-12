"""Check NaturalProductMech catalogue metadata against YAML and HTML, fleet #663, 2026-12-12.

Run --counts-only to measure candidate sections before modifying the browser.
"""
import argparse
import re
from collections import Counter
from functools import partial
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import yaml

ROOT = Path(__file__).resolve().parents[2]
KEYS = ("xrefs", "grounding", "questions")


def load_source():
    result = {}
    for path in (ROOT / "data/natural_products").rglob("*.yaml"):
        doc = yaml.load(path.read_bytes(), Loader=yaml.CSafeLoader)
        route = f'{doc["np_pathway"].lower()}/{path.stem}.html'
        result[route] = (
            bool(doc.get("xrefs")),
            bool(doc.get("grounding_notes")),
            any((item.get("status") or "OPEN") == "OPEN" for item in doc.get("discussions") or []),
        )
    return result


class ContentRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = {}
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-content-vector" in attrs:
            self.current = (attrs["data-content-vector"], {})
        if self.current and tag == "a":
            self.rows.setdefault(attrs["href"], self.current)
        if self.current and "data-feature" in attrs:
            self.current[1][attrs["data-feature"]] = attrs["data-state"]

    def handle_endtag(self, tag):
        if tag in ("li", "tr"):
            self.current = None


def verify_pages(values):
    parsed = ContentRows()
    parsed.feed((ROOT / "pages/browse.html").read_text())
    assert parsed.rows.keys() == values.keys()
    for path, fields in values.items():
        vector, cells = parsed.rows[path]
        assert vector == "".join("+" if value else "-" for value in fields), path
        expected = {k: "present" if flag else "missing" for k, flag in zip(KEYS, fields, strict=True)}
        assert cells == expected, path
        html = (ROOT / "pages" / path).read_text()
        markers = ("<th>Cross-references</th>", "<strong>Grounding review:</strong>", "<h2>Open questions ")
        assert tuple(marker in html for marker in markers) == fields, path


def browser_test(url, values):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as runner:
        browser = runner.chromium.launch(channel="chrome")
        for width in (320, 390, 1280):
            page = browser.new_page(viewport={"width": width, "height": 850})
            errors = []
            page.on("pageerror", lambda error, seen=errors: seen.append(str(error)))
            page.goto(url + "?from=reader")
            panel = page.locator("#content-filters")
            panel.locator("summary").focus()
            page.keyboard.press("Enter")
            rows = page.locator("li[data-content-vector]:visible")

            def check(criteria, page=page, rows=rows):
                wanted = {p for p, fields in values.items()
                          if all(fields[i] == state for i, state in criteria.items())}
                status = f"{len(wanted)} of {len(values)} compounds match"
                expect(page.locator("#browse-status")).to_have_text(status)
                actual = rows.evaluate_all("rs => rs.map(r => r.querySelector('a').getAttribute('href'))")
                assert set(actual) == wanted

            for i, key in enumerate(KEYS):
                control = panel.locator(f'[name="content-{key}"]')
                for state, positive in (("present", True), ("missing", False)):
                    control.select_option(state)
                    check({i: positive})
                control.select_option("")
            panel.locator('[name="content-questions"]').select_option("present")
            panel.locator('[name="content-grounding"]').select_option("missing")
            check({1: False, 2: True})
            page.select_option("#facet-sort", "label-desc")
            page.reload()
            check({1: False, 2: True})
            rows.first.locator("a").click()
            expect(page.get_by_role("heading", name="Open questions", exact=False)).to_be_visible()
            page.go_back()
            check({1: False, 2: True})
            page.fill("#browse-query", "not-a-record-by-this-name")
            expect(page.locator("#browse-empty")).to_be_visible()
            page.locator("#browse-search [type=reset]").click()
            check({})
            page.goto(url + "?content-questions=unassessed")
            expect(page.locator("#browse-empty")).to_be_visible()
            expect(panel.locator('[name="content-questions"]')).to_have_value("unassessed")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            group = next(iter(values)).split("/")[0]
            page.goto(urljoin(url, f"{group}/index.html?content-xrefs=present"))
            scoped = {p for p, fields in values.items() if p.startswith(group + "/") and fields[0]}
            actual = page.locator("tr[data-content-vector]:visible td:first-child a").evaluate_all(
                "links => links.map(a=>a.getAttribute('href'))")
            assert {f"{group}/{dest}" for dest in actual} == scoped
            page.locator('#pathway-filter [name="content-questions"]').focus()
            page.keyboard.press("Tab")
            expect(page.locator("#pathway-filter [type=reset]")).to_be_focused()
            assert not errors, errors
            page.close()
        group = min({path.split("/")[0] for path in values},
                    key=lambda name: sum(path.startswith(name + "/") for path in values))
        subset_url = urljoin(url, group + "/index.html")
        for address, rows_selector, status in (
            (url, "li[data-search]", "#browse-status"),
            (subset_url, "tr.pathway-row", "#pathway-status"),
        ):
            for fault in ("missing script", "missing control", "invalid vector", "unknown bookmark"):
                failed = browser.new_page()
                errors = []
                failed.on("pageerror", errors.append)
                if fault == "missing script":
                    failed.route("**/record-facets.js", lambda route: route.abort())
                elif fault in ("invalid vector", "missing control"):
                    def change_html(fault, route):
                        response = route.fetch()
                        html = response.text()
                        if fault == "invalid vector":
                            html, changed = re.subn(r'data-content-vector="[+?/-]+"',
                                                    'data-content-vector="invalid"', html, count=1)
                        else:
                            html, changed = re.subn(r'<label><span>Cross-references</span>.*?</label>',
                                                    '', html, count=1, flags=re.S)
                        assert changed == 1
                        route.fulfill(response=response, body=html)
                    failed.route(address + "*", partial(change_html, fault))
                clean = address + "?from=reader&content-layout=list"
                signed = clean + "&content-xrefs=" + ("future" if fault == "unknown bookmark" else "present")
                failed.goto(signed)
                expect(failed).to_have_url(signed)
                note = failed.locator("#content-unavailable")
                expect(note).to_contain_text("selected content filters are unavailable")
                expect(failed.locator(status)).to_be_hidden()
                expect(failed.locator(rows_selector + ":visible")).to_have_count(0)
                failed.get_by_role("button", name="Reset").click()
                expect(failed).to_have_url(clean)
                expect(failed.locator(rows_selector + ":visible").first).to_be_visible()
                expect(failed.locator(status)).to_be_visible()
                if fault == "invalid vector":
                    invalid = failed.locator(rows_selector).filter(has_text="Content assessment unavailable")
                    expect(invalid).to_have_count(1)
                if fault == "missing script":
                    failed.goto(signed)
                    expect(note).to_be_visible()
                    failed.unroute("**/record-facets.js")
                    failed.reload()
                    expect(note).to_be_hidden()
                    expect(failed.locator('[name="content-xrefs"]')).to_have_value("present")
                    shown = failed.locator(rows_selector + ":visible")
                    expected = sum(fields[0] for path, fields in values.items()
                                   if address == url or path.startswith(group + "/"))
                    expect(shown).to_have_count(expected)
                assert not errors, errors
                failed.close()
        offline = browser.new_page(java_script_enabled=False)
        offline.goto(url)
        assert offline.locator("li .mech-content-strip[aria-label]").count() == len(values)
        first = offline.locator("li[data-content-vector] a").first
        dest = urljoin(url, first.get_attribute("href"))
        first.click()
        expect(offline).to_have_url(dest)
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts-only", action="store_true")
    parser.add_argument("--url", help="Also exercise the catalogue in Chrome")
    args = parser.parse_args()
    values = load_source()
    print(len(values), "records")
    for i, name in enumerate(KEYS):
        print(name, dict(Counter(row[i] for row in values.values())))
    if not args.counts_only:
        verify_pages(values)
    if args.url:
        browser_test(args.url, values)
