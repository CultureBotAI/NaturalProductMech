"""Allow the dated map to lag edits while guarding its integrity and coverage."""

import json
import sys
from pathlib import Path

import pytest

from naturalproductmech.text_map_inputs import build_document, iter_inputs
from scripts import embedding_pipeline as pipeline
from scripts import text_map


def test_document_keeps_claims_distinct_and_skips_structure_and_housekeeping():
    record = {
        "identifier": "test:1",
        "label": "Sample",
        "np_pathway": "POLYKETIDES",
        "producer_organisms": [{"taxon_label": "Producer", "evidence_basis": "A_B"}],
        "occurrences": [{"taxon_label": "Producer"}, {"taxon_label": "Occurrence"}],
        "definition": "Description.",
        "synonyms": [{"value": "Alias"}],
        "smiles": "CC",
        "curation_status": "REVIEWED",
    }
    assert build_document(record) == (
        "Sample. polyketides natural product. produced by Producer. producer evidence: a b. "
        "found in Occurrence. Description. also known as Alias. identifiers: test:1"
    )


def make_example(tmp_path, count):
    folder = tmp_path / "data/natural_products/alkaloids"
    folder.mkdir(parents=True)
    for n in range(count):
        (folder / f"{n}.yaml").write_text(f"identifier: test:{n}\nlabel: Sample {n}\nnp_pathway: ALKALOIDS\n")
    rows = list(iter_inputs(tmp_path))
    points = [dict(row, x=10 * i, y=0) for i, row in enumerate(rows)]
    manifest = {
        "inputs": {"count": count, "corpus_sha256": "a" * 64},
        "encoder": pipeline.encoder_profile(library_versions={"fixture": "1"}),
        "generated_at_utc": "2026-11-23T04:15:00+00:00",
        "projection": {"method": "pacmap"},
        "source_vectors": {"sha256": "b" * 64},
    }
    return folder, text_map.site_artifact(points, manifest)


@pytest.fixture
def example(tmp_path):
    return make_example(tmp_path, 3)


def run_check(tmp_path, artifact, monkeypatch):
    path = tmp_path / "corpus_map.json"
    path.write_text(json.dumps(artifact))
    monkeypatch.setattr(text_map, "ARTIFACT", path)
    monkeypatch.setattr(text_map, "iter_inputs", lambda: iter_inputs(tmp_path))
    monkeypatch.setattr(sys, "argv", ["text_map", "check"])
    return text_map.main()


@pytest.mark.parametrize(
    ("edit", "counts"),
    [
        ("description", "1 changed, 0 added, 0 removed"),
        ("label", "1 changed, 0 added, 0 removed"),
        ("pathway", "1 changed, 0 added, 0 removed"),
        ("addition", "0 changed, 1 added, 0 removed"),
        ("removal", "0 changed, 0 added, 1 removed"),
    ],
)
def test_gate_reports_ordinary_edits_but_refresh_rejects_them(tmp_path, monkeypatch, capsys, edit, counts):
    folder, artifact = make_example(tmp_path, 20)
    path = folder / "0.yaml"
    if edit == "description":
        path.write_text(path.read_text() + "definition: Changed\n")
    elif edit == "label":
        path.write_text(path.read_text().replace("Sample 0", "Renamed"))
    elif edit == "pathway":
        path.write_text(path.read_text().replace("ALKALOIDS", "POLYKETIDES"))
    elif edit == "addition":
        (folder / "new.yaml").write_text("identifier: test:new\nlabel: New\n")
    else:
        path.unlink()
    assert run_check(tmp_path, artifact, monkeypatch) == 0
    assert counts in capsys.readouterr().out
    with pytest.raises(ValueError, match=counts):
        text_map.verify(artifact, iter_inputs(tmp_path), strict=True)


