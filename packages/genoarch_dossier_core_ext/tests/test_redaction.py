"""S15 task 14: redaction profiles, class C and D handling, reuse of the S08 attestation (decisions A10-D1 and A10-D4; label DEFAULT_ASSUMED)."""

from __future__ import annotations

import copy
import json
from dataclasses import replace
from datetime import date

import pytest
from genoarch_dossier_core_ext import redaction as R
from genoarch_dossier_core_ext.assumptions import DEFAULTS, LABEL, OWNER_LABEL

from ._support import base_input, case

RUN_DAY = date(2026, 12, 23)
ATT = case()["attestation"]


def _share(**changes):
    doc = base_input()
    doc["profile"] = "partner_share"
    doc.update(changes)
    return doc


def _rows(doc, key, klass):
    return [row for row in doc[key] if row.get("licence_class") == klass]


def test_there_is_no_public_profile():
    doc = base_input()
    doc["profile"] = "public"
    with pytest.raises(R.RedactionRefused) as caught:
        R.redact_input(doc, on=RUN_DAY)
    assert caught.value.code == "PROFILE" and caught.value.pointer == "/profile"
    assert "public" not in str(caught.value).replace("no public profile", "")


def test_the_internal_profile_keeps_variants_and_changes_nothing_else_by_itself():
    doc = base_input()
    result = R.redact_input(doc, on=RUN_DAY)
    assert result.profile == "internal" and result.level2_live is False
    assert result.document["case_summary"]["variants"] == doc["case_summary"]["variants"]
    assert not [a for a in result.actions if a.rule.startswith("variant")]


def test_a_class_d_row_keeps_id_link_and_digest_only():
    doc = base_input()
    original = {row["evidence_id"]: row for row in doc["evidence"]}
    result = R.redact_input(doc, on=RUN_DAY)
    kept = _rows(result.document, "evidence", "D")
    assert kept, "the example holds one class D evidence row"
    for row in kept:
        before = original[row["evidence_id"]]
        assert row["value"] is None and row["claim"] == R.CLASS_D_CLAIM
        assert (row["evidence_id"], row["url"], row["payload_sha256"]) == (before["evidence_id"], before["url"], before["payload_sha256"])
    assert result.counts()["class_d_kept_id_link_digest"] == len(kept)


def test_the_other_class_d_choice_drops_the_row_and_the_label_changes():
    doc = base_input()
    default = R.redact_input(doc, on=RUN_DAY)
    dropped = R.redact_input(doc, on=RUN_DAY, assumptions=replace(DEFAULTS, class_d="drop_rows"))
    assert len(dropped.document["evidence"]) == len(default.document["evidence"]) - len(_rows(default.document, "evidence", "D"))
    assert "class_d_row_dropped" in dropped.counts() and "class_d_row_dropped" not in default.counts()
    assert (default.stamp["label"], dropped.stamp["label"]) == (LABEL, OWNER_LABEL)
    assert {c["decision_id"] for c in default.stamp["choices"]} == {"A10-D1", "A10-D4"}


def test_a_class_c_row_without_the_taint_gets_it_and_the_other_choice_drops_it():
    doc = base_input()
    for key in ("evidence", "retrieval"):
        for row in doc[key]:
            if row["licence_class"] == "C":
                row["taint"] = None
    doc["evidence"][1]["licence_class"] = "C"
    doc["evidence"][1]["taint"] = None
    default = R.redact_input(doc, on=RUN_DAY)
    for key in ("evidence", "retrieval"):
        assert all(row["taint"] == R.CLASS_C_TAINT for row in _rows(default.document, key, "C"))
    assert default.counts()["class_c_taint_set"] >= 2
    gated = R.redact_input(doc, on=RUN_DAY, assumptions=replace(DEFAULTS, class_c="gate_out"))
    for key in ("evidence", "retrieval"):
        assert not _rows(gated.document, key, "C")
    assert gated.stamp["label"] == OWNER_LABEL


