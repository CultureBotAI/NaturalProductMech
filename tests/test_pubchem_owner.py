"""Full-key regression cases from the PubChem compound property responses."""

from collections import Counter

import pytest
import yaml

from scripts import extract_pubchem_bioassay as extract
from scripts import seed_from_sources as seed


@pytest.mark.parametrize(("cid", "wrong", "exact", "count", "has_owner"), [
    ("44259", "HKSZLNNOFSGOKW-UHFFFAOYSA-N", "HKSZLNNOFSGOKW-FYTWVXJKSA-N", 548, True),
    ("3035817", "KOZFSFOOLUUIGY-BLIZRMSTSA-N", "KOZFSFOOLUUIGY-SOLYNIJKSA-N", 115, True),
    ("5280980", "HZZVJAQRINQKSD-INJCQMSSSA-N", "HZZVJAQRINQKSD-PBFISZAISA-N", 6, True),
    ("9845622", "SLYDIPAXCVVRNY-BBJHAQHQSA-N", "SLYDIPAXCVVRNY-UOWMTANKSA-N", 3, False),
    ("5289019", "HXCSJGHKDZKLKV-KCTIBYJUSA-N", "KGTDRFCXGRULNK-JYOBTZKQSA-N", 2, False),
])
def test_only_exact_owner_can_use_cid(tmp_path, monkeypatch, cid, wrong, exact, count, has_owner):
    """The historical rows keep their original key even when an exact owner exists."""
    inventories = seed.read_inventories()
    xref = f"pubchem:{cid}"
    sources = [r for r in inventories["mibig_compounds"] if xref in r["database_ids"].split("|")]
    rows = [r for r in inventories["pubchem_bioassay"] if r["cid"] == cid and r["aid"]]
    assert len(rows) == count and {r["standard_inchi_key"] for r in rows} == {wrong}
    inputs = {"mibig_compounds": sources, "pubchem_bioassay": rows,
              "pubchem_compound_keys": inventories.get("pubchem_compound_keys", [])}
    records = {r["chemical_structure"]["standard_inchi_key"]: r for r in seed.build_records(inputs)}
    assert xref not in records[wrong].get("xrefs", [])
    assert not any(r.get("bioactivities") for r in records.values())
    assert not records[wrong].get("bioactivity_summary")
    assert (exact in records) == has_owner
    if has_owner:
        assert xref in records[exact]["xrefs"]
        inputs["pubchem_bioassay"] = [dict(rows[-1], standard_inchi_key=exact)]
        owner = next(r for r in seed.build_records(inputs)
                     if r["chemical_structure"]["standard_inchi_key"] == exact)
        assert len(owner["bioactivities"]) == 1

    monkeypatch.setattr(extract, "CORPUS_DIR", tmp_path)
    for order in [(wrong, exact), (exact, wrong), (wrong,)]:
        for path in tmp_path.glob("*.yaml"):
            path.unlink()
        for index, key in enumerate(order):
            (tmp_path / f"{index}.yaml").write_text(yaml.safe_dump({
                "chemical_structure": {"standard_inchi_key": key}, "xrefs": [xref],
            }))
        assert extract.cid_to_key() == ({cid: exact} if exact in order else {})


def test_dose_listing_is_not_an_experiment(monkeypatch):
    import gzip
    import json

    archive = seed.REPO_ROOT / "reviews/evidence/20261013-gentamicin/artifacts"
    protocol = json.loads(gzip.decompress((archive / "46f9fb85cc77d324-assay1195.json.gz").read_bytes()))
    desc = protocol["PC_AssayContainer"][0]["assay"]["descr"]
    assert desc["aid"] == {"id": 1195, "version": 1}
    assert 'Activity Outcome is "active" for all substances' in desc["protocol"][0]
    monkeypatch.setattr(extract, "fetch", lambda url: protocol)
    payload = {"Table": {
        "Columns": {"Column": ["AID", "Assay Name", "Assay Type", "Activity Outcome",
                               "Activity Name", "Activity Value [uM]"]},
        "Row": [{"Cell": ["1195", desc["name"], "Other", "Active", "", ""]},
                {"Cell": ["1234", "Measurement", "Other", "Active", "IC50", "2"]}],
    }}
    counts = Counter()
    rows = extract.rows_from_summary(payload, "5280980", "HZZVJAQRINQKSD-PBFISZAISA-N", counts)
    assert [r["aid"] for r in rows] == ["1195", "1234"]  # retain the raw listing
    assert counts["administrative_dose"] == counts["measurements"] == 1
    assert counts["calls"] == 0
    inputs = seed.read_inventories()
    sources = [r for r in inputs["mibig_compounds"] if r["mibig_accession"] == "BGC0000845"]
    doc, = seed.build_records({"mibig_compounds": sources, "pubchem_bioassay": rows,
                               "pubchem_compound_keys": inputs["pubchem_compound_keys"]})
    observation, = doc["bioactivities"]
    assert observation["assay"] == "Measurement" and observation["value"] == 2
    desc["aid"]["version"] += 1
    with pytest.raises(ValueError, match="1195"):
        extract.rows_from_summary(payload, "5280980", "HZZVJAQRINQKSD-PBFISZAISA-N", counts)


