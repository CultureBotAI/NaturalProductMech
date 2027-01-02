"""The fleet spelling must retain the local restriction on seeding."""

import csv

from scripts import check_source_queue as queue


def test_noncommercial_spelling_and_seed_guard(tmp_path, monkeypatch, capsys):
    with queue.QUEUE_PATH.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    blocked = {r["source_id"] for r in rows if r["redistribution"] == "NONCOMMERCIAL"}
    assert {"npatlas", "cmnpd", "npbs", "np-mrd", "cas-common-chemistry"} <= blocked
    assert "NON_COMMERCIAL" not in queue.REDISTRIBUTION
    assert queue.main() == 0

    seed = next(r for r in rows if r["status"] == "ADOPTED" and r["use"] == "SEED")
    seed["redistribution"] = "NONCOMMERCIAL"
    path = tmp_path / "queue.tsv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=queue.COLUMNS, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    monkeypatch.setattr(queue, "QUEUE_PATH", path)
    assert queue.main() == 1
    assert f"{seed['source_id']}: adopted as a SEED source" in capsys.readouterr().err
