"""Exact PubChem compound identities shared by extraction and offline seeding."""

import csv
import re
from pathlib import Path

COMPOUND_KEYS = Path(__file__).resolve().parents[2] / "data/raw/pubchem_compound_keys.tsv"


def compound_keys(rows: list[dict[str, str]] | None = None) -> dict[str, str]:
    """A blank property keeps the CID visible for audit but cannot match a structure."""
    if rows is None:
        with COMPOUND_KEYS.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
    keys = {}
    for row in rows:
        cid, key = row["cid"], row["standard_inchi_key"]
        if not re.fullmatch(r"[1-9][0-9]*", cid) or cid in keys:
            raise ValueError(f"Invalid or duplicate PubChem CID: {cid}")
        if key != "" and not re.fullmatch(r"[A-Z]{14}-[A-Z]{10}-[A-Z]", key):
            raise ValueError(f"Invalid InChIKey for PubChem CID {cid}")
        keys[cid] = key
    return keys


# Version 1 of AID 1195 assigns Active to every listed dose. Preserve the row in
# the source table without treating the administrative flag as an experiment.
DOSE_TITLE = "DSSTox (FDAMDD) FDA Maximum (Recommended) Daily Dose Database"
DOSE_SOURCE = "EPA DSSTox"


def dose_listing(row: dict[str, str]) -> bool:
    if row["aid"] != "1195":
        return False
    if (row["assay_name"] != DOSE_TITLE or row["assay_type"] != "Other"
            or row["depositor"] != DOSE_SOURCE or row["activity_outcome"] != "Active"
            or row["activity_name"] or row["activity_value_um"]):
        raise ValueError("PubChem AID 1195 row changed; review the protocol before importing")
    return True
