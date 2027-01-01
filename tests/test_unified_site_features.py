"""The fleet's unified website features, held on this site's pages.

Each test is driven by an input on which the old page and the fixed page
differ: a link that used to 404, a reference that used to be text, a section
that used to be absent. Tests over committed pages rely on `render --check`
in the gate to keep pages/ current.
"""
from __future__ import annotations

import html
import re

import pytest

from tests.test_render_pages import REPO_ROOT
from tests.test_render_pages import render_pages as site

PAGES = REPO_ROOT / "pages"


def between(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    return text[begin:text.index(end, begin + len(start))]


def hrefs(fragment: str) -> list[str]:
    return [html.unescape(href) for href in re.findall(r'href="([^"]*)"', fragment)]


def view(doc: dict, rel: str = "alkaloids/example.yaml") -> dict:
    return site.build_record(site.CORPUS_DIR / rel, doc)


def render_record(record: dict, **context) -> str:
    return site.template_environment().get_template("record.html").render(
        r=record, root="../", **context)


def page(rel: str) -> str:
    return (PAGES / rel).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def loaded():
    """Every record as the renderer reads it; loaded once, it is the slow part."""
    return site.load_records()


@pytest.fixture(scope="module")
def corpus(loaded):
    """Every record and its view, as `just render` builds them."""
    return [(path, doc, site.build_record(path, doc)) for path, doc in loaded]


def committed_record_pages():
    return sorted(p for p in PAGES.glob("*/*.html") if p.name != "index.html")


# ---------------------------------------------------------------------------
# cross_mech_links: every sibling link uses a route verified live (#986, #987)
# ---------------------------------------------------------------------------

#: claw's verified sibling route table (2026-10-25), search and record routes.
VERIFIED_ROUTES = (
    "https://culturebotai.github.io/CultureMech/app/browser.html?q=",
    "https://culturebotai.github.io/MediaIngredientMech/browser.html?q=",
    "https://culturebotai.github.io/CommunityMech/browser.html?q=",
    "https://culturebotai.github.io/TraitMech/pages/browse.html?q=",
    "https://culturebotai.github.io/proteintraitsmech/browse.html?q=",
    "https://culturebotai.github.io/AntibioticMech/pages/browse.html?q=",
    "https://culturebotai.github.io/CellStructureMech/pages/browse.html?q=",
    "https://culturebotai.github.io/HabitatMech/pages/browse.html?q=",
    "https://culturebotai.github.io/TaxonMech/pages/taxon.html?id=NCBITaxon:",
    "https://culturebotai.github.io/PathwayMech/pages/browse.html?q=",
    "https://culturebotai.github.io/PathwayMech/pages/records/",
    "https://culturebotai.github.io/DUFMech/index.html?q=",
    "https://culturebotai.github.io/CMMMech/pages/browse.html?q=",
    "https://culturebotai.github.io/AIMech/pages/browse.html?q=",
) + tuple(f"https://culturebotai.github.io/AntibioticMech/pages/{directory}/"
          for directory in ("antibacterial", "antimycobacterial", "antifungal", "antiprotozoal",
                            "antiviral", "biocide", "unspecified", "other"))
SIBLING = re.compile(r"https://culturebotai\.github\.io/(?!NaturalProductMech/|mechs/)[^\"'\s<>]+")


def test_every_sibling_url_on_a_committed_page_uses_a_verified_route():
    unverified = {}
    for path in [*committed_record_pages(), *PAGES.glob("*.html"), *PAGES.glob("*/index.html")]:
        for url in SIBLING.findall(path.read_text(encoding="utf-8")):
            url = html.unescape(url)
            if not url.startswith(VERIFIED_ROUTES):
                unverified.setdefault(url, path.relative_to(PAGES).as_posix())
    assert not unverified, sorted(unverified.items())[:10]


def test_antibioticmech_unspecified_class_links_its_directory_not_a_lowercased_name(monkeypatch):
    rows = {"CHEBI:41977": [{"identifier": "CHEBI:41977", "standard_inchi_key": "KEY",
                             "antimicrobial_class": "ANTIMICROBIAL_UNSPECIFIED",
                             "slug": "daunorubicin", "corpus_commit": "74f6cc8"}],
            "CHEBI:2": [{"identifier": "CHEBI:2", "standard_inchi_key": "KEY",
                         "antimicrobial_class": "SOMETHING_NEW", "slug": "two",
                         "corpus_commit": "74f6cc8"}]}
    monkeypatch.setattr(site, "antibiotic_routes", lambda: rows)
    link = {"corpus": "AntibioticMech", "identifier": "CHEBI:41977", "source_version": "74f6cc8",
            "relation": "SAME_STRUCTURE", "basis": "SAME_INCHIKEY"}
    assert site.related_link(link, {"standard_inchi_key": "KEY"})["url"] == (
        "https://culturebotai.github.io/AntibioticMech/pages/unspecified/daunorubicin.html")
    # A class with no known directory is left unlinked rather than guessed.
    assert "url" not in site.related_link({**link, "identifier": "CHEBI:2"},
                                          {"standard_inchi_key": "KEY"})


def test_the_four_pathwaymech_records_named_on_record_pages_are_links(corpus):
    linked = {}
    for _path, doc, record in corpus:
        for link in record["related"]:
            if link["corpus"] == "PathwayMech":
                linked[doc["identifier"]] = link.get("url")
    assert len(linked) == 4
    assert set(linked.values()) == {
        "https://culturebotai.github.io/PathwayMech/pages/records/MIBiG_BGC0002072.html",
        "https://culturebotai.github.io/PathwayMech/pages/records/MetaCyc_P101-PWY.html"}
    # The link needs the pinned row for this exact structure.
    link = {"corpus": "PathwayMech", "identifier": "MIBiG:BGC0002072",
            "source_version": "aa305727458c44ab05614901334540e2c87a9f3a"}
    assert "url" not in site.related_link(link, {"standard_inchi_key": "NOT-THE-PRODUCT"})


def test_explore_links_ask_each_sibling_only_what_it_can_answer():
    producers = [{"taxon_id": "NCBITaxon:562", "taxon_label": "Escherichia coli"},
                 {"taxon_id": "NCBITaxon:562", "taxon_label": "Escherichia coli"},
                 {"taxon_id": "NCBITaxon:101852", "taxon_label": "unpublished"},
                 {"taxon_id": None, "taxon_label": "unnamed host"}]
    clusters = [{"accession": "mibig:BGC0002072"}, {"accession": "mibig:BGC0002072"}]
    exact = {"identifier": "CHEBI:42", "label": "x",
             "chemical_structure": {"standard_inchi_key": "AAA-BBB-N"}}
    urls = [link["url"] for link in site.sibling_links(exact, producers, clusters)]
    assert urls == [
        "https://culturebotai.github.io/AntibioticMech/pages/browse.html?q=AAA-BBB-N",
        "https://culturebotai.github.io/MediaIngredientMech/browser.html?q=CHEBI%3A42",
        "https://culturebotai.github.io/TaxonMech/pages/taxon.html?id=NCBITaxon:562",
        "https://culturebotai.github.io/PathwayMech/pages/browse.html?q=BGC0002072",
    ]
    minted = {**exact, "identifier": "naturalproductmech:mibig-0123456789"}
    assert not any("MediaIngredientMech" in link["url"]
                   for link in site.sibling_links(minted, producers, clusters))
