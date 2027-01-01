"""Deterministic, dependency-free SVG diagrams for record mechanism graphs.

Adapted from NaturalProductMech PR 164, commit 507d34f2e07a.
The static graph supplements the record's evidence table.
"""

from __future__ import annotations

import json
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


# Each predicate sits over a private horizontal run leaving its subject.
# The next column's arrowheads occupy a separate strip, even at maximum fan-in.
_BOX_WIDTH = 236
_PADDING = 12
_CHAR_WIDTH = 8
_PORT_GAP = 34
_HEADROOM = 20
_TRACK_GAP = 14


def _layout(pairs: list[tuple[str, str]], lengths: list[int], lines: dict[str, list[str]]):
    """Allocate the ports and track space first, then route the arrows between them."""
    outgoing, incoming = defaultdict(list), defaultdict(list)
    for i, (a, b) in enumerate(pairs):
        outgoing[a].append(i)
        incoming[b].append(i)

    nodes = list(lines)
    levels = {}
    seeds = [key for key in nodes if not incoming[key]]
    for seed in seeds + nodes:
        if seed in levels:
            continue
        levels[seed] = 0
        queue = deque([seed])
        while queue:
            source = queue.popleft()
            for i in outgoing[source]:
                target = pairs[i][1]
                if target not in levels:
                    levels[target] = levels[source] + 1
                    queue.append(target)

    # Route every edge that cannot cross a single gap above the nodes.
    # Separate tracks on both sides keep parallel paths from sharing a bend.
    strips = defaultdict(int)
    exits, entries = defaultdict(int), defaultdict(int)
    bypass = {}
    for i, (a, b) in enumerate(pairs):
        start, end = levels[a], levels[b]
        strips[start] = max(strips[start], lengths[i] + 32)
        if end != start + 1:
            exits[start] += _TRACK_GAP
            entries[end] += _TRACK_GAP
            bypass[i] = (exits[start], entries[end], (len(bypass) + 1) * _TRACK_GAP)

    columns = []
    width = 0
    for level in range(max(levels.values()) + 1):
        x = width + entries[level] + _HEADROOM + 24
        columns.append(x)
        width = x + _BOX_WIDTH + strips[level] + exits[level] + 24

    top = 24 + len(bypass) * _TRACK_GAP
    next_y = [top] * len(columns)
    boxes = {}
    starts, ends = {}, {}
    for key in nodes:
        level = levels[key]
        degree = max(len(outgoing[key]), len(incoming[key]))
        height = max(92, 40 + len(lines[key]) * 17, degree * _PORT_GAP + 20)
        y = next_y[level]
        boxes[key] = columns[level], y, height
        next_y[level] += height + 32
        for ports, indices in ((starts, outgoing[key]), (ends, incoming[key])):
            first = y + (height - (len(indices) - 1) * _PORT_GAP) // 2
            for offset, i in enumerate(indices):
                ports[i] = first + offset * _PORT_GAP

    routes = []
    for i, (a, b) in enumerate(pairs):
        sx, sy = boxes[a][0] + _BOX_WIDTH, starts[i]
        tx, ty = boxes[b][0], ends[i]
        run = strips[levels[a]]
        right, left = sx + run, tx - _HEADROOM
        if i in bypass:
            out_track, in_track, rise = bypass[i]
            right += out_track
            left -= in_track
            lane = top - rise
            middle = f"L{right},{lane} L{left},{lane} L{left},{ty}"
        else:
            bend = (right + left) // 2
            middle = f"C{bend},{sy} {bend},{ty} {left},{ty}"
        path = f"M{sx},{sy} L{right},{sy} {middle} L{tx},{ty}"
        routes.append((path, sx + run / 2, sy - 10))
    return boxes, routes, width, max(next_y)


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
    pairs = [(str(edge["subject"]), str(edge["object"])) for edge in edges]
    predicates = [str(edge.get("predicate") or "related to") for edge in edges]
    lengths = [7 * len(predicate) for predicate in predicates]
    # Match the wrapping budget to the SVG advance even for wide glyphs.
    inner_width = _BOX_WIDTH - 2 * _PADDING
    lines = {
        key: textwrap.wrap(str(node.get("label") or key), inner_width // _CHAR_WIDTH) or [key]
        for key, node in nodes.items()
    }
    boxes, routes, width, height = _layout(pairs, lengths, lines)
    edge_markup = []
    for edge, (a, b), predicate, length, (path, lx, ly) in zip(
        edges, pairs, predicates, lengths, routes, strict=True
    ):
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
            f'stroke-width="1.7" stroke-linejoin="round" marker-end="url(#{uid}-arrow)"/>',
            f'<text x="{lx:g}" y="{ly:g}" text-anchor="middle" fill="#334155" '
            f'textLength="{length}" lengthAdjust="spacingAndGlyphs" '
            'style="paint-order:stroke;stroke:#f8fafc;stroke-width:4;stroke-linejoin:round">'
            f"{escape(predicate)}</text></g>",
        ]
    out = [
        '<figure class="mechanism-diagram" style="margin:1rem 0">',
        "<figcaption>Directed graph · arrows run from subject to object. "
        "Scroll to explore. Focus or hover over a node or arrow for details. "
        "The evidence table follows.</figcaption>",
        f'<input type="checkbox" id="{uid}-scale"/><label for="{uid}-scale"> Fit to width</label>',
        f"<style>#{uid}-scale:checked ~ div svg {{width:100%;height:auto}}</style>",
        '<div tabindex="0" role="region" aria-label="Scrollable mechanism graph" '
        'style="overflow:auto;max-height:75vh;border:1px solid #94a3b8;'
        'border-radius:8px;background:#f8fafc">',
        f'<svg xmlns="http://www.w3.org/2000/svg" class="mechanism-svg" role="group" '
        f'aria-labelledby="{uid}-title {uid}-desc" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        'style="display:block;max-width:none;font:13px system-ui,sans-serif;color:#172033">',
        f'<title id="{uid}-title">{escape(title)}</title>',
        f'<desc id="{uid}-desc">{len(nodes)} nodes and {len(edges)} directed relationships. '
        "Labels and evidence are also available in the adjacent table.</desc>",
        f'<defs><marker id="{uid}-arrow" markerWidth="10" markerHeight="8" '
        'refX="11" refY="4" orient="auto" markerUnits="userSpaceOnUse">'
        '<path d="M0,0 L10,4 L0,8 Z" fill="#475569"/></marker></defs>',
        "<style>.mechanism-svg{height:auto}.mechanism-svg .graph-node:focus rect,"
        ".mechanism-svg .graph-node:hover rect"
        "{stroke:#0369a1;stroke-width:3}.mechanism-svg .graph-edge:focus path,"
        ".mechanism-svg .graph-edge:hover path{stroke:#0369a1;stroke-width:3}</style>",
        *edge_markup,
    ]
    for key, node in nodes.items():
        x, y, box_h = boxes[key]
        node_type = str(node.get("node_type") or "NODE")
        label = str(node.get("label") or key)
        detail = f"{label} ({node_type}); {key}"
        if node.get("grounding"):
            detail += "; " + str(node["grounding"])
        dash = ' stroke-dasharray="5 3"' if node.get("unresolved") else ""
        out += [
            f'<g class="graph-node" tabindex="0" role="group" aria-label="{escape(detail, quote=True)}" '
            f'data-node-id="{escape(key, quote=True)}"><title>{escape(detail)}</title>',
            f'<rect x="{x}" y="{y}" width="{_BOX_WIDTH}" height="{box_h}" rx="8" '
            f'fill="#e0f2fe" stroke="#0369a1"{dash}/>',
            f'<text x="{x + _PADDING}" y="{y + 19}" fill="#075985" font-size="10" '
            f'textLength="{min(inner_width, 6 * len(node_type))}" lengthAdjust="spacingAndGlyphs">'
            f"{escape(node_type)}</text>",
        ]
        for i, line in enumerate(lines[key]):
            out.append(
                f'<text x="{x + _PADDING}" y="{y + 39 + i * 17}" fill="#172033" '
                f'textLength="{min(inner_width, _CHAR_WIDTH * len(line))}" lengthAdjust="spacingAndGlyphs">'
                f"{escape(line)}</text>"
            )
        out.append("</g>")
    out.append("</svg></div></figure>")
    return Markup("\n".join(out))
