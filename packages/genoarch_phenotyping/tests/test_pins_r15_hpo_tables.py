"""R15 pins (IMP104, tranche A) for the HPO table builder: the three aspect root ids and the table version.

PIN15-phenotyping-044 (ASPECT_ROOTS) and -047 (TABLE_VERSION).

The module text of `hpo_tables.py` names the three branches (inheritance, onset, modifier) but not their ids, and the table version is a
bare 1; neither is stated by a spec I could read, so the tests pin the current values. Whether those three ids are the right roots of the HPO release is
UNVERIFIED here (no ontology file is read). A change is a spec or owner decision, not a bug fix. The graph below is SYNTHETIC: node labels are made up and
the child ids are not HPO ids. Found by a flip: changing the onset root id, and changing the version to 2, left the old suite green.
"""
from genoarch_phenotyping.hpo_tables import build_aspects, build_replaced_by

IRI = "http://purl.obolibrary.org/obo/HP_"


def synthetic_graph():
    nodes = [
        {"id": IRI + "0000005", "lbl": "synthetic inheritance root"}, {"id": IRI + "9000001", "lbl": "synthetic inheritance child"},
        {"id": IRI + "0003674", "lbl": "synthetic onset root"}, {"id": IRI + "9000002", "lbl": "synthetic onset child"},
        {"id": IRI + "0012823", "lbl": "synthetic modifier root"}, {"id": IRI + "9000003", "lbl": "synthetic modifier child"},
        {"id": IRI + "9000004", "lbl": "synthetic obsolete term", "meta": {"deprecated": True}},
    ]
    edges = [
        {"sub": IRI + "9000001", "pred": "is_a", "obj": IRI + "0000005"},
        {"sub": IRI + "9000002", "pred": "is_a", "obj": IRI + "0003674"},
        {"sub": IRI + "9000003", "pred": "is_a", "obj": IRI + "0012823"},
    ]
    return {"meta": {"version": "http://purl.obolibrary.org/obo/hp/releases/2026-01-01/hp.json"}, "nodes": nodes, "edges": edges}


def test_the_default_roots_pick_the_three_branches_of_a_graph_that_holds_them():
    """ASPECT_ROOTS (PIN15-phenotyping-044): HP:0000005, HP:0003674, HP:0012823 stand for inheritance, onset, modifier; no spec states them (UNVERIFIED)."""
    table = build_aspects(synthetic_graph())
    assert table["roots"] == {"inheritance": "HP:0000005", "onset": "HP:0003674", "modifier": "HP:0012823"}
    assert table["inheritance"] == {"HP:0000005": "synthetic inheritance root", "HP:9000001": "synthetic inheritance child"}
    assert table["onset"] == {"HP:0003674": "synthetic onset root", "HP:9000002": "synthetic onset child"}
    assert table["modifier"] == {"HP:0012823": "synthetic modifier root", "HP:9000003": "synthetic modifier child"}
    assert table["release"] == "2026-01-01"


def test_both_tables_carry_version_one_and_their_format_name():
    """TABLE_VERSION = 1 (PIN15-phenotyping-047): both tables carry version 1 beside their format names; the bare version has no spec value."""
    aspects, replaced = build_aspects(synthetic_graph()), build_replaced_by(synthetic_graph())
    assert (aspects["format"], aspects["version"]) == ("genoarch-phenotyping-aspects", 1)
    assert (replaced["format"], replaced["version"]) == ("genoarch-phenotyping-replaced-by", 1)
    assert replaced["obsolete_without_replacement"] == ["HP:9000004"]
