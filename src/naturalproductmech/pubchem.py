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
