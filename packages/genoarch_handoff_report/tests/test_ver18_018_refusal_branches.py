"""VER18-018: one negative test for each refusal statement outside rank_link that the suite never ran.

HR-RESOLVE-TOKEN (a quantity the schema refuses), HR-KEY-REFUSED (two), HR-ID-FORM (two), HR-PIN-FORM (two), HR-PROV-REF, HR-SIGNOFF-DECISION and
HR-STATUS-WORD. Each case names the code, shows that the same call with valid input is accepted, and never looks for the input in the refusal text.
"""

import copy

import pytest
from genoarch_handoff_report import DEFAULT_PICKS, HandoffRefusal, signoff_from_decision, wording_digest
from genoarch_handoff_report.abstentions import resolve_with
from genoarch_handoff_report.ids import hgvsg_to_key, key_to_display_hgvsg, require_ids
from genoarch_handoff_report.pins import pinref_to_report_pin, to_pinref
from genoarch_handoff_report.provenance import prov_seqs
from genoarch_handoff_report.s05_s17 import s05_envelope
from genoarch_handoff_report.status import s06_stage_word
from genoarch_reconcile.models_s05 import S05Output
from genoarch_review.models import DecisionRevision, Session
from handoff_helpers import example_input

REGISTERED = next(iter(DEFAULT_PICKS.resolve_tokens))  # the start of a sentence that has a registered action token


def refusal(call):
    with pytest.raises(HandoffRefusal) as caught:
        call()
    return caught.value


@pytest.mark.parametrize("quantity", [-1, "x"])
def test_a_registered_sentence_with_a_quantity_the_schema_refuses_is_refused_as_a_token_problem(quantity):
    assert refusal(lambda: resolve_with(REGISTERED, quantity)).code == "HR-RESOLVE-TOKEN"
    assert resolve_with(REGISTERED, 2)[0].quantity == 2  # the same sentence with a valid quantity is accepted


def test_a_genomic_text_that_the_key_normaliser_refuses_keeps_the_interop_code():
    error = refusal(lambda: hgvsg_to_key("chr3:g.999999999999G>A", "GRCh38"))
    assert error.code == "HR-KEY-REFUSED" and error.detail_code
    assert hgvsg_to_key("chr3:g.50000200G>A", "GRCh38") == "3-50000200-G-A"


def test_a_key_with_no_valid_syntax_has_no_display_text_and_keeps_the_interop_code():
    error = refusal(lambda: key_to_display_hgvsg("not a key"))
    assert error.code == "HR-KEY-REFUSED" and error.detail_code
    assert key_to_display_hgvsg("7-100-C-T") == "7:g.100C>T"


@pytest.mark.parametrize(
    "ids",
    [
        {"case_id": "SYNTH-0001"}, {"run_id": "run_x"}, {"question_id": "Q1-wrong"}, {"variant_key": "chr3:g.50000200G>A"}, {"case_id": 5},
        {"no_such_class": "value-text"},
    ],
)
def test_an_identifier_of_the_wrong_shape_or_class_is_refused_without_repeating_it(ids):
    error = refusal(lambda: require_ids(**ids))
    assert error.code == "HR-ID-FORM" and all(len(str(value)) < 4 or str(value) not in str(error) for value in ids.values())
    require_ids(case_id="case_synth0001", run_id="run_synth0001", question_id="q_abcdefgh", variant_key="3-50000200-G-A")  # the right shapes are accepted


def test_a_hypothesis_without_a_gene_symbol_is_refused_by_the_s05_envelope():
    raw = copy.deepcopy(example_input()["s05_output"])
    assert s05_envelope(S05Output.model_validate(raw))["payload"]["hypotheses"][0]["gene_symbol"]  # the unchanged output is accepted
    raw["hypotheses"][0]["gene_symbol"] = None
    assert refusal(lambda: s05_envelope(S05Output.model_validate(raw))).code == "HR-ID-FORM"


def test_a_pin_row_that_the_pinref_model_refuses_is_refused_as_a_pin_form_problem():
    assert refusal(lambda: to_pinref({"date_quality": "release"})).code == "HR-PIN-FORM"
    assert to_pinref(example_input()["pin_rows"][0]).pin_id == 41


@pytest.mark.parametrize("missing", ["retrieved_at", "attribution_req"])
def test_a_register_row_without_a_field_of_the_report_pin_is_refused_as_a_pin_form_problem(missing):
    pin = to_pinref(example_input()["pin_rows"][0])
    register = example_input()["pin_register"]
    broken = {name: {field: value for field, value in row.items() if field != missing} for name, row in register.items()}
    assert refusal(lambda: pinref_to_report_pin(pin, broken)).code == "HR-PIN-FORM"
    assert pinref_to_report_pin(pin, register).resource == pin.resource_id


@pytest.mark.parametrize("refs", ["prov_event:1", 5, None, {"prov_event:1": 1}])
def test_a_provenance_reference_list_that_is_not_a_list_is_refused(refs):
    assert refusal(lambda: prov_seqs(refs)).code == "HR-PROV-REF"
    assert prov_seqs(["prov_event:3", 3, 7]) == [3, 7]  # a list keeps its order and drops repeats


def test_a_decision_that_the_sign_off_model_refuses_is_refused_with_the_decision_code():
    review = example_input()["review"]
    revision, session = DecisionRevision.model_validate(review["revision"]), Session.model_validate(review["session"])
    kwargs = {"case_id": "case_synth0001", "signoff_id": review["signoff_id"], "evidence": "sha256:" + "a" * 64, "wording": wording_digest()}
    assert len(signoff_from_decision(revision, session, **kwargs)) == 2
    assert refusal(lambda: signoff_from_decision(revision, session, acmg_class="not_a_class", **kwargs)).code == "HR-SIGNOFF-DECISION"


def test_a_stage_word_that_the_status_table_does_not_hold_fails_closed():
    unknown = {"all_unassessable": "NOT_A_WORD", "some_unassessable": "NOT_A_WORD", "none_unassessable": "NOT_A_WORD"}
    assert refusal(lambda: s06_stage_word([{"verdict": "unassessable"}], DEFAULT_PICKS.replace(s06_stage_word=unknown))).code == "HR-STATUS-WORD"
    assert s06_stage_word([{"verdict": "unassessable"}])  # the default table holds its words
