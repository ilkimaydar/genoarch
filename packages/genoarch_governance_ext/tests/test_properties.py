"""Property tests (hypothesis, derandomised by conftest): the rules hold for generated inputs, not only the hand-picked ones."""

from __future__ import annotations

from datetime import timedelta

import genoarch_gov as gov
from genoarch_governance_ext import (
    ACCESS_ACTIONS,
    CODES,
    PRINCIPALS,
    AuditChain,
    Context,
    MemoryStore,
    amend_record,
    check_store,
    decide,
    effective_days,
    purge_case,
    refine_code,
    start_timer,
    verify_rows,
)
from genoarch_governance_ext.access_matrix import oracle
from genoarch_governance_ext.classes import ITEM_CLASS
from genoarch_governance_ext.purge import PURGE_STORE_NAMES
from hypothesis import given, settings
from hypothesis import strategies as st

from tests._helpers import HUMAN, NOW, SCRIPT, c1

FEW = settings(max_examples=40, deadline=None)


@FEW
@given(record_days=st.integers(1, 4000), class_days=st.integers(1, 4000), cap=st.one_of(st.none(), st.integers(1, 4000)), model=st.sampled_from(["a", "b"]))
def test_effective_days_is_the_least_limit(record_days, class_days, cap, model):
    value = effective_days(record_days, class_days, tier_cap_days=cap, retention_model=model)
    limits = [record_days, class_days] + ([cap] if cap is not None else []) + ([30] if model == "b" else [])
    assert value == min(limits) and value in limits


@FEW
@given(cap=st.integers(1, 400))
def test_a_timer_exists_only_for_a_ttl_the_gate_allows_and_never_for_one_day_more(cap):
    timer = start_timer(c1(), "real_case_30d", NOW, tier_cap_days=cap)
    assert timer.effective_days == min(30, cap)
    allowed = gov.check(c1(), "persistence", {"where": "server", "ttl_days": timer.effective_days, "tier_cap_days": cap}, now=NOW).allowed
    one_more = gov.check(c1(), "persistence", {"where": "server", "ttl_days": 31, "tier_cap_days": cap}, now=NOW).allowed
    assert allowed and not one_more and timer.expires_at == NOW + timedelta(days=timer.effective_days)


@FEW
@given(count=st.integers(2, 12), edits=st.data())
def test_any_single_edit_of_a_stored_row_is_found_at_that_row(count, edits):
    chain = AuditChain(lambda: NOW)
    for i in range(count):
        chain.append(
            actor_type="user", actor_id="usr_synth00001", action="case.view", object_type="case", object_id="c-%d" % i, outcome="allowed", request_id="r-%d" % i
        )
    rows = chain.rows()
    index = edits.draw(st.integers(0, count - 1))
    field = edits.draw(st.sampled_from(["actor_id", "object_id", "outcome", "request_id"]))
    rows[index][field] = "denied" if field == "outcome" else "zz-changed"
    assert (rows[index]["seq"], "content") in {(s, c) for s, c, _m in verify_rows(rows)}


@FEW
@given(extra=st.lists(st.sampled_from(["uniprot", "string", "reactome", "alphafold"]), max_size=3, unique=True))
def test_a_widening_needs_a_human_attestation_and_a_narrowing_does_not(extra):
    def widen(body):
        body["processors_allowed"] = [*body["processors_allowed"], *extra]

    by_script = amend_record(c1(), widen, session=SCRIPT, now=NOW, attestation_id="att_synth00009", ethics_ref="SYNTH-EXEMPT-0002", jurisdiction="US")
    by_human = amend_record(c1(), widen, session=HUMAN, now=NOW, attestation_id="att_synth00009", ethics_ref="SYNTH-EXEMPT-0002", jurisdiction="US")
    assert (by_script.record is None) == bool(extra)
    assert by_human.record is not None and by_human.attestation_added == bool(extra)


@FEW
@given(
    principal=st.sampled_from(sorted(PRINCIPALS)),
    action=st.sampled_from([r["action"] for r in ACCESS_ACTIONS]),
    aal=st.sampled_from([1, 2]),
    human=st.booleans(),
    expired=st.booleans(),
    break_glass=st.booleans(),
    purged=st.booleans(),
)
def test_decisions_agree_with_the_oracle_and_use_the_published_codes(principal, action, aal, human, expired, break_glass, purged):
    ctx = Context(aal=aal, human=human, expired=expired, break_glass=break_glass, purged=purged)
    allowed, code = decide(principal, action, ctx)
    assert allowed == oracle(principal, action, ctx)
    assert (refine_code(principal, action, code) in CODES) and (allowed == (code == "ok"))


@FEW
@given(kind=st.text(max_size=12), where=st.text(max_size=12), ttl=st.one_of(st.none(), st.integers(-5, 4000)))
def test_check_store_never_raises_and_allows_only_classified_kinds(kind, where, ttl):
    decision = check_store(kind, where, ttl_days=ttl)
    assert (not decision.allowed) or kind in ITEM_CLASS


@FEW
@given(failing=st.sets(st.sampled_from(PURGE_STORE_NAMES), max_size=4))
def test_a_purge_is_all_or_nothing_for_the_receipt(failing):
    stores = [MemoryStore(name, {"case_synth00002": 1}) for name in PURGE_STORE_NAMES]
    for store in stores:
        store.fail = store.name in failing
    outcome = purge_case("case_synth00002", stores, now=NOW, audit=AuditChain(lambda: NOW), request_id="req-1", receipt_id="rcpt_synth0001")
    assert (outcome.status == "purged") == (not failing) and (outcome.receipt is not None) == (not failing)
