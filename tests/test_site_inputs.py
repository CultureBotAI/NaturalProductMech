"""The site must reject malformed inputs before touching the published tree."""

import json
import shutil
from pathlib import Path

import pytest

from scripts import render_pages as site


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    root = site.REPO_ROOT
    maps = tmp_path / "data/embeddings"
    maps.mkdir(parents=True)
    for name in ("corpus_map", "chemical-structure-map", "sequence_map"):
        file = name + ".json"
        data = json.loads((root / "data/embeddings" / file).read_text())
        key = next(k for k in ("points", "records", "proteins") if k in data)
        data[key] = data[key][:3]
        for count in ("n", "record_count", "n_proteins"):
            if count in data:
                data[count] = 3
        (maps / file).write_text(json.dumps(data))
    monkeypatch.setattr(site, "load_records", lambda: [])
    monkeypatch.setattr(site, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(site, "CHEMICAL_MAP_ARTIFACT", maps / "chemical-structure-map.json")
    monkeypatch.setattr(site, "PIN_ROOT", tmp_path, raising=False)
    (tmp_path / "conf").mkdir()
    shutil.copyfile(root / "conf/sibling_pins.yaml", tmp_path / "conf/sibling_pins.yaml")
    (tmp_path / "conf/taxonmech_published_ids.txt").write_text("NCBITaxon:123\n")
    raw = tmp_path / "data/raw"
    raw.mkdir()
    for file in ("antibioticmech_inchikeys.tsv", "pathwaymech_products.tsv"):
        with (root / "data/raw" / file).open() as source:
            (raw / file).write_text(source.readline() + source.readline())
    return maps


def refused(tmp_path, file, field):
    out = tmp_path / "pages"
    out.mkdir()
    marker = out / "previous.html"
    marker.write_text("unchanged")
    with pytest.raises(ValueError) as error:
        site.build(out)
    message = str(error.value)
    assert file in message and "row" in message and field in message, message
    assert list(out.iterdir()) == [marker] and marker.read_text() == "unchanged"


@pytest.mark.parametrize(
    "name,location,value",
    [
        ("sequence_map", ("proteins", 1, "records"), 1),
        ("sequence_map", ("proteins", 1, "groups"), "Other"),
        ("sequence_map", ("proteins", 1, "roles"), {"one": "Other"}),
        ("sequence_map", ("proteins", 1, "records", 0, "id"), []),
        ("sequence_map", ("proteins", 1, "x"), True),
        ("sequence_map", ("proteins", 1, "y"), float("inf")),
        ("sequence_map", ("proteins", 1, "length"), "123"),
        ("sequence_map", ("groups", 0), None),
        ("sequence_map", ("proteins", 1), None),
        ("sequence_map", ("proteins", 1, "records", 0, "page"), 12),
        ("sequence_map", ("proteins", 1, "label"), []),
        ("sequence_map", ("roles", 0), None),
        ("sequence_map", ("method",), "  "),
        ("corpus_map", ("points", 1, 3), ["abc"]),
        ("corpus_map", ("points", 1, 2), 700),
        ("corpus_map", ("classes", 0), None),
        ("chemical-structure-map", ("records", 1, "neighbors", 0, "distance"), ""),
        ("chemical-structure-map", ("records", 1, "synonyms"), "Other"),
        ("chemical-structure-map", ("configuration", "radii"), [True]),
    ],
)
def test_bad_map_or_pin_leaves_previous_site_intact(inputs, tmp_path, name, location, value):
    path = (tmp_path if name == "references" else inputs) / (name + ".json")
    data = json.loads(path.read_text())
    row = data
    for key in location[:-1]:
        row = row[key]
    row[location[-1]] = value
    path.write_text(json.dumps(data))
    refused(tmp_path, path.name, next(k for k in reversed(location) if isinstance(k, str)))


@pytest.mark.parametrize(
    "change,field",
    [
        ({"producer_organisms": [{"evidence": [{"reference": ["bad"]}]}]}, "reference"),
        ({"producer_organisms": [{"taxon_id": []}]}, "taxon_id"),
        ({"related_records": [{"basis": 12}]}, "basis"),
        ({"producer_organisms": [{"evidence": [], "evidence_basis": "  "}]}, "evidence_basis"),
        ({"source_concepts": [{"source_id": {}}]}, "source_id"),
    ],
)
def test_bad_reference_identifies_source(inputs, tmp_path, monkeypatch, change, field):
    doc = {"identifier": "test:1", "label": "Example", **change}
    monkeypatch.setattr(site, "load_records", lambda: [(Path("fixture.yaml"), doc)])
    refused(tmp_path, "fixture.yaml", field)


def test_one_read_and_only_documented_gaps(inputs, monkeypatch):
    path = inputs / "sequence_map.json"
    data = json.loads(path.read_text())
    first, second, third = data["proteins"]
    del first["x"]
    second.update(y="  ", label=" ", records=[])
    third.update(id=None, label="Named protein")
    third["records"][0].update(id=" ", label="Named owner")
    path.write_text(json.dumps(data))
    seen = []
    original = Path.open

    def watch(p, *args, **kwargs):
        if p.parent == inputs or p.name in {
            "antibioticmech_inchikeys.tsv",
            "pathwaymech_products.tsv",
            "taxonmech_published_ids.txt",
            "sibling_pins.yaml",
        }:
            seen.append(p.name)
        return original(p, *args, **kwargs)

    monkeypatch.setattr(Path, "open", watch)
    loaded = site.load_site_inputs()
    assert len(seen) == len(set(seen)) == 7
    a, b, c = loaded.sequence["proteins"]
    assert a["x"] is None and b["y"] is None
    assert loaded.sequence["n_proteins"] == 1
    assert loaded.sequence["n_records"] == len({r["id"] for r in c["records"] if r["id"]})
    assert b["label"] == b["id"] and not c["id"]
    assert not c["records"][0]["id"] and c["records"][0]["label"] == "Named owner"


def test_encoded_domain_is_checked_on_every_link_route():
    bad = "https://xn--a.example/path"
    assert site.curie_url(bad) is None
    assert site.curie_url("url:" + bad) is None
    assert "<a " not in str(site.autolink(bad))
    assert site.curie_url("https://example.org../") is None
    good = "https://xn--bcher-kva.example/path"
    assert site.curie_url(good) == good
    assert "<a " not in str(site.reference_link(bad))


@pytest.mark.parametrize(
    "name,field",
    [
        ("data/raw/antibioticmech_inchikeys.tsv", "corpus_commit"),
        ("data/raw/pathwaymech_products.tsv", "corpus_commit"),
        ("conf/taxonmech_published_ids.txt", "taxon"),
    ],
)
def test_bad_pin_is_rejected_even_when_unused(inputs, tmp_path, name, field):
    path = tmp_path / name
    path.write_text(path.read_text().rsplit("\t", 1)[0] + "\tbad\n")
    refused(tmp_path, path.name, field)


def test_bad_search_identifier_is_rejected_before_rendering(inputs, tmp_path):
    path = tmp_path / "conf/sibling_pins.yaml"
    path.write_text(path.read_text().replace("CHEBI:17076", "CHEBI:invalid"))
    refused(tmp_path, path.name, "chebi_ids")


def test_blank_owner_preserves_text_and_evidence(inputs, monkeypatch):
    path = inputs / "corpus_map.json"
    data = json.loads(path.read_text())
    data["points"][0] = [None, 2, 0, " ", "Named compound"]
    path.write_text(json.dumps(data))
    evidence = {"reference": " ", "label": "Named source"}
    doc = {
        "identifier": "test:1",
        "label": "Test",
        "producer_organisms": [{"evidence_basis": "TEST", "evidence": [evidence]}],
    }
    monkeypatch.setattr(site, "load_records", lambda: [(Path("example.yaml"), doc)])
    loaded = site.load_site_inputs()
    joined = site.join_text_map(loaded.text, {})
    assert joined["n"] == 0 and joined["points"][0][4] == "Named compound"
    assert site.references(loaded.records[0][1]["producer_organisms"][0]) == ["Named source"]


def test_missing_required_field_reports_its_row_before_render(inputs, tmp_path):
    path = inputs / "sequence_map.json"
    data = json.loads(path.read_text())
    del data["proteins"][2]["groups"]
    path.write_text(json.dumps(data))
    refused(tmp_path, path.name, "row 3, field proteins[3].groups")
