"""Exercise SVG layout, integrity, safety and the reviewed publication boundary."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

from naturalproductmech.site_diagram import REVIEWED_GRAPHS, graph_digest, graph_svg, reviewed_diagram
from scripts import render_pages

NS = {"s": "http://www.w3.org/2000/svg"}


def test_reviewed_diagram_is_limited_to_the_selected_record_and_graph_content(monkeypatch):
    graph = {"graph_id": "example", "nodes": [{"node_id": "first", "label": "Input"}], "edges": []}
    monkeypatch.setitem(REVIEWED_GRAPHS, ("test", "example"), graph_digest(graph))
    assert reviewed_diagram("test", graph)
    assert reviewed_diagram("other", graph) is None
    assert reviewed_diagram("test", {**graph, "graph_id": "elsewhere"}) is None
    assert reviewed_diagram("test", {**graph, "nodes": []}) is None


def test_built_pigment_page_draws_only_the_selected_native_relationships():
    root = Path(__file__).resolve().parents[1]
    html = (root / "pages/terpenoids/carotene.html").read_text()
    fragments = html.split('<figure class="mechanism-diagram"')[1:]
    assert len(fragments) == len(REVIEWED_GRAPHS)
    rendered = {}
    for fragment in fragments:
        diagram = ET.fromstring("<svg " + fragment.split("<svg ", 1)[1].split("</svg>", 1)[0] + "</svg>")
        key = diagram.find("s:title", NS).text
        rendered[key] = diagram
    for _, graph_id in REVIEWED_GRAPHS:
        path = root / "data/causal_graphs/OENHQHLEOONYIE-JLTXGRSLSA-N" / f"{graph_id}.yaml"
        graph = yaml.safe_load(path.read_text())["graph"]
        diagram = rendered[graph.get("title") or graph_id]
        assert_label_clearance(diagram, graph)
        assert [
            (edge.get("data-subject"), edge.get("data-object"), edge.find("s:text", NS).text)
            for edge in diagram.findall('.//s:g[@class="graph-edge"]', NS)
        ] == [(edge["subject"], edge["object"], edge["predicate"]) for edge in graph["edges"]]


def svg(graph, instance="one"):
    html = str(graph_svg(graph, instance))
    return ET.fromstring(html[html.index("<svg ") : html.index("</svg>") + 6])


def test_cycles_parallel_edges_isolated_and_unresolved_nodes_are_visible():
    graph = {
        "title": "Mechanism",
        "nodes": [
            {"node_id": "a", "label": "Source"},
            {"node_id": "b", "label": "Target"},
            {"node_id": "alone", "label": "Isolated"},
        ],
        "edges": [
            {"subject": "a", "object": "b", "predicate": "activates"},
            {"subject": "a", "object": "b", "predicate": "binds"},
            {"subject": "b", "object": "a", "predicate": "feedback"},
            {"subject": "b", "object": "b", "predicate": "self"},
            {"subject": "b", "object": "missing", "predicate": "causes"},
        ],
    }
    root = svg(graph)
    nodes = root.findall('.//s:g[@class="graph-node"]', NS)
    edges = root.findall('.//s:g[@class="graph-edge"]', NS)
    assert {n.attrib["data-node-id"] for n in nodes} == {"a", "b", "alone", "missing"}
    assert len(edges) == 5
    assert len({e.find("s:path", NS).attrib["d"] for e in edges}) == 5
    assert all(e.find("s:path", NS).attrib.get("marker-end") for e in edges)
    assert "UNRESOLVED" in "".join(root.itertext())
    assert graph["nodes"][-1]["node_id"] == "alone"  # source remains untouched


def test_labels_evidence_and_ids_are_escaped_and_keyboard_accessible():
    attack = '<script>alert("x")</script> & "quoted"'
    graph = {
        "title": attack,
        "nodes": [{"node_id": attack, "label": attack}],
        "edges": [
            {
                "subject": attack,
                "object": attack,
                "predicate": attack,
                "evidence": [{"reference": "PMID:123"}],
            }
        ],
    }
    root = svg(graph)
    assert root.find(".//s:script", NS) is None
    assert attack in "".join(root.itertext())
    assert "PMID:123" in "".join(root.itertext())
    assert all(g.attrib["tabindex"] == "0" for g in root.findall(".//s:g", NS))
    assert root.attrib["aria-labelledby"]


def test_multiple_graphs_have_distinct_markers_and_deterministic_output():
    graph = {"nodes": [{"node_id": "a", "label": "A"}], "edges": []}
    one, two = svg(graph, "one"), svg(graph, "two")
    assert one.find(".//s:marker", NS).attrib["id"] != two.find(".//s:marker", NS).attrib["id"]
    assert str(graph_svg(graph, "one")) == str(graph_svg(graph, "one"))
    assert "<svg" not in str(graph_svg({}))


def assert_label_clearance(diagram, graph):
    """Compare painted areas in SVG units, including the predicate's 4px outline."""
    left, top, width, height = map(float, diagram.get("viewBox").split())
    occupied = []
    for rect in diagram.findall('.//s:g[@class="graph-node"]/s:rect', NS):
        x, y, w, h = (float(rect.get(k)) for k in ("x", "y", "width", "height"))
        occupied.append((x, y, x + w, y + h))
    labels = diagram.findall('.//s:g[@class="graph-edge"]/s:text', NS)
    assert [label.text for label in labels] == [edge["predicate"] for edge in graph["edges"]]
    for label in labels:
        x, y = float(label.get("x")), float(label.get("y"))
        assert not any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in occupied), (label.text, x, y)
    for label in labels:
        x, y = float(label.get("x")), float(label.get("y"))
        half = float(label.get("textLength", 7 * len(label.text))) / 2 + 2
        box = x - half, y - 15, x + half, y + 6
        assert left <= box[0] < box[2] <= left + width
        assert top <= box[1] < box[3] <= top + height
        for x0, y0, x1, y1 in occupied:
            assert box[2] <= x0 or box[0] >= x1 or box[3] <= y0 or box[1] >= y1, (
                label.text,
                box,
                (x0, y0, x1, y1),
            )
        occupied.append(box)


