"""Full-key regression cases from the PubChem compound property responses."""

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
