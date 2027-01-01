"""Deterministic, dependency-free SVG diagrams for record mechanism graphs.

Adapted from NaturalProductMech PR 164, commit 507d34f2e07a.
The static graph supplements the record's evidence table.
"""

from __future__ import annotations

import json
import math
import textwrap
from collections import defaultdict, deque
from hashlib import sha256
from html import escape

from markupsafe import Markup


def graph_digest(graph: dict) -> str:
    raw = json.dumps(graph, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return sha256(raw.encode()).hexdigest()


REVIEWED_GRAPHS = {
    ("CHEBI:17579", "beta-carotene-dclcyb1-complementation"): (
        "2e58432b0df3208114fc2f966597f86631a07f3681b10717bdfe637b755fb9db"
    ),
    ("CHEBI:17579", "beta-carotene-dclcyb2-krd-complementation"): (
        "a4dda2472449e2d20f6bdd6059069ad56878b22567432fe6cb6de5ea2b426deb"
    ),
}


def reviewed_diagram(record_id: str, graph: dict):
    expected = REVIEWED_GRAPHS.get((record_id, graph.get("graph_id")))
    if expected and graph_digest(graph) == expected:
        return graph_svg(graph, record_id)
    return None


# Rectangles are in SVG units, including clearance for outlines and focus strokes.
_Box = tuple[float, float, float, float]


def _reserve_label(x: float, y: float, length: int, occupied: list[_Box]) -> float:
    """Find the nearest free baseline at this edge's anchor, then reserve its full extent."""
    left, right = x - length / 2 - 5, x + length / 2 + 5
    # A 13px label extends farther above its baseline than below. Each obstacle
    # spanning this x range rules out an interval of baselines, not just one point.
    ascent, descent = 17, 8
    blocked = sorted(
        (top - descent, bottom + ascent) for x0, top, x1, bottom in occupied if left < x1 and x0 < right
    )
    above = below = y
    for start, end in blocked:
        if start < below < end:
            below = end
    for start, end in reversed(blocked):
        if start < above < end:
            above = start
    baseline = above if y - above <= below - y else below
    occupied.append((left, baseline - ascent, right, baseline + descent))
    return baseline


def graph_svg(graph: dict, instance: str = "graph") -> Markup:
    """Render every supplied node and directed edge, including cycles/isolates.

    Breadth-first layers keep small mechanisms readable. Disconnected components
    and cyclic components get their own seeds. Missing endpoints are explicit
    dashed placeholders rather than silently omitted claims.
    """
    nodes = {str(n["node_id"]): dict(n) for n in (graph.get("nodes") or [])}
    edges = graph.get("edges") or []
    if not nodes and not edges:
        return Markup('<p class="graph-empty">No graph nodes or edges recorded.</p>')
    for edge in edges:
        for key in ("subject", "object"):
            node_id = str(edge[key])
            nodes.setdefault(
                node_id, {"node_id": node_id, "label": node_id, "node_type": "UNRESOLVED", "unresolved": True}
            )
    uid = (
        "graph-"
        + sha256((str(instance) + json.dumps(graph, sort_keys=True, default=str)).encode()).hexdigest()[:16]
    )
    title = str(graph.get("title") or graph.get("graph_id") or "Mechanism graph")
    children: dict[str, list[str]] = defaultdict(list)
    indegree = dict.fromkeys(nodes, 0)
    for edge in edges:
        a, b = str(edge["subject"]), str(edge["object"])
        children[a].append(b)
        indegree[b] += 1
    levels: dict[str, int] = {}
    seeds = [n for n in nodes if not indegree[n]]
    for seed in seeds + list(nodes):
        if seed in levels:
            continue
        levels[seed] = 0
        queue = deque([seed])
        while queue:
            source = queue.popleft()
            for target in children[source]:
                if target not in levels:
                    levels[target] = levels[source] + 1
                    queue.append(target)
    lines = {key: textwrap.wrap(str(n.get("label") or key), 29) or [key] for key, n in nodes.items()}
    box_h = max(76, 40 + max(map(len, lines.values())) * 17)
    box_w, row_gap = 236, 90
    predicates = [str(edge.get("predicate") or "related to") for edge in edges]
    # Use the same advance for layout and SVG textLength, independent of the
    # installed system font. Widen only gaps carrying long forward predicates.
    lengths = [7 * len(predicate) for predicate in predicates]
    gaps = [180] * max(levels.values())
    for edge, length in zip(edges, lengths, strict=True):
        level = levels[str(edge["subject"])]
        if levels[str(edge["object"])] == level + 1:
            gaps[level] = max(gaps[level], length + 32)
    columns = [60]
    for gap in gaps:
        columns.append(columns[-1] + box_w + gap)
    rows: dict[int, int] = defaultdict(int)
    positions = {}
    for key in nodes:
        level = levels[key]
        positions[key] = (columns[level], 70 + rows[level] * (box_h + row_gap))
        rows[level] += 1
    width = max(x for x, _ in positions.values()) + box_w + 100
    height = max(y for _, y in positions.values()) + box_h + 100
    # The longest back-edge excursion gets space inside the viewBox.
    height += len(edges) * 10
    occupied = [(x - 2, y - 2, x + box_w + 2, y + box_h + 2) for x, y in positions.values()]
    edge_markup = []
    parallel: dict[tuple[str, str], int] = defaultdict(int)
    for index, (edge, predicate, length) in enumerate(zip(edges, predicates, lengths, strict=True)):
        a, b = str(edge["subject"]), str(edge["object"])
        x1, y1 = positions[a]
        x2, y2 = positions[b]
        pair = (a, b)
        offset = parallel[pair] * 22
        parallel[pair] += 1
        if x2 > x1:
            sx, sy, tx, ty = x1 + box_w, y1 + box_h / 2, x2, y2 + box_h / 2
            bend = (sx + tx) / 2
            path = f"M{sx},{sy} C{bend},{sy - offset} {bend},{ty - offset} {tx},{ty}"
            if sy == ty and levels[b] > levels[a] + 1:
                # Take the gutter above the row instead of hiding a straight
                # arrow and its predicate behind every intervening node.
                lane = y1 - 14 - offset
                path = (
                    f"M{sx},{sy} C{sx + 90},{sy} {sx},{lane} {sx + 90},{lane} "
                    f"H{tx - 90} C{tx},{lane} {tx - 90},{ty} {tx},{ty}"
                )
                lx, ly = bend, lane - 10
            elif sy != ty and tx - sx >= 1.5 * length + 32:
                # Anchor diagonals nearer their subject, at t=1/3 on the cubic,
                # so two crossing arrows keep their labels on opposite arms.
                lx = (8 * sx + 18 * bend + tx) / 27
                ly = (20 * sy + 7 * ty - 18 * offset) / 27 - 10
            else:
                lx, ly = bend, (sy + ty) / 2 - 10 - offset * 0.75
        elif x1 == x2 and a != b:
            sx, sy, tx, ty = x1 + box_w, y1 + box_h / 2, x2 + box_w, y2 + box_h / 2
            lane = sx + 65 + offset
            path = f"M{sx},{sy} C{lane},{sy} {lane},{ty} {tx},{ty}"
            lx, ly = lane, (sy + ty) / 2
        elif a == b:
            sx, sy = x1 + box_w - 30, y1
            path = f"M{sx},{sy} C{sx + 100},{sy - 60 - offset} {sx - 80},{sy - 60 - offset} {sx - 50},{sy}"
            lx, ly = sx + 10, sy - 30 - offset
        else:
            sx, sy, tx, ty = x1 + box_w / 2, y1 + box_h, x2 + box_w / 2, y2 + box_h
            lane = max(sy, ty) + 40 + index * 10 + offset
            path = f"M{sx},{sy} C{sx},{lane} {tx},{lane} {tx},{ty}"
            lx, ly = (sx + tx) / 2, lane - 5
        ly = _reserve_label(lx, ly, length, occupied)
        evidence = "; ".join(
            str(e.get("reference", "")) for e in edge.get("evidence", []) if isinstance(e, dict)
        )
        details = f"{nodes[a].get('label', a)} — {predicate} → {nodes[b].get('label', b)}"
        if evidence:
            details += "; Evidence: " + evidence
        edge_markup += [
            f'<g class="graph-edge" tabindex="0" role="group" aria-label="{escape(details, quote=True)}" '
            f'data-subject="{escape(a, quote=True)}" data-object="{escape(b, quote=True)}">',
            f'<title>{escape(details)}</title><path d="{path}" fill="none" stroke="#475569" '
            f'stroke-width="1.7" marker-end="url(#{uid}-arrow)" clip-path="url(#{uid}-lanes)"/>',
            f'<text x="{lx:g}" y="{ly:g}" text-anchor="middle" fill="#334155" '
            f'textLength="{length}" lengthAdjust="spacingAndGlyphs" '
            'style="paint-order:stroke;stroke:#f8fafc;stroke-width:4;stroke-linejoin:round">'
            f"{escape(predicate)}</text></g>",
        ]
    # Crowded lanes and loops may need room beyond any side of the original canvas.
    left = min(0, math.floor(min(box[0] for box in occupied)) - 8)
    top = min(0, math.floor(min(box[1] for box in occupied)) - 8)
    width = max(width, math.ceil(max(box[2] for box in occupied)) + 8) - left
    height = max(height, math.ceil(max(box[3] for box in occupied)) + 8) - top
    # Cut each disjoint label rectangle out of the paths' paint area.
    # An arrow drawn later cannot strike through a previously drawn label.
    clip = f"M{left},{top}h{width}v{height}h-{width}Z" + "".join(
        f"M{x0 + 2:g},{y0 + 2:g}H{x1 - 2:g}V{y1 - 2:g}H{x0 + 2:g}Z"
        for x0, y0, x1, y1 in occupied[len(nodes) :]
    )
    out = [
        '<figure class="mechanism-diagram" style="margin:1rem 0">',
        "<figcaption>Directed graph · arrows run from subject to object. "
        "Focus or hover over a node or arrow for details; the evidence table follows.</figcaption>",
        f'<input type="checkbox" id="{uid}-scale"/>'
        f'<label for="{uid}-scale"> Show at full size (scroll to explore)</label>',
        f"<style>#{uid}-scale:checked ~ div svg {{width:{width}px;height:{height}px}}</style>",
        '<div tabindex="0" role="region" aria-label="Scrollable mechanism graph" '
        'style="overflow:auto;max-height:75vh;border:1px solid #94a3b8;'
        'border-radius:8px;background:#f8fafc">',
        f'<svg xmlns="http://www.w3.org/2000/svg" class="mechanism-svg" role="group" '
        f'aria-labelledby="{uid}-title {uid}-desc" '
        f'width="{width}" height="{height}" viewBox="{left} {top} {width} {height}" '
        'style="display:block;max-width:none;font:13px system-ui,sans-serif;color:#172033">',
        f'<title id="{uid}-title">{escape(title)}</title>',
        f'<desc id="{uid}-desc">{len(nodes)} nodes and {len(edges)} directed relationships. '
        "Labels and evidence are also available in the adjacent table.</desc>",
        f'<defs><marker id="{uid}-arrow" markerWidth="10" markerHeight="8" '
        'refX="9" refY="4" orient="auto" markerUnits="userSpaceOnUse">'
        '<path d="M0,0 L10,4 L0,8 Z" fill="#475569"/></marker>'
        f'<clipPath id="{uid}-lanes"><path clip-rule="evenodd" d="{clip}"/></clipPath></defs>',
        "<style>.mechanism-svg{width:100%;height:auto}.mechanism-svg .graph-node:focus rect,"
        ".mechanism-svg .graph-node:hover rect"
        "{stroke:#0369a1;stroke-width:3}.mechanism-svg .graph-edge:focus path,"
        ".mechanism-svg .graph-edge:hover path{stroke:#0369a1;stroke-width:3}</style>",
        *edge_markup,
    ]
    for key, node in nodes.items():
        x, y = positions[key]
        node_type = str(node.get("node_type") or "NODE")
        label = str(node.get("label") or key)
        detail = f"{label} ({node_type}); {key}"
        if node.get("grounding"):
            detail += "; " + str(node["grounding"])
        dash = ' stroke-dasharray="5 3"' if node.get("unresolved") else ""
        out += [
            f'<g class="graph-node" tabindex="0" role="group" aria-label="{escape(detail, quote=True)}" '
            f'data-node-id="{escape(key, quote=True)}"><title>{escape(detail)}</title>',
            f'<rect x="{x}" y="{y}" width="{box_w}" height="{box_h}" rx="8" '
            f'fill="#e0f2fe" stroke="#0369a1"{dash}/>',
            f'<text x="{x + 12}" y="{y + 19}" fill="#075985" font-size="10">{escape(node_type)}</text>',
        ]
        for i, line in enumerate(lines[key]):
            out.append(f'<text x="{x + 12}" y="{y + 39 + i * 17}" fill="#172033">{escape(line)}</text>')
        out.append("</g>")
    out.append("</svg></div></figure>")
    return Markup("\n".join(out))
