"""Decisions: every assumed default carries its decision id and the label DEFAULT_ASSUMED, lives in one settings object; a changed value changes the output."""

from __future__ import annotations

import json

import pytest
from genoarch_safety import rules
from genoarch_safety_ext import (
    ASSUMED_LABEL,
    DECISIONS,
    DEFAULTS,
    SET_LABEL,
    Settings,
    SignOff,
    assumption_rows,
    panel_label,
    plan_quota,
    review_state,
    table_digest,
)
from genoarch_safety_ext.defaults import LICENCE_AUTHORITIES, UNRESOLVED_POLICIES, UNVERIFIED_ITEMS

from .helpers import coverage_status, flag_ids, run

EXPECTED_IDS = {"IFC04:TH07", "IFC04:TH08", "IFC04:TH09", "S14:D1", "S14:O1", "S14:O2", "S14:O3"}


def rows_by_id(result) -> dict:
    return {row["decision_id"]: row for row in result.assumptions}


def test_every_decision_names_its_default_an_alternative_a_source_and_the_tasks_that_depend_on_it():
    assert {d.decision_id for d in DECISIONS} == EXPECTED_IDS
    for d in DECISIONS:
        assert d.assumed and d.alternatives and d.source and d.tasks and all(t.startswith("B") for t in d.tasks)


def test_the_default_run_labels_every_decision_default_assumed_and_nothing_else():
    rows = rows_by_id(run())
    assert set(rows) == EXPECTED_IDS
    assert {row["label"] for row in rows.values()} == {ASSUMED_LABEL}
    assert ASSUMED_LABEL == "DEFAULT_ASSUMED" and SET_LABEL == "SET_BY_CALLER"


def test_the_choices_live_in_one_frozen_settings_object():
    with pytest.raises(Exception):
        DEFAULTS.vital_panel = "v2"  # type: ignore[misc]
    assert set(Settings.__dataclass_fields__) == {
        "kind_table_signoff",
        "vital_panel",
        "openfda_platform_key",
        "wording_reviewed",
        "licence_authority",
        "unresolved_class",
    }
    with pytest.raises(ValueError):
        Settings(licence_authority="owner_says_so")
    with pytest.raises(ValueError):
        Settings(unresolved_class="as_class_a")


def test_o1_a_signoff_bound_to_the_table_changes_the_label_and_a_stale_one_does_not_apply():
    digest = table_digest()
    bound = Settings(kind_table_signoff=SignOff("pharmacologist", "2026-12-01", digest))
    stale = Settings(kind_table_signoff=SignOff("pharmacologist", "2026-12-01", "0" * 64))
    assert bound.signoff_state(digest) == "bound" and stale.signoff_state(digest) == "stale" and DEFAULTS.signoff_state(digest) == "none"
    assert review_state(DEFAULTS)["signoff"] == "none" and review_state(bound)["signoff"] == "bound" and review_state(stale)["signoff"] == "stale"
    # a sign-off bound to this table is the caller's setting; a stale one does not apply, so the default stands and the row says why
    assert rows_by_id(run(bound))["S14:O1"]["label"] == SET_LABEL and rows_by_id(run(stale))["S14:O1"]["label"] == ASSUMED_LABEL
    values = {rows_by_id(run(s))["S14:O1"]["value"] for s in (bound, stale, DEFAULTS)}
    assert len(values) == 3 and "earlier table" in rows_by_id(run(stale))["S14:O1"]["value"]


def test_o1_the_vital_panel_name_changes_the_panel_block_and_the_label(monkeypatch):
    monkeypatch.setitem(rules.VITAL_PANELS, "v2", ("heart", "liver"))
    base, other = run(), run(Settings(vital_panel="v2"))
    assert base.panel["panel"] == "v1" and other.panel["panel"] == "v2" and other.panel["organs"] == ["heart", "liver"]
    assert base.panel["label"] == ASSUMED_LABEL and other.panel["label"] == SET_LABEL and panel_label(DEFAULTS) == base.panel


