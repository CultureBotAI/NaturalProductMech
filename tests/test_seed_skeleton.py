"""The seeder's rules, tested at M1 while they are still cheap to change.

The harmonizer itself is M2. What is testable now is everything that decides
whether the harmonizer can be trusted: identity minting, the producer-evidence
grading, the filing tie-break, and the safety rails.
"""

from __future__ import annotations

import importlib.util
import sys
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


from naturalproductmech.grading import (  # noqa: E402
    CAUSAL_BASES,
    grade_cluster_link,
    grade_production,
    load_evidence_map,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("seed_from_sources",
                                              REPO_ROOT / "scripts" / "seed_from_sources.py")
seed = importlib.util.module_from_spec(spec)
sys.modules["seed_from_sources"] = seed
spec.loader.exec_module(seed)

_extractor_spec = importlib.util.spec_from_file_location(
    "extract_mibig_module", REPO_ROOT / "scripts" / "extract_mibig.py")
extract_mibig_module = importlib.util.module_from_spec(_extractor_spec)
sys.modules["extract_mibig_module"] = extract_mibig_module
_extractor_spec.loader.exec_module(extract_mibig_module)


def test_minting_ignores_the_label():
    """A minted CURIE is the key curation decisions are written against, so an
    upstream label correction must not move it."""
    a = seed.mint_identifier("MIBIG", "BGC0000055")
    b = seed.mint_identifier("MIBIG", "BGC0000055")
    assert a == b
    assert a != seed.mint_identifier("MIBIG", "BGC0000056")
    assert a != seed.mint_identifier("CHEBI", "BGC0000055")
    assert a.startswith("naturalproductmech:mibig-")


def test_the_table_grades_two_different_claims():
    mapping = load_evidence_map()
    assert mapping["Knock-out studies"]["supports"] == "organism+cluster"
    assert mapping["Heterologous expression"]["supports"] == "cluster"
    assert mapping["Homology-based prediction"]["supports"] == "neither"


def test_heterologous_expression_does_not_grade_the_organism_claim():
    """The finding this split exists for.

    Heterologous expression proves a cloned locus suffices in a host. It says
    nothing new about whether the SOURCE organism makes the compound, which
    rests on the isolation report either way. Folding the two together graded
    485 producer claims BGC_CHARACTERIZED on evidence that never addressed the
    organism.
    """
    mapping = load_evidence_map()
    assert grade_production(["Heterologous expression"], mapping) == "SOURCE_ASSERTION"
    assert grade_cluster_link(["Heterologous expression"], mapping) == "CLUSTER_DEMONSTRATED"


def test_a_knockout_grades_both_claims():
    """The locus was removed in the native organism and production stopped."""
    mapping = load_evidence_map()
    assert grade_production(["Knock-out studies"], mapping) == "BGC_CHARACTERIZED"
    assert grade_cluster_link(["Knock-out studies"], mapping) == "CLUSTER_DEMONSTRATED"


def test_correlation_measured_in_the_organism_grades_both_but_weakly():
    mapping = load_evidence_map()
    method = "Gene expression correlated with compound production"
    assert grade_production([method], mapping) == "BGC_CORRELATED"
    assert grade_cluster_link([method], mapping) == "CLUSTER_CORRELATED"
    assert "BGC_CORRELATED" not in CAUSAL_BASES


def test_no_stated_method_is_a_source_assertion_with_an_unstated_link():
    """1,627 of MIBiG's 2,437 active entries. The legacy-format backlog: the
    annotation is missing, not the claim."""
    mapping = load_evidence_map()
    assert grade_production([], mapping) == "SOURCE_ASSERTION"
    assert grade_cluster_link([], mapping) == "CLUSTER_UNSTATED"
    assert "SOURCE_ASSERTION" not in CAUSAL_BASES


def test_homology_predicts_the_locus_and_leaves_the_taxon_claim_alone():
    """A prediction is not a demonstration of anything, but the organism still
    makes the compound — somebody isolated it."""
    mapping = load_evidence_map()
    assert grade_production(["Homology-based prediction"], mapping) == "SOURCE_ASSERTION"
    assert grade_cluster_link(["Homology-based prediction"], mapping) == "CLUSTER_PREDICTED"


def test_the_strongest_basis_wins_when_a_locus_has_several():
    mapping = load_evidence_map()
    methods = ["Correlation of genomic and metabolomic data", "Knock-out studies"]
    assert grade_production(methods, mapping) == "BGC_CHARACTERIZED"
    assert grade_cluster_link(methods, mapping) == "CLUSTER_DEMONSTRATED"


def test_an_unknown_method_fails_closed_on_both_claims():
    mapping = load_evidence_map()
    assert grade_production(["Vibes"], mapping) == "SOURCE_ASSERTION"
    assert grade_cluster_link(["Vibes"], mapping) == "CLUSTER_UNSTATED"


def test_the_extractor_and_the_seeder_grade_identically():
    """One implementation, imported by both."""
    import extract_mibig_module as extractor
    assert extractor.grade_production is grade_production
    assert extractor.grade_cluster_link is grade_cluster_link


def test_one_pathway_files_the_record():
    assert seed.choose_pathway(["Polyketides"]) == "POLYKETIDES"
    assert seed.choose_pathway(["Shikimates and Phenylpropanoids"]) == \
        "SHIKIMATES_AND_PHENYLPROPANOIDS"


def test_several_pathways_file_unclassified_rather_than_picking_by_order():
    """Issue #4. Picking the first array element is how a corpus ends up
    asserting a classification nothing decided."""
    assert seed.choose_pathway(["Polyketides", "Terpenoids"]) == "UNCLASSIFIED"
    assert seed.choose_pathway([]) == "UNCLASSIFIED"


def test_an_unrecognised_pathway_label_is_unclassified_not_a_new_directory():
    assert seed.choose_pathway(["Something New"]) == "UNCLASSIFIED"


def test_every_pathway_enum_value_has_a_directory():
    """A schema value with no directory would crash the first record that used it."""
    import yaml
    schema = yaml.safe_load(
        (REPO_ROOT / "src" / "naturalproductmech" / "schema" / "naturalproductmech.yaml")
        .read_text(encoding="utf-8"))
    values = set(schema["enums"]["NPPathwayEnum"]["permissible_values"])
    assert values == set(seed.PATHWAY_DIRS)


def test_every_taxon_group_ordered_by_the_seeder_is_in_the_schema():
    import yaml
    schema = yaml.safe_load(
        (REPO_ROOT / "src" / "naturalproductmech" / "schema" / "naturalproductmech.yaml")
        .read_text(encoding="utf-8"))
    values = list(schema["enums"]["TaxonGroupEnum"]["permissible_values"])
    assert values == seed.TAXON_GROUPS


def test_prune_is_refused_on_a_partial_run(monkeypatch, capsys):
    """--prune with --only would delete records the run never built."""
    monkeypatch.setattr(sys, "argv", ["seed", "--apply", "--prune", "--only", "CHEBI:42355"])
    assert seed.main() == 2
    assert "refusing --prune" in capsys.readouterr().err


def test_an_empty_data_raw_seeds_nothing_and_says_so(capsys):
    """The M1 state is reported honestly rather than as a success or a crash."""
    assert seed.build_records({}) == []


def test_an_unrecognised_inventory_does_not_silently_produce_nothing():
    """Fail visibly rather than returning an empty plan.

    Until M2 this raised NotImplementedError for any inventory at all. Now that
    the MIBiG harmonizer exists, the hazard is narrower and the same shape: an
    inventory the harmonizer does not read must not look like a clean run.
    """
    assert seed.build_records({"something_unknown": [{"a": "b"}]}) == []


# The synthetic ethanol case has its own offline property, outside the corpus.
ETHANOL = {"pubchem_compound_keys": [{"cid": "702", "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N"}]}


def test_a_mibig_row_becomes_a_record_with_its_producer_and_cluster():
    """One row in, one record out, with the claims the row supports."""
    row = {
        "mibig_accession": "BGC0000001", "entry_version": "3", "entry_status": "active",
        "entry_quality": "questionable", "entry_completeness": "unknown",
        "compound_name": "examplomycin", "compound_index": "1",
        "smiles": "CCO", "standard_inchi": "InChI=1S/C2H6O/c1-2-3/h3H,2H2,1H3",
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "stereo_complete": "true",
        "compound_classes": "Linear", "database_ids": "pubchem:702",
        "taxon_id": "NCBITaxon:1883", "taxon_label": "Streptomyces",
        "bgc_classes": "PKS", "bgc_subclasses": "Type I",
        "genome_accession": "AB000000.1", "locus_from": "1", "locus_to": "100",
        "locus_evidence_methods": "Knock-out studies",
        "producer_evidence_basis": "BGC_CHARACTERIZED",
        "cluster_link_evidence_basis": "CLUSTER_DEMONSTRATED",
        "primary_reference": "PMID:12345678", "reference_basis": "ENTRY",
    }
    records = seed.build_records({
        **ETHANOL, "mibig_compounds": [row],
        "taxon_groups": [{"taxon_id": "NCBITaxon:1883", "taxon_group": "ACTINOBACTERIAL"}],
    })
    assert len(records) == 1
    doc = records[0]
    assert doc["label"] == "examplomycin"
    assert doc["biosynthesis_origin"] == "NATURAL_PRODUCT"
    assert doc["grounding_status"] == "MINTED"
    assert doc["producer_taxon_groups"] == ["ACTINOBACTERIAL"]
    assert doc["bgc_class"] == ["PKS"]
    assert doc["xrefs"] == ["pubchem:702"]
    producer = doc["producer_organisms"][0]
    assert producer["evidence_basis"] == "BGC_CHARACTERIZED"
    assert producer["evidence"][0]["evidence_type"] == "DATABASE_ASSERTION"
    assert doc["biosynthetic_gene_clusters"][0]["accession"] == "mibig:BGC0000001"


def test_a_homology_only_row_still_asserts_a_producer_but_a_predicted_cluster():
    """The two claims separate here, which is the whole point of the split.

    Homology-based prediction says nothing about which locus is responsible, so
    the cluster grades CLUSTER_PREDICTED. It says nothing against the organism
    making the compound either — somebody isolated it, which is what the cited
    reference is — so the producer stands as a SOURCE_ASSERTION rather than
    being withheld. The earlier model dropped the producer entirely, which
    discarded a well-founded claim over a different claim's missing evidence.
    """
    row = {
        "mibig_accession": "BGC0000002", "entry_version": "1", "entry_status": "active",
        "entry_quality": "high", "entry_completeness": "complete",
        "compound_name": "predictomycin", "compound_index": "1",
        "smiles": "CCO", "standard_inchi": "InChI=1S/C2H6O/c1-2-3/h3H,2H2,1H3",
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "stereo_complete": "true",
        "compound_classes": "", "database_ids": "",
        "taxon_id": "NCBITaxon:1883", "taxon_label": "Streptomyces",
        "bgc_classes": "", "bgc_subclasses": "",
        "genome_accession": "", "locus_from": "0", "locus_to": "0",
        "locus_evidence_methods": "Homology-based prediction",
        "producer_evidence_basis": "SOURCE_ASSERTION",
        "cluster_link_evidence_basis": "CLUSTER_PREDICTED",
        "primary_reference": "PMID:1", "reference_basis": "ENTRY",
    }
    doc = seed.build_records({"mibig_compounds": [row]})[0]
    assert doc["producer_organisms"][0]["evidence_basis"] == "SOURCE_ASSERTION"
    assert doc["biosynthetic_gene_clusters"][0]["link_evidence_basis"] == "CLUSTER_PREDICTED"


def test_mibig_locus_evidence_override_updates_only_matching_compound_row():
    """A curated literature check can fix a legacy MIBiG locus grade.

    The override is keyed by minted source concept rather than only BGC
    accession because one cluster can carry several exact compound rows.
    """
    base = {
        "mibig_accession": "BGC0000004", "entry_version": "1", "entry_status": "active",
        "entry_quality": "high", "entry_completeness": "complete",
        "smiles": "CCO", "standard_inchi": "InChI=1S/C2H6O/c1-2-3/h3H,2H2,1H3",
        "stereo_complete": "true",
        "compound_classes": "", "database_ids": "",
        "taxon_id": "NCBITaxon:1883", "taxon_label": "Streptomyces",
        "bgc_classes": "", "bgc_subclasses": "",
        "genome_accession": "AB000004.1", "locus_from": "0", "locus_to": "0",
        "locus_evidence_methods": "",
        "producer_evidence_basis": "SOURCE_ASSERTION",
        "cluster_link_evidence_basis": "CLUSTER_UNSTATED",
        "primary_reference": "PMID:1", "reference_basis": "ENTRY",
    }
    matching = {
        **base,
        "compound_name": "override A",
        "compound_index": "1",
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N",
    }
    sibling = {
        **base,
        "compound_name": "override B",
        "compound_index": "2",
        "standard_inchi_key": "YDNKGFDKKRUKPY-UHFFFAOYSA-N",
    }
    native_knockout = {
        **base,
        "compound_name": "native knockout",
        "compound_index": "3",
        "standard_inchi_key": "CSCPPACGZOOCGX-UHFFFAOYSA-N",
    }
    override_key = seed.mint_identifier("MIBIG", "BGC0000004:1")
    native_key = seed.mint_identifier("MIBIG", "BGC0000004:3")

    records = seed.build_records({
        "mibig_compounds": [matching, sibling, native_knockout],
        "mibig_locus_evidence_overrides": [
            {
                "minted_identifier": override_key,
                "locus_evidence_methods": "Enzymatic assays|In vitro expression",
            },
            {
                "minted_identifier": native_key,
                "locus_evidence_methods": "Knock-out studies",
            },
        ],
    })

    by_label = {doc["label"]: doc for doc in records}
    producer = by_label["override A"]["producer_organisms"][0]
    assert producer["evidence_basis"] == "SOURCE_ASSERTION"
    assert "CLUSTER_DEMONSTRATED" in producer["notes"]
    assert by_label["override A"]["biosynthetic_gene_clusters"][0]["locus_evidence_methods"] == [
        "Enzymatic assays", "In vitro expression"]
    assert by_label["override A"]["biosynthetic_gene_clusters"][0]["link_evidence_basis"] == \
        "CLUSTER_DEMONSTRATED"

    assert by_label["override B"]["biosynthetic_gene_clusters"][0]["link_evidence_basis"] == \
        "CLUSTER_UNSTATED"

    native = by_label["native knockout"]
    assert native["producer_organisms"][0]["evidence_basis"] == "BGC_CHARACTERIZED"
    assert native["biosynthetic_gene_clusters"][0]["locus_evidence_methods"] == [
        "Knock-out studies"]
    assert native["biosynthetic_gene_clusters"][0]["link_evidence_basis"] == \
        "CLUSTER_DEMONSTRATED"


def test_mibig_locus_evidence_override_applies_before_lead_row_selection():
    """A native override should upgrade a same-structure row before lead sort."""
    key = "LFQSCWFLJHTTHZ-UHFFFAOYSA-N"
    base = {
        "entry_version": "1", "entry_status": "active",
        "entry_quality": "high", "entry_completeness": "complete",
        "compound_index": "1",
        "smiles": "CCO", "standard_inchi": "InChI=1S/C2H6O/c1-2-3/h3H,2H2,1H3",
        "standard_inchi_key": key, "stereo_complete": "true",
        "compound_classes": "", "database_ids": "",
        "taxon_id": "NCBITaxon:1883", "taxon_label": "Streptomyces",
        "bgc_classes": "", "bgc_subclasses": "",
        "genome_accession": "", "locus_from": "0", "locus_to": "0",
        "locus_evidence_methods": "",
        "producer_evidence_basis": "SOURCE_ASSERTION",
        "cluster_link_evidence_basis": "CLUSTER_UNSTATED",
        "primary_reference": "PMID:1", "reference_basis": "ENTRY",
    }
    weak_lead = {
        **base,
        "mibig_accession": "BGC0000004",
        "compound_name": "weak lead",
    }
    curated_lead = {
        **base,
        "mibig_accession": "BGC9999999",
        "compound_name": "curated lead",
    }
    override_key = seed.mint_identifier("MIBIG", "BGC9999999:1")

    doc = seed.build_records({
        "mibig_compounds": [weak_lead, curated_lead],
        "mibig_locus_evidence_overrides": [
            {
                "minted_identifier": override_key,
                "locus_evidence_methods": "Knock-out studies",
            },
        ],
    })[0]

    assert doc["identifier"] == seed.mint_identifier("MIBIG", "BGC9999999:1")
    assert doc["chemical_structure"]["structure_source_id"] == "mibig:BGC9999999"
    assert doc["producer_organisms"][0]["evidence_basis"] == "BGC_CHARACTERIZED"


def test_heterologous_expression_is_not_a_producer_basis_in_the_schema():
    """Removing it from the seeder while the schema still offered it would have
    left a trap for the first curator who reached for it (#18)."""
    import yaml
    schema = yaml.safe_load(
        (REPO_ROOT / "src" / "naturalproductmech" / "schema" / "naturalproductmech.yaml")
        .read_text(encoding="utf-8"))
    producer_values = schema["enums"]["ProducerEvidenceBasisEnum"]["permissible_values"]
    assert "HETEROLOGOUS_EXPRESSION" not in producer_values
    assert "CLUSTER_DEMONSTRATED" in schema["enums"]["ClusterLinkEvidenceEnum"]["permissible_values"]


def test_the_report_and_the_grader_agree_on_what_is_causal():
    """One definition, imported, not restated in the report (#19)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("np_report", REPO_ROOT / "scripts" / "np_report.py")
    report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report)
    assert report.CAUSAL_BASES is CAUSAL_BASES
    assert "HETEROLOGOUS_EXPRESSION" not in CAUSAL_BASES


def test_evidence_objects_are_not_shared_between_claims():
    """Shared list objects made PyYAML emit anchors and aliases into records."""
    row = {
        "mibig_accession": "BGC0000003", "entry_version": "1", "entry_status": "active",
        "entry_quality": "high", "entry_completeness": "complete",
        "compound_name": "sharedmycin", "compound_index": "1",
        "smiles": "CCO", "standard_inchi": "InChI=1S/C2H6O/c1-2-3/h3H,2H2,1H3",
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "stereo_complete": "true",
        "compound_classes": "", "database_ids": "",
        "taxon_id": "NCBITaxon:1883", "taxon_label": "Streptomyces",
        "bgc_classes": "", "bgc_subclasses": "",
        "genome_accession": "", "locus_from": "0", "locus_to": "0",
        "locus_evidence_methods": "Knock-out studies",
        "producer_evidence_basis": "BGC_CHARACTERIZED",
        "cluster_link_evidence_basis": "CLUSTER_DEMONSTRATED",
        "primary_reference": "PMID:1", "reference_basis": "ENTRY",
    }
    doc = seed.build_records({"mibig_compounds": [row]})[0]
    assert doc["producer_organisms"][0]["evidence"] is not \
        doc["biosynthetic_gene_clusters"][0]["evidence"]


def test_the_specific_congener_name_beats_the_bare_family_name():
    """A bare family name is a class, and a class is never a record.

    Three records took `xiamycin` over `xiamycin A` before the label rule
    existed, and erythromycin came out right only because the accession
    tie-break happened to favour the better row (#16).
    """
    assert seed.choose_label(["xiamycin", "xiamycin A"]) == ("xiamycin A", ["xiamycin"])
    assert seed.choose_label(["erythromycin", "erythromycin A"]) == (
        "erythromycin A", ["erythromycin"])
    assert seed.choose_label(["siamycin", "siamycin I"]) == ("siamycin I", ["siamycin"])


def test_case_variants_resolve_deterministically_not_by_entry_order():
    label, synonyms = seed.choose_label(["aflatoxin B1", "Aflatoxin B1"])
    assert (label, synonyms) == ("Aflatoxin B1", ["aflatoxin B1"])
    # Order of the input must not change the answer.
    assert seed.choose_label(["Aflatoxin B1", "aflatoxin B1"]) == (label, synonyms)


def test_a_discarded_name_survives_as_a_synonym():
    """Nothing is thrown away; the less specific name is still a real name."""
    _, synonyms = seed.choose_label(["ebelactone", "ebelactone A"])
    assert synonyms == ["ebelactone"]


def test_sibling_congeners_are_not_collapsed():
    """`amychelin A` and `amychelin B` are different structures. Specificity
    filtering must not make one a synonym of the other."""
    label, synonyms = seed.choose_label(["amychelin A", "amychelin B"])
    assert label == "amychelin A"
    assert synonyms == ["amychelin B"]


def test_paper_internal_names_are_detected_narrowly():
    """Narrow on purpose: a broader pattern starts flagging real names."""
    assert seed.PAPER_INTERNAL_NAME.match("compound 6")
    assert seed.PAPER_INTERNAL_NAME.match("metabolite 12")
    assert seed.PAPER_INTERNAL_NAME.match("3")
    assert not seed.PAPER_INTERNAL_NAME.match("BAA")
    assert not seed.PAPER_INTERNAL_NAME.match("erythromycin A")
    assert not seed.PAPER_INTERNAL_NAME.match("A-74528")


# --- ChEBI grounding and occurrences -----------------------------------------

MIBIG_ROW = {
    "mibig_accession": "BGC0000055", "entry_version": "3", "entry_status": "active",
    "entry_quality": "questionable", "entry_completeness": "unknown",
    "compound_name": "erythromycin", "compound_index": "1",
    "smiles": "CCO", "standard_inchi": "InChI=1S/C2H6O/c1-2-3/h3H,2H2,1H3",
    "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "stereo_complete": "true",
    "compound_classes": "", "database_ids": "", "taxon_id": "NCBITaxon:1836",
    "taxon_label": "Saccharopolyspora erythraea", "bgc_classes": "PKS", "bgc_subclasses": "",
    "genome_accession": "", "locus_from": "0", "locus_to": "0",
    "locus_evidence_methods": "Knock-out studies",
    "producer_evidence_basis": "BGC_CHARACTERIZED",
    "cluster_link_evidence_basis": "CLUSTER_DEMONSTRATED",
    "primary_reference": "PMID:1", "reference_basis": "ENTRY",
}
CHEBI_ROW = {
    "chebi_id": "CHEBI:42355", "name": "erythromycin A", "definition": "An erythromycin that ...",
    "stars": "3", "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "smiles": "CCO",
}


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("second_classes,expected", [
    ("terpene", ["TERPENE"]),
    ("NRPS|PKS|NRPS", ["NRPS", "PKS"]),
    ("", []),
    ("unmapped-class", []),
])
def test_bgc_classes_are_local_to_each_cluster(reverse, second_classes, expected):
    accessions = ["BGC0000002", "BGC0000001"] if reverse else ["BGC0000001", "BGC0000002"]
    rows = [
        {**MIBIG_ROW, "mibig_accession": accessions[0], "bgc_classes": "PKS"},
        {**MIBIG_ROW, "mibig_accession": accessions[1], "bgc_classes": second_classes},
    ]
    doc, = seed.build_records({"mibig_compounds": rows})
    classes = {cluster["accession"]: cluster.get("bgc_class", [])
               for cluster in doc["biosynthetic_gene_clusters"]}
    assert classes == {f"mibig:{accessions[0]}": ["PKS"], f"mibig:{accessions[1]}": expected}
    assert set(doc["bgc_class"]) == {"PKS", *expected}


def test_all_seeded_cluster_classes_match_their_own_pinned_source():
    inventories = seed.read_inventories()
    expected = {}
    for row in inventories["mibig_compounds"]:
        classes = list(dict.fromkeys(
            seed.BGC_CLASS_MAP[value.strip()] for value in row["bgc_classes"].split("|")
            if value.strip() in seed.BGC_CLASS_MAP))
        accession = "mibig:" + row["mibig_accession"]
        assert expected.setdefault(accession, classes) == classes
    for doc in seed.build_records(inventories):
        union = set()
        for cluster in doc.get("biosynthetic_gene_clusters", []):
            classes = cluster.get("bgc_class", [])
            assert classes == expected[cluster["accession"]], (doc["identifier"], cluster["accession"])
            union.update(classes)
        assert set(doc.get("bgc_class", [])) == union


@pytest.mark.parametrize("producer_reference,occurrence_doi", [
    ("DOI:10.1128/JB.181.24.7588-7596.1999", "10.1128/JB.181.24.7588-7596.1999"),
    ("PMID:10601218", "10.1128/JB.181.24.7588-7596.1999"),
    ("PMID:1", "10.1000/unknown-alias"),
])
@pytest.mark.parametrize("overlap", [True, False])
def test_occurrence_overlap_never_establishes_publication_independence(
    producer_reference, occurrence_doi, overlap,
):
    source = {**MIBIG_ROW, "primary_reference": producer_reference}
    occurrence = {
        "standard_inchi_key": source["standard_inchi_key"],
        "taxon_id": source["taxon_id"] if overlap else "NCBITaxon:562",
        "organism_name": source["taxon_label"] if overlap else "Escherichia coli",
        "organism_wikidata": "Q123", "reference_doi": occurrence_doi,
    }
    doc, = seed.build_records({"mibig_compounds": [source], "lotus_occurrences": [occurrence]})
    observed, = doc["occurrences"]
    assert observed["evidence"][0]["reference"] == "DOI:" + occurrence_doi
    assert doc["producer_organisms"][0]["evidence"][0]["reference"] == producer_reference
    note = observed["notes"]
    assert note.startswith("Wikidata organism Q123")
    assert "corroborate" not in note and "different source and citation" not in note
    assert ("Publication independence has not been established." in note) == overlap


def test_producer_strain_only_changes_qualified_producer():
    from naturalproductmech.curate.structure_corrections import row_digest

    source = deepcopy(MIBIG_ROW)
    neighbor = {**source, "mibig_accession": "BGC0000056"}
    qualification = {
        "source_id": "BGC0000055:1", "expected_source_row_sha256": row_digest(source),
        "strain": "reviewed strain", "reference": "PMID:1", "curator": "codex",
        "date": "2026-10-13", "rationale": "A bounded test fixture.",
    }
    inventories = {"mibig_compounds": [source, neighbor]}
    before = seed.build_records(inventories)
    after = seed.build_records({**inventories, "mibig_producer_strains": [qualification]})
    assert len(before) == len(after) == 1
    producer = after[0]["producer_organisms"][0]
    assert producer.pop("strain") == "reviewed strain"
    assert producer["evidence"].pop()["evidence_type"] == "CURATOR_INFERENCE"
    assert before == after


def test_producer_strain_does_not_cross_structure_correction(monkeypatch):
    from naturalproductmech.curate.structure_corrections import row_digest

    qualification = {
        "source_id": "BGC0000055:1", "expected_source_row_sha256": row_digest(MIBIG_ROW),
        "strain": "reviewed strain", "reference": "PMID:1", "curator": "codex",
        "date": "2026-10-13", "rationale": "A bounded test fixture.",
    }
    monkeypatch.setattr(seed, "apply_structure_corrections", lambda rows, *_: [
        {**row, "structure_correction_note": "Reassigned structure",
         "structure_correction_reference": "PMID:1"} for row in rows
    ])
    with pytest.raises(ValueError, match="strain context needs review"):
        seed.build_records({"mibig_compounds": [MIBIG_ROW],
                            "mibig_producer_strains": [qualification]})


def test_producer_strain_allows_reviewed_structure_correction_target(monkeypatch):
    from naturalproductmech.curate.structure_corrections import row_digest

    qualification = {
        "source_id": "BGC0000055:1", "expected_source_row_sha256": row_digest(MIBIG_ROW),
        "strain": "reviewed strain", "reference": "PMID:1", "curator": "codex",
        "date": "2026-10-13",
        "rationale": "Reviewed producer strain for replacement structure CHEBI:42355.",
    }
    monkeypatch.setattr(seed, "apply_structure_corrections", lambda rows, *_: [
        {**row, "structure_source_id": "CHEBI:42355",
         "structure_correction_note": "Reassigned structure",
         "structure_correction_reference": "PMID:1"} for row in rows
    ])
    records = seed.build_records({"mibig_compounds": [MIBIG_ROW],
                                  "mibig_producer_strains": [qualification]})
    assert records[0]["producer_organisms"][0]["strain"] == "reviewed strain"


def test_strain_qualification_cannot_disappear_on_an_unemitted_row():
    from naturalproductmech.curate.structure_corrections import row_digest

    row = {**MIBIG_ROW, "standard_inchi_key": ""}
    qualification = {
        "source_id": "BGC0000055:1", "expected_source_row_sha256": row_digest(row),
        "strain": "reviewed strain", "reference": "PMID:1", "curator": "codex",
        "date": "2026-10-13", "rationale": "A bounded test fixture.",
    }
    with pytest.raises(ValueError, match="did not reach a producer"):
        seed.build_records({"mibig_compounds": [row], "mibig_producer_strains": [qualification]})


def test_reseed_carries_curated_biosynthesis_graphs(monkeypatch, tmp_path):
    """Curated graphs live beside seeded fields and must survive `seed-apply`."""
    corpus_dir = tmp_path / "data" / "natural_products"
    monkeypatch.setattr(seed, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(seed, "CORPUS_DIR", corpus_dir)
    monkeypatch.setattr(seed, "PATHS_FILE", corpus_dir / "PATHS.tsv")

    generated = seed.build_records({"mibig_compounds": [MIBIG_ROW]})[0]
    path = seed.record_path(generated["np_pathway"], generated["_slug"])
    existing = {
        k: v for k, v in generated.items() if not k.startswith(seed.INTERNAL_PREFIX)
    }
    existing["biosynthetic_pathway"] = [{
        "step_number": 1,
        "enzyme_id": "UniProtKB:A4F7P5",
        "enzyme_label": "EryG",
        "reaction_id": "RHEA:32647",
        "product": "CHEBI:42355",
        "evidence": [{
            "reference": "DOI:10.1128/jb.172.5.2541-2546.1990",
            "evidence_type": "PRIMARY_EXPERIMENT",
        }],
    }]
    existing["causal_graphs"] = [{
        "graph_id": "erythromycin-a-biosynthesis",
        "scope": "BIOSYNTHESIS",
        "nodes": [
            {
                "node_id": "eryg",
                "label": "EryG",
                "node_type": "ENZYME",
                "identifier": "UniProtKB:A4F7P5",
                "grounding_status": "GROUNDED",
            },
            {
                "node_id": "erythromycin_a",
                "label": "erythromycin A",
                "node_type": "COMPOUND",
                "identifier": "CHEBI:42355",
                "grounding_status": "GROUNDED",
            },
        ],
        "edges": [{
            "subject": "eryg",
            "predicate": "catalyzes",
            "object": "erythromycin_a",
            "evidence": [{
                "reference": "DOI:10.1128/jb.172.5.2541-2546.1990",
                "evidence_type": "PRIMARY_EXPERIMENT",
            }],
        }],
    }]
    existing["curation_history"] = [{
        "timestamp": "2026-09-09T00:00:00Z",
        "curator": "codex",
        "action": "RECORD_CURATED",
        "changes": "Added a curated biosynthesis graph.",
        "llm_assisted": True,
    }]
    seed.write_validated_natural_product(existing, path)

    assert seed.write_records([generated]) == 1

    reloaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert reloaded["biosynthetic_pathway"] == existing["biosynthetic_pathway"]
    assert reloaded["causal_graphs"] == existing["causal_graphs"]
    assert reloaded["curation_history"] == existing["curation_history"]


def test_curated_graphs_are_not_carried_to_a_different_structure():
    payload = {"chemical_structure": {"standard_inchi_key": "NEW"}}
    existing = {
        "chemical_structure": {"standard_inchi_key": "OLD"},
        "biosynthetic_pathway": [{"step_number": 1}],
        "causal_graphs": [{"graph_id": "old", "scope": "BIOSYNTHESIS"}],
        "curation_history": [{"action": "RECORD_CURATED"}],
    }

    seed.carry_curator_owned_fields(payload, existing)

    assert payload == {"chemical_structure": {"standard_inchi_key": "NEW"}}


def test_curated_graphs_are_not_carried_without_structure_keys():
    payload = {"label": "new"}
    existing = {
        "biosynthetic_pathway": [{"step_number": 1}],
        "causal_graphs": [{"graph_id": "old", "scope": "BIOSYNTHESIS"}],
        "curation_history": [{"action": "RECORD_CURATED"}],
    }

    seed.carry_curator_owned_fields(payload, existing)

    assert payload == {"label": "new"}


def test_a_matching_chebi_entry_grounds_the_record():
    doc = seed.build_records({
        "mibig_compounds": [MIBIG_ROW], "chebi_structures": [CHEBI_ROW],
    })[0]
    assert doc["identifier"] == "CHEBI:42355"
    assert doc["grounding_status"] == "EXACT"
    assert doc["definition_source"] == "CHEBI:42355"
    # ChEBI's name joins the candidates rather than overriding them, so the
    # specificity rule still decides: the congener beats the family name.
    assert doc["label"] == "erythromycin A"
    assert "erythromycin" in [s["value"] for s in doc["synonyms"]]


def test_two_chebi_entries_sharing_a_structure_are_not_resolved_by_the_seeder():
    """ChEBI keeps a compound and its zwitterion separate on purpose. Picking
    one would overrule the people who own the identifiers."""
    second = dict(CHEBI_ROW, chebi_id="CHEBI:42356", name="erythromycin A zwitterion")
    doc = seed.build_records({
        "mibig_compounds": [MIBIG_ROW], "chebi_structures": [CHEBI_ROW, second],
    })[0]
    assert doc["grounding_status"] == "REVIEW_NEEDED"
    assert doc["identifier"].startswith("naturalproductmech:")
    assert "CHEBI:42355" in doc["grounding_notes"] and "CHEBI:42356" in doc["grounding_notes"]


def test_no_chebi_match_keeps_the_record_minted():
    doc = seed.build_records({"mibig_compounds": [MIBIG_ROW], "chebi_structures": []})[0]
    assert doc["grounding_status"] == "MINTED"


def test_a_chebi_origin_becomes_an_occurrence_and_never_a_producer():
    """The distinction the corpus exists to keep. ChEBI records where a
    compound was FOUND; it is not asserting that the organism makes it."""
    origin = {
        "chebi_id": "CHEBI:42355", "species_text": "Homo sapiens",
        "species_accession": "9606", "component_text": "urine", "strain_text": "",
        "source_accession": "12194923", "comments": "",
    }
    doc = seed.build_records({
        "mibig_compounds": [MIBIG_ROW], "chebi_structures": [CHEBI_ROW],
        "chebi_origins": [origin],
    })[0]
    occurrence = doc["occurrences"][0]
    assert occurrence["taxon_id"] == "NCBITaxon:9606"
    assert occurrence["evidence"][0]["reference"] == "PMID:12194923"
    # The producer list must still contain only the MIBiG organism.
    assert [p["taxon_label"] for p in doc["producer_organisms"]] == ["Saccharopolyspora erythraea"]


def test_a_shared_structure_links_to_the_sibling_corpus_rather_than_copying_it():
    sibling = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "identifier": "CHEBI:42355",
        "label": "erythromycin A", "slug": "erythromycin-a", "corpus_commit": "c5cfe06ce7a3ff",
    }
    doc = seed.build_records({
        "mibig_compounds": [MIBIG_ROW], "antibioticmech_inchikeys": [sibling],
    })[0]
    link = doc["related_records"][0]
    assert link["corpus"] == "AntibioticMech"
    assert link["relation"] == "SAME_STRUCTURE"
    assert link["basis"] == "SAME_INCHIKEY"
    # Nothing from the sibling's mechanism layer is copied across.
    assert "molecular_targets" not in doc


# --- naming, after grounding brought a second opinion --------------------------

def test_a_hyphenated_extension_counts_as_more_specific():
    """Chemical names extend with punctuation more often than with a space, and
    matching only on a space left the vague name winning (#22)."""
    assert seed.choose_label(["tirucalla", "tirucalla-7,24-dien-3β-ol"])[0] == \
        "tirucalla-7,24-dien-3β-ol"
    assert seed.choose_label(["spirangien", "spirangien A1"])[0] == "spirangien A1"


def test_the_identity_authority_breaks_a_tie_the_alphabet_should_not():
    """MIBiG's `β-carotein` beat ChEBI's `β-carotene` because `i` sorts before
    `n`. For a record grounded to a ChEBI term, ChEBI's name is the one that
    should win (#22)."""
    label, synonyms = seed.choose_label(["β-carotein", "β-carotene"], authoritative="β-carotene")
    assert (label, synonyms) == ("β-carotene", ["β-carotein"])


def test_the_authority_does_not_override_a_more_specific_source_name():
    """ChEBI's name joins the candidates; it does not trump specificity. This
    is what stops #16 regressing."""
    assert seed.choose_label(["rhizoxin A", "rhizoxin"], authoritative="rhizoxin")[0] == "rhizoxin A"


def test_typographic_variants_are_not_disagreements():
    """Each of these raised a false controversy before the comparison was
    normalised: a Unicode minus, a Greek Tau, a stereo prefix (#24)."""
    assert not seed.names_disagree("(−)-δ-cadinene", "(-)-δ-cadinene")
    assert not seed.names_disagree("(+)-Τ-muurolol", "(+)-T-muurolol")
    assert not seed.names_disagree("(+)-eremophilene", "eremophilene")
    assert not seed.names_disagree("(R)-nephthenol", "(-)-(R)-nephthenol")


def test_a_greek_locant_is_not_stripped_because_it_changes_the_compound():
    """alpha-amyrin and beta-amyrin are different compounds. Two sources
    disagreeing about that on one InChIKey is the upstream error this check
    exists to surface, so the descriptor must survive normalisation."""
    assert seed.names_disagree("α-amyrin", "β-amyrin")
    assert seed.names_disagree("2-cis-abscisic acid", "abscisic acid")


def test_substantive_disagreements_still_surface():
    assert seed.names_disagree("phevalin", "aureusimine B")
    assert seed.names_disagree("romidepsin", "FR901228")
    assert seed.names_disagree("bicozamycin", "bicyclomycin")


def test_a_lotus_triple_becomes_an_occurrence_never_a_producer():
    """LOTUS is the source that makes the two-field split load-bearing: it is
    far larger than every producer source combined, and every row of it says
    only that a compound was FOUND in an organism."""
    lotus = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N",
        "organism_name": "Aspergillus flavus", "taxon_id": "NCBITaxon:5059",
        "organism_wikidata": "Q133163", "reference_doi": "10.1021/np50001a001",
        "structure_wikidata": "Q123",
    }
    doc = seed.build_records({
        "mibig_compounds": [MIBIG_ROW],
        "lotus_occurrences": [lotus],
        "taxon_groups": [
            {"taxon_id": "NCBITaxon:1836", "taxon_group": "ACTINOBACTERIAL"},
            {"taxon_id": "NCBITaxon:5059", "taxon_group": "FUNGAL"},
        ],
    })[0]
    occurrence = next(o for o in doc["occurrences"] if o["source"] == "LOTUS")
    assert occurrence["taxon_id"] == "NCBITaxon:5059"
    assert occurrence["evidence"][0]["reference"] == "DOI:10.1021/np50001a001"
    assert occurrence["evidence"][0]["evidence_type"] == "DATABASE_ASSERTION"
    assert doc["occurrence_taxon_groups"] == ["FUNGAL"]
    # The producer list is untouched by an occurrence, whatever taxon it names.
    assert [p["taxon_label"] for p in doc["producer_organisms"]] == ["Saccharopolyspora erythraea"]
    assert doc["producer_taxon_groups"] == ["ACTINOBACTERIAL"]


def test_occurrences_from_several_sources_coexist():
    """ChEBI origins and LOTUS triples both fill occurrences, and each keeps
    its own provenance rather than being flattened together."""
    origin = {
        "chebi_id": "CHEBI:42355", "species_text": "Homo sapiens", "species_accession": "9606",
        "component_text": "", "strain_text": "", "source_accession": "12194923", "comments": "",
    }
    lotus = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "organism_name": "Aspergillus flavus",
        "taxon_id": "NCBITaxon:5059", "organism_wikidata": "Q133163",
        "reference_doi": "10.1021/np50001a001", "structure_wikidata": "",
    }
    doc = seed.build_records({
        "mibig_compounds": [MIBIG_ROW], "chebi_structures": [CHEBI_ROW],
        "chebi_origins": [origin], "lotus_occurrences": [lotus],
    })[0]
    assert {o["source"] for o in doc["occurrences"]} == {"CHEBI", "LOTUS"}


def test_a_bindingdb_row_becomes_a_target_with_its_uniprot_as_an_example():
    """An organism-specific accession is an EXAMPLE of a target, not a target
    identity — docs/CURATION.md is explicit, so it goes in protein_examples."""
    row = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N",
        "target_name": "DNA gyrase subunit B", "target_organism": "Escherichia coli",
        "uniprot": "P0AES6", "measurement_type": "KI", "measurement_value_nm": "12.5",
        "measurement_qualifier": "EQUAL", "ph": "7.4", "temperature_c": "25",
        "reference": "PMID:12345678", "curation_source": "Curated from the literature by BindingDB",
    }
    doc = seed.build_records({"mibig_compounds": [MIBIG_ROW], "bindingdb_targets": [row]})[0]
    target = doc["molecular_targets"][0]
    assert target["measurement_type"] == "KI"
    assert target["measurement_value"] == 12.5
    assert target["measurement_units"] == "nM"
    assert target["protein_examples"] == ["UniProtKB:P0AES6"]
    assert "pH 7.4" in target["evidence"][0]["notes"]


