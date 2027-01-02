"""Exercise SVG layout, integrity, safety and the reviewed publication boundary."""

import math
import re
import xml.etree.ElementTree as ET

import pytest

from naturalproductmech.site_diagram import REVIEWED_GRAPHS, graph_digest, graph_svg, reviewed_diagram
from scripts import render_pages
from tests.test_site_browser import probe

NS = {"s": "http://www.w3.org/2000/svg"}


def test_reviewed_diagram_is_limited_to_the_selected_record_and_graph_content(monkeypatch):
    graph = {"graph_id": "example", "nodes": [{"node_id": "first", "label": "Input"}], "edges": []}
    monkeypatch.setitem(REVIEWED_GRAPHS, ("test", "example"), graph_digest(graph))
    assert reviewed_diagram("test", graph)
    assert reviewed_diagram("other", graph) is None
    assert reviewed_diagram("test", {**graph, "graph_id": "elsewhere"}) is None
    assert reviewed_diagram("test", {**graph, "nodes": []}) is None


def test_radicicol_draws_reviewed_branches_and_keeps_single_steps_as_tables():
    path = render_pages.CORPUS_DIR / "polyketides/radicicol.yaml"
    graphs = render_pages.build_record(path, render_pages.read_natural_product(path))["graphs"]
    assert {g["graph_id"] for g in graphs if g["diagram"]} == {
        "radicicol-hsp90-inhibition",
        "radicicol-rdc2-database-chlorination",
        "radicicol-rdc1-rdc5-proposed-pks-roles",
    }


def test_published_diagrams_match_their_graphs_and_keep_the_evidence_tables(record_paths, records):
    seen = set()
    for path, doc in zip(record_paths, records, strict=True):
        graphs = doc.get("causal_graphs")
        if not graphs:
            continue
        page = render_pages.record_href(doc, path)
        html = (render_pages.PAGES_DIR / page).read_text()
        count = 0
        for number, graph in enumerate(graphs, 1):
            table = f'aria-label="Causal graph {number} edges"><table>'
            assert table in html
            key = (doc["identifier"], graph["graph_id"])
            if key not in REVIEWED_GRAPHS:
                continue
            seen.add(key)
            count += 1
            assert graph_digest(graph) == REVIEWED_GRAPHS[key]
            figure = str(reviewed_diagram(doc["identifier"], graph))
            assert figure + '\n<div class="scroll" role="region" tabindex="0" ' + table in html
            diagram = ET.fromstring(figure[figure.index("<svg ") : figure.index("</svg>") + 6])
            assert_accessible_diagram(diagram, graph)
        assert html.count('<figure class="mechanism-diagram"') == count
    assert seen == REVIEWED_GRAPHS.keys()


def assert_accessible_diagram(diagram, graph):
    assert_label_clearance(diagram, graph)
    assert diagram.find("s:title", NS).text == (graph.get("title") or graph["graph_id"])
    assert "adjacent table" in diagram.find("s:desc", NS).text
    labels = {n["node_id"]: n.get("label") or n["node_id"] for n in graph["nodes"]}
    nodes = diagram.findall('.//s:g[@class="graph-node"]', NS)
    assert [node.get("data-node-id") for node in nodes] == list(labels)
    edges = diagram.findall('.//s:g[@class="graph-edge"]', NS)
    for arrow, edge in zip(edges, graph["edges"], strict=True):
        source, target = edge["subject"], edge["object"]
        assert (arrow.get("data-subject"), arrow.get("data-object")) == (source, target)
        assert arrow.find("s:path", NS).get("marker-end")
        # A phone can pan the diagram, but one whole predicate must fit at native size.
        available = 390 - 2 * 20 - 2  # page padding and frame borders
        assert float(arrow.find("s:text", NS).get("textLength")) + 4 <= available
        text = f"{labels[source]} — {edge['predicate']} → {labels[target]}"
        assert arrow.get("aria-label").startswith(text)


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


def layout_example(pairs, lengths):
    return {
        "nodes": [{"node_id": key} for key in sorted(set("".join(pairs)))],
        "edges": [
            {"subject": a, "object": b, "predicate": str(i).zfill(length)}
            for i, ((a, b), length) in enumerate(zip(pairs, lengths, strict=True))
        ],
    }


def path_points(edge):
    return [
        (float(x), float(y))
        for x, y in re.findall(r"(-?[\d.]+),(-?[\d.]+)", edge.find("s:path", NS).get("d"))
    ]


def predicate_box(label):
    x, y = float(label.get("x")), float(label.get("y"))
    half = float(label.get("textLength")) / 2 + 2
    return x - half, y - 15, x + half, y + 6


