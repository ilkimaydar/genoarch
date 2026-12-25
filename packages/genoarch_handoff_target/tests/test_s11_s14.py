"""S11 to S14 (IFC03 rows 36 to 42): a retrieved compound becomes an S14 compound subject."""

from __future__ import annotations

import pytest
from genoarch_handoff_target import HandoffRefused
from genoarch_handoff_target.s11_s14 import compound_subject, compound_subjects

from .helpers import s11_output


def test_round_trip_for_every_row_of_the_real_s11_output():
    out = s11_output()
    subjects = compound_subjects(out)
    assert len(subjects) == len(out["compounds"]) >= 1
    first = subjects[0]
    assert first.kind == "compound" and first.compound.chembl_id == out["compounds"][0]["compound"]["parent_chembl"]
    assert first.compound.role == "repurposing"
    assert first.compound.application_numbers == ["NDA000001"]
    assert first.gene is None and first.direction is None


def test_a_row_without_a_name_uses_the_chembl_id_as_the_display_name():
    row = s11_output()["compounds"][0]
    assert row["compound"]["name"] is None
    assert compound_subject(row).compound.names == [row["compound"]["parent_chembl"]]


def test_a_name_is_kept_when_s11_has_one():
    row = s11_output()["compounds"][0]
    row["compound"]["name"] = "SYNTHETIC-NAME"
    assert compound_subject(row).compound.names == ["SYNTHETIC-NAME"]


def test_only_the_approvals_of_this_compound_are_kept():
    row = s11_output()["compounds"][0]
    approved = [{"parent_chembl": "OTHER", "application": "NDA999999"}, {"parent_chembl": row["compound"]["parent_chembl"], "application": "NDA000001"}]
    assert compound_subject(row, approved).compound.application_numbers == ["NDA000001"]


def test_negative_a_row_without_a_parent_is_refused():
    row = s11_output()["compounds"][0]
    row["compound"]["parent_chembl"] = None
    with pytest.raises(HandoffRefused) as caught:
        compound_subject(row)
    assert caught.value.refusal.code == "HO_BAD_SHAPE"
