"""Refresh the website's TaxonMech destination list from an immutable local Git blob.

Run with the repository's locked Python environment, passing a local TaxonMech checkout.
Only producer IDs offered by the record-page template need to be kept in this repository.
"""

from __future__ import annotations

import argparse
import gzip
import io
import subprocess
from collections.abc import Iterable
from pathlib import Path

import ijson
import yaml

ROOT = Path(__file__).resolve().parents[1]
REVISION = "92dfe9ce59df371f4a8025d0752f65c3038da5d6"
INDEX_BLOB = "a0bcb7177a020b6ef3e67cec9cb34eece11dafa9"
OUTPUT = ROOT / "conf/taxonmech_published_ids.txt"


def published_candidates(index: Iterable[dict], candidates: set[str]) -> set[str]:
    """Keep only candidates whose published page is the viewer route for that same ID."""
    return {
        row["identifier"] for row in index
        if row["identifier"] in candidates and row["page"] == f"taxon.html?id={row['identifier']}"
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("taxonmech", type=Path, help="local TaxonMech Git repository")
    args = parser.parse_args()
    compressed = subprocess.check_output(
        ["git", "-C", str(args.taxonmech), "cat-file", "blob", INDEX_BLOB]
    )

    candidates = set()
    for path in (ROOT / "data/natural_products").rglob("*.yaml"):
        record = yaml.load(path.read_bytes(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        for producer in (record.get("producer_organisms") or [])[:4]:
            if producer.get("taxon_id"):
                candidates.add(producer["taxon_id"])

    with gzip.open(io.BytesIO(compressed), "rb") as stream:
        published = published_candidates(ijson.items(stream, "item"), candidates)
    header = (
        "# Published TaxonMech destinations among this site's producer links.\n"
        f"# Source: CultureBotAI/TaxonMech {REVISION}, pages/index.json.gz\n"
        f"# Git blob: {INDEX_BLOB}\n"
        "# Refresh: uv run --locked python scripts/refresh_taxonmech_links.py path/to/TaxonMech\n"
    )
    OUTPUT.write_text(header + "".join(identifier + "\n" for identifier in sorted(published)),
                      encoding="utf-8")
    print(f"{len(published)} published IDs among {len(candidates)} producer-link candidates")


if __name__ == "__main__":
    main()
