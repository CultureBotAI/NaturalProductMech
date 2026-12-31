"""Legacy entry points must stop before starting an encoder or projector."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def assert_retired(result):
    assert result.returncode != 0
    assert "retired" in result.stderr.lower()
    assert "locked" in result.stderr
    assert "scripts/embedding_pipeline.py" in result.stderr


@pytest.mark.parametrize("script", ["embed_records.py", "embed_map.py"])
def test_legacy_script_exits_before_generation(tmp_path, script):
    # An isolated copy has neither corpus nor vectors. No invocation can update the site.
    target = tmp_path / script
    shutil.copyfile(ROOT / "scripts" / script, target)
    result = subprocess.run([sys.executable, str(target)], cwd=tmp_path, text=True, capture_output=True)
    assert_retired(result)


@pytest.mark.skipif(not shutil.which("just"), reason="requires the just command runner")
@pytest.mark.parametrize("command", [
    ["embed"], ["embed", "--model", "custom model"], ["embed-map", "--method", "pca"],
    ["embed-dry"], ["embed-canary"],
])
def test_legacy_recipes_stop_without_invoking_a_runtime(tmp_path, command):
    shutil.copyfile(ROOT / "justfile", tmp_path / "justfile")
    for name in ("python3", "python", "uv"):
        stub = tmp_path / name
        stub.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > invoked\n')
        stub.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}
    result = subprocess.run(["just", *command], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert not (tmp_path / "invoked").exists()
    assert_retired(result)