def test_an_unknown_licence_class_fails_closed_and_a_retrieval_row_of_class_d_never_stays():
    doc = base_input()
    doc["evidence"][1]["licence_class"] = "Z"
    doc["retrieval"][1]["licence_class"] = None
    result = R.redact_input(doc, on=RUN_DAY)
    assert result.document["evidence"][1]["licence_class"] == "D" and result.document["evidence"][1]["value"] is None
    assert len(result.document["retrieval"]) == len(doc["retrieval"]) - 1
    assert {"class_unknown_handled_as_d", "class_d_retrieval_row_dropped"} <= set(result.counts())


def test_a_class_d_row_without_a_digest_is_logged():
    doc = base_input()
    for row in _rows(doc, "evidence", "D"):
        row["payload_sha256"] = None
    assert "class_d_digest_missing" in R.redact_input(doc, on=RUN_DAY).counts()


def test_partner_share_without_an_s08_record_removes_variant_rows_and_variant_text():
    result = R.redact_input(_share(), attestation=None, on=RUN_DAY)
    assert result.level2_live is False and result.document["share_attestation"] is None
    assert result.document["case_summary"]["variants"] == []
    assert R.has_variant_text(result.document) is False
    assert {"variant_rows_removed", "variant_text_removed"} <= set(result.counts())


def test_a_bare_claim_of_liveness_in_the_input_is_replaced():
    claimed = _share(share_attestation={"level": 2, "live": True})
    result = R.redact_input(claimed, attestation=None, on=RUN_DAY)
    assert result.level2_live is False and result.document["share_attestation"] is None
    assert result.counts()["attestation_without_s08_record_removed"] == 1
    assert R.has_variant_text(result.document) is False


def test_a_live_level_2_record_from_s08_keeps_the_variants_and_is_not_typed_in():
    doc = _share()
    result = R.redact_input(doc, attestation=ATT, on=RUN_DAY)
    assert result.level2_live is True and result.document["share_attestation"] == {"level": 2, "live": True}
    assert result.document["case_summary"]["variants"] == doc["case_summary"]["variants"]
    assert result.counts()["attestation_taken_from_s08"] == 1


@pytest.mark.parametrize(
    "change",
    [
        {"expires_at": "2026-12-22"},
        {"revoked_at": "2026-12-21T00:00:00Z"},
        {"scope": "level1_terms"},
        {"scope": "repository_deposit"},
        {"scope": "an_unknown_scope"},
    ],
)
def test_an_attestation_that_is_not_a_live_level_2_record_never_lifts_the_redaction(change):
    result = R.redact_input(_share(), attestation=dict(ATT, **change), on=RUN_DAY)
    assert result.level2_live is False
    assert R.has_variant_text(result.document) is False


def test_the_expiry_day_is_the_last_live_day():
    on_the_day = R.share_attestation_from_s08(dict(ATT, expires_at="2026-12-23"), RUN_DAY)
    day_after = R.share_attestation_from_s08(dict(ATT, expires_at="2026-12-22"), RUN_DAY)
    assert on_the_day == {"level": 2, "live": True} and day_after == {"level": 2, "live": False}
    assert R.share_attestation_from_s08(None, RUN_DAY) is None


def test_the_deposit_scope_is_level_zero_and_a_missing_day_is_taken_from_the_assembly_stamp():
    assert R.share_attestation_from_s08(dict(ATT, scope="repository_deposit"), RUN_DAY) == {"level": 0, "live": False}
    late = _share(assembled_at="2027-07-01T00:00:00Z")
    assert R.redact_input(late, attestation=ATT).level2_live is False  # the record ended on 2027-06-30
    early = _share(assembled_at="2026-12-23T00:00:00Z")
    assert R.redact_input(early, attestation=ATT).level2_live is True
    broken = _share(assembled_at="not a time")
    with pytest.raises(R.RedactionRefused) as caught:
        R.redact_input(broken, attestation=ATT)
    assert caught.value.code == "INPUT"


def test_the_input_is_not_changed_and_a_second_run_is_identical():
    doc = _share()
    before = copy.deepcopy(doc)
    first = R.redact_input(doc, attestation=None, on=RUN_DAY)
    second = R.redact_input(doc, attestation=None, on=RUN_DAY)
    assert doc == before
    assert first.document == second.document and first.actions == second.actions