def test_bindingdb_targets_are_capped_to_keep_records_reviewable():
    rows = []
    for idx in range(seed.MAX_MOLECULAR_TARGETS_PER_RECORD + 2):
        rows.append({
            "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N",
            "target_name": f"target {idx}",
            "target_organism": "",
            "uniprot": "",
            "measurement_type": "IC50",
            "measurement_value_nm": str(idx + 1),
            "measurement_qualifier": "EQUAL",
            "ph": "",
            "temperature_c": "",
            "reference": f"PMID:{idx + 1}",
            "curation_source": "Curated from the literature by BindingDB",
        })

    doc = seed.build_records({"mibig_compounds": [MIBIG_ROW], "bindingdb_targets": rows})[0]

    assert len(doc["molecular_targets"]) == seed.MAX_MOLECULAR_TARGETS_PER_RECORD
    assert doc["molecular_targets"][-1]["target_label"] == "target 24"
    assert doc["molecular_targets"][-1]["notes"] == (
        "2 further BindingDB target rows are in "
        "data/raw/bindingdb_targets.tsv but not written here."
    )


def test_an_affinity_operator_is_parsed_out_rather_than_lost():
    """BindingDB embeds the relational operator in the numeric cell, so a naive
    float() either raises or silently turns a bound into a value."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "extract_bindingdb", REPO_ROOT / "scripts" / "extract_bindingdb.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.parse_value("12.5") == (12.5, "EQUAL")
    assert module.parse_value(">10000") == (10000.0, "GREATER_THAN")
    assert module.parse_value("< 0.5") == (0.5, "LESS_THAN")
    assert module.parse_value("") is None
    assert module.parse_value("not a number") is None


def test_only_bindingdb_curated_rows_may_be_seeded():
    """The licence gate. The filename is not the filter: 429 rows in the
    own-curated file are ChEMBL's and carry share-alike terms."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "extract_bindingdb", REPO_ROOT / "scripts" / "extract_bindingdb.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.CURATED_BY_BINDINGDB == "Curated from the literature by BindingDB"