def assert_label_clearance(diagram, graph):
    """Compare painted areas in SVG units, including the predicate's 4px outline."""
    left, top, width, height = map(float, diagram.get("viewBox").split())
    occupied = []
    for rect in diagram.findall('.//s:g[@class="graph-node"]/s:rect', NS):
        x, y, w, h = (float(rect.get(k)) for k in ("x", "y", "width", "height"))
        occupied.append((x, y, x + w, y + h))
    labels = diagram.findall('.//s:g[@class="graph-edge"]/s:text', NS)
    assert [label.text for label in labels] == [edge["predicate"] for edge in graph["edges"]]
    label_boxes = list(map(predicate_box, labels))
    for label, box in zip(labels, label_boxes, strict=True):
        assert left <= box[0] < box[2] <= left + width
        assert top <= box[1] < box[3] <= top + height
        for x0, y0, x1, y1 in occupied:
            assert box[2] <= x0 or box[0] >= x1 or box[3] <= y0 or box[1] >= y1, (
                label.text,
                box,
                (x0, y0, x1, y1),
            )
        occupied.append(box)

    # The stroke itself must be clear, without a mask cutting out most of an edge.
    # A cubic lies within the bounds of its endpoints and control points.
    arrivals = set()
    for edge in diagram.findall('.//s:g[@class="graph-edge"]', NS):
        path = edge.find("s:path", NS)
        assert path.get("clip-path") is None
        points = path_points(edge)
        assert points[-1] not in arrivals
        arrivals.add(points[-1])
        segments = (
            [points[:2], points[1:-1], points[-2:]]
            if "C" in path.get("d")
            else list(zip(points, points[1:], strict=False))
        )
        for segment in segments:
            xs, ys = zip(*segment, strict=True)
            for x0, y0, x1, y1 in label_boxes:
                assert (
                    max(xs) + 1.5 <= x0 or min(xs) - 1.5 >= x1 or max(ys) + 1.5 <= y0 or min(ys) - 1.5 >= y1
                ), (path.get("d"), (x0, y0, x1, y1))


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


@pytest.mark.parametrize("count", [2, 24])
def test_parallel_predicates_follow_distinct_visible_paths_to_their_targets(count):
    graph = layout_example(["ab"] * count, [31] * count)
    diagram = svg(graph)
    assert_label_clearance(diagram, graph)
    edges = diagram.findall('.//s:g[@class="graph-edge"]', NS)
    routes = [path_points(edge) for edge in edges]
    target = diagram.find('.//s:g[@data-node-id="b"]/s:rect', NS)
    for edge, route in zip(edges, routes, strict=True):
        (sx, sy), (end, y) = route[:2]
        tx, ty = route[-1]
        assert tx == float(target.get("x"))
        assert float(target.get("y")) < ty < float(target.get("y")) + float(target.get("height"))
        # A full uninterrupted run immediately underneath each predicate.
        left, _, right, bottom = predicate_box(edge.find("s:text", NS))
        assert sy == y and sx < left < right < end and 0 < y - bottom <= 8


def test_return_labels_leave_the_loop_arrowhead_intact():
    graph = layout_example(["ab", "ab", "ba", "ba", "cc"], [5, 5, 51, 51, 5])
    diagram = svg(graph)
    assert_label_clearance(diagram, graph)
    marker = diagram.find(".//s:marker", NS)
    edges = diagram.findall('.//s:g[@class="graph-edge"]', NS)
    # Bound the entire oriented triangle, including its base.
    w, h = float(marker.get("markerWidth")), float(marker.get("markerHeight"))
    dx, dy = float(marker.get("refX")), float(marker.get("refY"))
    corners = [(-dx, -dy), (w - dx, h / 2 - dy), (-dx, h - dy)]
    for edge in edges:
        (x, y), (tx, ty) = path_points(edge)[-2:]
        angle = math.atan2(ty - y, tx - x)
        cos, sin = math.cos(angle), math.sin(angle)
        xs = [tx + u * cos - v * sin for u, v in corners]
        ys = [ty + u * sin + v * cos for u, v in corners]
        for other in edges:
            x0, y0, x1, y1 = predicate_box(other.find("s:text", NS))
            assert max(xs) <= x0 or x1 <= min(xs) or max(ys) <= y0 or y1 <= min(ys)


