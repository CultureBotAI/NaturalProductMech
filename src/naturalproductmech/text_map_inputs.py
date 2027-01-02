"""Build the exact record text used for both projection and freshness checks."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

import yaml

ROOT = Path(__file__).resolve().parents[2]
ADAPTER_VERSION = "naturalproductmech-existing-full-text-v1"


def pick_synonyms(entries: list[dict], limit: int = 6) -> list[str]:
    """The record's synonyms, shortest first."""
    values = [str(e["value"]) for e in entries if e.get("value")]
    return sorted(dict.fromkeys(values), key=lambda v: (len(v), v))[:limit]


def humanize(value: str) -> str:
    """AMINO_ACIDS_AND_PEPTIDES -> 'amino acids and peptides'."""
    return (value or "").replace("_", " ").lower()


def build_document(record: dict) -> str:
    """Put descriptive fields first in the 512-token window, identifiers last.

    An occurrence is distinct from evidence of production. Preserve that
    distinction and the original map's field order and truncation rules.
    """
    parts: list[str] = [str(record.get("label") or record.get("identifier"))]

    # Include the filing pathway in the molecule description.
    pathway = humanize(record.get("np_pathway", ""))
    if pathway and pathway != "unclassified":
        parts.append(f"{pathway} natural product")
    classes = [str(c) for c in (record.get("compound_classes") or []) if c]
    if classes:
        parts.append(", ".join(classes[:4]))
    bgc = [humanize(str(c)) for c in (record.get("bgc_class") or []) if c]
    if bgc:
        parts.append("gene cluster class: " + ", ".join(bgc[:4]))

    # Use the activity summary, omitting individual assay names.
    activity = [humanize(str(a)) for a in (record.get("bioactivity_summary") or []) if a]
    if activity:
        parts.append("activity: " + ", ".join(activity[:6]))

    # Keep producer taxa and the evidence for production together.
    producers = dict.fromkeys(
        str(p.get("taxon_label")) for p in (record.get("producer_organisms") or []) if p.get("taxon_label")
    )
    if producers:
        parts.append("produced by " + ", ".join(list(producers)[:4]))
    bases = dict.fromkeys(
        humanize(str(p.get("evidence_basis")))
        for p in (record.get("producer_organisms") or [])
        if p.get("evidence_basis")
    )
    if bases:
        parts.append("producer evidence: " + ", ".join(list(bases)[:3]))

    # Report other occurrences separately.
    found_in = dict.fromkeys(
        str(o.get("taxon_label")) for o in (record.get("occurrences") or []) if o.get("taxon_label")
    )
    occurrences = [name for name in found_in if name not in producers]
    if occurrences:
        parts.append("found in " + ", ".join(occurrences[:6]))

    targets = [
        str(t.get("target_label")) for t in (record.get("molecular_targets") or []) if t.get("target_label")
    ]
    if targets:
        parts.append("targets: " + ", ".join(dict.fromkeys(targets))[:200])

    if record.get("definition"):
        parts.append(str(record["definition"]))

    synonyms = pick_synonyms(record.get("synonyms") or [])
    if synonyms:
        parts.append("also known as " + ", ".join(synonyms[:6]))

    # Keep identifiers last so that truncation preserves the description.
    ground = [str(record.get("identifier"))]
    ground += [str(x) for x in (record.get("xrefs") or [])]
    ground += [
        str(c.get("accession"))
        for c in (record.get("biosynthetic_gene_clusters") or [])
        if c.get("accession")
    ]
    ground = list(dict.fromkeys(g for g in ground if g))[:12]
    parts.append("identifiers: " + ", ".join(ground))

    # Strip a trailing period before joining: ChEBI definitions end with one and
    # the join would otherwise produce ".." mid-document.
    return ". ".join(p.rstrip().rstrip(".") for p in parts if p and p.strip())


def iter_inputs(root: Path = ROOT) -> Iterator[dict]:
    """Yield the shared pipeline's input rows in stable source-path order."""
    seen = set()
    corpus = root / "data/natural_products"
    if corpus.is_symlink() or corpus.parent.is_symlink():
        raise ValueError(f"Expected a local corpus directory: {corpus}")
    for path in sorted(corpus.rglob("*.yaml")):
        if path.is_symlink():
            raise ValueError(f"Refusing a symlinked record: {path}")
        record = yaml.load(path.read_bytes(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        if not isinstance(record, dict):
            raise ValueError(f"{path}: expected a record mapping")
        for key in ("identifier", "label"):
            if not isinstance(record.get(key), str) or not record[key].strip():
                raise ValueError(f"{path}: missing {key}")
        identifier = record["identifier"]
        if identifier in seen:
            raise ValueError(f"{path}: duplicate identifier {identifier}")
        seen.add(identifier)
        text = build_document(record)
        category = record.get("np_pathway") or "UNCLASSIFIED"
        yield {
            "identifier": identifier,
            "label": " ".join(record["label"].split()),
            "category": category,
            "source_path": path.relative_to(root).as_posix(),
            "page": f"{category.lower()}/{quote(path.stem, safe='-')}.html",
            "text": text,
            "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "adapter_version": ADAPTER_VERSION,
        }
    if not seen:
        raise ValueError(f"No natural product records under {root}")
