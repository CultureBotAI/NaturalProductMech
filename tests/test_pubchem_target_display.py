"""Render PubChem target accessions after their actual extraction and seeding."""

from collections import Counter
from html import escape

import pytest

from scripts.extract_pubchem_bioassay import rows_from_summary
from tests.test_seed_skeleton import ETHANOL, MIBIG_ROW, seed
from tests.test_website_audit import record, render


@pytest.mark.parametrize(("accession", "expected", "grounded"), [
    ("NP_002256, NP_005692", "NP_002256, NP_005692 (ungrounded)", None),
    ("NP_002256,\nNP_005692 & <other>", "NP_002256,\nNP_005692 & <other> (ungrounded)", None),
    ("", "Not recorded", None),
    ("P24666", "UniProtKB:P24666", "UniProtKB:P24666"),
], ids=["list", "whitespace-and-markup", "missing", "grounded"])
def test_extracted_target_reaches_the_visible_assay_cell(accession, expected, grounded):
    summary = {"Table": {
        "Columns": {"Column": ["AID", "Assay Name", "Activity Outcome", "Target Accession"]},
        "Row": [{"Cell": ["1", "Example assay", "Active", accession]}],
    }}
    rows = rows_from_summary(summary, "702", MIBIG_ROW["standard_inchi_key"], Counter())
    doc, = seed.build_records({**ETHANOL, "mibig_compounds": [MIBIG_ROW], "pubchem_bioassay": rows})
    observation, = doc["bioactivities"]
    assert observation.get("target_enzyme") == grounded
    page = render("record.html", r=record(doc))
    visible = escape(expected)
    if grounded:
        visible = f'<a href="https://www.uniprot.org/uniprotkb/P24666/entry">{visible}</a>'
    assert f'<td class="mono">{visible}</td>' in page
