"""Offline checks for the sibling links offered on compound pages."""

import re
from pathlib import Path

import pytest

from tests.test_website_audit import record, render

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://culturebotai.github.io/TaxonMech/pages/"


@pytest.mark.parametrize(("producer", "route", "text"), [
    ({"taxon_id": "NCBITaxon:101510", "taxon_label": "Published"},
     "taxon.html?id=NCBITaxon:101510", "TaxonMech: Published (NCBITaxon:101510)"),
    ({"taxon_id": "NCBITaxon:101852", "taxon_label": "Missing & absent"},
     "browse.html?q=Missing%20%26%20absent", "Search TaxonMech: Missing &amp; absent"),
    ({"taxon_id": "NCBITaxon:101852"},
     "browse.html?q=NCBITaxon%3A101852", "Search TaxonMech: NCBITaxon:101852"),
])
def test_producer_handoff_distinguishes_records_from_searches(producer, route, text):
    view = record({"identifier": "CHEBI:1", "producer_organisms": [producer]})
    page = render("record.html", r=view)
    assert re.findall(r'href="(https://culturebotai\.github\.io/TaxonMech/[^"]*)"', page) == (
        [BASE + route] if route else []
    )
    assert text in page


def test_membership_requires_the_same_identifier_and_its_exact_viewer_route():
    from scripts.refresh_taxonmech_links import published_candidates

    candidates = {"NCBITaxon:1", "NCBITaxon:2", "NCBITaxon:3"}
    index = [{"identifier": "NCBITaxon:1", "page": "taxon.html?id=NCBITaxon:1"},
             {"identifier": "NCBITaxon:2", "page": "taxon.html?id=NCBITaxon:1"},
             {"identifier": "NCBITaxon:3", "page": "browse.html?q=NCBITaxon:3"},
             {"identifier": "NCBITaxon:4", "page": "taxon.html?id=NCBITaxon:4"}]
    assert published_candidates(index, candidates) == {"NCBITaxon:1"}


def test_every_generated_taxonmech_link_has_a_published_destination():
    published = {line for line in (ROOT / "conf/taxonmech_published_ids.txt").read_text().splitlines()
                 if line and not line.startswith("#")}
    links = re.compile(r'''<a\b[^>]*\bhref=(["'])(https://culturebotai\.github\.io/TaxonMech/[^"']*)\1'''
                       r"[^>]*>(.*?)</a>", re.DOTALL)
    record_route = BASE + "taxon.html?id="
    linked_ids = set()
    for page in (ROOT / "pages").rglob("*.html"):
        for _, url, label in links.findall(page.read_text(encoding="utf-8")):
            if url.startswith(BASE + "browse.html?q="):
                assert label.startswith("Search TaxonMech: ") and url.split("?q=")[1]
                continue
            assert url.startswith(record_route), (page.name, url)
            linked_ids.add(url.removeprefix(record_route))
    assert linked_ids, "No direct TaxonMech destinations were checked"
    assert linked_ids <= published, sorted(linked_ids - published)