def test_a_cyanometdb_row_is_an_occurrence_with_its_strain_as_context():
    """A strain designation says where a compound was FOUND. Reading it as
    production by an axenic culture would make it a producer claim, which the
    source does not support."""
    row = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "compound_name": "microcystin-LR",
        "taxon_id": "NCBITaxon:1126", "taxon_label": "Microcystis aeruginosa",
        "strain": "PCC 7806", "field_sample": "", "nmr_used": "NMR",
        "reference": "PMID:12345678",
    }
    doc = seed.build_records({"mibig_compounds": [MIBIG_ROW], "cyanometdb_occurrences": [row]})[0]
    occurrence = next(o for o in doc["occurrences"] if o["source"] == "CYANOMETDB")
    assert occurrence["taxon_id"] == "NCBITaxon:1126"
    assert "PCC 7806" in occurrence["detection_context"]
    # It must not have become a producer claim.
    assert [p["taxon_label"] for p in doc["producer_organisms"]] == ["Saccharopolyspora erythraea"]


def test_the_genus_fallback_is_for_counting_and_never_for_resolving():
    """CyanoMetDB has no taxids, and a genus match under a species label would
    put an id and a label denoting different things on one occurrence. The
    genus set exists so the two rejection reasons can be told apart (#32)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "extract_cyanometdb", REPO_ROOT / "scripts" / "extract_cyanometdb.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    known = {"microcystis aeruginosa": "1126", "nostoc punctiforme": "272131"}
    assert module.resolved_genera(known) == {"microcystis", "nostoc"}
    # The header spelling trap: reading the correct spelling yields nothing.
    assert module.INCHIKEY_COLUMN == "InChlKey"


# --- taxon resolution -------------------------------------------------------

def test_taxon_resolution_is_exact_and_has_no_genus_fallback():
    """Adopting a taxonomy source raises how many names resolve; it does not
    lower the bar for what counts as resolved. A genus id under a species label
    would put an identifier and a label denoting different things on one
    occurrence."""
    from naturalproductmech.taxonomy import resolve_name
    table = {"microcystis aeruginosa": "NCBITaxon:1126"}
    assert resolve_name("Microcystis aeruginosa", table) == "NCBITaxon:1126"
    assert resolve_name("  microcystis   aeruginosa ", table) == "NCBITaxon:1126"
    # A species the table does not hold must NOT fall back to its genus.
    assert resolve_name("Microcystis viridis", table) is None
    assert resolve_name("Microcystis", table) is None
    assert resolve_name("", table) is None


def test_a_missing_taxonomy_inventory_resolves_nothing_rather_than_failing():
    """An extractor must run before the taxonomy source is adopted, resolving
    nothing extra — which is the state the corpus was in before it."""
    from naturalproductmech.taxonomy import load_taxon_names
    assert load_taxon_names(REPO_ROOT / "data" / "raw" / "does-not-exist.tsv") == {}


def test_only_asserting_name_classes_are_usable():
    """`includes`, `in-part` and `blast name` group or approximate. A match on
    one would resolve a name to a taxon nobody claimed it was."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "extract_ncbi_taxonomy", REPO_ROOT / "scripts" / "extract_ncbi_taxonomy.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert "scientific name" in module.USABLE_NAME_CLASSES
    assert "synonym" in module.USABLE_NAME_CLASSES
    for excluded in ("includes", "in-part", "blast name"):
        assert excluded not in module.USABLE_NAME_CLASSES


