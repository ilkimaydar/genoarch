"""Three rules of the note that the earlier tests left open (found by flipping one operator at a time in a scratch copy of `engine.py` and `documents.py`).

Each follows the spec's reference note builder (`S18_examples/s18_note.py`) or the S18 section 2 rule named in its docstring; no rule here is new.
SYNTHETIC records only.
"""

from __future__ import annotations

from genoarch_feasibility import RegulatoryTable, document_pointers
from genoarch_feasibility.vocab import DOCUMENT_POINTER_IDS, DOCUMENT_UNVERIFIED

from . import builders as B
from .helpers import example_target, run_target


def test_an_id_that_is_in_the_table_but_outside_the_closed_pointer_list_is_not_shown_and_is_flagged():
    """The reference builder hides an id that is outside the closed list even when the table holds it and it was recorded in time."""
    outside = "NOT-IN-THE-LIST"
    inside = DOCUMENT_POINTER_IDS[0]
    rows = [{"id": name, "recorded_at": "2020-01-01", "verified": True, "signed_off": True} for name in (outside, inside)]
    table = RegulatoryTable.model_validate({"table_version": "SYN-TABLE-1", "rows": rows})
    assert outside in table.by_id() and outside not in DOCUMENT_POINTER_IDS
    pointers, table_rows, unverified = document_pointers([outside, inside], B.ASOF, table)
    assert [p.reg_id for p in pointers] == [inside] and [r.id for r in table_rows] == [inside] and unverified == [DOCUMENT_UNVERIFIED]


def test_a_registered_study_alone_that_matches_a_blocked_row_is_a_flag_for_a_person_and_never_evidence(bundle):
    """S18 section 2, R4: a record (a paper or a registered study) that matches a blocked row sets relation_to_s09 inconsistent; nothing is shown as support."""
    raw = example_target(bundle, "T2")
    study = B.nct(7, "2024-01-01", "interventional", 12, "Gene replacement with AAV for the disease")
    fixture = {"pubmed": {"status": "ok", "records": []}, "registry": {"status": "ok", "records": [study]}}
    note, _, _ = run_target(bundle, raw, fixture)
    row = {item["modality"]: item for item in note["rows"]}["augment_or_replace"]
    assert row["s09_state"] == "blocked" and row["relation_to_s09"] == "inconsistent" and "evidence" not in row
    assert row["flag"]["record_ids"] == ["SYN-NCT-0007"]
    assert not [item for item in note["rows"] if item["s09_state"] == "blocked" and item is not row and "relation_to_s09" in item]


def test_a_gap_that_every_candidate_row_has_is_listed_once(bundle):
    """The reference builder keeps one gap per (item, state); T1 has four candidate rows and none of the three S09 blocks."""
    raw = example_target(bundle, "T1")
    for key in ("mechanism_map", "reach_map", "oligo_criteria"):
        del raw["s09"][key]
    note, _, _ = run_target(bundle, raw, bundle["precedent_fixtures"]["T1"])
    keys = [(gap["item"], gap["state"]) for gap in note["gaps"]]
    assert len([row for row in note["rows"] if "evidence" in row]) >= 3, "several rows would each add the same gap"
    assert len(keys) == len(set(keys)) and {"mechanism_map", "reach_map", "oligo_criteria"} <= {item for item, _ in keys}
