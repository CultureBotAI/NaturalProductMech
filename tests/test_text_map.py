"""Map inputs, saved coordinates and site coverage must stay in step."""

import json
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


@pytest.fixture
def example(tmp_path):
    folder = tmp_path / "data/natural_products/alkaloids"
    folder.mkdir(parents=True)
    for n in range(3):
        (folder / f"{n}.yaml").write_text(
            f"identifier: test:{n}\nlabel: Sample {n}\nnp_pathway: ALKALOIDS\n"
        )
    rows = list(iter_inputs(tmp_path))
    points = [dict(row, x=10 * i, y=0) for i, row in enumerate(rows)]
    manifest = {
        "inputs": {"count": 3, "corpus_sha256": "example"},
        "encoder": {"model": pipeline.MODEL, "revision": pipeline.MODEL_REVISION},
        "generated_at_utc": "2026-11-23T04:15:00+00:00",
        "projection": {"method": "pacmap"},
        "source_vectors": {"sha256": "example"},
    }
    return folder, text_map.site_artifact(points, manifest)


def test_check_counts_text_edits_and_membership_separately(tmp_path, example):
    folder, artifact = example
    path = folder / "0.yaml"
    path.write_text(path.read_text() + "curation_status: REVIEWED\n")
    assert "0 changed, 0 added, 0 removed" in text_map.verify(artifact, iter_inputs(tmp_path))
    path.write_text(path.read_text() + "definition: Changed\n")
    other = folder / "1.yaml"
    other.write_text(other.read_text().replace("test:1", "test:3"))
    with pytest.raises(ValueError, match="1 changed, 1 added, 1 removed"):
        text_map.verify(artifact, iter_inputs(tmp_path))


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


def test_published_map_is_current():
    artifact = json.loads(Path("data/embeddings/corpus_map.json").read_bytes())
    assert "0 changed, 0 added, 0 removed" in text_map.verify(artifact, iter_inputs())
    page = Path("pages/map.html").read_text()
    assert artifact["generated_at_utc"][:10] in page
    assert "just text-map" in page and "just embed" not in page
    assert "text_sha256" not in page
