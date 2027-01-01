#!/usr/bin/env python3
"""Render the browsable site under pages/ from the committed corpus.

    just render
    just render-check

The site is committed, like the corpus and the inventories, so a reader gets
what CI rendered rather than what their toolchain happens to produce. That also
means it can go stale against the corpus exactly as a record could go stale
against `data/raw/`, which is what `--check` is for: it renders to a temporary
directory and fails if `pages/` differs.

What the pages are FOR
----------------------
The corpus exists to keep a producer claim and an occurrence apart, so every
page that can show the distinction shows it. A record page gives producers
their evidence basis and occurrences their citation, in separate sections, and
says on each what the claim does and does not assert. A pathway page counts
causal against asserted producer claims per record, because that ratio is the
honest summary of how much of this corpus is demonstrated.

The filing pathway is NPClassifier's and therefore computed, so the record page
says which model version decided it rather than presenting it as an assertion.
"""

from __future__ import annotations

import argparse
import csv
import filecmp
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = REPO_ROOT / "src" / "naturalproductmech" / "templates"
CORPUS_DIR = REPO_ROOT / "data" / "natural_products"
PAGES_DIR = REPO_ROOT / "pages"
SITE_BASE = "https://culturebotai.github.io/NaturalProductMech/pages/"
CHEMICAL_MAP_ARTIFACT = REPO_ROOT / "data" / "embeddings" / "chemical-structure-map.json"

PATHWAY_TITLES = {
    "ALKALOIDS": "Alkaloids",
    "AMINO_ACIDS_AND_PEPTIDES": "Amino acids and peptides",
    "CARBOHYDRATES": "Carbohydrates",
    "FATTY_ACIDS": "Fatty acids",
    "POLYKETIDES": "Polyketides",
    "SHIKIMATES_AND_PHENYLPROPANOIDS": "Shikimates and phenylpropanoids",
    "TERPENOIDS": "Terpenoids",
    "UNCLASSIFIED": "Unclassified",
}
PATHWAY_BLURBS = {
    "UNCLASSIFIED": "The classifier returned several pathways or none, so the "
                    "filing decision was left open rather than resolved by array order.",
}

#: Fields the index reports coverage for, in the order `just report` uses.
COVERAGE_FIELDS = [
    "biosynthesis_origin", "producer_taxon_groups", "occurrence_taxon_groups",
    "producer_organisms", "occurrences", "biosynthetic_gene_clusters",
    "biosynthetic_pathway", "bioactivities", "bioactivity_summary", "molecular_targets",
    "causal_graphs", "related_records", "discussions",
]

sys.path.insert(0, str(REPO_ROOT / "src"))
from naturalproductmech.catalogue_sections import record_vector, template_context  # noqa: E402
from naturalproductmech.claw_facets.facets import verify  # noqa: E402
from naturalproductmech.grading import CAUSAL_BASES  # noqa: E402
from naturalproductmech.graph_components import read_natural_product  # noqa: E402
from naturalproductmech.site_diagram import reviewed_diagram  # noqa: E402


@lru_cache(maxsize=1)
def taxonmech_published_ids() -> frozenset[str]:
    """Read the verified subset of TaxonMech's published record routes."""
    path = REPO_ROOT / "conf" / "taxonmech_published_ids.txt"
    return frozenset(line for line in path.read_text(encoding="utf-8").splitlines()
                     if line and not line.startswith("#"))


def corpus_commit() -> str:
    """The commit the corpus was rendered from, or a marker when unknown.

    Not embedded in a page: a commit id would make every page differ on every
    commit, and `--check` would then be a test of the git history rather than
    of the site. It is printed, for whoever runs the render.
    """
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def load_records() -> list[tuple[Path, dict[str, Any]]]:
    out = []
    for path in sorted(CORPUS_DIR.rglob("*.yaml")):
        doc = read_natural_product(path)
        if isinstance(doc, dict) and doc.get("identifier"):
            out.append((path, doc))
    return out


def slug_of(path: Path) -> str:
    return path.stem


