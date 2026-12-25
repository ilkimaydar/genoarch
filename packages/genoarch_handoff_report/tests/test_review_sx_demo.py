"""Sign-offs from SL08 decisions, the SL08 gate, SX1 records and demo cases (AD15, AD16, AD17, AD21, AD22)."""

import copy
from pathlib import Path

import genoarch_training
import pytest
from genoarch_handoff_report import (
    DEFAULT_PICKS,
    HandoffRefusal,
    can,
    case_view,
    demo_case_view,
    demo_label_to_case_id,
    destination_for,
    policy_hash,
    run_policy_hash,
    sharing_level,
    signoff_from_decision,
    split_run_request,
    stage_tokens,
    wording_digest,
)
from genoarch_handoff_report.example import run_example
from genoarch_handoff_report.review_gate import KNOWN_FLAGS, require
from genoarch_report.model import SignOff
from genoarch_review.models import DecisionRevision, Session
from genoarch_schema import RunRequest
from genoarch_training import load_demo_case
from handoff_helpers import example_input

EVIDENCE = "sha256:" + "a" * 64


def decision_parts():
    review = example_input()["review"]
    return DecisionRevision.model_validate(review["revision"]), Session.model_validate(review["session"]), review


def build(**changes):
    revision, session, review = decision_parts()
    args = {"case_id": "case_synth0001", "signoff_id": review["signoff_id"], "evidence": EVIDENCE, "wording": wording_digest(), **changes}
    return signoff_from_decision(
        changes.pop("revision", revision), changes.pop("session", session), **{k: v for k, v in args.items() if k not in ("revision", "session")}
    )


def test_a_decision_becomes_s17_records_with_the_two_hashes_apart():
    records = build()
    assert [r.signoff_id for r in records] == ["so_synth0001", "so_synth0001-2"] and all(isinstance(r, SignOff) for r in records)
    first, second = records
    assert first.decision == "rejected" and first.reason_code == "insufficient_evidence" and first.actor_type == "human_session" and first.status == "active"
    assert first.subject.id == "9-30000400-A-G" and first.subject.kind == "variant" and first.evidence_sha256 == EVIDENCE != first.wording_sha256
    assert first.wording_sha256 == wording_digest() and second.reviewer.account_id == "acct_synth0002" and second.decision == first.decision
    assert build(evidence="a" * 64)[0].evidence_sha256 == EVIDENCE  # a bare digest is accepted and written with its prefix


def test_the_live_state_in_the_report_depends_on_the_evidence_hash():
    result = run_example(example_input())
    variant = next(v for v in result["report"]["variants"] if v["variant_id"] == "9-30000400-A-G")
    assert variant["investigator_review"]["state"] == "live" and variant["investigator_review"]["decision"] == "rejected"
    tampered = copy.deepcopy(result["report_input"])
    s04 = next(e for e in tampered["envelopes"] if e["stage"] == "S04")
    next(v for v in s04["payload"]["variants"] if v["id"] == "9-30000400-A-G")["points"]["total"] = 9  # the evidence changed after the review
    from genoarch_report import build_report

    stale = build_report(tampered).model_dump(mode="json")
    assert next(v for v in stale["variants"] if v["variant_id"] == "9-30000400-A-G")["investigator_review"]["state"] == "stale"


@pytest.mark.parametrize(
    "changes, code",
    [
        ({"evidence": None}, "HR-SIGNOFF-HASH"),
        ({"wording": ""}, "HR-SIGNOFF-HASH"),
        ({"wording": EVIDENCE}, "HR-SIGNOFF-HASH"),  # one combined value cannot be both
        ({"evidence": "not a digest"}, "HR-SIGNOFF-HASH"),
        ({"session": Session(session_id="sess_x", kind="api_key")}, "HR-SIGNOFF-HUMAN"),
        ({"session": Session(session_id="sess_x", kind="automation")}, "HR-SIGNOFF-HUMAN"),
    ],
)
def test_a_record_is_refused_not_guessed(changes, code):
    with pytest.raises(HandoffRefusal) as caught:
        build(**changes)
    assert caught.value.code == code


def test_decision_word_reason_and_subject_tables_fail_closed():
    revision, session, review = decision_parts()
    base = revision.model_dump(mode="json")

    def make(**decision_changes):
        raw = copy.deepcopy(base)
        raw["decision"].update(decision_changes)
        return DecisionRevision.model_validate(raw)

    with pytest.raises(HandoffRefusal) as caught:
        build(revision=make(reason_code=None))
    assert caught.value.code == "HR-SIGNOFF-REASON"
    with pytest.raises(HandoffRefusal):
        build(revision=make(reason_code="duplicate_of_other_candidate"))  # no S17 counterpart, and none is invented
    with pytest.raises(HandoffRefusal) as caught:
        build(revision=make(subject={"gene": "GENEC", "variant": None}))
    assert caught.value.code == "HR-SIGNOFF-SUBJECT"
    with pytest.raises(HandoffRefusal) as caught:
        build(picks=DEFAULT_PICKS.replace(review_decision={"reject": "rejected"}), revision=make(decision="retain"))
    assert caught.value.code == "HR-SIGNOFF-DECISION"
    assert build(revision=make(decision="retain", reason_code="evidence_reviewed"))[0].decision == "candidate"
    assert build(revision=make(decision="unresolved", reason_code="segregation_pending"))[0].decision == "unknown"