def test_the_log_names_a_pointer_and_a_rule_and_never_a_value():
    result = R.redact_input(_share(), attestation=None, on=RUN_DAY)
    report = result.report()
    assert all(set(action) == {"pointer", "rule"} for action in report["actions"])
    assert R.has_variant_text(json.loads(json.dumps(report))) is False
    assert report["label"] == LABEL and report["profile"] == "partner_share" and report["level2_live"] is False
    assert sum(report["counts"].values()) == len(report["actions"])


def test_variant_text_is_replaced_by_a_fixed_token():
    variant = base_input()["case_summary"]["variants"][0]["id"]
    assert R.has_variant_text(variant) and R.scrub_variant_text(f"seen {variant} once") == f"seen {R.VARIANT_TOKEN} once"
    assert R.has_variant_text("no variant here") is False


@pytest.mark.parametrize("text", ["p.(Arg123*)", "p.R123X", "chr7:100000100 C>T", "chrM:3243A>G", "seen p.Gly12Asp once"])
def test_shapes_that_the_core_patterns_miss_are_caught_by_the_extra_pattern(text):
    assert R.EXTRA_VARIANT_RE.search(text) and R.has_variant_text(text)
    assert R.VARIANT_TOKEN in R.scrub_variant_text(text) and not R.has_variant_text(R.scrub_variant_text(text))


@pytest.mark.parametrize("text", ["S15 task 14", "register row L02A-45", "page p.12", "chromosome 7 region", "T2 compound", "exon 5"])
def test_the_extra_pattern_leaves_stage_names_register_rows_and_prose_alone(text):
    assert not R.EXTRA_VARIANT_RE.search(text) and R.scrub_variant_text(text) == text


def test_a_partner_share_input_with_a_missed_shape_is_scrubbed_where_it_sits():
    doc = _share()
    doc["case_summary"]["note"] = "seen as p.(Arg123*) and chr7:100000100 C>T"
    result = R.redact_input(doc, attestation=None, on=RUN_DAY)
    assert R.has_variant_text(result.document) is False and "/case_summary/note" in {a.pointer for a in result.actions}


@pytest.mark.parametrize(
    "text",
    [
        "7:117559590:G:A",
        "chr7-117559590-G-A",
        "chr7 117559590 G A",
        "R123X",
        "KRAS G12D",
        "CFTR F508del",
        "RS113993960",
        "rs113993960",
        "VCV000007105",
        "RCV000007523.2",
        "1521G>A",
        "IVS3+1G>A",
        "c.(1521_1523)del",
        "Gly12Asp",
        "Phe508del",
        "c.15\u200b21G>A",  # a zero-width space inside the change
        "\uff43.\uff11\uff15\uff12\uff11\uff27\uff1e\uff21",  # full-width letters
        "c\u2024 1521G>A",  # a look-alike dot
    ],
)
def test_the_shapes_found_by_the_VER23_probe_are_scrubbed_in_a_partner_share_text(text):
    # VER23 IMP71: before this change each of these text shapes passed a partner_share redaction unchanged.
    assert R.has_variant_text(text)
    scrubbed = R.scrub_variant_text(text)
    assert R.VARIANT_TOKEN in scrubbed and not R.has_variant_text(scrubbed)


@pytest.mark.parametrize(
    "text",
    [
        "S15D-PROGRAMME_STATUS_UNVERIFIED",
        "S15C-NO_REGISTRY_FOUND",
        "SB12-14",
        "A10-D4",
        "H3K27M",
        "S100A8",
        "HEK293T",
        "ORPHA:558",
        "HP:0001250",
        "2026-12-25T10:00:00Z",
        "BRCA1",
        "SX1-D7",
    ],
)
def test_the_added_shapes_leave_step_codes_register_ids_and_ontology_ids_alone(text):
    assert R.scrub_variant_text(text) == text and not R.has_variant_text(text)
