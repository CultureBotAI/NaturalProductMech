"""Documentary metadata displayed on a natural product detail page."""
from .claw_facets.facets import STATES, Facets

PROFILE = {"version": 1, "features": [
    {"key": "xrefs", "short": "Xref", "label": "Cross-references"},
    {"key": "grounding", "short": "Note", "label": "Identifier grounding note"},
    {"key": "questions", "short": "Q", "label": "Open questions"},
]}


def template_context():
    return {
        "content": Facets(PROFILE), "profile": PROFILE,
        "state_labels": {name: label for name, _, label in STATES.values()},
    }


def record_vector(view):
    indicators = {
        "xrefs": view["xrefs"], "grounding": view["grounding_note"], "questions": view["discussions"],
    }
    return "".join("+" if indicators[f["key"]] else "-" for f in PROFILE["features"])
