"""Refresh the existing corpus map, or check its saved inputs without an encoder."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from scripts import embedding_pipeline as pipeline

# The isolated numerical runtime has PyYAML but does not install the site project.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from naturalproductmech.text_map_inputs import ROOT, iter_inputs  # noqa: E402

ARTIFACT = ROOT / "data/embeddings/corpus_map.json"


def checksum(artifact: dict) -> str:
    return hashlib.sha256(pipeline.canonical(artifact)).hexdigest()


def site_artifact(points: list[dict], manifest: dict) -> dict:
    """Keep the site's five-column point format, scaling each axis to [0, 1]."""
    if len(points) != manifest["inputs"]["count"]:
        raise ValueError("Refusing to install a partial projection")
    classes = sorted({row["category"] for row in points})

    def unit(axis):
        values = [row[axis] for row in points]
        lo = min(values)
        span = max(values) - lo or 1
        return [round((value - lo) / span, 8) for value in values]

    artifact = {
        "method": manifest["projection"]["method"],
        "model": manifest["encoder"]["model"],
        "generated_at_utc": manifest["generated_at_utc"],
        "generated_from": "scripts/text_map.py",
        "corpus_fingerprint": manifest["inputs"]["corpus_sha256"],
        "n": len(points),
        "classes": classes,
        "points": [
            [x, y, classes.index(row["category"]), row["identifier"], row["label"]]
            for x, y, row in zip(unit("x"), unit("y"), points, strict=True)
        ],
        "receipt": {
            "text_sha256": {row["identifier"]: row["text_sha256"] for row in points},
            "encoder": manifest["encoder"],
            "projection": manifest["projection"],
            "vectors_sha256": manifest["source_vectors"]["sha256"],
        },
    }
    return {**artifact, "map_sha256": checksum(artifact)}


def verify(artifact: dict, rows) -> str:
    """Count input changes by identity, independently of the order of points."""
    if not artifact.get("receipt"):
        raise ValueError("No saved input hashes. Run just text-map to refresh the map.")
    saved = artifact["receipt"]["text_sha256"]
    live = {row["identifier"]: row for row in rows}
    changed = sum(saved[key] != live[key]["text_sha256"] for key in saved.keys() & live.keys())
    added = len(live.keys() - saved.keys())
    removed = len(saved.keys() - live.keys())
    summary = f"{len(live)} records, {changed} changed, {added} added, {removed} removed"
    if changed or added or removed:
        raise ValueError(f"Stale map inputs: {summary}. Run just text-map.")
    payload = dict(artifact)
    if payload.pop("map_sha256") != checksum(payload):
        raise ValueError("Map checksum mismatch")
    encoder = artifact["receipt"]["encoder"]
    if (encoder["model"], encoder["revision"]) != (pipeline.MODEL, pipeline.MODEL_REVISION):
        raise ValueError("Map uses a different encoder")
    points = artifact["points"]
    if artifact["n"] != len(points) or len(points) != len(live) or {p[3] for p in points} != live.keys():
        raise ValueError("Map points do not cover each current record exactly once")
    for _, _, index, key, label in points:
        if (artifact["classes"][index], label) != (live[key]["category"], live[key]["label"]):
            raise ValueError(f"Stale map label or pathway for {key}")
    return summary


def build(work: Path, device: str | None) -> None:
    """Verify the complete projection and reread the corpus before replacing the map."""
    work.mkdir(parents=True, exist_ok=True)
    inputs = work / "inputs.jsonl"
    cache = work / "vectors.sqlite"
    output = work / "projection"
    with inputs.open("wb") as stream:
        for row in iter_inputs():
            stream.write(pipeline.canonical(row) + b"\n")
    identity = pipeline.inspect_inputs(inputs)
    print(f"Encoding {identity['count']} records", flush=True)
    profile, encode = pipeline.local_encoder(device)
    result = pipeline.populate_cache(inputs, cache, profile, encode, batch_size=16)
    del encode
    print(f"{result['encoded']} encoded, {result['reused']} reused. Projecting with PaCMAP.", flush=True)
    pipeline.build_map(inputs, cache, output, profile, maximum=identity["count"])
    bundle = pipeline.current_bundle(output)
    manifest = pipeline.validate_bundle(bundle, input_path=inputs, cache_path=cache)
    artifact = site_artifact(json.loads((bundle / "points.json").read_bytes()), manifest)
    print(verify(artifact, iter_inputs()))
    pipeline.atomic_json(ARTIFACT, artifact)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="compare current text to the committed map without inference")
    refresh = commands.add_parser("build", help="replace the map after a verified full projection")
    refresh.add_argument("--work-dir", type=Path, default=ROOT / ".temp/text-map")
    refresh.add_argument("--device", choices=["cpu", "mps", "cuda"])
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.work_dir, args.device)
        else:
            print(verify(json.loads(ARTIFACT.read_bytes()), iter_inputs()))
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        print(f"Text map: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