def test_all_dose_rows_stay_raw():
    inventories = seed.read_inventories()
    doses = [r for r in inventories["pubchem_bioassay"] if r["aid"] == "1195"]
    assert len(doses) == len({r["standard_inchi_key"] for r in doses}) == 24
    assert all(r["activity_outcome"] == "Active" for r in doses)
    records = seed.build_records(inventories)
    assert not any("FDAMDD" in ob["assay"] for doc in records for ob in doc.get("bioactivities", []))
    doses[0]["assay_name"] += " changed"
    with pytest.raises(ValueError, match="1195"):
        seed.build_records(inventories)


@pytest.mark.parametrize("key", ["", "HKSZLNNOFSGOKW-UHFFFAOYSA-N"])
def test_missing_or_wrong_key_cannot_supply_evidence(key):
    inputs = seed.read_inventories()
    source = next(r for r in inputs["mibig_compounds"] if r["mibig_accession"] == "BGC0000826")
    row = next(r for r in inputs["pubchem_bioassay"] if r["cid"] == "44259")
    owner = source["standard_inchi_key"]
    pins = [{"cid": "44259", "standard_inchi_key": key}] if key else []
    doc, = seed.build_records({"mibig_compounds": [source], "pubchem_compound_keys": pins,
                               "pubchem_bioassay": [dict(row, standard_inchi_key=owner)]})
    assert "pubchem:44259" not in doc.get("xrefs", [])
    assert not doc.get("bioactivities")


def test_identity_drift_refuses_refresh_and_preserves_raw(tmp_path, monkeypatch, capsys):
    import sys

    cid, key = "44259", "HKSZLNNOFSGOKW-FYTWVXJKSA-N"
    stale = "HKSZLNNOFSGOKW-UHFFFAOYSA-N"
    data = tmp_path / extract.INVENTORY_NAME
    extract.write_inventory(data, [{"cid": cid, "standard_inchi_key": stale, "aid": "1"}])
    before = data.read_bytes()
    monkeypatch.setattr(extract, "RAW_DIR", tmp_path)
    monkeypatch.setattr(extract, "MANIFEST_PATH", tmp_path / "MANIFEST.yaml")
    monkeypatch.setattr(extract, "cid_to_key", lambda: {cid: key})
    monkeypatch.setattr(sys, "argv", ["extract", "--canary"])

    def changed(url):
        assert "property/InChIKey" in url
        return {"PropertyTable": {"Properties": [{"CID": int(cid), "InChIKey": stale}]}}

    monkeypatch.setattr(extract, "fetch", changed)
    assert extract.main() != 0
    assert "44259" in capsys.readouterr().err
    assert data.read_bytes() == before and not extract.MANIFEST_PATH.exists()


def test_conflicting_snapshot_is_not_order_dependent():
    from naturalproductmech.pubchem import compound_keys

    clash = [{"cid": "44259", "standard_inchi_key": key} for key in (
        "HKSZLNNOFSGOKW-UHFFFAOYSA-N", "HKSZLNNOFSGOKW-FYTWVXJKSA-N",
    )]
    for rows in (clash, clash[::-1]):
        with pytest.raises(ValueError, match="44259"):
            compound_keys(rows)


def test_refresh_keeps_old_row_and_queries_the_exact_pair(tmp_path, monkeypatch):
    import sys

    cid, key = "3035817", "KOZFSFOOLUUIGY-SOLYNIJKSA-N"
    stale = "KOZFSFOOLUUIGY-BLIZRMSTSA-N"
    data = tmp_path / extract.INVENTORY_NAME
    extract.write_inventory(data, [{"cid": cid, "standard_inchi_key": stale, "aid": "10",
                                    "depositor": "Original"}])
    old, = extract.read_inventory(data)
    manifest = tmp_path / "MANIFEST.yaml"
    manifest.write_text("{}")
    monkeypatch.setattr(extract, "RAW_DIR", tmp_path)
    monkeypatch.setattr(extract, "MANIFEST_PATH", manifest)
    monkeypatch.setattr(extract, "cid_to_key", lambda: {cid: key})
    monkeypatch.setattr(extract, "POLITE_DELAY", 0)
    monkeypatch.setattr(sys, "argv", ["extract", "--canary"])
    urls = []

    def fetch(url):
        urls.append(url)
        if "property/InChIKey" in url:
            return {"PropertyTable": {"Properties": [{"CID": int(cid), "InChIKey": key}]}}
        if "assaysummary" in url:
            return {"Table": {
                "Columns": {"Column": ["CID", "AID", "Assay Name", "Activity Outcome"]},
                "Row": [{"Cell": [cid, "10", "Experiment", "Active"]}],
            }}
        assert "/aid/10/" in url
        return {"PC_AssayContainer": [{"assay": {"descr": {
            "aid": {"id": 10}, "aid_source": {"db": {"name": "New"}},
        }}}]}

    monkeypatch.setattr(extract, "fetch", fetch)
    assert extract.main() == 0
    historical, current = extract.read_inventory(data)
    assert historical == old
    assert current["standard_inchi_key"] == key and current["depositor"] == "New"
    assert len(urls) == 3
    before = data.read_bytes(), manifest.read_bytes()
    assert extract.main() == 0 and len(urls) == 3
    assert (data.read_bytes(), manifest.read_bytes()) == before