@pytest.mark.parametrize(("replacements", "status"), [(1, 0), (2, 1)])
def test_gate_counts_only_current_owners_at_95_and_90_percent(
    tmp_path, monkeypatch, capsys, replacements, status
):
    folder, artifact = make_example(tmp_path, 20)
    for n in range(replacements):
        path = folder / f"{n}.yaml"
        path.write_text(path.read_text().replace("test:", "replacement:"))
    assert run_check(tmp_path, artifact, monkeypatch) == status
    out, err = capsys.readouterr()
    summary = err if status else out
    assert f"0 changed, {replacements} added, {replacements} removed" in summary
    assert f"{20 - replacements}/20" in summary
    if status:
        assert "95%" in err


@pytest.mark.parametrize("damage", ["checksum", "missing", "coordinate", "label", "index", "encoder", "hash"])
def test_gate_rejects_damaged_map_even_after_edits(tmp_path, example, monkeypatch, capsys, damage):
    folder, artifact = example
    (folder / "2.yaml").unlink()
    if damage == "checksum":
        artifact["map_sha256"] = "0" * 64
    else:
        if damage == "missing":
            artifact["points"].pop()
            artifact["n"] -= 1
        elif damage == "coordinate":
            artifact["points"][2][0] = None
        elif damage == "label":
            artifact["points"][2][4] = None
        elif damage == "index":
            artifact["points"][2][2] = -1
        elif damage == "encoder":
            artifact["receipt"]["encoder"]["revision"] = "0" * 40
        else:
            artifact["receipt"]["text_sha256"]["test:2"] = "invalid"
        del artifact["map_sha256"]
        artifact["map_sha256"] = text_map.checksum(artifact)
    assert run_check(tmp_path, artifact, monkeypatch) == 1
    assert "Stale map inputs" not in capsys.readouterr().err


def test_check_counts_text_edits_and_membership_separately(tmp_path, example):
    folder, artifact = example
    path = folder / "0.yaml"
    path.write_text(path.read_text() + "curation_status: REVIEWED\n")
    assert "0 changed, 0 added, 0 removed" in text_map.verify(artifact, iter_inputs(tmp_path))
    path.write_text(path.read_text() + "definition: Changed\n")
    other = folder / "1.yaml"
    other.write_text(other.read_text().replace("test:1", "test:3"))
    with pytest.raises(ValueError, match="1 changed, 1 added, 1 removed"):
        text_map.verify(artifact, iter_inputs(tmp_path), strict=True)


def test_cannot_reuse_a_point_or_change_coordinates(tmp_path, example):
    _, artifact = example
    assert [point[:2] for point in artifact["points"]] == [[0, 0], [0.5, 0], [1, 0]]
    artifact["points"][0][0] = 0.75
    with pytest.raises(ValueError, match="checksum"):
        text_map.verify(artifact, iter_inputs(tmp_path))
    artifact["points"][0] = artifact["points"][1]
    del artifact["map_sha256"]
    artifact["map_sha256"] = text_map.checksum(artifact)
    with pytest.raises(ValueError, match="exactly once"):
        text_map.verify(artifact, iter_inputs(tmp_path))


def test_duplicate_owner_rejected(tmp_path, example):
    folder, _ = example
    (folder / "duplicate.yaml").write_bytes((folder / "0.yaml").read_bytes())
    with pytest.raises(ValueError, match="duplicate identifier test:0"):
        list(iter_inputs(tmp_path))


def test_reject_partial_projection():
    with pytest.raises(ValueError, match="partial projection"):
        text_map.site_artifact([], {"inputs": {"count": 1}})


def test_input_must_be_a_local_record(tmp_path, example):
    folder, _ = example
    (folder / "link.yaml").symlink_to(folder / "0.yaml")
    with pytest.raises(ValueError, match="symlinked record"):
        list(iter_inputs(tmp_path))


def test_published_map_meets_gate_and_shows_its_generation_date():
    artifact = json.loads(Path("data/embeddings/corpus_map.json").read_bytes())
    text_map.verify(artifact, iter_inputs())
    page = Path("pages/map.html").read_text()
    assert artifact["generated_at_utc"][:10] in page
    assert "just text-map" in page and "just embed" not in page
    assert "text_sha256" not in page