def test_the_picks_change_what_is_built():
    assert len(build(picks=DEFAULT_PICKS.replace(second_read={"agree": "needs_second_review"}))) == 1  # the second read gives no second record
    revision, _, _ = decision_parts()
    raw = revision.model_dump(mode="json")
    raw["decision"]["second_read"]["verdict"] = "not_assessed"
    unread = DecisionRevision.model_validate(raw)
    assert len(build(revision=unread)) == 1 and len(build(revision=unread, picks=DEFAULT_PICKS.replace(second_read={"not_assessed": "live"}))) == 2
    assert build(picks=DEFAULT_PICKS.replace(signoff_reason={"evidence_insufficient": "other_no_text"}))[0].reason_code == "other_no_text"


def test_the_gate_stand_in_fails_closed():
    assert KNOWN_FLAGS == frozenset()
    assert can("case_x", "export", lambda case, flag: True) is False  # not in the registry
    assert can("case_x", "export") is False and can("case_x", "export", lambda case, flag: True, known={"export"}) is True
    assert can("case_x", "export", lambda case, flag: False, known={"export"}) is False
    with pytest.raises(HandoffRefusal) as caught:
        require("case_x", "export", lambda case, flag: True)
    assert caught.value.code == "HR-GATE-FLAG"
    assert [sharing_level(d) for d in ("self", "collaborator", "third_party_node")] == [0, 1, 2]
    assert [destination_for(sharing_level(d)) for d in ("self", "collaborator", "third_party_node")] == ["self", "collaborator", "third_party_node"]
    for bad in ("public", None):
        with pytest.raises(HandoffRefusal):
            sharing_level(bad)
    with pytest.raises(HandoffRefusal):
        destination_for(7)
    assert sharing_level("collaborator", DEFAULT_PICKS.replace(destination_level={"collaborator": 2})) == 2


# a stand-in text, joined at run time so that no scanner reads it as a credential
FAKE_VALUE = "SYNTH" + "ETIC-" + "not-" + "real"


def board_request():
    return {
        "governance_id": "gov_synth0001",
        "profile_hash": "b" * 64,
        "stages": ["s05_reconcile", "s07_omics"],
        "knowledge_asof": "2026-12-23",
        "ceiling_credits": 5,
        "byok": [{"resource_id": "alphagenome", "key": FAKE_VALUE}],
        "case_id": "case_synth0001",
        "alpha": 0.1,
        "asof_rule": "strict",
        "allow_approximate": False,
    }


def test_a_board_run_request_splits_and_the_secret_never_enters_a_record():
    request, side = split_run_request(board_request(), {"alphagenome": "alphagenome"})
    assert isinstance(request, RunRequest) and request.byok == ["alphagenome"] and request.stages == ["s05_reconcile", "s07_omics"]
    assert side == {"case_id": "case_synth0001", "asof_rule": "strict", "allow_approximate": False, "alpha": 0.1}
    assert FAKE_VALUE not in request.model_dump_json() and FAKE_VALUE not in repr(side)


def test_a_board_request_that_cannot_be_split_is_refused_without_echo():
    for board, providers in ((board_request(), {}), ({**board_request(), "governance_id": "SYNTH-GOV"}, {"alphagenome": "alphagenome"})):
        with pytest.raises(HandoffRefusal) as caught:
            split_run_request(board, providers)
        assert caught.value.code == "HR-RUN-SPLIT" and "SYNTH-GOV" not in str(caught.value)


def test_stage_labels_need_a_register_and_a_token_shape():
    registry = {"4c": "s04_variants", "6": "s06_mechanism"}
    assert stage_tokens(["4c", "6"], registry) == ["s04_variants", "s06_mechanism"]
    for labels, reg in ((["9"], registry), (["4c"], {"4c": "Not A Token"})):
        with pytest.raises(HandoffRefusal) as caught:
            stage_tokens(labels, reg)
        assert caught.value.code == "HR-STAGE-TOKEN"


def test_the_run_policy_hash_is_the_one_canonical_hash():
    policy = {"policy_name": "first name", "alpha": 0.1, "asof_rule": "strict"}
    assert run_policy_hash(policy) == policy_hash({**policy, "policy_name": "another name"}) and len(run_policy_hash(policy)) == 64
    assert run_policy_hash({**policy, "alpha": 0.05}) != run_policy_hash(policy)


def demo_files():
    return sorted((Path(genoarch_training.__file__).parent / "demo_cases").glob("demo_case_SYNTH-000?.synthetic.json"))


def test_the_three_shipped_demo_cases_pass_through_the_shared_model():
    files = demo_files()
    assert len(files) == 3
    for path in files:
        demo = load_demo_case(path)
        built = demo_case_view(demo)
        assert built["ids"]["case_id"] == demo_label_to_case_id(demo.case_id) and built["label"] == demo.case_id
        assert (
            built["view"]["spec_hash"] == built["case_spec"].spec_hash() and built["view"]["spec_hash"] != built["demo_spec_hash"]
        )  # two hashes, never conflated (IF02-128)
        assert built["view"] == case_view(built["case_spec"]) and "demo_spec_hash" not in built["view"]
    with pytest.raises(HandoffRefusal):
        demo_case_view(load_demo_case(files[0]), created_year=1800)


@pytest.mark.parametrize("label", ["SYNTH-12", "synth-0001", "case_synth0001", "SYNTH-00001", None])
def test_a_demo_label_has_one_shape(label):
    with pytest.raises(HandoffRefusal):
        demo_label_to_case_id(label)
