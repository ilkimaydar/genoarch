"""Property tests of the verdict rules. The oracle below is written from the SL10 text, not from `rules.py`."""
from __future__ import annotations

from genoarch_qa import engine, rules
from genoarch_qa.engine import Measurement
from genoarch_qa.models import GateVerdict, GoldenDiff
from genoarch_qa.registry import Criterion
from hypothesis import given
from hypothesis import strategies as st

LEGAL = {
    "blocker": [("PASS", None), ("FAIL", None), ("NOT_RUN", "NOT_RUN"), ("NOT_RUN", "PIN_DRIFT"), ("NOT_RUN", "OWNER_INPUT_MISSING"),
                ("NOT_RUN", "LEAKAGE_UNSTRATIFIED"), ("NOT_RUN", "SNAPSHOT_UNAPPROVED"), ("BLOCKED", "LABELS_UNOBTAINABLE")],
    "fail_closed": [("PASS", None), ("FALLBACK", None), ("FAIL", None), ("NOT_RUN", "NOT_RUN"), ("NOT_RUN", "PIN_DRIFT"), ("BLOCKED", "LABELS_UNOBTAINABLE")],
    "blocked_allowed": [("PASS", None), ("FAIL", None), ("BLOCKED", "LABELS_UNOBTAINABLE"), ("NOT_RUN", "NOT_RUN"), ("NOT_RUN", "PIN_DRIFT")],
    "report_only": [("REPORTED", None), ("NOT_RUN", "NOT_RUN"), ("NOT_RUN", "PIN_DRIFT")],
}
# A hand-written severity per (class, status, reason): 0 releases, 1 abstains, 2 holds. Independent of rules.row_level.
SEVERITY = {
    "blocker": {("PASS", None): 0, ("FAIL", None): 2, ("BLOCKED", "LABELS_UNOBTAINABLE"): 1},
    "fail_closed": {("PASS", None): 0, ("FALLBACK", None): 0, ("FAIL", None): 2, ("BLOCKED", "LABELS_UNOBTAINABLE"): 1},
    "blocked_allowed": {("PASS", None): 0, ("BLOCKED", "LABELS_UNOBTAINABLE"): 0, ("FAIL", None): 2},
    "report_only": {("REPORTED", None): 0, ("NOT_RUN", "NOT_RUN"): 0, ("NOT_RUN", "PIN_DRIFT"): 1},
}


def severity(cls: str, status: str, reason):
    if (status, reason) in SEVERITY[cls]:
        return SEVERITY[cls][(status, reason)]
    return 1  # every other NOT_RUN of a gating class abstains


def oracle(rows, unattributed):
    level = 2 if unattributed else 0
    for cls, status, reason in rows:
        level = max(level, severity(cls, status, reason))
    return ("RELEASE", "ABSTAINED_NO_DECISION", "HOLD")[level]


@st.composite
def row_tuples(draw):
    cls = draw(st.sampled_from(sorted(LEGAL)))
    status, reason = draw(st.sampled_from(LEGAL[cls]))
    return cls, status, reason


rows_strategy = st.lists(row_tuples(), min_size=0, max_size=12)


@given(rows_strategy, st.integers(min_value=0, max_value=3))
def test_decide_equals_the_oracle(rows, unattributed):
    assert rules.decide(rows, unattributed) == oracle(rows, unattributed)


@given(rows_strategy, st.integers(min_value=0, max_value=3), st.randoms(use_true_random=False))
def test_row_order_does_not_matter(rows, unattributed, rnd):
    shuffled = list(rows)
    rnd.shuffle(shuffled)
    assert rules.decide(shuffled, unattributed) == rules.decide(rows, unattributed)


@given(st.lists(row_tuples(), min_size=1, max_size=12), st.data(), st.integers(min_value=0, max_value=2))
def test_a_worse_status_never_improves_the_verdict(rows, data, unattributed):
    """The monotone property: changing one row to a status of higher severity never lowers the verdict."""
    index = data.draw(st.integers(min_value=0, max_value=len(rows) - 1))
    cls, status, reason = rows[index]
    new_status, new_reason = data.draw(st.sampled_from(LEGAL[cls]))
    if severity(cls, new_status, new_reason) < severity(cls, status, reason):
        return
    changed = list(rows)
    changed[index] = (cls, new_status, new_reason)
    assert rules.verdict_rank(rules.decide(changed, unattributed)) >= rules.verdict_rank(rules.decide(rows, unattributed))


@given(rows_strategy)
def test_pass_to_any_worse_status_never_improves(rows):
    base = rules.verdict_rank(rules.decide(rows))
    for cls in LEGAL:
        for status, reason in LEGAL[cls]:
            if severity(cls, status, reason) >= 1:
                assert rules.verdict_rank(rules.decide(rows + [(cls, status, reason)])) >= base


@given(rows_strategy)
def test_an_unattributed_change_always_holds(rows):
    assert rules.decide(rows, 1) == "HOLD"


@given(rows_strategy, st.sampled_from(["blocker", "fail_closed", "blocked_allowed"]))
def test_a_failing_gating_row_always_holds(rows, cls):
    assert rules.decide(rows + [(cls, "FAIL", None)]) == "HOLD"


@given(rows_strategy)
def test_adding_a_passing_blocker_changes_nothing(rows):
    assert rules.decide(rows + [("blocker", "PASS", None)]) == rules.decide(rows)


@given(rows_strategy)
def test_release_means_no_row_stops_it(rows):
    if rules.decide(rows) == "RELEASE":
        assert all(severity(c, s, r) == 0 for c, s, r in rows)


@given(rows_strategy, st.integers(min_value=0, max_value=2))
def test_engine_verdicts_always_validate(rows, unattributed):
    """Any legal rows through `build_verdict` give a document that passes every GV rule, including the exact message."""
    criteria = [Criterion.model_validate({"criterion_id": f"C-{i}", "stage": "S01", "target": "R1", "class": cls, "alpha": None,
                                          "threshold_ref": {"spec": "S01", "section": "8", "text": "invented"}, "threshold_status": "SET",
                                          "threshold_basis": None, "id_source": "spec", "test_exists": True, "class_basis": "invented"})
                for i, (cls, _, _) in enumerate(rows)]
    pins = {"hpo": "x"}
    measurements = [Measurement(criterion_id=f"C-{i}", status=s, measured=None if s in ("NOT_RUN", "BLOCKED") else "ok", reason_code=r, pins=pins)
                    for i, (_, s, r) in enumerate(rows)]
    built = engine.assemble_rows(criteria, measurements, pins)
    if not built:
        return
    diff = GoldenDiff(identical=0, changed_attributed=0, changed_unattributed=unattributed)
    verdict = engine.build_verdict("R1-x", "R1", pins, built, diff)
    assert GateVerdict.model_validate(verdict.model_dump(mode="json", by_alias=True)) == verdict
    assert (verdict.message is not None) == (verdict.verdict == "ABSTAINED_NO_DECISION")
    assert verdict.verdict == oracle(rows, unattributed)