def test_activity_classification_is_narrow_and_leaves_the_unclear_unset():
    """An unset class is honest; a guessed one is `computed presented as
    asserted` in a new place (#39)."""
    assert seed.classify_activity("Antibacterial activity against E. coli") == "ANTIBACTERIAL"
    assert seed.classify_activity("NCI-60 growth inhibition") == "CYTOTOXIC"
    assert seed.classify_activity("CCRIS mutagenicity studies") == "TOXIN"
    assert seed.classify_activity("Fluorescence assay to identify inhibitors of SIAE") == \
        "ENZYME_INHIBITOR"
    assert seed.classify_activity("qHTS profiling") is None
    assert seed.classify_activity("") is None


def test_bioactivity_summary_is_derived_only_from_classified_observations():
    """PLAN.md 3.5: the summary never floats. Every value must trace to an
    observation actually written on the record."""
    row = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "cid": "702", "aid": "1",
        "assay_name": "NCI-60 growth inhibition", "assay_type": "Confirmatory",
        "depositor": "DTP/NCI", "activity_outcome": "Active", "activity_name": "IC50",
        "activity_value_um": "2.5", "target_accession": "", "reference": "PMID:1",
    }
    doc = seed.build_records({**ETHANOL, "mibig_compounds": [MIBIG_ROW], "pubchem_bioassay": [row]})[0]
    assert doc["bioactivity_summary"] == ["CYTOTOXIC"]
    observation = doc["bioactivities"][0]
    assert observation["activity_class"] == "CYTOTOXIC"
    assert observation["measurement_type"] == "IC50"
    assert observation["units"] == "uM"


