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
        if (status !== "Showing 2 of 2 plotted compounds.") return status;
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
    assert counts == ["0 matching compounds in the table. 0 plotted (0 listed).",
                      "1 matching compound in the table. 1 plotted (1 listed).",
                      "2 matching compounds in the table. 2 plotted (2 listed)."]


def test_structure_search_filters_open_table_including_unplaced_rows(tmp_path):
    artifact = json.loads(site.CHEMICAL_MAP_ARTIFACT.read_text())
    page = render("chemical_map.html", quality=artifact["quality"])
    shutil.copyfile(site.TEMPLATES_DIR / "chemical_map.js", tmp_path / "chemical-map.js")
    result = probe(tmp_path, page, """
        const table = document.getElementById("map-table");
        const search = document.getElementById("map-search");
        const pathway = document.getElementById("map-class");
        function snapshot() {
          return [[...table.querySelectorAll("tbody th")].map(th => th.textContent),
                  document.getElementById("map-table-count").textContent,
                  document.getElementById("map-search-count").textContent,
                  document.querySelectorAll("#map-results button").length];
        }
        function type(value) {
          search.value = value;
          search.dispatchEvent(new Event("input"));
          return snapshot();
        }
        table.open = true;
        table.dispatchEvent(new Event("toggle"));
        const initial = snapshot();
        const partial = type("Tab");
        const only = type("  TABLEONLY  ");
        pathway.value = "TERPENOIDS";
        pathway.dispatchEvent(new Event("change"));
        const excluded = snapshot();
        document.getElementById("map-reset").click();
        const alias = type("shared");
        const cleared = type("");
        table.open = false;
        type("alias-id");
        table.open = true;
        table.dispatchEvent(new Event("toggle"));
        return {initial, partial, only, excluded, alias, cleared, reopened: snapshot()};
    """, setup="""
        history.replaceState = () => {};
        const base = {np_pathway: "ALKALOIDS", synonyms: ["shared"], fragment_count: 1,
                      structure_input: "SMILES"};
        const records = [
          {...base, identifier: "a", label: "Tablet", x: 0, y: 1},
          {...base, identifier: "b", label: "Other", x: 1, y: 0, np_pathway: "TERPENOIDS", synonyms: []},
          {...base, identifier: "c", label: "Tableonly", x: null, y: 1000}
        ];
        window.fetch = async path => ({ok: true, json: async () =>
          path.endsWith("chemical-search.json") ? {c: ["alias-id"]} : {records}});
    """)
    unplaced = "Tableonly (no coordinates)"
    assert result["only"] == [[unplaced], "1 of 3 table rows · 0 of 2 plotted compounds",
                              "1 matching compound in the table. 0 plotted (0 listed).", 0]
    assert result["initial"] == [["Tablet", "Other", unplaced],
                                 "3 of 3 table rows · 2 of 2 plotted compounds", "", 0]
    assert result["partial"] == [["Tablet", unplaced], "2 of 3 table rows · 1 of 2 plotted compounds",
                                 "2 matching compounds in the table. 1 plotted (1 listed).", 1]
    assert result["excluded"] == [[], "0 of 3 table rows · 0 of 2 plotted compounds",
                                  "0 matching compounds in the table. 0 plotted (0 listed).", 0]
    assert result["alias"] == result["partial"]
    assert result["cleared"] == result["initial"]
    assert result["reopened"] == result["only"]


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
            json: async () => ({{groups: [], roles: [], channels: [], length_bins: [],
                proteins: [{{id: "P1", label: "P1", primary_group: "Test", groups: [], roles: [],
                    channels: [], records: [], x: 0, y: 0}}]}})
          }});
        }});
    """)
    if success:
        assert result["loaded"] == "Showing 1 of 1 plotted proteins."
        assert result["searched"] == "Showing 0 of 1 plotted proteins."
        assert not result["disabled"]
    else:
        assert "HTTP 503" in result["loaded"]
        assert result["searched"] == result["loaded"]
        assert result["disabled"]
    assert result["waiting"]


@pytest.mark.parametrize("width", [390, 1280])
def test_overview_product_name_and_identifier_fit_the_box(tmp_path, width):
    path = site.CORPUS_DIR / "terpenoids/10-oxodehydrodihydrobotrydial.yaml"
    doc = yaml.safe_load(path.read_text())
    record = render("record.html", r=site.build_record(path, doc), root="")
    frame = f'<iframe width="{width}" height="844" srcdoc="{escape(record)}"></iframe>'
    info = probe(tmp_path, f"<!doctype html><html><head></head><body>{frame}</body></html>", """
        const doc = document.querySelector("iframe").contentDocument;
        await doc.fonts.ready;
        const svg = doc.querySelector(".mechanism-graph-wrap svg");
        const box = svg.querySelectorAll("rect")[2].getBoundingClientRect();
        const labels = [...svg.querySelectorAll("text")].slice(7, 9);
        return labels.map(label => {
          const bounds = label.getBoundingClientRect();
          return [label.textContent, bounds.left >= box.left && bounds.right <= box.right];
        });
    """)
    assert info == [[doc["label"], True], [doc["identifier"], True]]


@pytest.mark.parametrize("width", [320, 390])
@pytest.mark.parametrize("slug", ["dehydrohistidyltryptophanyldiketopiperazine", "anisomycin"])
def test_linked_tags_fit_phone(tmp_path, slug, width, monkeypatch):
    path = site.CORPUS_DIR / f"alkaloids/{slug}.yaml"
    doc = yaml.safe_load(path.read_text())
    # Keep the long unbroken label as a layout fixture even though its key is unlisted.
    if slug != "anisomycin":
        monkeypatch.setattr(site.standalone_pins().searches, "inchikeys",
                            [doc["chemical_structure"]["standard_inchi_key"]])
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
    if slug == "anisomycin":
        assert "Search MediaIngredientMech (CHEBI:338412) ↗" in info["labels"]
        assert not any("AntibioticMech" in label for label in info["labels"])
    else:
        assert f"Search AntibioticMech ({doc['label']}) ↗" in info["labels"]


@pytest.mark.parametrize("kind,prefix", [("chemical", "map"), ("sequence", "seq")])
def test_map_table_uses_current_record_route(tmp_path, kind, prefix):
    routes = {"known": "alkaloids/current.html"}
    if kind == "chemical":
        artifact = json.loads(site.CHEMICAL_MAP_ARTIFACT.read_text())
        point = artifact["records"][0]
        payload = {**artifact, "records": [{**point, "identifier": key, "label": key, "path": "wrong.html"}
                               for key in ("known", "retired")]}
        shutil.copyfile(site.TEMPLATES_DIR / "chemical_map.js", tmp_path / "chemical-map.js")
        payload["records"].append({**point, "identifier": None, "label": "Owner without ID"})
        del payload["records"][0]["label"]
        page = render("chemical_map.html", quality=artifact["quality"], map_routes=routes)
    else:
        artifact = json.loads((REPO_ROOT / "data/embeddings/sequence_map.json").read_text())
        protein = artifact["proteins"][0]
        payload = {**artifact, "proteins": [{**protein, "records": [
            {**protein["records"][0], "id": key, "label": key, "page": "wrong.html"}
            for key in ("known", "retired")]}]}
        payload["roles"] = [{"id": "role-only"}]
        del payload["proteins"][0]["id"]
        anonymous = {**protein["records"][0], "id": "", "label": "Owner without ID"}
        payload["proteins"][0]["records"].append(anonymous)
        del payload["proteins"][0]["records"][0]["label"]
        page = render("sequence_map.html", seq_map=artifact, map_routes=routes)
    # Feed the client the same validated data as the renderer, including a
    # table-only row whose other coordinate would distort the plot bounds.
    maps = tmp_path / "data/embeddings"
    maps.mkdir(parents=True)
    key = "proteins" if kind == "sequence" else "records"
    if kind == "sequence":
        payload[key].append({**protein, "records": []})
    payload[key][-1].update(x=None, y=1e6)
    file = maps / ("sequence_map.json" if kind == "sequence" else "chemical-structure-map.json")
    file.write_text(json.dumps(payload))
    inputs = site.site_inputs.load(maps, maps / "chemical-structure-map.json", site.PIN_ROOT, lambda: [])
    payload = inputs.sequence if kind == "sequence" else inputs.chemical
    setup = ("history.replaceState = () => {}; window.fetch = async path => ({ok:true, "
             "json:async () => path.endsWith('chemical-search.json') ? {known:[]} : "
             + json.dumps(payload, ensure_ascii=True).replace("<", "\\u003c") + "});")
    result = probe(tmp_path, page, f"""
        const table = document.getElementById('{prefix}-table');
        table.open = true;
        table.dispatchEvent(new Event('toggle'));
        const body = table.querySelector('tbody');
        return [document.getElementById('{prefix}-status').textContent, body.rows.length,
            body.textContent.includes('retired') && body.textContent.includes('Owner without ID'),
            [...body.querySelectorAll('a')]
            .filter(a => ['known', 'retired'].includes(a.textContent))
            .map(a => [a.textContent, a.getAttribute('href')]),
            document.getElementById('{prefix}-table-count').textContent,
            document.getElementById('{prefix}-search-count').textContent];
    """, setup=setup)
    count = len(payload[key]) - 1
    assert result[0].startswith(f"Showing {count} of {count} ")
    assert result[1:4] == [len(payload[key]), True, [["known", routes["known"]]]]
    if kind == "sequence":
        assert result[4].startswith("1 of 1 plotted proteins")
        assert result[5] == "1 matching plotted protein (1 listed)."


def test_text_map_does_not_plot_partial_rows(tmp_path):
    data = {"points": [[0, 0, 0, "one", "First"], [1, 1, 0, "two", "Second"],
                       [None, 1, 0, "", "Unplaced"]], "classes": ["OTHER"], "hrefs": {}, "n": 2}
    page = render("map.html", map=data, map_json=json.dumps(data), root="")
    result = probe(tmp_path, page, """
        const table = document.getElementById("corpus-map-table");
        table.open = true;
        table.dispatchEvent(new Event("toggle"));
        return [arcs, table.querySelectorAll("tbody tr").length, table.textContent.includes("Unplaced"),
                document.getElementById("corpus-map-table-count").textContent];
    """, setup="""
        history.replaceState = () => {};
        let arcs = 0;
        CanvasRenderingContext2D.prototype.arc = () => { arcs++; };
    """)
    assert result[:3] == [2, 3, True]
    assert result[3].startswith("2 of 2 plotted compounds")


def test_text_map_searches_both_spellings_of_the_displayed_pathway(tmp_path):
    data = {"points": [[0, 1, 0, "a", "First"], [1, 0, 1, "b", "Other"]],
            "classes": ["FATTY_ACIDS", "ALKALOIDS"], "hrefs": {}, "n": 2}
    page = render("map.html", map=data, map_json=json.dumps(data), root="")
    result = probe(tmp_path, page, """
        const input = document.getElementById("corpus-map-q");
        const table = document.getElementById("corpus-map-table");
        table.open = true;
        const canvas = document.getElementById("corpus-map");
        const box = canvas.getBoundingClientRect();
        return ["Fatty acids", "fatty_acids"].map(query => {
          input.value = query;
          input.dispatchEvent(new Event("input"));
          canvas.dispatchEvent(new MouseEvent("mousemove", {
            clientX: box.left + 24 * box.width / canvas.width,
            clientY: box.top + 24 * box.height / canvas.height
          }));
          return [document.querySelector("#map-controls .legend").textContent,
                  document.getElementById("map-hover").textContent,
                  [...table.querySelectorAll("tbody tr")].map(row => row.cells[2].textContent)];
        });
    """, setup="history.replaceState = () => {};")
    assert result == [["fatty acids", "First — fatty acids", ["fatty acids"]]] * 2