@pytest.mark.parametrize(("key", "count", "pairs"), [("a", 87, ["ab"]), ("c", 29, ["ab", "ac", "bc"])])
def test_wide_node_text_stays_inside_its_box(key, count, pairs):
    graph = layout_example(pairs, [31] * len(pairs))
    node = next(n for n in graph["nodes"] if n["node_id"] == key)
    node["label"] = "W" * count
    diagram = svg(graph)
    assert_label_clearance(diagram, graph)
    group = diagram.find(f'.//s:g[@data-node-id="{key}"]', NS)
    rect = group.find("s:rect", NS)
    left, top, w, h = (float(rect.get(attr)) for attr in ("x", "y", "width", "height"))
    lines = group.findall("s:text", NS)[1:]
    assert "".join(line.text for line in lines) == node["label"]
    for line in lines:
        # 29 Ws measured 348 units on the reviewer's 13px system font.
        width = float(line.get("textLength", 12 * len(line.text)))
        assert left < float(line.get("x")) <= left + w - 10 - width
        assert top + 13 <= float(line.get("y")) <= top + h - 5


def test_phone_starts_at_native_size_and_fit_is_opt_in():
    figure = str(graph_svg(layout_example(["ab", "bc"], [31, 31])))
    assert "Fit to width" in figure
    assert "overflow:auto" in figure
    assert re.search(r'<input type="checkbox" id="[^"]+-scale"\s*/>', figure)
    assert re.search(r":checked\s*~\s*div svg\s*\{width:100%;height:auto", figure)
    assert ".mechanism-svg{width:100%" not in figure


@pytest.fixture(scope="module")
def stroke_runs(tmp_path_factory):
    """Measure actual SVG strokes in one browser session for all five figures."""
    path = render_pages.CORPUS_DIR / "polyketides/mycophenolic-acid.yaml"
    graphs = render_pages.build_record(path, render_pages.read_natural_product(path))["graphs"]
    original = next(g for g in graphs if g["graph_id"] == "mycophenolic-acid-pb864-sidechain-reconstitution")

    sources = [f"S{i}" for i in range(12)]
    targets = [f"T{i}" for i in range(12)]
    pairs = list(zip(sources, reversed(targets), strict=True)) + [("hub", source) for source in sources]
    dense = {
        "nodes": [{"node_id": key} for key in ["hub", *sources, *targets]],
        "edges": [{"subject": a, "object": b, "predicate": f"edge {i}"} for i, (a, b) in enumerate(pairs, 1)],
    }
    tall = {
        "nodes": [{"node_id": "A"}, {"node_id": "C", "label": "word " * 360}, {"node_id": "B"}],
        "edges": [
            {"subject": "A", "object": "C", "predicate": "one"},
            {"subject": "A", "object": "B", "predicate": "two"},
            {"subject": "A", "object": "B", "predicate": "six"},
        ],
    }
    page = (render_pages.REPO_ROOT / "pages/terpenoids/carotene.html").read_text()
    published = re.findall(r'<figure class="mechanism-diagram".*?</figure>', page, re.S)
    assert len(published) == 2
    figures = [graph_svg(original), graph_svg(dense), graph_svg(tall), *published]
    return probe(
        tmp_path_factory.mktemp("stroke-runs"),
        "<!doctype html><html><head></head><body>" + "".join(figures) + "</body></html>",
        """
        return Array.from(document.querySelectorAll("figure svg"), svg => {
          const paths = Array.from(svg.querySelectorAll(".graph-edge path"));
          const boxes = paths.map(path => {
            const {x, y, width, height} = path.getBBox();
            const r = parseFloat(getComputedStyle(path).strokeWidth) / 2;
            return {left: x-r, right: x+width+r, top: y-r, bottom: y+height+r};
          });
          let longest = 0, pair = [];
          for (const [i, path] of paths.entries()) {
            const first = Array(paths.length).fill(-1);
            const length = path.getTotalLength();
            for (let distance = 0; distance <= length; distance += 0.25) {
              const pt = path.getPointAtLength(distance);
              for (const [j, box] of boxes.entries()) {
                if (j === i) continue;
                if (pt.x < box.left || pt.x > box.right || pt.y < box.top || pt.y > box.bottom ||
                    !paths[j].isPointInStroke(pt)) {
                  first[j] = -1;
                  continue;
                }
                if (first[j] < 0) first[j] = distance;
                if (distance - first[j] > longest) {
                  longest = distance - first[j];
                  pair = [i, j];
                }
              }
            }
          }
          return {edges: paths.length, longest, pair};
        });
        """,
    )


@pytest.mark.parametrize(
    ("index", "edge_count"),
    [(0, 42), (1, 24), (2, 3), (3, 3), (4, 2)],
    ids=["original-42", "reverse-12", "tall-node", "published-1", "published-2"],
)
def test_longest_centerline_run_inside_another_stroke(stroke_runs, index, edge_count):
    result = stroke_runs[index]
    assert result["edges"] == edge_count
    # A right-angle crossing spans one 1.7-unit stroke. Sample every quarter SVG unit.
    assert result["longest"] <= 2, result