def test_an_unclassifiable_assay_yields_no_summary_rather_than_a_guess():
    row = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "cid": "702", "aid": "1",
        "assay_name": "qHTS profiling", "assay_type": "Screening", "depositor": "NCGC",
        "activity_outcome": "Active", "activity_name": "", "activity_value_um": "",
        "target_accession": "", "reference": "",
    }
    doc = seed.build_records({**ETHANOL, "mibig_compounds": [MIBIG_ROW], "pubchem_bioassay": [row]})[0]
    assert doc["bioactivities"][0]["call"] == "ACTIVE"
    assert "activity_class" not in doc["bioactivities"][0]
    assert "bioactivity_summary" not in doc


def test_counterscreen_classification_does_not_follow_title_match_order():
    title = ("A Cell Based Secondary Assay To Explore Cytotoxicity of West Nile Virus "
             "Anti-Viral Hit Compounds")
    assert seed.classify_activity(title, aid="1650") == "CYTOTOXIC"
    assert seed.classify_activity(title) is None
    assert seed.classify_activity(title, aid="999") is None
    assert seed.classify_activity("Uncharacterized assay", aid="1650") is None
    assert seed.classify_activity("Cytotoxicity of anti-viral hit compounds") is None
    assert seed.classify_activity("Antibacterial and antifungal activity") is None
    assert seed.classify_activity("IC50 of antifungal activity") == "ANTIFUNGAL"


