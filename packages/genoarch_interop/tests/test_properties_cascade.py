"""Property tests for the cascade: whatever the stage records, an export is never more positive than its source (SF4 section 5)."""

import copy

from genoarch_interop import abstention as ab
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

SETTINGS = settings(max_examples=200, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
NAMES = ["phenotype_rank", "variant_prioritise", "pathogenicity", "reconcile", "routing", "report", "target_assess"]
ANSWER_WORDS = ["SUCCEEDED", "complete", "partial", "answered", "completed", "proceed", "pass", "ranked"]
ABSTAIN_WORDS = ["ABSTAINED", "abstain"]
OTHER_WORDS = ["SKIPPED", "FAILED", "BLOCKED", "cancelled"]
ABSTENTION = {"code": "NO_EVIDENCE", "message": "no usable evidence", "resolves_with": [{"action": "supply_annotations"}]}
DENIAL = {"code": "licence_forbids", "detail": "not licensed"}
HASH = st.text(alphabet="0123456789abcdef", min_size=64, max_size=64)
LEDGER = st.one_of(
    st.none(), st.fixed_dictionaries({"guarantee": st.sampled_from(ab.GUARANTEES), "n_cal": st.integers(0, 10000), "alpha_spent": st.floats(0, 1)})
)


@st.composite
def record(draw, name):
    kind = draw(st.sampled_from(["answer", "abstain", "denied", "other"]))
    item = {"stage": name, "ledger": draw(LEDGER)}
    if kind == "answer":
        item.update(
            status=draw(st.sampled_from(ANSWER_WORDS)), output_hash=draw(HASH), item_abstentions=draw(st.sampled_from([None, [{"code": "NO_EVIDENCE"}]]))
        )
    elif kind == "abstain":
        item.update(status=draw(st.sampled_from(ABSTAIN_WORDS)), abstention=ABSTENTION)
    elif kind == "denied":
        item.update(status="DENIED", denial=DENIAL)
    else:
        item.update(status=draw(st.sampled_from(OTHER_WORDS)), abstention=draw(st.sampled_from([None, ABSTENTION])))
    return {k: v for k, v in item.items() if v is not None}


@st.composite
def stages(draw):
    names = draw(st.lists(st.sampled_from(NAMES), min_size=1, max_size=6, unique=True))
    return [draw(record(n)) for n in names]


@SETTINGS
@given(stages())
def test_an_export_never_breaks_the_cascade(source):
    exported = ab.export_stage_entries(source)
    assert ab.check_cascade(source, exported.entries) == []
    assert [e["stage"] for e in exported.entries] == [r["stage"] for r in source]
    for entry, record_ in zip(exported.entries, source):
        mapped = ab.normalise_status(record_["status"])
        if mapped.status.value != "SUCCEEDED":
            assert "result_ref" not in entry and "completeness" not in entry
        if mapped.status.value == "ABSTAINED":
            assert entry["abstention"]["reason"] == "no_evidence_found"


@SETTINGS
@given(stages())
def test_raising_any_non_answer_to_a_complete_answer_is_always_flagged(source):
    exported = [dict(e) for e in ab.export_stage_entries(source).entries]
    raised = set()
    for entry, record_ in zip(exported, source):
        mapped = ab.normalise_status(record_["status"])
        if mapped.status.value != "SUCCEEDED" or mapped.completeness == "partial" or record_.get("item_abstentions"):
            entry.update(status="SUCCEEDED", completeness="complete")
            raised.add(record_["stage"])
    flagged = ab.check_cascade(source, exported)
    assert {f.split()[1] for f in flagged if f.startswith(("CASCADE_STATUS_UP", "CASCADE_COMPLETENESS_UP"))} == raised


@SETTINGS
@given(stages())
def test_lowering_a_status_is_never_a_violation(source):
    exported = [dict(e) for e in ab.export_stage_entries(source).entries]
    for entry in exported:
        entry.update(status="FAILED")
        entry.pop("completeness", None)
        entry.pop("result_ref", None)
    flagged = ab.check_cascade(source, exported)
    assert not [f for f in flagged if f.startswith(("CASCADE_STATUS_UP", "CASCADE_PAYLOAD", "CASCADE_COMPLETENESS_UP", "CASCADE_ENTRY"))]


@SETTINGS
@given(stages())
def test_the_export_is_deterministic_and_does_not_change_its_input(source):
    before = copy.deepcopy(source)
    first = ab.export_stage_entries(source)
    second = ab.export_stage_entries(copy.deepcopy(source))
    assert source == before and first.entries == second.entries and ab.entries_hash(first.entries) == ab.entries_hash(second.entries)


@SETTINGS
@given(
    st.sampled_from(["SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED", "BLOCKED", "DENIED", "CANCELLED"]),
    st.sampled_from([None, "complete", "partial"]),
    st.sampled_from(["SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED", "BLOCKED", "DENIED", "CANCELLED"]),
    st.sampled_from([None, "complete", "partial"]),
)
def test_positivity_is_a_consistent_order(a, ca, b, cb):
    pa, pb = ab.positivity(a, ca), ab.positivity(b, cb)
    assert (pa > pb) == (pb < pa) and (pa == pb) == (pb == pa)
    assert ab.positivity("SUCCEEDED", "complete") >= pa and ab.positivity("FAILED") <= pa