def test_crossing_edges_with_distinct_endpoints_reserve_separate_labels():
    graph = {
        "nodes": [{"node_id": key} for key in "abcd"],
        "edges": [
            {"subject": "a", "object": "d", "predicate": "has activity"},
            {"subject": "b", "object": "c", "predicate": "inhibits"},
        ],
    }
    diagram = svg(graph)
    assert_label_clearance(diagram, graph)
    # Later arrows must not paint through earlier labels.
    clip = diagram.find(".//s:clipPath", NS)
    assert clip is not None
    assert clip.find("s:path", NS).get("clip-rule") == "evenodd"
    for path in diagram.findall('.//s:g[@class="graph-edge"]/s:path', NS):
        assert path.get("clip-path") == f"url(#{clip.get('id')})"


def test_edge_skipping_a_column_clears_the_intervening_node():
    # The first seed places d three columns away before the second reaches it via x.
    graph = {
        "nodes": [{"node_id": key} for key in "asxbcd"],
        "edges": [
            {"subject": a, "object": b, "predicate": "links"} for a, b in ("xd", "ab", "bc", "cd", "sx")
        ],
    }
    assert_label_clearance(svg(graph), graph)


@pytest.mark.parametrize(
    "slug,index",
    [
        ("alkaloids/congocidine", 0),
        ("polyketides/daunorubicin", 0),
        ("polyketides/mycophenolic-acid", 5),
    ],
)
def test_issue_1293_diagrams_remain_unpublished_and_labels_are_clear(slug, index):
    path = render_pages.CORPUS_DIR / f"{slug}.yaml"
    graph = render_pages.build_record(path, render_pages.read_natural_product(path))["graphs"][index]
    assert graph["diagram"] is None
    assert_label_clearance(svg(graph), graph)


def test_long_and_crowded_labels_stay_in_view_for_every_edge_direction():
    graph = {
        "nodes": [{"node_id": key} for key in "abc"],
        "edges": [
            {"subject": a, "object": b, "predicate": f"long_predicate_for_relationship_{i}"}
            for i, (a, b) in enumerate(["ab", "ac", "bc", "ba", "bb"] * 6)
        ],
    }
    assert_label_clearance(svg(graph), graph)
    assert graph_svg(graph) == graph_svg(graph)
