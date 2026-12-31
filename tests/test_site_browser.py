"""Run the site's actual templates and scripts in a local headless browser."""

import json
import os
import re
import shutil
import subprocess
from html import unescape

import pytest

from tests.test_website_audit import REPO_ROOT, site


def probe(tmp_path, page, script, setup=""):
    chrome = os.environ.get("CHROME_BIN") or shutil.which("chromium") or shutil.which("google-chrome")
    if not chrome:
        pytest.skip("Install Chromium or set CHROME_BIN to exercise site interactions")
    for name in ("style.css", "theme-toggle.js"):
        shutil.copyfile(site.TEMPLATES_DIR / name, tmp_path / name)
    # Supply local data before the map initializes. No server or external requests.
    page = page.replace("<head>", f"<head><script>{setup}</script>", 1)
    path = tmp_path / "probe.html"
    path.write_text(page + f"""
    <script>
      window.addEventListener("load", async () => {{
        const result = await (async () => {{ {script} }})();
        const output = document.createElement("pre");
        output.id = "probe-output";
        output.textContent = JSON.stringify(result);
        document.body.append(output);
      }});
    </script>""", encoding="utf-8")
    run = subprocess.run(
        [chrome, "--headless", "--disable-background-networking", "--no-first-run",
         f"--user-data-dir={tmp_path / 'profile'}", "--dump-dom", "--virtual-time-budget=2000",
         path.as_uri()],
        capture_output=True, text=True, check=True, timeout=40,
    )
    match = re.search(r'<pre id="probe-output">(.*?)</pre>', run.stdout, re.S)
    assert match, run.stderr
    return json.loads(unescape(match[1]))


def test_structure_map_match_counts(tmp_path):
    page = (REPO_ROOT / "pages/chemical-map.html").read_text()
    shutil.copyfile(site.TEMPLATES_DIR / "chemical_map.js", tmp_path / "chemical-map.js")
    counts = probe(tmp_path, page, """
        const input = document.getElementById("map-search");
        const status = document.getElementById("map-status").textContent;
        if (status !== "Showing 2 of 2 compounds.") return status;
        return ["missing", "first", "both"].map(query => {
          input.value = query;
          input.dispatchEvent(new Event("input"));
          return document.getElementById("map-search-count").textContent;
        });
    """, setup="""
        history.replaceState = () => {};
        const records = ["first", "second"].map((identifier, x) => ({
          identifier, label: identifier, synonyms: ["both"], x, y: x, np_pathway: "ALKALOIDS"
        }));
        window.fetch = async path => ({
          ok: true,
          json: async () => path.endsWith("chemical-search.json") ? {first: [], second: []} : {records}
        });
    """)
    assert counts == ["0 matching compounds; 0 shown.", "1 matching compound; 1 shown.",
                      "2 matching compounds; 2 shown."]
