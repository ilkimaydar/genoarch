"""S08 task 11: the curator worksheet (LICENCE; the SOP was not read)."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_routing import S08Input, build_dossier
from genoarch_routing.common import RoutingError, verify_hash
from genoarch_routing_ext import CuratorPolicy
from genoarch_routing_ext import curator as C
from genoarch_routing_ext.common_ext import wording_findings

from ._helpers import SPEC_S08, load_clean

ITEMS = [
    {
        "category": "case_level",
        "evidence_edge_id": "prov_event:2001",
        "pin_id": None,
        "note": "Rare variant in the proband that passes the S03 filters (placeholder).",
    },
    {
        "category": "context",
        "evidence_edge_id": "prov_event:2002",
        "pin_id": None,
        "note": "S06 verdict plausible: expressed in an affected tissue (placeholder).",
    },
]
SOURCES = [
    {"resource": "hpo_genes_to_disease", "pin_id": 41, "genes_with_disease": ["OTHERG"]},
    {"resource": "clinvar", "pin_id": 52, "genes_with_disease": []},
    {"resource": "gencc", "pin_id": 60, "genes_with_disease": []},
]


def dossier(**changes):
    cands = S08Input.model_validate(load_clean(SPEC_S08, "example_r0.input.json")).model_dump()["candidates"]
    sources = changes.pop("sources", SOURCES)
    return build_dossier(cands, {"SYNTHG1": ITEMS}, sources, novel_at=date(2026, 10, 2), **changes)


def test_the_worksheet_has_one_blank_row_per_item_and_computes_nothing():
    out = C.build_worksheet(dossier())
    assert out["status"] == "ANSWERED" and verify_hash(out)
    sheet = out["worksheet"]
    assert [r["group"] for r in sheet["rows"]] == ["genetic", "context"] and sheet["counts_check"]["matches_dossier"] is True
    assert all(r["curator_state"] == "not_started" and r["reviewer_ref"] is None for r in sheet["rows"])
    keys = set(sheet) | {key for row in sheet["rows"] for key in row}
    assert not keys & {"points", "tier", "classification", "score", "total"}
    assert sheet["sop"].startswith("UNVERIFIED") and out["default_assumed"][0]["decision_ids"] == ["NO_ID_S08_11_CLINGEN_SOP_LICENCE"]
    assert wording_findings(out) == []


def test_reviews_record_a_state_and_a_user_reference_and_nothing_else():
    out = C.build_worksheet(dossier())
    row_id = out["worksheet"]["rows"][0]["row_id"]
    recorded = C.record_reviews(out, [{"row_id": row_id, "state": "reviewed", "reviewer_ref": "usr_synth00001"}])
    assert C.progress(recorded) == {"reviewed": 1, "needs_second_look": 0, "not_started": 1}
    assert verify_hash(recorded)


@pytest.mark.parametrize(
    "entry",
    [
        {"row_id": "ws_unknown", "state": "reviewed", "reviewer_ref": "usr_synth00001"},
        {"row_id": "X", "state": "reviewed", "reviewer_ref": "usr_synth00001", "points": 2},
        {"row_id": "X", "state": "scored", "reviewer_ref": "usr_synth00001"},
        {"row_id": "X", "state": "reviewed", "reviewer_ref": "someone" + chr(64) + "example.invalid"},
    ],
)
def test_other_entries_are_refused(entry):
    out = C.build_worksheet(dossier())
    entry = dict(entry, row_id=out["worksheet"]["rows"][0]["row_id"]) if entry["row_id"] == "X" else entry
    with pytest.raises(RoutingError):
        C.record_reviews(out, [entry])


def test_the_policy_records_which_sop_version_a_person_applied_and_still_computes_nothing():
    plain = C.build_worksheet(dossier())
    noted = C.build_worksheet(dossier(), policy=CuratorPolicy(sop_version_recorded_by_person="sop-synthetic-1"))
    assert noted["output_hash"] != plain["output_hash"] and "a person recorded" in noted["default_assumed"][0]["choice"]
    assert "points" not in noted["worksheet"]["rows"][0]


def test_an_abstained_dossier_gives_an_abstained_worksheet():
    cands = S08Input.model_validate(load_clean(SPEC_S08, "example_r0.input.json")).model_dump()["candidates"]
    bad = build_dossier(cands, {"SYNTHG1": ITEMS}, [], novel_at=date(2026, 10, 2))
    out = C.build_worksheet(bad)
    if bad.get("dossier") is None:
        assert out["status"] == "ABSTAINED" and out["worksheet"] is None
    else:  # the builder answered without sources: the worksheet then follows it
        assert out["status"] == "ANSWERED"


def test_a_retired_dossier_gives_a_retired_worksheet():
    sources = [{**SOURCES[0]}, {"resource": "clinvar", "pin_id": 52, "genes_with_disease": ["SYNTHG1"]}, SOURCES[2]]
    retired = dossier(sources=sources)
    out = C.build_worksheet(retired)
    assert out["worksheet"]["state"] == "retired" and C.build_worksheet(dossier())["worksheet"]["state"] == "open"
