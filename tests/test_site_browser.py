"""Run the site's actual templates and scripts in a local headless browser."""

import json
import os
import re
import shutil
import subprocess
from html import escape, unescape

import pytest
import yaml

from tests.test_website_audit import REPO_ROOT, render, site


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
        # Phones overlay their scrollbars. Linux would take 15 px from the tested width.
        [chrome, *(["--no-sandbox"] if os.environ.get("CI") else []), "--headless",
         "--hide-scrollbars", "--disable-background-networking", "--no-first-run",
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


@pytest.mark.parametrize("success", [False, True])
def test_sequence_search_waits_for_data(tmp_path, success):
    page = render("sequence_map.html", seq_map={})
    result = probe(tmp_path, page, """
        const input = document.getElementById("seq-search");
        const status = document.getElementById("seq-status");
        const disabled = () => input.matches(":disabled");
        const waiting = disabled();
        resolveMap();
        await new Promise(resolve => setTimeout(resolve, 0));
        const loaded = status.textContent;
        input.value = "absent";
        input.dispatchEvent(new Event("input"));
        return {waiting, disabled: disabled(), loaded, searched: status.textContent};
    """, setup=f"""
        history.replaceState = () => {{}};
        let resolveMap;
        window.fetch = () => new Promise(resolve => {{
          resolveMap = () => resolve({{
            ok: {str(success).lower()}, status: 503,
            json: async () => ({{proteins: [{{id: "P1", records: [], x: 0, y: 0}}]}})
          }});
        }});
    """)
    if success:
        assert result["loaded"] == "Showing 1 of 1 proteins."
        assert result["searched"] == "Showing 0 of 1 proteins."
        assert not result["disabled"]
    else:
        assert "HTTP 503" in result["loaded"]
        assert result["searched"] == result["loaded"]
        assert result["disabled"]
    assert result["waiting"]


@pytest.mark.parametrize("width", [320, 390])
@pytest.mark.parametrize("slug", ["dehydrohistidyltryptophanyldiketopiperazine", "anisomycin"])
def test_linked_tags_fit_phone(tmp_path, slug, width):
    path = site.CORPUS_DIR / f"alkaloids/{slug}.yaml"
    doc = yaml.safe_load(path.read_text())
    record = render("record.html", r=site.build_record(path, doc), root="")
    frame = f'<iframe width="{width}" height="844" srcdoc="{escape(record)}"></iframe>'
    info = probe(tmp_path, f"<!doctype html><html><head></head><body>{frame}</body></html>", """
        const doc = document.querySelector("iframe").contentDocument;
        await doc.fonts.ready;
        const links = [...doc.querySelectorAll(".cross-mech-links a.tag")];
        const accessible = links.every(link => {
          link.focus();
          return link.tabIndex === 0 && doc.activeElement === link && link.href &&
                 link.scrollWidth <= link.clientWidth && link.innerText === link.textContent;
        });
        return {viewport: doc.documentElement.clientWidth, width: doc.documentElement.scrollWidth,
                accessible, labels: links.map(link => link.textContent)};
    """)
    assert info["viewport"] == width
    assert info["width"] <= width
    assert info["accessible"]
    assert f"Search AntibioticMech ({doc['label']}) ↗" in info["labels"]
