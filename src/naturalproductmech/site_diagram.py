"""Deterministic, dependency-free SVG diagrams for record mechanism graphs.

Adapted from NaturalProductMech pull request #164.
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
    ("naturalproductmech:mibig-a1391b5f90", "antimycin-a1b-cytochrome-b-inhibition"): (
        "c5f846ff460ef6d8d2605bf6e28941fb3c8641f59cd3f0b39f304f6ecb6c5bfc"
    ),
    ("naturalproductmech:mibig-f6e5a95e78", "apicidin-hdac-inhibition"): (
        "a50d4144f7fb8e7e3dc9f93fb6bb2e10053e0f5c7d19e3d8ca20df7631a90830"
    ),
    ("CHEBI:15956", "biotin-streptavidin-avidin-binding"): (
        "fb5e3cd5cc5663c85e483f43b1b1f9566f271ea77cc23318f46ebc3dba5c7d86"
    ),
    ("CHEBI:41977", "daunorubicin-dnrk-database-methylation"): (
        "2f0ea160b2d462bdd96f769946c12bc5c090a73daaab706055c7a93634262d5d"
    ),
    ("CHEBI:42223", "emodin-casein-kinase-2-inhibition"): (
        "4661385f5df98ddf430689526f214b4fdc3ae672b770af9f6d58bbf74601279d"
    ),
    ("CHEBI:42223", "emodin-phog-database-anthrone-oxidation"): (
        "19cfc9e21699739c1f4d86e0bdc67f1fbd7c1b7eab716d7f903ade47c9eaab48"
    ),
    ("CHEBI:42223", "emodin-phok-database-substrate-reduction"): (
        "d1dac213a54f262ea4dbbd63d7779d4d53b4734a63fc8d755ba73c4a10ac81cc"
    ),
    ("naturalproductmech:mibig-01731d46ec", "feglymycin-mura-inhibition"): (
        "de9c9e70badcb7e77532403d1129f75b2d3dc80dc4ae8142df57dd3f9fa76853"
    ),
    ("naturalproductmech:mibig-eae1cf3296", "huperzine-a-ache-inhibition"): (
        "82424c2087c2d98ff70655b2e2f1bd9269d43ca7c7034c4075e527c195f8b9ae"
    ),
    ("CHEBI:43572", "kojic-acid-flavus-kojart-database-biosynthesis-secretion"): (
        "0c69cdebb00f6fb391b6150cf7115a6e7e03a74ee2fe549251a4508c99260179"
    ),
    ("CHEBI:43572", "kojic-acid-japonicus-qdo-structural-database-bioactivity"): (
        "1f38e10041d53f7fcddd6f8a60a868fec711ab61fa590fae130ddab1229fe8b9"
    ),
    ("CHEBI:43572", "kojic-acid-kojart-database-biosynthesis-secretion"): (
        "bbd02f441b61234b10216e417186a7b4ad3eb8c59e2068e88f8d4790e7666892"
    ),
    ("CHEBI:43572", "kojic-acid-kpea-kap126-database-regulation"): (
        "3be439d2094ea8fa197936756a607366d4ba5e8cbddb070e62365cb03e031a6b"
    ),
    ("CHEBI:43572", "kojic-acid-pir-yhhw-database-inhibition"): (
        "c5e138c592d779a518dc1f4987055dce8658b51f4f71fca2ab9d3848be9da5b0"
    ),
    ("CHEBI:43572", "kojic-acid-tyrbm-deposited-structures"): (
        "c97acbd186f4acc1e7da380eae848c271e433e15587a1d46ae68f61596f5734c"
    ),
    ("CHEBI:43572", "kojic-acid-tyrosinase-inhibition"): (
        "7ac6a7e25d9a47144b1c64292989d3f23a8ab93a995f3a04bdae68490d92fa1f"
    ),
    ("CHEBI:43572", "kojic-acid-tyrp1-deposited-structures"): (
        "ad713477cc456c933231963106328b71d4f15ca29bd476ba81eb3f8848b2fbed"
    ),
    ("CHEBI:168396", "mycophenolic-acid-impdh-inhibition"): (
        "c56f659cc91809b3bcf0fe0df39ad8bd7627604c315190d605349903459f30b4"
    ),
    ("CHEBI:168396", "mycophenolic-acid-mpag-ibt23078-similarity-context"): (
        "1585274f6aa4add6e37206a601244141dff8e1875fb468ab2c82f00a8912ca20"
    ),
    ("CHEBI:168396", "mycophenolic-acid-mpag-o-methylation"): (
        "f9ee4f207482b81f24b6dd2bf163ca38c2b1d6564b50b5e10e8be29c9353d690"
    ),
    ("CHEBI:168396", "mycophenolic-acid-mpah-prime-structural-reference"): (
        "5e18e51feeb0e0128a6ac06899e1f9c0eb0e8587aac7caf5a25227fd4b86a9e8"
    ),
    ("CHEBI:50202", "naringenin-carbonic-anhydrase-inhibition"): (
        "3b290ae2d6b637f949c83d191661ad9776e1e2d2f1291f162de5d022a50f1872"
    ),
    ("CHEBI:27953", "physostigmine-cholinesterase-inhibition"): (
        "6d28e6be0cd32f09321b0404af84a40770c00f2947ff05cb73200b6c5d2e4e65"
    ),
    ("naturalproductmech:mibig-7fc8631300", "radicicol-hsp90-inhibition"): (
        "87efe9b89f27e49f8ca39ac69ded38048c46d93876bcf3964662da2921739d6a"
    ),
    ("naturalproductmech:mibig-7fc8631300", "radicicol-rdc1-rdc5-proposed-pks-roles"): (
        "7b2ab527650e083f9e61d84629db874f84d998c3f4480a5b5c638762972fbe58"
    ),
    ("naturalproductmech:mibig-7fc8631300", "radicicol-rdc2-database-chlorination"): (
        "fa5300ba19553f0d0f0f9bf19b3f0049d34d21fac53f30c786b09159a57d7d83"
    ),
    ("CHEBI:9200", "soraphen-a-sorm-inferred-o-methylation"): (
        "3aac2977454150353298366d49d0ab67a2144a6ba1aac19eab08bf7a09b24436"
    ),
    ("naturalproductmech:mibig-c702c4be08", "staurosporine-akt-inhibition"): (
        "b92f9eb2fc9c1b7bfb74417df8322d07ece42935aa508f8f9613d72813789dee"
    ),
    ("naturalproductmech:mibig-c702c4be08", "staurosporine-chk1-inhibition"): (
        "858ff62ae1489563d392fbc66172fd0c971c17dd1e5b7cf8cc19ee60280cf249"
    ),
    ("naturalproductmech:mibig-c702c4be08", "staurosporine-pdgfrb-vegfr2-inhibition"): (
        "419653e9fddbc6944272d51a28fac6705e0e1255dd2153de8629c05159dff5cd"
    ),
    ("naturalproductmech:mibig-c702c4be08", "staurosporine-pkc-inhibition"): (
        "5cea26321a1b2b637d58b7e081e0c7c033e3ad371980d1a21a14857dcfc933ce"
    ),
    ("naturalproductmech:mibig-c702c4be08", "staurosporine-plk-inhibition"): (
        "b77be7a19156c703e3d03e4c37e27a52df8e8ddc52c9fc7a7048d950a17ea723"
    ),
    ("naturalproductmech:mibig-10668139e4", "telomestatin-helicase-inhibition"): (
        "652ef5a2c5c25c0325ad38f2e0d6aaac058a7b275c1b465d8d7bd525ea263135"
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

    # Each edge has its own departure and arrival columns and its own row above
    # the nodes. The gaps grow with the number of tracks on either side.
    strips = defaultdict(int)
    exits, entries = defaultdict(int), defaultdict(int)
    tracks = []
    for (a, b), length in zip(pairs, lengths, strict=True):
        start, end = levels[a], levels[b]
        strips[start] = max(strips[start], length + 32)
        exits[start] += _TRACK_GAP
        entries[end] += _TRACK_GAP
        tracks.append((exits[start], entries[end]))

    columns = []
    width = 0
    for level in range(max(levels.values()) + 1):
        x = width + entries[level] + _HEADROOM + 24
        columns.append(x)
        width = x + _BOX_WIDTH + strips[level] + exits[level] + 24

    # Earlier routes take the outer row across a gap, so parallel edges nest.
    first_lane = 24
    top = first_lane + len(tracks) * _TRACK_GAP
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
        out_track, in_track = tracks[i]
        right = sx + run + out_track
        left = tx - _HEADROOM - in_track
        lane = first_lane + i * _TRACK_GAP
        path = f"M{sx},{sy} L{right},{sy} L{right},{lane} L{left},{lane} L{left},{ty} L{tx},{ty}"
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