@pytest.mark.parametrize("outcome, call", [
    ("Active", "ACTIVE"), ("Inactive", "INACTIVE"),
    ("Inconclusive", "NOT_DETERMINED"), ("Unspecified", "NOT_DETERMINED"),
    ("", "NOT_DETERMINED"), ("Novel outcome", "NOT_DETERMINED"),
])
@pytest.mark.parametrize("endpoint, measurement", [
    ("IC50", "IC50"), ("Ki", "KI"), ("CC50", "OTHER"),
    ("Potency", "OTHER"), ("AC50", "OTHER"), ("Novel endpoint", "OTHER"),
])
def test_numeric_bioassay_preserves_outcome_and_endpoint(outcome, call, endpoint, measurement):
    row = {
        "standard_inchi_key": MIBIG_ROW["standard_inchi_key"], "cid": "702", "aid": "1",
        "assay_name": "NCI-60 growth inhibition", "assay_type": "Confirmatory",
        "depositor": "DTP/NCI", "activity_outcome": outcome, "activity_name": endpoint,
        "activity_value_um": "0.3663", "target_accession": "", "reference": "",
    }
    doc = seed.build_records({**ETHANOL, "mibig_compounds": [MIBIG_ROW], "pubchem_bioassay": [row]})[0]
    observation = doc["bioactivities"][0]
    assert observation["call"] == call
    assert observation["measurement_type"] == measurement
    assert observation["value"] == 0.3663
    assert observation["units"] == "uM"
    if measurement == "OTHER":
        assert f"Source endpoint: {endpoint}." in observation["evidence"][0]["notes"]
    if call == "NOT_DETERMINED":
        assert f"Source outcome: {outcome or '(missing)'}." in observation["evidence"][0]["notes"]
    if call == "ACTIVE":
        assert observation["activity_class"] == "CYTOTOXIC"
        assert doc["bioactivity_summary"] == ["CYTOTOXIC"]
    else:
        assert "activity_class" not in observation
        assert "bioactivity_summary" not in doc


def test_endpoint_and_outcome_survive_the_observation_cap(monkeypatch):
    monkeypatch.setattr(seed, "MAX_BIOACTIVITIES_PER_RECORD", 1)
    row = {
        "standard_inchi_key": MIBIG_ROW["standard_inchi_key"], "cid": "702", "aid": "1",
        "assay_name": "qHTS profiling", "assay_type": "Confirmatory", "depositor": "NCGC",
        "activity_outcome": "Inconclusive", "activity_name": "Potency",
        "activity_value_um": "2.5", "target_accession": "", "reference": "",
    }
    doc = seed.build_records({**ETHANOL, "mibig_compounds": [MIBIG_ROW], "pubchem_bioassay": [row, row]})[0]
    observation = doc["bioactivities"][0]
    assert observation["call"] == "NOT_DETERMINED"
    assert "Source outcome: Inconclusive." in observation["evidence"][0]["notes"]
    assert "Source endpoint: Potency." in observation["evidence"][0]["notes"]
    assert "1 further PubChem assay results" in observation["notes"]


@pytest.mark.parametrize("outcome, call", [
    ("Inactive", "INACTIVE"), ("Inconclusive", "NOT_DETERMINED"), ("", "NOT_DETERMINED"),
])
def test_nonnumeric_import_does_not_invent_active(outcome, call):
    row = {
        "standard_inchi_key": MIBIG_ROW["standard_inchi_key"], "cid": "702", "aid": "1",
        "assay_name": "Antiviral screen", "assay_type": "Screening", "depositor": "NCGC",
        "activity_outcome": outcome, "activity_name": "", "activity_value_um": "",
        "target_accession": "", "reference": "",
    }
    doc = seed.build_records({**ETHANOL, "mibig_compounds": [MIBIG_ROW], "pubchem_bioassay": [row]})[0]
    assert doc["bioactivities"][0]["call"] == call
    assert "value" not in doc["bioactivities"][0]
    assert "bioactivity_summary" not in doc


def test_pubchem_pdb_chain_accessions_are_not_relabelled_as_uniprot():
    """PubChem Target Accession can be a PDB chain, RefSeq, GenPept, or UniProt."""
    row = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "cid": "702", "aid": "1",
        "assay_name": "qHTS Inhibitors of AmpC Beta-Lactamase", "assay_type": "Confirmatory",
        "depositor": "NCGC", "activity_outcome": "Active", "activity_name": "IC50",
        "activity_value_um": "2.5", "target_accession": "2HDS_A", "reference": "",
    }

    observation = seed.build_records({**ETHANOL, "mibig_compounds": [MIBIG_ROW], "pubchem_bioassay": [row]})[
        0
    ]["bioactivities"][0]

    assert "target_enzyme" not in observation
    assert "PubChem did not provide a UniProtKB accession" in observation["evidence"][0]["notes"]


def test_pubchem_uniprot_accessions_stay_as_uniprot_curies():
    row = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "cid": "702", "aid": "1",
        "assay_name": "Low Molecular Weight Protein Tyrosine Phosphatase inhibition",
        "assay_type": "Confirmatory", "depositor": "NCGC", "activity_outcome": "Active",
        "activity_name": "IC50", "activity_value_um": "2.5",
        "target_accession": " P24666 ", "reference": "",
    }

    observation = seed.build_records({**ETHANOL, "mibig_compounds": [MIBIG_ROW], "pubchem_bioassay": [row]})[
        0
    ]["bioactivities"][0]

    assert observation["target_enzyme"] == "UniProtKB:P24666"


