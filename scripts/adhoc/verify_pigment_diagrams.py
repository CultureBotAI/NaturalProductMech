"""Verify the two selected beta-carotene diagrams for the record Pages PR, 2026-12-11.

Inputs are the record's native sidecars and, with --browser, the built record page.
Print graph digests and coverage; optionally check keyboard/scroll at desktop and mobile widths.
"""
import argparse
from pathlib import Path

import yaml

from naturalproductmech.site_diagram import REVIEWED_GRAPHS, graph_digest

ROOT = Path(__file__).resolve().parents[2]
SIDECARS = ROOT / "data/causal_graphs/OENHQHLEOONYIE-JLTXGRSLSA-N"
PAGE = ROOT / "pages/terpenoids/carotene.html"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", type=Path, help="Chromium executable for checking the built page")
    args = parser.parse_args()
    graphs = []
    for record_id, graph_id in REVIEWED_GRAPHS:
        if record_id != "CHEBI:17579":
            continue
        component = yaml.safe_load((SIDECARS / f"{graph_id}.yaml").read_text())
        graph = component["graph"]
        assert component["record_id"] == record_id and graph["graph_id"] == graph_id
        graphs.append(graph)
        print(graph_id, graph_digest(graph), len(graph["nodes"]), len(graph["edges"]))
    if not args.browser:
        return

    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.browser)
        for width in (390, 1280):
            context = browser.new_context(viewport={"width": width, "height": 850}, java_script_enabled=False)
            page = context.new_page()
            page.goto(PAGE.as_uri())
            figures = page.locator("figure.mechanism-diagram")
            assert figures.count() == len(graphs)
            for graph in graphs:
                title = graph.get("title") or graph["graph_id"]
                figure = figures.filter(has=page.locator("svg > title", has_text=title))
                assert figure.count() == 1
                toggle = figure.get_by_role("checkbox")
                toggle.focus()
                page.keyboard.press("Space")
                assert toggle.is_checked()
                region = figure.get_by_role("region")
                region.focus()
                assert region.evaluate("e => document.activeElement === e")
                assert region.evaluate("e => e.getBoundingClientRect().right <= innerWidth + 1")
                nodes = figure.locator(".graph-node")
                ids = nodes.evaluate_all("ns => ns.map(n => n.dataset.nodeId)")
                assert ids == [n["node_id"] for n in graph["nodes"]]
                assert nodes.evaluate_all("""nodes => nodes.every(n => {
                    const box = n.querySelector('rect').getBBox()
                    return [...n.querySelectorAll('text')].every(t => {
                        const b = t.getBBox()
                        return b.x >= box.x && b.x + b.width <= box.x + box.width
                    })
                })""")
                arrows = figure.locator(".graph-edge")
                assert arrows.evaluate_all("es => es.map(e => [e.dataset.subject, e.dataset.object])") == [
                    [e["subject"], e["object"]] for e in graph["edges"]]
                assert arrows.evaluate_all("""edges => edges.every(e =>
                    e.querySelector('path').getAttribute('marker-end')
                    === 'url(#' + e.ownerSVGElement.querySelector('marker').id + ')')""")
                for arrow, edge in zip(arrows.all(), graph["edges"], strict=True):
                    assert arrow.locator("text").text_content() == edge["predicate"]
                    arrow.focus()
                    assert arrow.evaluate("e => e === document.activeElement")
                evidence = figure.locator("xpath=following-sibling::div[1]//table//details/summary")
                assert evidence.count() == len(graph["edges"])
            context.close()
        browser.close()


if __name__ == "__main__":
    main()
