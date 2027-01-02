"""Strict website input contract. Validate before touching the output tree.

Maps may be unavailable as a whole. Within an artifact only display labels,
owner identities/paths and coordinates can be missing, null or blank. An
absent owner list means no owners. Never coerce a number, boolean or array
into text. Unplaced rows belong to the searchable table, never the plot.
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, ValidationError


def blank(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


def display(value: object) -> object:
    if value is None:
        return ""
    return value.strip() if isinstance(value, str) else value


Text = Annotated[str, StringConstraints(pattern=r"\S")]
Display = Annotated[str, BeforeValidator(display)]
Coordinate = Annotated[float | None, BeforeValidator(blank)]


class Shape(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class Role(Shape):
    id: Text
    label: Display = ""


class Owner(Shape):
    id: Display = ""
    label: Display = ""
    page: Display = ""
    group: Text
    role: Text
    role_label: Display = ""
    channel: Text


class Protein(Shape):
    id: Display = ""
    label: Display = ""
    organism: Display = ""
    taxon_id: Display = ""
    length: int
    length_bin: Text
    x: Coordinate = None
    y: Coordinate = None
    primary_group: Text
    groups: list[Text]
    primary_role: Text
    primary_role_label: Display = ""
    roles: list[Text]
    channels: list[Text]
    records: list[Owner] = Field(default_factory=list)


class SequenceMap(Shape):
    mech: Text
    model: Text
    revision: Text
    dim: int
    pooling: Text
    window: int
    overlap: int
    method: Text
    prep: Text
    neighbors: int
    seed: int
    n_proteins: int
    n_records: int
    n_mentions: int
    group_label: Display = ""
    groups: list[Text]
    roles: list[Role]
    channels: list[Text]
    length_bins: list[Text]
    proteins: list[Protein]


# Projections cover only the website's reference fields in the larger YAML
# schema. Omitted optional sections stay absent. Do not rewrite scientific data.
class Projection(Shape):
    model_config = ConfigDict(extra="allow")


class Evidence(Shape):
    reference: Display = ""
    label: Display = ""
    evidence_type: Text = ""
    evidence_source: Text = ""
    supports: Text = ""
    explanation: Text = ""
    snippet: Text = ""
    notes: str = ""
    retrieved_on: Text = ""


class Cited(Projection):
    evidence: list[Evidence] = Field(default_factory=list)
    reference: Display = ""


class Graph(Projection):
    edges: list[Cited] = Field(default_factory=list)


def check(path: Path, model: type[Shape], data: object, row: int = 1) -> Shape:
    """Report one-based row numbers, including nested list positions."""
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        error = exc.errors(include_input=False)[0]
        fields = []
        location = error["loc"]
        for part in location:
            if isinstance(part, int):
                if len(fields) == 1 and "[" not in fields[0]:
                    row = part + 1
                fields[-1] += f"[{part + 1}]"
            else:
                fields.append(part)
        field = ".".join(fields) or "$"
        if model is TextMap and len(location) == 3 and location[0] == "points":
            column = ("x", "y", "class", "identifier", "label")[location[2]]
            field = f"points[{row}].{column}"
        raise ValueError(f"{path}: row {row}, field {field}: {error['msg']}") from None


def read(path: Path, model: type[Shape]) -> tuple[dict, dict, str]:
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: row {getattr(exc, 'lineno', 1)}, field $: {exc}") from None
    return check(path, model, data).model_dump(), data, raw


def placed(row: dict) -> bool:
    return row["x"] is not None and row["y"] is not None


def sequence_map(path: Path) -> tuple[dict | None, str]:
    if not path.exists():
        return None, ""
    seq, original, raw = read(path, SequenceMap)
    for role in seq["roles"]:
        role["label"] = role["label"] or role["id"]
    for protein in seq["proteins"]:
        protein["label"] = protein["label"] or protein["id"] or "Unidentified protein"
        protein["primary_role_label"] = protein["primary_role_label"] or protein["primary_role"]
        for owner in protein["records"]:
            owner["label"] = owner["label"] or owner["id"] or "Unnamed compound"
            owner["role_label"] = owner["role_label"] or owner["role"]
    plotted = [protein for protein in seq["proteins"] if placed(protein)]
    seq["n_proteins"] = len(plotted)
    seq["n_records"] = len({owner["id"] for p in plotted for owner in p["records"] if owner["id"]})
    return seq, download(seq, original, raw)


def checked_records(records):
    for path, doc in records:
        view = check(path, Record, doc).model_dump(exclude_unset=True)
        view["label"] = view.get("label") or view["identifier"]
        if view != doc:
            doc.update(view)
    return records


class Producer(Shape):
    taxon_id: Display = ""
    taxon_label: Display = ""
    evidence: list[Evidence]
    evidence_basis: Text
    biosynthetic_gene_cluster: Text = ""
    strain: Text = ""
    source: Text = ""
    source_version: Text = ""
    notes: Text = ""


class Sibling(Shape):
    basis: Text
    identifier: Display = ""
    label: Display = ""
    corpus: Text
    relation: Text
    source_version: Text


class Concept(Shape):
    source_id: Display = ""
    source_label: Display = ""
    source: Text
    source_version: Text = ""
    minted_identifier: Display = ""


class Record(Cited):
    identifier: Text
    label: Display = ""
    producer_organisms: list[Producer] = []
    related_records: list[Sibling] = []
    source_concepts: list[Concept] = []
    xrefs: list[Text] = []
    bioactivities: list[Cited] = []
    molecular_targets: list[Cited] = []
    occurrences: list[Cited] = []
    biosynthetic_gene_clusters: list[Cited] = []
    biosynthetic_pathway: list[Cited] = []
    discussions: list[Cited] = []
    causal_graphs: list[Graph] = []


def point(value):
    if not isinstance(value, list) or not 3 <= len(value) <= 5:
        raise ValueError("expected [x, y, class index, optional owner, optional label]")
    return tuple(value + [""] * (5 - len(value)))


class MapReceipt(Shape):
    text_sha256: dict[Text, Text]
    encoder: dict
    projection: dict
    vectors_sha256: Text


class TextMap(Shape):
    generated_at_utc: Text | None = None
    receipt: MapReceipt | None = Field(default=None, exclude=True)
    map_sha256: Text | None = Field(default=None, exclude=True)
    method: Text
    model: Text
    n: int
    corpus_fingerprint: Text
    classes: list[Text]
    generated_from: Text
    points: list[Annotated[tuple[Coordinate, Coordinate, int, Display, Display], BeforeValidator(point)]]


class Configuration(Shape):
    include_chirality: bool
    min_dist: float
    n_components: int
    n_neighbors: int
    quality_neighbors: int
    radii: list[int]
    random_state: int
    weights: list[float]


class Quality(Shape):
    duplicate_inchi_key_groups: list[list[Text]]
    inchi_fallback_count: int
    multifragment_count: int
    neighbor_overlap_at_10: float
    stereoisomer_pair_count: int
    trustworthiness_at_10: float
    zero_distance_stereoisomer_pairs: list[list[Text]]


class Neighbor(Shape):
    distance: float
    identifier: Display = ""
    label: Display = ""


class Compound(Shape):
    canonical_isomeric_smiles: Text
    compound_classes: Display = ""
    curation_status: Text
    fragment_count: int
    grounding_status: Text
    identifier: Display = ""
    label: Display = ""
    neighbors: list[Neighbor]
    np_pathway: Text
    path: Display = ""
    structure_input: Text
    synonyms: list[Text]
    x: Coordinate = None
    y: Coordinate = None


class Versions(Shape):
    numpy: Text
    python: Text
    rdkit: Text
    scikit_learn: Text
    umap: Text


class ChemicalMap(Shape):
    configuration: Configuration
    corpus_fingerprint: Text
    display_hash: Text
    input_hash: Text
    model_version: Text
    quality: Quality
    record_count: int
    records: list[Compound]
    schema_version: int
    structure_hash: Text
    versions: Versions


Commit = Annotated[str, StringConstraints(pattern=r"^[a-fA-F0-9]{40}$")]


class BrowserSearches(Shape):
    antibioticmech_commit: Commit
    inchikeys: list[Annotated[str, StringConstraints(pattern=r"^[A-Z]{14}-[A-Z]{10}-[A-Z]$")]]
    mediaingredientmech_commit: Commit
    chebi_ids: list[Annotated[str, StringConstraints(pattern=r"^CHEBI:[0-9]+$")]]


class SiblingPins(Projection):
    browser_searches: BrowserSearches


class Pin(Shape):
    standard_inchi_key: Text
    identifier: Display
    label: Display
    corpus_commit: Commit


class Antibiotic(Pin):
    antimicrobial_class: Text
    slug: Text


class Pathway(Pin):
    basis: Text


def routes(path, model):
    result = {}
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if sorted(reader.fieldnames or []) != sorted(model.model_fields):
            raise ValueError(f"{path}: row 1, field header: expected {', '.join(model.model_fields)}")
        for row in reader:
            if None in row or None in row.values():
                field = next((k for k, v in row.items() if v is None), "columns")
                raise ValueError(f"{path}: row {reader.line_num}, field {field}: incorrect column count")
            pin = check(path, model, row, reader.line_num).model_dump()
            if pin["identifier"]:
                result.setdefault(pin["identifier"], []).append(pin)
    return result


@dataclass
class Pins:
    antibiotics: dict
    pathways: dict
    taxa: set[str]
    searches: BrowserSearches


def load_pins(root):
    path = root / "conf/taxonmech_published_ids.txt"
    taxa = set()
    for line, taxon in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if taxon.startswith("#"):
            continue
        if not re.fullmatch(r"NCBITaxon:[0-9]+", taxon):
            raise ValueError(f"{path}: row {line}, field taxon: expected NCBITaxon ID")
        taxa.add(taxon)
    path = root / "conf/sibling_pins.yaml"
    with path.open(encoding="utf-8") as stream:
        config = check(path, SiblingPins, yaml.safe_load(stream))
    raw = root / "data/raw"
    return Pins(
        routes(raw / "antibioticmech_inchikeys.tsv", Antibiotic),
        routes(raw / "pathwaymech_products.tsv", Pathway),
        taxa,
        config.browser_searches,
    )


def download(artifact, original, raw):
    """Keep the original bytes unless gap normalization changed the data."""
    return raw if artifact == original else json.dumps(artifact, ensure_ascii=False) + "\n"


@dataclass
class SiteInputs:
    records: list
    pins: Pins
    text: dict | None
    chemical: dict | None
    chemical_download: str
    sequence: dict | None
    sequence_download: str


def load(maps, chemical_path, pin_root, load_records):
    pins = load_pins(pin_root)
    sequence, seq_download = sequence_map(maps / "sequence_map.json")
    text = chemical = None
    chemical_download = ""
    path = maps / "corpus_map.json"
    if path.exists():
        text, _, _ = read(path, TextMap)
        for index, row in enumerate(text["points"], 1):
            if not 0 <= row[2] < len(text["classes"]):
                raise ValueError(f"{path}: row {index}, field points.class: index out of range")
    if chemical_path.exists():
        chemical, original, raw = read(chemical_path, ChemicalMap)
        for row in chemical["records"]:
            row["label"] = row["label"] or row["identifier"] or "Unnamed compound"
            for neighbor in row["neighbors"]:
                if not neighbor["label"]:
                    # A neighbor normally carries only the identifier and distance.
                    del neighbor["label"]
        chemical_download = download(chemical, original, raw)
    return SiteInputs(
        checked_records(load_records()), pins, text, chemical, chemical_download, sequence, seq_download
    )