def test_o2_a_platform_key_changes_the_cap_the_plan_and_the_label():
    plain, keyed = plan_quota(70, 15, DEFAULTS), plan_quota(70, 15, Settings(openfda_platform_key=True))
    assert (plain.cap, plain.fits, plain.label) == (1000, False, ASSUMED_LABEL)
    assert (keyed.cap, keyed.fits, keyed.label) == (120000, True, SET_LABEL)
    assert rows_by_id(run(Settings(openfda_platform_key=True)))["S14:O2"]["label"] == SET_LABEL


def test_o3_a_wording_review_claim_changes_the_label_but_not_a_word_of_the_fixed_messages():
    base, other = run(), run(Settings(wording_reviewed=True))
    assert rows_by_id(other)["S14:O3"]["label"] == SET_LABEL and rows_by_id(base)["S14:O3"]["label"] == ASSUMED_LABEL
    assert [o.output.summary.headline for o in base.subjects] == [o.output.summary.headline for o in other.subjects]


def test_th09_the_licence_authority_changes_which_sources_are_read():
    register = coverage_status(run(), "GENE_C")
    spec = coverage_status(run(Settings(licence_authority="spec")), "GENE_C")
    closed = coverage_status(run(Settings(licence_authority="fail_closed")), "GENE_C")
    assert register["ClinGen dosage sensitivity"] == "NOT_ASSESSED_LICENCE" and spec["ClinGen dosage sensitivity"] == "ASSESSED"
    assert closed["ClinGen dosage sensitivity"] == "NOT_ASSESSED_LICENCE"
    assert coverage_status(run(Settings(licence_authority="fail_closed")), "SYNTHAMIDE")["Drugs@FDA"] == "NOT_ASSESSED_LICENCE"
    assert coverage_status(run(), "SYNTHAMIDE")["Drugs@FDA"] == "ASSESSED"
    assert set(LICENCE_AUTHORITIES) == {"register", "spec", "fail_closed"}


def test_th08_reading_class_u_as_class_d_reads_the_source_and_marks_it_request_scoped():
    default, other = run(), run(Settings(unresolved_class="as_class_d"))
    assert coverage_status(default, "GENE_C")["ClinGen dosage sensitivity"] == "NOT_ASSESSED_LICENCE"
    assert coverage_status(other, "GENE_C")["ClinGen dosage sensitivity"] == "ASSESSED"
    clingen = [f for f in subject_flags(other, "GENE_C") if f.source.name == "ClinGen dosage sensitivity"]
    assert clingen and all(f.licence_class == "D" and f.persist is False for f in clingen)
    assert rows_by_id(other)["IFC04:TH08"]["label"] == SET_LABEL and set(UNRESOLVED_POLICIES) == {"fail_closed", "as_class_d"}


def subject_flags(result, name):
    return next(s for s in result.subjects if s.name == name).output.flags


def test_d1_the_share_alike_panel_parameter_changes_the_chembl_row_and_the_label():
    inp = run().base  # a base result exists; the input is rebuilt below with the panel switched on
    assert inp is not None
    from .helpers import example_input

    data = json.loads(example_input().model_dump_json())
    data["params"]["share_alike_panel"] = True
    from genoarch_safety import S14Input

    on = run(inp=S14Input.model_validate(data))
    assert rows_by_id(on)["S14:D1"]["label"] == SET_LABEL and rows_by_id(run())["S14:D1"]["label"] == ASSUMED_LABEL
    assert coverage_status(on, "SYNTHAMIDE")["ChEMBL safety-assay records"] != coverage_status(run(), "SYNTHAMIDE")["ChEMBL safety-assay records"]


def test_an_unverified_list_travels_with_every_result_and_assumption_rows_have_a_fixed_order():
    assert run().to_dict()["unverified"] == list(UNVERIFIED_ITEMS) and len(UNVERIFIED_ITEMS) >= 5
    ids = [row["decision_id"] for row in assumption_rows(DEFAULTS, share_alike_panel=False, table_digest=table_digest())]
    assert ids == sorted(ids) == [d.decision_id for d in DECISIONS]


def test_the_flag_ids_of_the_default_run_do_not_depend_on_the_label_settings():
    assert flag_ids(run(), "GENE_C") == flag_ids(run(Settings(wording_reviewed=True)), "GENE_C")