def alkaloid_tree(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Group filed alkaloids by all of their recorded NPClassifier superclasses."""
    rows = []
    named_superclasses = set()
    unassigned_group = "No assigned superclass"
    for record in records:
        superclasses = (record["classification"] or {}).get("superclass_results") or []
        categories = list(dict.fromkeys(value for value in superclasses if value))
        named_superclasses.update(categories)
        rows.append({
            "id": record["identifier"],
            "label": record["label"] or record["identifier"],
            "group": PATHWAY_TITLES["ALKALOIDS"] if categories else unassigned_group,
            "categories": categories or [unassigned_group],
            "url": f"{SITE_BASE}alkaloids/{quote(record['slug'], safe='')}.html",
        })
    return {"title": "Alkaloids with superclass assignments", "records": rows,
            "superclass_count": len(named_superclasses), "unassigned_group": unassigned_group}


def measurement(item: dict[str, Any]) -> str:
    value, units = item.get("measurement_value"), item.get("measurement_units")
    kind = item.get("measurement_type") or ""
    if value is None:
        return kind
    return f"{kind} {value:g} {units or ''}".strip()


def first_reference(item: dict[str, Any]) -> str:
    for evidence in item.get("evidence") or []:
        if evidence.get("reference"):
            return evidence["reference"]
    return ""


def references(item: dict[str, Any]) -> list[str]:
    return [
        evidence["reference"]
        for evidence in item.get("evidence") or []
        if evidence.get("reference")
    ]


def pathway_endpoint(item: dict[str, Any], singular: str, plural: str) -> str:
    values = item.get(plural) or []
    if isinstance(values, str):
        values = [values]
    if values:
        return " + ".join(values)
    return item.get(singular) or "ungrounded"


def search_identifiers(doc: dict[str, Any]) -> list[str]:
    """Presentation aliases from the record; no identity or map changes."""
    return list(dict.fromkeys(filter(None, [doc["identifier"],
        (doc.get("chemical_structure") or {}).get("standard_inchi_key"),
        *(doc.get("xrefs") or []),
        *(s.get("source_id") for s in doc.get("source_concepts") or [])])))


# --- sibling Mechs -------------------------------------------------------------
#: The sibling routes a page may use, each verified live on 2026-10-25 (HTTP 200,
#: and the query restored into the sibling's search with a filtered count).
#: A guessed route is how every Explore-across-X-Mech tag came to 404; the
#: tests hold every emitted sibling URL to these prefixes.
SIBLING_SEARCH = {
    "AntibioticMech": "https://culturebotai.github.io/AntibioticMech/pages/browse.html?q=",
    "MediaIngredientMech": "https://culturebotai.github.io/MediaIngredientMech/browser.html?q=",
    "PathwayMech": "https://culturebotai.github.io/PathwayMech/pages/browse.html?q=",
}
#: TaxonMech opens only verified, published taxa. PathwayMech names a record page after its
#: identifier; AntibioticMech files a record under its class directory.
TAXONMECH_TAXON = "https://culturebotai.github.io/TaxonMech/pages/taxon.html?id="
PATHWAYMECH_RECORDS = "https://culturebotai.github.io/PathwayMech/pages/records/"
ANTIBIOTICMECH_PAGES = "https://culturebotai.github.io/AntibioticMech/pages/"
#: AntibioticMech's class -> directory map, as its scripts/seed_from_sources.py
#: CLASS_DIRS states it at the pinned corpus commit (conf/sibling_pins.yaml).
#: Not the lowercased class name: ANTIMICROBIAL_UNSPECIFIED is filed under
#: unspecified/, and lowercasing sent all 50 of those links to a 404 (#986).
ANTIBIOTICMECH_CLASS_DIRS = {
    "ANTIBACTERIAL": "antibacterial",
    "ANTIMYCOBACTERIAL": "antimycobacterial",
    "ANTIFUNGAL": "antifungal",
    "ANTIPROTOZOAL": "antiprotozoal",
    "ANTIVIRAL": "antiviral",
    "BIOCIDE": "biocide",
    "ANTIMICROBIAL_UNSPECIFIED": "unspecified",
    "OTHER": "other",
}
_NCBI_TAXON = re.compile(r"NCBITaxon:[0-9]+")


def _pinned_rows(name: str) -> dict[str, list[dict[str, str]]]:
    result: dict[str, list[dict[str, str]]] = {}
    source = REPO_ROOT / "data" / "raw" / name
    if source.exists():
        with source.open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                result.setdefault(row["identifier"], []).append(row)
    return result


@lru_cache(maxsize=1)
def antibiotic_routes() -> dict[str, list[dict[str, str]]]:
    """Use the target's routes in the already pinned structure-join inventory."""
    return _pinned_rows("antibioticmech_inchikeys.tsv")


@lru_cache(maxsize=1)
def pathway_routes() -> dict[str, list[dict[str, str]]]:
    """The PathwayMech records the pinned product inventory names."""
    return _pinned_rows("pathwaymech_products.tsv")


def _pinned(rows: list[dict[str, str]], link: dict[str, Any], structure: dict[str, Any]) -> list:
    """Rows for this exact structure at the link's pinned sibling commit."""
    return [r for r in rows
            if r["standard_inchi_key"] == structure.get("standard_inchi_key")
            and r["corpus_commit"].startswith(link.get("source_version") or "")]


def related_link(link: dict[str, Any], structure: dict[str, Any]) -> dict[str, Any]:
    """A sibling record link, given a URL only where the pinned inventory proves it.

    The URL comes from the sibling's own route for the exact structure at the
    pinned commit, never from the identifier alone; without that proof the
    entry stays text.
    """
    result = dict(link)
    token, separator, note = (link.get("basis") or "").partition(":")
    if token in {"SAME_INCHIKEY", "SAME_MIBIG_PRODUCT", "SAME_TERMINAL_PRODUCT_INCHIKEY"}:
        token = token.lower().replace("_", " ")
    result["basis_label"] = token + separator + note
    if link.get("corpus") == "AntibioticMech":
        rows = _pinned(antibiotic_routes().get(link.get("identifier"), []), link, structure)
        routes = {(ANTIBIOTICMECH_CLASS_DIRS.get(r["antimicrobial_class"]), r["slug"]) for r in rows}
        if len(routes) == 1:
            category, slug = next(iter(routes))
            if category:
                result["url"] = (f"{ANTIBIOTICMECH_PAGES}"
                                 f"{quote(category, safe='')}/{quote(slug, safe='')}.html")
    elif link.get("corpus") == "PathwayMech":
        if _pinned(pathway_routes().get(link.get("identifier"), []), link, structure):
            # PathwayMech names a record page after its identifier, with ':'
            # and '/' replaced by '_' (#987).
            page = str(link["identifier"]).replace(":", "_").replace("/", "_")
            result["url"] = f"{PATHWAYMECH_RECORDS}{quote(page, safe='')}.html"
    return result


def bioactivity_target(observation: dict[str, Any]) -> str:
    """Display the seeder's explicit PubChem fallback without asserting a database link."""
    if observation.get("target_enzyme"):
        return observation["target_enzyme"]
    for evidence in observation.get("evidence") or []:
        match = re.search(
            r"(?:^|\. )Target accession (.+?) was left ungrounded because "
            r"PubChem did not provide a UniProtKB accession\.",
            evidence.get("notes") or "",
            re.DOTALL,
        )
        if match:
            return f"{match[1]} (ungrounded)"
    return "Not recorded"


def sibling_links(doc: dict[str, Any], producers: list[dict[str, Any]],
                  clusters: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The record's hand-offs to sibling Mechs, each on a verified route.

    AntibioticMech is searched by the Standard InChIKey, which its browse
    indexes. MediaIngredientMech is searched only for a ChEBI identity, the
    identifier its browser matches; no sibling can answer this corpus's minted
    identifiers, so those records get no MediaIngredientMech search. A producer
    taxon opens TaxonMech's taxon route, and a gene cluster is searched in
    PathwayMech by its MIBiG accession, which PathwayMech's browse indexes.
    """
    label = doc.get("label", "")
    identifier = doc["identifier"]
    links = []
    inchi_key = (doc.get("chemical_structure") or {}).get("standard_inchi_key")
    if inchi_key:
        links.append({"text": f"AntibioticMech ({label})",
                      "url": SIBLING_SEARCH["AntibioticMech"] + quote(inchi_key, safe="")})
    if identifier.startswith("CHEBI:"):
        links.append({"text": f"MediaIngredientMech ({identifier})",
                      "url": SIBLING_SEARCH["MediaIngredientMech"] + quote(identifier, safe="")})
    taxa: dict[str, str] = {}
    for producer in producers:
        taxon = producer.get("taxon_id") or ""
        if _NCBI_TAXON.fullmatch(taxon) and taxon in taxonmech_published_ids():
            taxa.setdefault(taxon, producer.get("taxon_label") or "")
    for taxon, taxon_label in list(taxa.items())[:4]:
        name = f"{taxon_label} ({taxon})" if taxon_label else taxon
        links.append({"text": f"TaxonMech: {name}", "url": TAXONMECH_TAXON + taxon})
    accessions = dict.fromkeys(c["accession"] for c in clusters if c.get("accession"))
    for accession in list(accessions)[:3]:
        local = str(accession).split(":", 1)[-1]
        links.append({"text": f"PathwayMech ({accession})",
                      "url": SIBLING_SEARCH["PathwayMech"] + quote(local, safe="")})
    return links


def build_record(path: Path, doc: dict[str, Any]) -> dict[str, Any]:
    filing = doc.get("np_pathway") or "UNCLASSIFIED"
    producers = []
    for p in doc.get("producer_organisms") or []:
        producers.append({**p, "causal": p.get("evidence_basis") in CAUSAL_BASES,
                          "evidence": p.get("evidence") or [],
                          "references": list(dict.fromkeys(references(p)))})
    occurrences = []
    for o in doc.get("occurrences") or []:
        occurrences.append({**o, "reference": first_reference(o)})
    clusters = []
    for c in doc.get("biosynthetic_gene_clusters") or []:
        clusters.append({**c, "demonstrated": c.get("link_evidence_basis") == "CLUSTER_DEMONSTRATED"})
    targets = []
    for t in doc.get("molecular_targets") or []:
        targets.append({**t, "measurement": measurement(t), "reference": first_reference(t)})
    bioactivities = []
    seen_bioactivities: set[str] = set()
    duplicate_bioactivities = 0
    for b in doc.get("bioactivities") or []:
        # Full source equality only: a missing target, changed condition, or
        # different evidence makes a distinct entry even if its value matches.
        key = json.dumps(b, sort_keys=True, ensure_ascii=False)
        if key in seen_bioactivities:
            duplicate_bioactivities += 1
            continue
        seen_bioactivities.add(key)
        measured = measurement({
            "measurement_type": b.get("measurement_type"),
            "measurement_value": b.get("value"),
            "measurement_units": b.get("units"),
        })
        result = "; ".join(part for part in (measured, b.get("call")) if part)
        bioactivities.append({"assay": b.get("assay", ""), "result": result,
                              "reference": first_reference(b), "source": b,
                              "target": bioactivity_target(b)})
    steps = []
    for s in doc.get("biosynthetic_pathway") or []:
        steps.append({
            **s,
            "reference": first_reference(s),
            "substrate_display": pathway_endpoint(s, "substrate", "substrates"),
            "product_display": pathway_endpoint(s, "product", "products"),
        })
    graphs = []
    for g in doc.get("causal_graphs") or []:
        labels = {n.get("node_id"): n.get("label", n.get("node_id", ""))
                  for n in g.get("nodes") or []}
        edges = [{**e,
                  "subject_label": labels.get(e.get("subject"), e.get("subject", "")),
                  "object_label": labels.get(e.get("object"), e.get("object", "")),
                  "references": references(e)}
                 for e in g.get("edges") or []]
        graphs.append({**g, "edges": edges, "diagram": reviewed_diagram(doc["identifier"], g)})

    view = {
        "label": doc.get("label", ""),
        "identifier": doc["identifier"],
        "slug": slug_of(path),
        "synonyms": [s["value"] for s in doc.get("synonyms") or []],
        "definition": doc.get("definition"),
        "grounding_status": doc.get("grounding_status", ""),
        "grounding_note": doc.get("grounding_notes"),
        "search_identifiers": search_identifiers(doc),
        "curation_status": doc.get("curation_status", ""),
        "bioactivity_summary": doc.get("bioactivity_summary") or [],
        "structure": doc.get("chemical_structure") or {},
        "xrefs": doc.get("xrefs") or [],
        "pathway_title": PATHWAY_TITLES.get(filing, filing),
        "classification": doc.get("np_classification"),
        "bgc_class": doc.get("bgc_class") or [],
        "producers": producers,
        "occurrences": occurrences,
        # The record caps what it carries; say so rather than implying the
        # inventories hold no more (#28).
        "occurrences_capped": None,
        "clusters": clusters,
        "targets": targets,
        "bioactivities": bioactivities,
        "bioactivity_duplicates": duplicate_bioactivities,
        "bioactivity_total": len(bioactivities),
        "related": [related_link(link, doc.get("chemical_structure") or {})
                    for link in doc.get("related_records") or []],
        "sibling_links": sibling_links(doc, producers, clusters),
        "discussions": [d for d in doc.get("discussions") or []
                        if (d.get("status") or "OPEN") == "OPEN"],
        "pathway_steps": steps,
        "graphs": graphs,
        "source_concepts": doc.get("source_concepts") or [],
        "record_path": str(path.relative_to(REPO_ROOT)),
        "causal": sum(1 for p in producers if p["causal"]),
        "weak": sum(1 for p in producers if not p["causal"]),
        "n_occurrences": len(occurrences),
        "n_clusters": len(clusters),
    }
    view["content_vector"] = record_vector(view)
    return view


def join_text_map(artifact: dict[str, Any], hrefs: dict[str, str]) -> dict[str, Any]:
    """Only show extant owners; never retag an old identity's text embedding."""
    points = [point for point in artifact["points"] if point[3] in hrefs]
    return {
        **artifact,
        "points": points,
        "n": len(points),
        "hrefs": {point[3]: hrefs[point[3]] for point in points},
    }


def load_chemical_map(record_ids: set[str]) -> dict[str, Any] | None:
    """The committed structure-map artifact, or None when it has not been built.

    Checked against the live corpus rather than trusted: an artifact naming a
    different record set would draw a map of a corpus that no longer exists,
    and the page gives no hint that anything is stale. Absent is fine and the
    map page is skipped — `just chemical-map` is a separate, heavier step than
    `just render`.
    """
    if not CHEMICAL_MAP_ARTIFACT.exists():
        return None
    artifact = json.loads(CHEMICAL_MAP_ARTIFACT.read_text(encoding="utf-8"))
    rows = artifact.get("records")
    if not isinstance(rows, list):
        raise SystemExit(f"{CHEMICAL_MAP_ARTIFACT}: records must be a list")
    map_ids = {row.get("identifier") for row in rows if isinstance(row, dict)}
    if map_ids != record_ids or len(rows) != len(record_ids):
        raise SystemExit(
            f"{CHEMICAL_MAP_ARTIFACT.relative_to(REPO_ROOT)} names a different record "
            f"set than the corpus ({len(rows)} vs {len(record_ids)}); "
            f"regenerate with `just chemical-map`"
        )
    return artifact


def corpus_digest(records: list[tuple[Path, dict[str, Any]]]) -> str:
    import hashlib
    h = hashlib.sha256()
    for path, doc in records:
        ident = str(doc.get("identifier", ""))
        inchi = str((doc.get("chemical_structure") or {}).get("standard_inchi_key", ""))
        h.update(f"{path.name}:{ident}:{inchi}\n".encode())
    return h.hexdigest()[:12]


def build(out_dir: Path) -> tuple[int, int]:
    facet_assets = TEMPLATES_DIR.parent / "claw_facets"
    verify(facet_assets)
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)),
                      autoescape=select_autoescape(["html"]),
                      trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True)
    env.globals.update(template_context())
    records = load_records()
    digest = corpus_digest(records)
    gen_on = retrieved_on()
    provenance = f"{len(records)} records · {gen_on} · corpus SHA-256 {digest}"
    by_pathway: dict[str, list[dict[str, Any]]] = {}
    coverage: Counter[str] = Counter()
    producer_claims = causal_claims = occurrence_records = 0

    for path, doc in records:
        built = build_record(path, doc)
        by_pathway.setdefault(doc.get("np_pathway") or "UNCLASSIFIED", []).append(built)
        for field in COVERAGE_FIELDS:
            if doc.get(field):
                coverage[field] += 1
        producer_claims += len(built["producers"])
        causal_claims += built["causal"]
        occurrence_records += 1 if built["occurrences"] else 0

    label_counts = Counter(doc.get("label", "").casefold() for _, doc in records)
    for items in by_pathway.values():
        for item in items:
            item["duplicate_label"] = label_counts[item["label"].casefold()] > 1

    pathways = []
    for key in PATHWAY_TITLES:
        items = sorted(by_pathway.get(key, []), key=lambda r: (r["label"].lower(), r["identifier"]))
        if not items:
            continue
        pathways.append({
            "key": key, "slug": key.lower(), "title": PATHWAY_TITLES[key],
            "blurb": PATHWAY_BLURBS.get(key, ""), "count": len(items), "records": items,
        })

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    tree_records = []
    for pathway in pathways:
        for record in pathway["records"]:
            assignments = (record["classification"] or {}).get("superclass_results") or []
            categories = list(dict.fromkeys(value for value in assignments if value))
            tree_records.append({
                "id": record["identifier"], "label": record["label"] or record["identifier"],
                "group": pathway["title"],
                "categories": categories or ["No superclass assigned"],
                "url": f"{pathway['slug']}/{quote(record['slug'], safe='')}.html",
            })
    (out_dir / "product-tree.html").write_text(env.get_template("product_tree.html").render(
        root="", tree={"title": "Natural products", "records": tree_records},
        public_base=SITE_BASE.rstrip("/") + "/",
        has_alkaloids=bool(by_pathway.get("ALKALOIDS")), build_provenance=provenance,
    ), encoding="utf-8")
    shutil.copyfile(TEMPLATES_DIR / "style.css", out_dir / "style.css")
    for asset in ("record-facets.css", "record-facets.js"):
        shutil.copyfile(facet_assets / asset, out_dir / asset)
    if (TEMPLATES_DIR / "theme-toggle.js").exists():
        shutil.copyfile(TEMPLATES_DIR / "theme-toggle.js", out_dir / "theme-toggle.js")

    # conf/sources.yaml is a mapping of source key -> config at the top level,
    # alongside a couple of non-source settings. Counting its keys blindly
    # would report `producer_scope` as a data source.
    sources_path = REPO_ROOT / "conf" / "sources.yaml"
    source_count = 0
    if sources_path.exists():
        conf = yaml.safe_load(sources_path.read_text(encoding="utf-8")) or {}
        source_count = sum(1 for value in conf.values()
                           if isinstance(value, dict) and "license" in value)

    (out_dir / "index.html").write_text(env.get_template("index.html").render(
        root="", total=len(records), source_count=source_count, pathways=pathways,
        coverage=[(f, coverage.get(f, 0)) for f in COVERAGE_FIELDS],
        generated_on=gen_on,
        build_provenance=provenance,
        stats={"producer_claims": producer_claims, "causal": causal_claims,
               "occurrence_records": occurrence_records},
    ), encoding="utf-8")
    (out_dir / "browse.html").write_text(env.get_template("browse.html").render(
        root="", total=len(records), pathways=pathways, build_provenance=provenance), encoding="utf-8")
    (out_dir / "404.html").write_text(env.get_template("not_found.html").render(
        root=SITE_BASE, build_provenance=provenance), encoding="utf-8")

    # The corpus map, when its JSON has been built. Committed and small, so the
    # site renders the historical coordinates only when the artifact is present.
    corpus_map_path = REPO_ROOT / "data" / "embeddings" / "corpus_map.json"
    if corpus_map_path.exists():
        corpus_map = json.loads(corpus_map_path.read_text(encoding="utf-8"))
        href_by_identifier = {
            record["identifier"]: f"{pathway['slug']}/{record['slug']}.html"
            for pathway in pathways for record in pathway["records"]
        }
        corpus_map = join_text_map(corpus_map, href_by_identifier)
        (out_dir / "map.html").write_text(
            env.get_template("map.html").render(
                root="", map=corpus_map, build_provenance=provenance,
                # Embedded as JSON in a <script> tag, so the two characters
                # that would end it early are escaped.
                map_json=json.dumps(corpus_map, separators=(",", ":"))
                .replace("<", "\\u003c").replace("\u2028", "\\u2028")
                .replace("\u2029", "\\u2029")),
            encoding="utf-8")

    # The structure map, when its artifact has been built. Skipped rather than
    # half-drawn: `just chemical-map` needs RDKit and UMAP, which `just render`
    # does not, so a checkout that has never run it still renders a whole site.
    chemical_map = load_chemical_map({doc["identifier"] for _, doc in records})
    if chemical_map is not None:
        (out_dir / "chemical-map.html").write_text(
            env.get_template("chemical_map.html").render(
                root="", quality=chemical_map["quality"],
                model_version=chemical_map["model_version"],
                total=len(records), build_provenance=provenance),
            encoding="utf-8")
        shutil.copyfile(TEMPLATES_DIR / "chemical_map.js", out_dir / "chemical-map.js")
        (out_dir / "data").mkdir(exist_ok=True)
        (out_dir / "data" / "chemical-search.json").write_text(
            json.dumps({doc["identifier"]: search_identifiers(doc) for _, doc in records},
                       ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8")
        shutil.copyfile(CHEMICAL_MAP_ARTIFACT,
                        out_dir / "data" / "chemical-structure-map.json")

    sequence_map_path = REPO_ROOT / "data" / "embeddings" / "sequence_map.json"
    if sequence_map_path.exists():
        seq_map = json.loads(sequence_map_path.read_text(encoding="utf-8"))
        (out_dir / "sequence-map.html").write_text(
            env.get_template("sequence_map.html").render(
                root="", seq_map=seq_map, build_provenance=provenance
            ),
            encoding="utf-8",
        )
        (out_dir / "data").mkdir(exist_ok=True)
        shutil.copyfile(sequence_map_path, out_dir / "data" / "sequence_map.json")

    record_template = env.get_template("record.html")
    pathway_template = env.get_template("pathway.html")
    written = 0
    for pathway in pathways:
        directory = out_dir / pathway["slug"]
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "index.html").write_text(
            pathway_template.render(
                root="../", pathway=pathway, build_provenance=provenance
            ),
            encoding="utf-8",
        )
        if pathway["key"] == "ALKALOIDS":
            tree_dir = directory / "tree"
            tree_dir.mkdir()
            (tree_dir / "index.html").write_text(env.get_template("alkaloid_tree.html").render(
                root="../../", tree=alkaloid_tree(pathway["records"]), build_provenance=provenance,
            ), encoding="utf-8")
        for record in pathway["records"]:
            (directory / f"{record['slug']}.html").write_text(
                record_template.render(root="../", r=record, build_provenance=provenance), encoding="utf-8")
            written += 1
    return written, len(pathways)


def retrieved_on() -> str:
    """The manifest's retrieval date — the corpus's own notion of 'when'.

    Deliberately not today's date: a page that says when it was rendered
    differs on every render and would make `--check` fail for no reason.
    """
    manifest = REPO_ROOT / "data" / "raw" / "MANIFEST.yaml"
    if manifest.exists():
        value = (yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}).get("retrieved_on")
        if value:
            return f"from sources retrieved {value}"
    return "from the committed inventories"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=PAGES_DIR)
    parser.add_argument("--check", action="store_true",
                        help="render to a temporary directory and fail if pages/ differs")
    args = parser.parse_args(argv)

    if not args.check:
        written, pathways = build(args.out)
        if args.out.resolve() == PAGES_DIR.resolve():
            shutil.copyfile(args.out / "404.html", REPO_ROOT / "404.html")
        print(f"rendered {written} record pages across {pathways} pathways "
              f"-> {args.out.relative_to(REPO_ROOT)} (corpus at {corpus_commit()})")
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        expected = Path(tmp) / "pages"
        build(expected)
        if not args.out.exists():
            print("pages/ is not rendered; run `just render`", file=sys.stderr)
            return 1
        differences = _diff(expected, args.out)
        if args.out.resolve() == PAGES_DIR.resolve():
            root_404 = REPO_ROOT / "404.html"
            if not root_404.exists() or root_404.read_bytes() != (expected / "404.html").read_bytes():
                differences.append("../404.html: missing or stale publication-root recovery page")
        if differences:
            print("pages/ is out of step with the corpus:", file=sys.stderr)
            for line in differences[:20]:
                print(f"  {line}", file=sys.stderr)
            if len(differences) > 20:
                print(f"  … and {len(differences) - 20} more", file=sys.stderr)
            print("\nRun `just render` and commit the result.", file=sys.stderr)
            return 1
    print("pages/ is in step with the corpus")
    return 0


def _diff(expected: Path, actual: Path) -> list[str]:
    want = {p.relative_to(expected) for p in expected.rglob("*") if p.is_file()}
    have = {p.relative_to(actual) for p in actual.rglob("*") if p.is_file()}
    out = [f"{p}: expected but not committed" for p in sorted(want - have)]
    out += [f"{p}: committed but not rendered" for p in sorted(have - want)]
    for rel in sorted(want & have):
        if not filecmp.cmp(expected / rel, actual / rel, shallow=False):
            out.append(f"{rel}: differs")
    return out


if __name__ == "__main__":
    raise SystemExit(main())