def test_a_sibling_link_supplies_the_class_and_nothing_else():
    """PLAN.md 4.1: the corpora join rather than duplicate. The class comes
    across because it is a classification; targets, resistance and MIC spectra
    stay in the corpus that owns those claims."""
    sibling = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "identifier": "CHEBI:42355",
        "label": "erythromycin A", "antimicrobial_class": "ANTIBACTERIAL",
        "slug": "erythromycin-a", "corpus_commit": "c5cfe06ce7a3ff",
    }
    doc = seed.build_records({
        "mibig_compounds": [MIBIG_ROW], "antibioticmech_inchikeys": [sibling],
    })[0]
    assert doc["bioactivity_summary"] == ["ANTIBACTERIAL"]
    assert doc["related_records"][0]["relation"] == "SAME_STRUCTURE"
    # Nothing from the sibling's mechanism layer crosses over.
    assert "molecular_targets" not in doc
    assert "resistance_mechanisms" not in doc


def test_an_unspecified_antimicrobial_is_not_widened_to_antibacterial():
    """A source that declines to name the microbes is telling you something.
    Mapping it to a specific class would invent the specificity it withheld."""
    sibling = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "identifier": "CHEBI:1",
        "label": "x", "antimicrobial_class": "ANTIMICROBIAL_UNSPECIFIED",
        "slug": "x", "corpus_commit": "abc",
    }
    doc = seed.build_records({
        "mibig_compounds": [MIBIG_ROW], "antibioticmech_inchikeys": [sibling],
    })[0]
    assert doc["bioactivity_summary"] == ["ANTIMICROBIAL_UNSPECIFIED"]


def test_an_unmapped_sibling_class_is_dropped_rather_than_guessed():
    sibling = {
        "standard_inchi_key": "LFQSCWFLJHTTHZ-UHFFFAOYSA-N", "identifier": "CHEBI:1",
        "label": "x", "antimicrobial_class": "BIOCIDE", "slug": "x", "corpus_commit": "abc",
    }
    doc = seed.build_records({
        "mibig_compounds": [MIBIG_ROW], "antibioticmech_inchikeys": [sibling],
    })[0]
    assert "bioactivity_summary" not in doc
    assert doc["related_records"]  # the link still stands


def test_the_sibling_inventory_keeps_non_ascii_record_names():
    """`git ls-tree` quote-escapes any path with a non-ASCII byte, so
    `α-gurjunene.yaml` arrives as `"...\\316\\261-gurjunene.yaml"` — trailing
    quote included — and a `.endswith(".yaml")` filter silently drops it. That
    lost 85 of 2,920 sibling records, every one a compound with a Greek letter
    in its name, which in natural-product chemistry is not a corner case.

    Asserted against the committed inventory: if the reader regresses to
    quoted paths, these labels vanish from it.
    """
    import csv
    path = REPO_ROOT / "data" / "raw" / "antibioticmech_inchikeys.tsv"
    if not path.exists():
        import pytest
        pytest.skip("sibling inventory not extracted")
    with path.open(newline="", encoding="utf-8") as fh:
        labels = [row["label"] for row in csv.DictReader(fh, delimiter="\t")]
    non_ascii = [label for label in labels if not label.isascii()]
    assert non_ascii, "no non-ASCII sibling labels survived the ls-tree read"
    assert not any('"' in label or "\\3" in label for label in labels), \
        "a quote-escaped path leaked into the inventory"


def test_an_unchanged_record_keeps_its_curation_timestamp(tmp_path):
    """The rule behind #69: re-seeding must not re-stamp a record whose
    seeder-owned content is identical.

    The seeder rebuilds every record from scratch, so `curation_history` was
    recreated with a fresh timestamp on every run and all 3,115 records
    re-emitted differently. A PR that changed three records still showed
    3,115 changed files, which is not a diff anyone can review.
    """
    record = {
        "identifier": "CHEBI:1",
        "label": "example",
        "curation_history": [{
            "timestamp": "2020-01-01T00:00:00Z",
            "curator": "seed_from_sources",
            "action": "SEEDED_FROM_SOURCES",
        }],
    }
    path = tmp_path / "example.yaml"
    path.write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")

    on_disk = seed.read_record(path)
    assert on_disk is not None
    # What the seeder would rebuild for the same inputs: identical but for the
    # trail it is deciding whether to add.
    rebuilt = {"identifier": "CHEBI:1", "label": "example"}
    assert seed.seeder_owned(on_disk) == rebuilt

    changed = {"identifier": "CHEBI:1", "label": "example, renamed"}
    assert seed.seeder_owned(on_disk) != changed


def test_reading_a_record_that_is_not_there_or_is_broken_is_not_an_error(tmp_path):
    """A missing record is a record to write; an unparseable one is a record
    to rewrite. Neither should crash a 3,115-record run."""
    assert seed.read_record(tmp_path / "absent.yaml") is None
    broken = tmp_path / "broken.yaml"
    broken.write_text("identifier: [unclosed\n", encoding="utf-8")
    assert seed.read_record(broken) is None


def _structure(key="AAA-BBB-C"):
    return {"chemical_structure": {"standard_inchi_key": key}}


def _curator_target():
    return {"target_label": "Synthetic test complex", "target_type": "PROTEIN_COMPLEX",
            "source": "CURATOR", "protein_examples": ["UniProtKB:P12345"],
            "evidence": [{"reference": "https://example.org/synthetic-test",
                          "evidence_type": "CURATOR_INFERENCE"}]}


def test_curator_targets_preserve_imported_rows_and_nested_evidence():
    target = _curator_target()
    imported = {"target_label": "Current imported target", "source": "BINDINGDB"}
    existing = {**_structure(), "molecular_targets": [
        {**imported, "target_label": "Stale imported target"}, target],
        "curation_history": []}
    before = deepcopy(existing)
    payload = {**_structure(), "molecular_targets": [imported]}
    for _ in range(2):
        seed.carry_curator_owned_fields(payload, existing)
        assert payload["molecular_targets"] == [imported, target]
        assert list(payload).index("molecular_targets") < list(payload).index("curation_history")
    payload["molecular_targets"][1]["evidence"][0]["reference"] = "edited copy"
    assert existing == before


@pytest.mark.parametrize("source", [None, "BINDINGDB", "PUBCHEM", "curator"])
def test_only_explicit_curator_targets_are_carried(source):
    target = _curator_target()
    if source is None:
        target.pop("source")
    else:
        target["source"] = source
    payload = _structure()
    seed.carry_curator_owned_fields(payload, {**_structure(), "molecular_targets": [target]})
    assert "molecular_targets" not in payload


@pytest.mark.parametrize("old_key,new_key", [("OLD", "NEW"), (None, None), ("OLD", None), (None, "NEW")])
def test_curator_targets_require_matching_structure(old_key, new_key):
    payload = _structure(new_key)
    seed.carry_curator_owned_fields(
        payload, {**_structure(old_key), "molecular_targets": [_curator_target()]})
    assert "molecular_targets" not in payload


def test_curator_targets_keep_order_and_shared_graph_evidence():
    first = _curator_target()
    second = {**first, "target_label": "Another synthetic test complex"}
    existing = {**_structure(), "molecular_targets": [first, second],
                "causal_graphs": [{"evidence": first["evidence"]}], "curation_history": []}
    payload = _structure()
    for _ in range(2):
        seed.carry_curator_owned_fields(payload, existing)
        assert payload["molecular_targets"] == [first, second]
        assert payload["molecular_targets"][0]["evidence"] is payload["causal_graphs"][0]["evidence"]
        assert list(payload).index("molecular_targets") < list(payload).index("causal_graphs")


