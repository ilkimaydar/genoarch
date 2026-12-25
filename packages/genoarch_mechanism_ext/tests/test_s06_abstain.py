"""S06 task 11: IMP28's abstentions in platform form (token action, Detail up to 300, A10 reason, licence reasons as denials)."""

from __future__ import annotations

import pytest
from genoarch_mechanism.models import AbstentionOut, ResolveStep
from genoarch_mechanism_ext import ReviewRecord, UnmappedResolver, envelopes, fit_detail, resolver_token, to_envelope
from genoarch_mechanism_ext.s06_abstain import DETAIL_LIMIT, S06_CODE_REASONS
from genoarch_schema import AbstentionReason


def out(code="INCONCLUSIVE", message="The evidence did not reach the pre-set bar, so no verdict is given.", steps=()):
    return AbstentionOut(code=code, message=message, resolves_with=tuple(steps))


@pytest.mark.parametrize("code", ["TISSUE_NOT_COVERED", "FAMILY_COVERAGE_LOW", "INCONCLUSIVE", "IMPLAUSIBLE_WITHHELD"])
def test_each_stage_code_becomes_an_abstention_with_an_a10_reason(code):
    env = to_envelope(out(code))
    assert env.abstention is not None and env.denial is None
    assert env.abstention.reason == AbstentionReason(S06_CODE_REASONS[code]) and env.abstention.code == code


def test_the_licence_gate_becomes_a_denial_not_an_abstention():
    env = to_envelope(out("LICENCE_GATE", "A module was withheld by the licence gate for this profile."))
    assert env.abstention is None and env.denial.code == "licence_forbids" and S06_CODE_REASONS["LICENCE_GATE"] is None


def test_exactly_one_of_abstention_and_denial_is_set():
    for code in S06_CODE_REASONS:
        env = to_envelope(out(code))
        assert (env.abstention is None) != (env.denial is None)


@pytest.mark.parametrize("length, truncated", [(10, False), (299, False), (300, False), (301, True), (900, True)])
def test_detail_is_cut_at_the_limit_and_marked(length, truncated):
    message = " ".join(["word"] * 300)[:length].rstrip() or "x" * 10
    message = (message + " end") if len(message) < 10 else message
    env = to_envelope(out(message=message))
    shown = env.abstention.detail
    assert len(shown) <= DETAIL_LIMIT and env.truncated == (len(message) > DETAIL_LIMIT)
    assert env.message_full == message and (not truncated or shown.endswith("..."))


def test_fit_detail_leaves_a_short_text_alone_and_cuts_at_a_space():
    assert fit_detail("short text") == "short text"
    cut = fit_detail("alpha " * 100)
    assert len(cut) <= 300 and cut.endswith("...") and "alph..." not in cut


@pytest.mark.parametrize(
    "action, token",
    [
        ("name the affected tissue so that a covered resource can be read", "name_tissue_override"),
        ("add a single-cell or fetal dataset for this stage", "add_fetal_dataset"),
        ("RNA-seq from a clinically accessible tissue of the person", "rnaseq_accessible_tissue"),
        ("enable a permitted module", "enable_permitted_module"),
        ("supply data for the network family", "supply_family_data"),
        ("add evidence from the organism family", "add_family_evidence"),
        ("more solved cases in stratum nervous_system", "more_solved_cases"),
        ("owner decision on the operator profile", "owner_decision_operator"),
        ("use a permitted alternative module", "use_permitted_module"),
    ],
)
def test_resolver_text_to_token(action, token):
    assert resolver_token(ResolveStep(action=action)).action == token


def test_the_quantity_travels_with_the_token():
    assert resolver_token(ResolveStep(action="more solved cases in stratum x", quantity=38)).quantity == 38


def test_an_unknown_resolver_text_is_refused_not_turned_into_a_token():
    with pytest.raises(UnmappedResolver) as err:
        resolver_token(ResolveStep(action="do something new here"))
    assert "something new" not in str(err.value)


def test_wording_is_a_draft_until_a_review_record_covers_the_stage():
    from datetime import date

    assert to_envelope(out()).wording_status == "UNREVIEWED_DRAFT"
    record = ReviewRecord(reviewer_role="clinical_geneticist", reviewed_on=date(2026, 12, 24), scope=("S06",), evidence_ref="SYNTH-REVIEW-1")
    assert to_envelope(out(), reviews=[record]).wording_status == "REVIEWED"


def test_the_envelope_carries_the_theme_labels():
    ids = {label["decision_id"] for label in to_envelope(out()).labels}
    assert {"OD-055", "TH12", "TH13"} <= ids
    assert "TH14" in {label["decision_id"] for label in to_envelope(out("LICENCE_GATE", "withheld by the licence gate")).labels}


def test_envelopes_keep_the_order_of_the_input():
    codes = ["INCONCLUSIVE", "TISSUE_NOT_COVERED", "LICENCE_GATE"]
    assert [e.code for e in envelopes([out(c) for c in codes])] == codes


@pytest.mark.parametrize("code", ["TISSUE_NOT_COVERED", "FAMILY_COVERAGE_LOW", "INCONCLUSIVE", "IMPLAUSIBLE_WITHHELD"])
def test_the_reasons_agree_with_the_shared_interop_adapter_when_given_this_table(code):
    from genoarch_interop.abstention import to_abstention

    table = {name: (reason, "IMP65 local pick (IFC04 TH13)") for name, reason in S06_CODE_REASONS.items() if reason}
    shared = to_abstention({"code": code, "message": "The evidence did not reach the pre-set bar, so no verdict is given."}, stage="S06", code_reasons=table)
    assert shared.abstention.reason.value == to_envelope(out(code)).abstention.reason.value


def test_the_shared_adapter_has_no_entry_for_the_s06_codes_without_the_table():
    from genoarch_interop.abstention import CODE_REASONS

    assert not set(S06_CODE_REASONS) & set(CODE_REASONS)  # VER13-014: the five codes are not registered yet
