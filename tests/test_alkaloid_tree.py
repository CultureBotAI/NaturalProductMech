"""Alkaloid tree classification, escaping and published record destinations."""
import json
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urlparse

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

from scripts import render_pages


class TreePage(HTMLParser):
    def __init__(self, html, script_id="mech-tree-data"):
        super().__init__()
        self.script_id = script_id
        self.data_script = False
        self.payload = ""
        self.hrefs = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script":
            self.data_script = attrs.get("id") == self.script_id
        if tag == "a":
            self.hrefs.append(attrs["href"])

    def handle_endtag(self, tag):
        if tag == "script":
            self.data_script = False

    def handle_data(self, data):
        if self.data_script:
            self.payload += data


def test_tree_keeps_source_memberships_identifiers_and_safe_labels(tmp_path):
    rows = [{"identifier": "EX:1", "label": "</script> & label", "slug": "space #1",
             "classification": {"superclass_results": ["Class B", "Class A", "Class B"],
                                "class_results": ["Different rank"]}},
            {"identifier": "EX:2", "label": "</script> & label", "slug": "other",
             "classification": None}]
    env = Environment(loader=FileSystemLoader(render_pages.TEMPLATES_DIR),
                      autoescape=select_autoescape(["html"]))
    output = tmp_path / "index.html"
    output.write_text(env.get_template("alkaloid_tree.html").render(
        tree=render_pages.alkaloid_tree(rows), root="../../"))
    html = output.read_text()
    assert "</script> & label" not in html
    page = TreePage(html)
    snapshot = json.loads(page.payload)
    first, second = snapshot["records"]
    assert first == {"id": "EX:1", "label": "</script> & label",
                     "url": render_pages.SITE_BASE + "alkaloids/space%20%231.html",
                     "group": "Alkaloids", "categories": ["Class B", "Class A"]}
    assert second["id"] == "EX:2"
    assert second["categories"] == ["No assigned superclass"]
    assert second["group"] == snapshot["unassigned_group"]
    assert snapshot["superclass_count"] == 2
    assert "../other.html" in page.hrefs
    assert "../space%20%231.html" not in page.hrefs
    assert render_pages.alkaloid_tree([])["records"] == []


def test_published_tree_agrees_with_every_alkaloid_and_links_to_its_page():
    category = render_pages.PAGES_DIR / "alkaloids"
    tree = TreePage((category / "tree/index.html").read_text())
    assert "../index.html" in tree.hrefs
    assert "tree/index.html" in TreePage((category / "index.html").read_text()).hrefs
    snapshot = json.loads(tree.payload)
    rows = snapshot["records"]
    sources = {}
    for path in render_pages.CORPUS_DIR.rglob("*.yaml"):
        doc = yaml.load(path.read_bytes(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        if doc.get("np_pathway") == "ALKALOIDS":
            superclasses = (doc.get("np_classification") or {}).get("superclass_results") or []
            sources[doc["identifier"]] = (path.with_suffix(".html").name, set(superclasses))
    assert len(rows) == len(sources)
    assert {row["id"] for row in rows} == sources.keys()
    assert snapshot["superclass_count"] == len({name for _, names in sources.values() for name in names})
    unassigned_links = set()
    for row in rows:
        filename, superclasses = sources[row["id"]]
        if superclasses:
            assert row["group"] == "Alkaloids"
        else:
            assert row["group"] == snapshot["unassigned_group"]
            unassigned_links.add("../" + urlparse(row["url"]).path.rsplit("/", 1)[-1])
        assert set(row["categories"]) == (superclasses or {"No assigned superclass"})
        assert row["url"].startswith(render_pages.SITE_BASE + "alkaloids/")
        assert unquote(urlparse(row["url"]).path.rsplit("/", 1)[-1]) == filename
        assert (category / filename).is_file()
    assert {href for href in tree.hrefs if href.startswith("../") and href.count("/") == 1} == {
        "../index.html", *unassigned_links}


def test_full_tree_matches_every_native_classification_and_file():
    pages = render_pages.PAGES_DIR
    tree = TreePage((pages / "product-tree.html").read_text(encoding="utf-8"), "product-tree-data")
    rows = json.loads(tree.payload)["records"]
    indexed = {row["id"]: row for row in rows}
    assert len(indexed) == len(rows)
    for path in render_pages.CORPUS_DIR.rglob("*.yaml"):
        record = yaml.load(path.read_bytes(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        row = indexed.pop(record["identifier"])
        filing = record.get("np_pathway") or "UNCLASSIFIED"
        assert row["label"] == (record.get("label") or record["identifier"])
        assert row["group"] == render_pages.PATHWAY_TITLES[filing]
        names = (record.get("np_classification") or {}).get("superclass_results") or []
        assigned = list(dict.fromkeys(name for name in names if name))
        assert row["categories"] == (assigned or ["No superclass assigned"])
        assert row["url"] == f"{filing.lower()}/{quote(path.stem, safe='')}.html"
        assert (pages / filing.lower() / f"{path.stem}.html").is_file()
    assert not indexed


def test_full_tree_preserves_reserved_filenames_and_missing_classifications(
    tmp_path, monkeypatch, minimal_record,
):
    doc = {**minimal_record, "label": "", "np_pathway": None, "np_classification": None}
    source = tmp_path / "data" / "natural_products" / "unclassified" / "space #?%.yaml"
    monkeypatch.setattr(render_pages, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(render_pages, "load_records", lambda: [(source, doc)])
    monkeypatch.setattr(render_pages, "CHEMICAL_MAP_ARTIFACT", tmp_path / "absent.json")
    pages = tmp_path / "pages"
    assert render_pages.build(pages) == (1, 1)
    tree = TreePage((pages / "product-tree.html").read_text(encoding="utf-8"), "product-tree-data")
    [row] = json.loads(tree.payload)["records"]
    assert row == {"id": doc["identifier"], "label": doc["identifier"], "group": "Unclassified",
                   "categories": ["No superclass assigned"], "url": "unclassified/space%20%23%3F%25.html"}
    assert (pages / "unclassified" / "space #?%.html").is_file()