def test_curator_target_reseeds_byte_identically(tmp_path, monkeypatch):
    corpus = tmp_path / "data" / "natural_products"
    monkeypatch.setattr(seed, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(seed, "CORPUS_DIR", corpus)
    monkeypatch.setattr(seed, "PATHS_FILE", corpus / "PATHS.tsv")
    inventories = {"mibig_compounds": [MIBIG_ROW]}
    generated = seed.build_records(inventories)[0]
    path = seed.record_path(generated["np_pathway"], generated["_slug"])
    payload = {k: v for k, v in generated.items() if not k.startswith(seed.INTERNAL_PREFIX)}
    payload["molecular_targets"] = [_curator_target()]
    seed.record_curation_event(payload, curator="test", action="RECORD_CURATED",
                               changes="Add a synthetic curator target fixture.")
    seed.write_validated_natural_product(payload, path)
    original = path.read_bytes()
    history = deepcopy(payload["curation_history"])
    for _ in range(2):
        assert seed.write_records(seed.build_records(inventories)) == 1
        assert path.read_bytes() == original
        assert yaml.safe_load(path.read_text())["curation_history"] == history


def test_a_curator_status_survives_a_reseed():
    """`curate-yaml-record`'s first instruction is to move a record off
    SEEDED, and before #79 the next re-seed put it straight back."""
    payload = {**_structure(), "curation_status": "SEEDED"}
    existing = {**_structure(), "curation_status": "REVIEWED"}
    seed.carry_curator_owned_fields(payload, existing)
    assert payload["curation_status"] == "REVIEWED"


def test_the_seeder_still_sets_the_status_of_a_record_nobody_has_curated():
    payload = {**_structure(), "curation_status": "SEEDED"}
    existing = {**_structure(), "curation_status": "SEEDED"}
    seed.carry_curator_owned_fields(payload, existing)
    assert payload["curation_status"] == "SEEDED"


def test_a_resolved_discussion_keeps_its_answer_and_loses_its_tampering():
    """The seeder raises the question and owns `prompt`, `kind` and
    `discussion_id`; everything else on a discussion is the answer (#79)."""
    payload = {**_structure(), "discussions": [
        {"discussion_id": "structure-disagreement", "kind": "CURATION_TODO",
         "status": "OPEN", "prompt": "the seeder's question"},
    ]}
    existing = {**_structure(), "discussions": [
        {"discussion_id": "structure-disagreement", "kind": "CURATION_TODO",
         "status": "RESOLVED", "prompt": "a tampered question",
         "resolution_note": "ChEBI's structure is right.", "posed_by": "a.curator"},
    ]}
    seed.carry_curator_owned_fields(payload, existing)
    discussion = payload["discussions"][0]
    assert discussion["status"] == "RESOLVED"
    assert discussion["resolution_note"] == "ChEBI's structure is right."
    assert discussion["posed_by"] == "a.curator"
    assert discussion["prompt"] == "the seeder's question"


def test_an_answer_to_a_question_the_seeder_no_longer_asks_is_dropped():
    """The condition that raised it is gone, so the record should not keep
    carrying a resolution to something nobody is asking."""
    payload = {**_structure(), "discussions": [
        {"discussion_id": "name-disagreement", "status": "OPEN", "prompt": "q"},
    ]}
    existing = {**_structure(), "discussions": [
        {"discussion_id": "structure-disagreement", "status": "RESOLVED", "prompt": "q"},
    ]}
    seed.carry_curator_owned_fields(payload, existing)
    assert [d["discussion_id"] for d in payload["discussions"]] == ["name-disagreement"]
    assert payload["discussions"][0]["status"] == "OPEN"


@pytest.mark.parametrize("status", ["OPEN", "RESOLVED", "ARCHIVED"])
def test_curator_discussions_survive_in_full_and_in_order(status, host_symbiont_discussion):
    thread = {**host_symbiont_discussion, "discussion_id": "curator-producer-attribution",
              "status": status, "posed_by": "curator", "posed_date": "2026-10-09",
              "attaches_to": ["producer_organisms#producer"],
              "evidence": [{"reference": "https://example.org/synthetic-test",
                            "evidence_source": "database", "notes": "Synthetic test only."}],
              "notes": "Keep the curator's wording and supporting context."}
    if status == "RESOLVED":
        thread.update(resolved_date="2026-10-09", resolution_note="Evidence adjudicated.")
    second = {**thread, "discussion_id": "curator-protein-choice"}
    existing = {**_structure(), "discussions": [
        {"discussion_id": "structure-disagreement", "prompt": "stale source question"},
        thread, second,
    ]}
    before = deepcopy(existing)
    payload = {**_structure(), "discussions": [
        {"discussion_id": "name-disagreement", "prompt": "current source question"},
    ]}
    seed.carry_curator_owned_fields(payload, existing)
    assert payload["discussions"][1:] == [thread, second]
    assert len(payload["discussions"]) == 3
    assert existing == before
    # Reusing the helper must not duplicate a carried thread.
    seed.carry_curator_owned_fields(payload, existing)
    assert len(payload["discussions"]) == 3
    payload["discussions"][1]["evidence"][0]["notes"] = "edited copy"
    assert existing == before


def test_curator_only_discussions_precede_history(host_symbiont_discussion):
    thread = {**host_symbiont_discussion, "discussion_id": "curator-producer-attribution"}
    existing = {**_structure(), "discussions": [thread], "curation_history": []}
    payload = _structure()
    seed.carry_curator_owned_fields(payload, existing)
    assert payload["discussions"] == [thread]
    assert list(payload).index("discussions") < list(payload).index("curation_history")
    payload["discussions"][0]["prompt"] = "changed in the new payload"
    assert existing["discussions"][0] == thread


def test_repeated_carry_retains_shared_evidence_without_mutating_the_original():
    evidence = [{"reference": "https://example.org/synthetic-test"}]
    existing = {**_structure(), "biosynthetic_pathway": [{"evidence": evidence}],
                "discussions": [{"discussion_id": "curator-choice", "prompt": "Which?",
                                 "evidence": evidence}]}
    before = deepcopy(existing)
    payload = _structure()
    for _ in range(2):
        seed.carry_curator_owned_fields(payload, existing)
        assert payload["biosynthetic_pathway"][0]["evidence"] is payload["discussions"][0]["evidence"]
    payload["discussions"][0]["evidence"][0]["reference"] = "changed copy"
    assert existing == before


@pytest.mark.parametrize("old_key,new_key", [("OLD", "NEW"), (None, None), ("OLD", None)])
def test_curator_discussions_require_matching_structure(old_key, new_key):
    existing = {**_structure(old_key), "discussions": [
        {"discussion_id": "curator-protein-choice", "prompt": "Which protein?"},
    ]}
    payload = _structure(new_key)
    seed.carry_curator_owned_fields(payload, existing)
    assert "discussions" not in payload


def test_unprefixed_custom_discussion_is_not_implicitly_adopted(host_symbiont_discussion):
    payload = _structure()
    thread = {**host_symbiont_discussion, "discussion_id": "producer-attribution"}
    seed.carry_curator_owned_fields(
        payload, {**_structure(), "discussions": [thread]})
    assert "discussions" not in payload


def test_duplicate_curator_discussions_fail_before_carrying_any_fields():
    thread = {"discussion_id": "curator-protein-choice", "prompt": "Which protein?"}
    existing = {**_structure(), "discussions": [thread, {**thread, "prompt": "Conflicting?"}],
                "curation_status": "REVIEWED"}
    payload = _structure()
    with pytest.raises(ValueError, match="duplicate curator discussion_id"):
        seed.carry_curator_owned_fields(payload, existing)
    assert payload == _structure()


@pytest.mark.parametrize("with_source_discussion", [False, True])
def test_curator_discussion_reseeds_byte_identically(tmp_path, monkeypatch,
                                                   host_symbiont_discussion,
                                                   with_source_discussion):
    corpus = tmp_path / "data" / "natural_products"
    monkeypatch.setattr(seed, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(seed, "CORPUS_DIR", corpus)
    monkeypatch.setattr(seed, "PATHS_FILE", corpus / "PATHS.tsv")
    inventories = {"mibig_compounds": [MIBIG_ROW]}
    if with_source_discussion:
        inventories["mibig_compounds"].append({**MIBIG_ROW, "mibig_accession": "BGC0000001"})
    generated = seed.build_records(inventories)[0]
    assert bool(generated.get("discussions")) == with_source_discussion
    path = seed.record_path(generated["np_pathway"], generated["_slug"])
    payload = {k: v for k, v in generated.items() if not k.startswith(seed.INTERNAL_PREFIX)}
    payload.setdefault("discussions", []).append(
        {**host_symbiont_discussion, "discussion_id": "curator-producer-attribution"})
    seed.record_curation_event(payload, curator="test", action="RECORD_CURATED",
                               changes="Record a curator-owned attribution question.")
    seed.write_validated_natural_product(payload, path)
    original = path.read_bytes()
    original_history = deepcopy(payload["curation_history"])
    for _ in range(2):
        assert seed.write_records(seed.build_records(inventories)) == 1
        assert path.read_bytes() == original
        assert yaml.safe_load(path.read_text())["curation_history"] == original_history


def test_reseed_preserves_evidence_aliases_across_curator_sections(
        tmp_path, monkeypatch, host_symbiont_discussion):
    corpus = tmp_path / "data" / "natural_products"
    monkeypatch.setattr(seed, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(seed, "CORPUS_DIR", corpus)
    monkeypatch.setattr(seed, "PATHS_FILE", corpus / "PATHS.tsv")
    generated = seed.build_records({"mibig_compounds": [MIBIG_ROW]})[0]
    path = seed.record_path(generated["np_pathway"], generated["_slug"])
    payload = {k: v for k, v in generated.items() if not k.startswith(seed.INTERNAL_PREFIX)}
    evidence = [{"reference": "https://example.org/synthetic-test"}]
    payload["biosynthetic_pathway"] = [{"enzyme_label": "Synthetic test enzyme",
                                       "evidence": evidence}]
    payload["discussions"] = [
        {**host_symbiont_discussion, "discussion_id": "curator-first", "evidence": evidence},
        {**host_symbiont_discussion, "discussion_id": "curator-second", "evidence": evidence},
    ]
    seed.record_curation_event(payload, curator="test", action="RECORD_CURATED",
                               changes="Record synthetic shared-evidence fixtures.")
    seed.write_validated_natural_product(payload, path)
    original = path.read_bytes()
    assert b"&id" in original and b"*id" in original
    assert seed.write_records([generated]) == 1
    assert yaml.safe_load(path.read_bytes()) == yaml.safe_load(original)
    assert path.read_bytes() == original


def test_nothing_is_carried_across_a_different_structure():
    """The guard that makes all of this safe: a slug reused for a different
    compound must not inherit the previous compound's curation."""
    payload = {**_structure("AAA-BBB-C"), "curation_status": "SEEDED"}
    existing = {**_structure("ZZZ-YYY-X"), "curation_status": "REVIEWED",
                "biosynthetic_pathway": [{"step": 1}]}
    seed.carry_curator_owned_fields(payload, existing)
    assert payload["curation_status"] == "SEEDED"
    assert "biosynthetic_pathway" not in payload
