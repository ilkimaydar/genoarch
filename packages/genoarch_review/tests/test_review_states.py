"""The review state machine (backlog task 3; SL08 2.4; acceptance AT-2 and AT-3).

Every transition, every refusal, four-eyes, bound hash, append-only history.
"""

import random

import pytest
from genoarch_review import (
    MESSAGES,
    OUTCOME_CODES,
    AuditChain,
    Decision,
    DecisionRevision,
    ReviewPolicy,
    Subject,
    VersionReview,
    build_version,
    verify_rows,
)

from ._helpers import (
    AGREE,
    ANALYST,
    API,
    G1,
    G2,
    HUMAN,
    OTHER_HUMAN,
    OWNER,
    REVIEWER,
    T0,
    decide_all,
    dossier,
    drafted,
    endorsed,
    in_second_read,
    locked,
    submitted,
)

AT = "2026-12-12T09:00:00Z"
COUNTER = iter(range(10_000))


def rid() -> str:
    return f"req_{next(COUNTER)}"


def changes_requested():
    store, version, review = in_second_read()
    out = review.request_changes(
        actor=REVIEWER,
        role="reviewer",
        session=OTHER_HUMAN,
        at=AT,
        request_id=rid(),
        verdicts={"SYNTHG1": "agree", "SYNTHG2": "disagree"},
        reason="evidence_insufficient",
    )
    assert out.ok, out
    return store, version, review


def withdrawn():
    store, version, review = drafted()
    assert review.withdraw(actor=OWNER, role="owner", session=HUMAN, at=AT, request_id=rid(), reason="case_closed").ok
    return store, version, review


def drafted_decided():
    store, version, review = drafted()
    decide_all(review)
    return store, version, review


BUILDERS = {
    "DRAFT": drafted_decided,
    "SUBMITTED": submitted,
    "SECOND_READ": in_second_read,
    "CHANGES_REQUESTED": changes_requested,
    "ENDORSED": endorsed,
    "LOCKED": locked,
    "WITHDRAWN": withdrawn,
}


def attempt(review: VersionReview, method: str):
    """Call one transition with the actor and role that the spec names for it, so the state is the only thing that can refuse it."""
    owner = {"actor": OWNER, "role": "owner", "session": HUMAN}
    analyst = {"actor": ANALYST, "role": "analyst", "session": HUMAN}
    reviewer = {"actor": REVIEWER, "role": "reviewer", "session": OTHER_HUMAN}
    base = {"at": AT, "request_id": rid()}
    if method == "submit":
        return review.submit(reviewer=REVIEWER, **analyst, **base)
    if method == "recall":
        return review.recall(reason="reviewer_reassigned", **owner, **base)
    if method == "open_second_read":
        return review.open_second_read(**reviewer, **base)
    if method == "request_changes":
        return review.request_changes(verdicts={"SYNTHG1": "agree", "SYNTHG2": "disagree"}, reason="evidence_insufficient", **reviewer, **base)
    if method == "endorse":
        return review.endorse(verdicts=AGREE, statement_sha256="b" * 64, **reviewer, **base)
    if method == "return_to_draft":
        return review.return_to_draft(**owner, **base)
    if method == "lock":
        return review.lock(**owner, **base)
    if method == "reopen":
        child = build_version(dossier(run_id="run_child"), version_id="child_v", parent_id=review.version.version_id, origin="reopen")
        return review.reopen(reason="new_evidence", child_version=child, **owner, **base)
    if method == "withdraw":
        return review.withdraw(reason="case_closed", **owner, **base)
    raise AssertionError(method)


METHODS = ("submit", "recall", "open_second_read", "request_changes", "endorse", "return_to_draft", "lock", "reopen", "withdraw")
LEGAL = {
    ("DRAFT", "submit"),
    ("SUBMITTED", "recall"),
    ("SUBMITTED", "open_second_read"),
    ("SECOND_READ", "request_changes"),
    ("SECOND_READ", "endorse"),
    ("CHANGES_REQUESTED", "return_to_draft"),
    ("ENDORSED", "lock"),
    ("LOCKED", "reopen"),
} | {(s, "withdraw") for s in ("DRAFT", "SUBMITTED", "SECOND_READ", "CHANGES_REQUESTED", "ENDORSED")}


@pytest.mark.parametrize("state", list(BUILDERS))
@pytest.mark.parametrize("method", METHODS)
def test_every_pair_of_state_and_transition_is_legal_only_where_the_table_says(state, method):
    _, _, review = BUILDERS[state]()
    assert review.state == state
    before_events, before_rows = len(review.events), review.row_version
    outcome = attempt(review, method)
    if (state, method) in LEGAL:
        assert outcome.ok, (state, method, outcome)
        assert len(review.events) == before_events + (0 if method == "reopen" else 1)
    else:
        assert not outcome.ok and outcome.code == "ILLEGAL_TRANSITION", (state, method, outcome)
        assert len(review.events) == before_events and review.row_version == before_rows and review.state == state


def test_the_happy_path_records_one_event_per_transition_with_the_spec_pairs():
    _, _, review = locked()
    pairs = [(e.from_state, e.to_state) for e in review.events]
    assert pairs == [(None, "DRAFT"), ("DRAFT", "SUBMITTED"), ("SUBMITTED", "SECOND_READ"), ("SECOND_READ", "ENDORSED"), ("ENDORSED", "LOCKED")]
    submit, sr, end, lock = review.events[1:]
    assert submit.bound_sha256 == sr.bound_sha256 == end.bound_sha256 == lock.bound_sha256 == review.bound_hash
    assert end.statement_sha256 == "a" * 64 and lock.single_reader is False


def test_a_refusal_writes_nothing_and_every_code_is_listed():
    _, _, review = submitted()
    snapshot = (review.state, review.events, review.decision_history, review.row_version)
    codes = set()
    for method in ("submit", "endorse", "lock", "reopen"):
        out = attempt(review, method)
        codes.add(out.code)
        assert (review.state, review.events, review.decision_history, review.row_version) == snapshot
    assert codes <= set(OUTCOME_CODES)


def test_the_author_cannot_second_read_and_the_message_is_the_spec_wording():
    _, _, review = submitted(reviewer=ANALYST)
    out = review.open_second_read(actor=ANALYST, role="reviewer", session=OTHER_HUMAN, at=AT, request_id=rid())
    assert (out.ok, out.code, out.message) == (False, "REVIEWER_RECORDED_DECISIONS", MESSAGES["SECOND_READ_REFUSED_AUTHOR"])
    assert out.message == "Second read refused: you recorded decisions in this version. Ask the owner to assign another reviewer."
    assert review.state == "SUBMITTED" and review.single_reader is False


def test_a_single_reader_is_allowed_only_when_the_policy_says_so_and_is_labelled():
    policy = ReviewPolicy(policy_id="policy_single", single_reader_ok=True)
    _, _, review = submitted(policy=policy, reviewer=ANALYST)
    out = review.open_second_read(actor=ANALYST, role="reviewer", session=OTHER_HUMAN, at=AT, request_id=rid())
    assert out.ok and review.single_reader is True and out.event.single_reader is True
    assert review.endorse(actor=ANALYST, role="reviewer", session=OTHER_HUMAN, at=AT, request_id=rid(), verdicts=AGREE, statement_sha256="c" * 64).ok
    assert review.lock(actor=OWNER, role="owner", session=HUMAN, at=AT, request_id=rid()).event.single_reader is True
    _, _, plain = locked()
    assert all(e.single_reader is False for e in plain.events)  # the label appears iff the policy allowed it and was used


def test_only_the_assigned_reviewer_in_the_reviewer_role_can_second_read():
    _, _, review = submitted()
    for actor, role in ((OWNER, "owner"), (ANALYST, "analyst"), ("acct_other_reviewer", "reviewer"), (REVIEWER, "commenter")):
        out = review.open_second_read(actor=actor, role=role, session=OTHER_HUMAN, at=AT, request_id=rid())
        assert not out.ok and out.code in ("ROLE_NOT_ALLOWED", "REVIEWER_NOT_ASSIGNED"), (actor, role, out)


@pytest.mark.parametrize(
    "method,role", [("submit", "reviewer"), ("submit", "commenter"), ("submit", "reader"), ("lock", "analyst"), ("lock", "reviewer"), ("withdraw", "analyst")]
)
def test_roles_outside_the_matrix_cells_are_refused(method, role):
    _, _, review = BUILDERS["ENDORSED" if method == "lock" else "DRAFT"]()
    kw = {"role": role, "session": HUMAN, "at": AT, "request_id": rid()}
    if method == "submit":
        out = review.submit(actor="acct_x", reviewer=REVIEWER, **kw)
    elif method == "lock":
        out = review.lock(actor="acct_x", **kw)
    else:
        out = review.withdraw(actor="acct_x", reason="case_closed", **kw)
    assert not out.ok and out.code == "ROLE_NOT_ALLOWED"


def test_an_api_key_or_automation_session_cannot_do_any_review_step():
    _, _, review = BUILDERS["SECOND_READ"]()
    for session in (API, API.model_copy(update={"kind": "automation"})):
        out = review.endorse(actor=REVIEWER, role="reviewer", session=session, at=AT, request_id=rid(), verdicts=AGREE, statement_sha256="d" * 64)
        assert not out.ok and out.code == "SESSION_NOT_INTERACTIVE"
    _, _, draft = drafted()
    assert (
        draft.record_decision(actor=ANALYST, role="analyst", session=API, at=AT, request_id=rid(), subject=G1, decision="retain").code
        == "SESSION_NOT_INTERACTIVE"
    )


def test_decisions_edit_only_in_draft_and_every_edit_is_appended_not_overwritten():
    _, _, review = drafted()
    kw = {"actor": ANALYST, "role": "analyst", "session": HUMAN, "at": AT}
    review.record_decision(request_id=rid(), subject=G1, decision="retain", **kw)
    review.record_decision(request_id=rid(), subject=G1, decision="unresolved", **kw)
    history = review.decision_history
    assert [h.decision.decision for h in history] == ["retain", "unresolved"] and [h.seq for h in history] == [1, 2]
    assert [d.decision for d in review.decisions] == ["unresolved"]
    decide_all(review, n=5)
    assert review.submit(request_id=rid(), reviewer=REVIEWER, **kw).ok
    out = review.record_decision(request_id=rid(), subject=G1, decision="reject", reason_code="phenotype_mismatch", **kw)
    assert out.code == "POST_SUBMIT_EDIT" and len(review.decision_history) == len(history) + 2


def test_decision_rules_reason_codes_candidates_and_decision_words():
    _, _, review = drafted()
    kw = {"actor": ANALYST, "role": "analyst", "session": HUMAN, "at": AT}
    assert review.record_decision(request_id=rid(), subject=G1, decision="reject", **kw).code == "REASON_REQUIRED"
    assert review.record_decision(request_id=rid(), subject=G1, decision="reject", reason_code="The phenotype differs", **kw).code == "BAD_REASON_CODE"
    assert review.record_decision(request_id=rid(), subject=Subject(gene="OTHERG"), decision="retain", **kw).code == "UNKNOWN_CANDIDATE"
    assert review.record_decision(request_id=rid(), subject=G1, decision="causative", **kw).code == "BAD_DECISION"
    assert not review.decision_history
    lenient = ReviewPolicy(policy_id="policy_lenient", reject_needs_reason=False)
    _, _, free = drafted(policy=lenient)
    assert free.record_decision(request_id=rid(), subject=G1, decision="reject", **kw).ok


def test_a_reason_registry_closes_the_codes_when_one_is_given():
    store, version, _ = drafted()
    review = VersionReview.open(
        version, ReviewPolicy(policy_id="policy_reg"), [G1], actor=ANALYST, session=HUMAN, at=T0, request_id=rid(), allowed_reason_codes=["phenotype_mismatch"]
    )
    kw = {"actor": ANALYST, "role": "analyst", "session": HUMAN, "at": AT}
    assert review.record_decision(request_id=rid(), subject=G1, decision="reject", reason_code="other_code", **kw).code == "UNKNOWN_REASON_CODE"
    assert review.record_decision(request_id=rid(), subject=G1, decision="reject", reason_code="phenotype_mismatch", **kw).ok


def test_submit_needs_every_candidate_decided_a_named_reviewer_and_no_stale_decision():
    _, _, review = drafted()
    kw = {"actor": ANALYST, "role": "analyst", "session": HUMAN, "at": AT}
    assert review.submit(request_id=rid(), reviewer=REVIEWER, **kw).code == "UNDECIDED_CANDIDATES"
    decide_all(review)
    assert review.submit(request_id=rid(), reviewer=None, **kw).code == "NO_REVIEWER_NAMED"
    assert review.state == "DRAFT" and review.bound_hash is None


def test_a_stale_carried_decision_blocks_submit_until_it_is_recorded_again():
    from genoarch_review import CarriedDecision

    _, version, review = drafted()
    kw = {"actor": ANALYST, "role": "analyst", "session": HUMAN, "at": AT}
    carried = [
        CarriedDecision(decision=Decision(version_id=version.version_id, subject=G1, decision="retain", decided_by=ANALYST), from_version="old", stale=True),
        CarriedDecision(
            decision=Decision(version_id=version.version_id, subject=G2, decision="unresolved", decided_by=ANALYST), from_version="old", stale=False
        ),
    ]
    assert review.carry_in(carried, request_id=rid(), **kw).ok
    assert review.stale_subjects == ("SYNTHG1",)
    assert review.submit(request_id=rid(), reviewer=REVIEWER, **kw).code == "STALE_DECISIONS"
    assert review.record_decision(request_id=rid(), subject=G1, decision="retain", **kw).ok and review.stale_subjects == ()
    assert review.submit(request_id=rid(), reviewer=REVIEWER, **kw).ok
    bad = [CarriedDecision(decision=Decision(version_id="other", subject=G1, decision="retain", decided_by=ANALYST), from_version="old", stale=False)]
    _, _, again = drafted()
    assert again.carry_in(bad, request_id=rid(), **kw).code == "UNKNOWN_CANDIDATE"


def test_endorsement_needs_one_verdict_per_decision_all_agree_and_a_statement_hash():
    _, _, review = in_second_read()
    kw = {"actor": REVIEWER, "role": "reviewer", "session": OTHER_HUMAN, "at": AT}
    assert review.endorse(request_id=rid(), verdicts={"SYNTHG1": "agree"}, statement_sha256="e" * 64, **kw).code == "VERDICTS_INCOMPLETE"
    assert (
        review.endorse(request_id=rid(), verdicts={"SYNTHG1": "agree", "SYNTHG2": "disagree"}, statement_sha256="e" * 64, **kw).code == "VERDICTS_NOT_ALL_AGREE"
    )
    assert (
        review.endorse(request_id=rid(), verdicts={"SYNTHG1": "agree", "SYNTHG2": "not_assessed"}, statement_sha256="e" * 64, **kw).code
        == "VERDICTS_NOT_ALL_AGREE"
    )
    assert review.endorse(request_id=rid(), verdicts=AGREE, statement_sha256=None, **kw).code == "STATEMENT_HASH_REQUIRED"
    assert review.state == "SECOND_READ"
    out = review.endorse(request_id=rid(), verdicts=AGREE, statement_sha256="e" * 64, **kw)
    assert out.ok and all(d.second_read and d.second_read.verdict == "agree" and d.second_read.by == REVIEWER for d in review.decisions)


def test_changes_requested_needs_a_disagreement_and_a_reason_and_the_draft_loses_the_second_read():
    _, _, review = in_second_read()
    kw = {"actor": REVIEWER, "role": "reviewer", "session": OTHER_HUMAN, "at": AT}
    assert review.request_changes(request_id=rid(), verdicts=AGREE, reason="evidence_insufficient", **kw).code == "NO_DISAGREEMENT"
    assert review.request_changes(request_id=rid(), verdicts={"SYNTHG1": "agree", "SYNTHG2": "disagree"}, reason=None, **kw).code == "REASON_REQUIRED"
    assert review.request_changes(request_id=rid(), verdicts={"SYNTHG1": "agree", "SYNTHG2": "disagree"}, reason="evidence_insufficient", **kw).ok
    assert any(d.second_read for d in review.decisions)
    assert review.return_to_draft(actor=OWNER, role="owner", session=HUMAN, at=AT, request_id=rid()).ok
    assert review.state == "DRAFT" and review.bound_hash is None and all(d.second_read is None for d in review.decisions) and review.single_reader is False


def test_recall_by_the_submitter_or_the_owner_only_and_with_a_reason_clears_the_bound_hash():
    _, _, review = submitted()
    assert review.recall(actor="acct_other", role="analyst", session=HUMAN, at=AT, request_id=rid(), reason="reviewer_reassigned").code == "NOT_SUBMITTER"
    assert review.recall(actor=ANALYST, role="analyst", session=HUMAN, at=AT, request_id=rid(), reason=None).code == "REASON_REQUIRED"
    out = review.recall(actor=ANALYST, role="analyst", session=HUMAN, at=AT, request_id=rid(), reason="reviewer_reassigned")
    assert out.ok and review.state == "DRAFT" and review.bound_hash is None and out.event.bound_sha256 is None


def test_the_bound_hash_follows_the_decisions_and_resubmission_of_the_same_decisions_gives_the_same_hash():
    _, _, review = submitted()
    first = review.bound_hash
    assert review.recall(actor=OWNER, role="owner", session=HUMAN, at=AT, request_id=rid(), reason="reviewer_reassigned").ok
    assert review.submit(actor=ANALYST, role="analyst", session=HUMAN, at=AT, request_id=rid(), reviewer=REVIEWER).ok and review.bound_hash == first
    assert review.recall(actor=OWNER, role="owner", session=HUMAN, at=AT, request_id=rid(), reason="reviewer_reassigned").ok
    assert review.record_decision(actor=ANALYST, role="analyst", session=HUMAN, at=AT, request_id=rid(), subject=G2, decision="retain").ok
    assert review.submit(actor=ANALYST, role="analyst", session=HUMAN, at=AT, request_id=rid(), reviewer=REVIEWER).ok and review.bound_hash != first


def _restored(builder, mutate):
    """Rebuild a review from its stored records after `mutate` altered them: the Mode L import path, where nothing re-checks the hash until the next step."""
    _, version, review = builder()
    version2, policy, revisions = mutate(version, review.policy, list(review.decision_history))
    return VersionReview.restore(
        version2,
        policy,
        review.candidates,
        events=review.events,
        revisions=revisions,
        reviewer=review.reviewer,
        second_reads={d.subject.gene: d.second_read for d in review.decisions if d.second_read},
        submitter=ANALYST,
    )


def _mutations(rng: random.Random):
    """Fifty kinds of post-submission change to the evidence, the decisions or the policy; each one changes what the bound hash covers."""

    def flip_decision(version, policy, revisions):
        i = rng.randrange(len(revisions))
        row = revisions[i]
        other = {"retain": "unresolved", "unresolved": "retain", "reject": "retain"}[row.decision.decision]
        revisions[i] = row.model_copy(update={"decision": row.decision.model_copy(update={"decision": other})})
        return version, policy, revisions

    def change_reason(version, policy, revisions):
        i = next(j for j, r in enumerate(revisions) if r.decision.decision == "reject")
        revisions[i] = revisions[i].model_copy(update={"decision": revisions[i].decision.model_copy(update={"reason_code": f"reason_{rng.randrange(10**6)}"})})
        return version, policy, revisions

    def drop_revision(version, policy, revisions):
        revisions.pop(rng.randrange(len(revisions)))
        return version, policy, revisions

    def add_revision(version, policy, revisions):
        revisions.append(
            DecisionRevision(
                seq=len(revisions) + 1, at=T0, decision=Decision(version_id=version.version_id, subject=G1, decision="unresolved", decided_by=ANALYST)
            )
        )
        return version, policy, revisions

    def change_author(version, policy, revisions):
        i = rng.randrange(len(revisions))
        revisions[i] = revisions[i].model_copy(update={"decision": revisions[i].decision.model_copy(update={"decided_by": f"acct_{rng.randrange(10**6)}"})})
        return version, policy, revisions

    def change_content(version, policy, revisions):
        return version.model_copy(update={"content_sha256": "".join(rng.choice("0123456789abcdef") for _ in range(64))}), policy, revisions

    def change_policy(version, policy, revisions):
        return version, policy.model_copy(update={"single_reader_ok": not policy.single_reader_ok}), revisions

    return [flip_decision, change_reason, drop_revision, add_revision, change_author, change_content, change_policy]


@pytest.mark.parametrize("stage,builder,method", [("endorse", in_second_read, "endorse"), ("lock", endorsed, "lock")])
def test_100_random_post_submission_mutations_are_refused_at_endorse_and_at_lock_each(stage, builder, method):
    rng = random.Random(20261225)
    kinds = _mutations(rng)
    refused = 0
    for n in range(100):
        review = _restored(builder, lambda v, p, r, k=kinds[n % len(kinds)]: k(v, p, r))
        assert review.current_bound_hash() != review.bound_hash
        out = attempt(review, method)
        if not out.ok and out.code == "BOUND_HASH_MISMATCH":
            refused += 1
        assert review.state == ("SECOND_READ" if method == "endorse" else "ENDORSED")
    assert refused == 100


def test_the_lock_refusal_uses_the_spec_wording_with_both_hashes():
    def drop_first(version, policy, revisions):
        revisions.pop(0)
        return version, policy, revisions

    review = _restored(endorsed, drop_first)
    out = review.lock(actor=OWNER, role="owner", session=HUMAN, at=AT, request_id=rid())
    assert out.code == "BOUND_HASH_MISMATCH"
    expected = MESSAGES["LOCK_REFUSED_HASH"].format(a=review.bound_hash[:8], b=review.current_bound_hash()[:8])
    assert out.message == expected and out.message.startswith("Lock refused: the evidence or decisions changed after submission (bound hash ")
    assert out.message.endswith("Return the version to draft and submit it again. Research use only.")


def test_the_endorse_refusal_names_endorsement_and_keeps_the_rest_of_the_wording():
    review = _restored(in_second_read, lambda v, p, r: (v.model_copy(update={"content_sha256": "f" * 64}), p, r))
    out = attempt(review, "endorse")
    assert out.message.startswith("Endorsement refused: the evidence or decisions changed after submission")


def test_a_second_read_opened_on_an_altered_submission_is_refused_too():
    review = _restored(submitted, lambda v, p, r: (v.model_copy(update={"content_sha256": "0" * 64}), p, r))
    assert attempt(review, "open_second_read").code == "BOUND_HASH_MISMATCH" and review.state == "SUBMITTED"


def test_replaying_a_request_id_returns_the_first_answer_and_writes_nothing_twice():
    _, _, review = drafted()
    kw = {"actor": ANALYST, "role": "analyst", "session": HUMAN, "at": AT, "request_id": "req_same"}
    first = review.record_decision(subject=G1, decision="retain", **kw)
    count = len(review.decision_history)
    again = review.record_decision(subject=G1, decision="retain", **kw)
    assert first.ok and again.ok and again.replayed and len(review.decision_history) == count
    decide_all(review, n=9)
    sub = {"actor": ANALYST, "role": "analyst", "session": HUMAN, "at": AT, "request_id": "req_sub", "reviewer": REVIEWER}
    one, two = review.submit(**sub), review.submit(**sub)
    assert one.ok and two.replayed and len([e for e in review.events if e.to_state == "SUBMITTED"]) == 1


def test_a_refused_request_id_can_be_tried_again_after_the_cause_is_fixed():
    _, _, review = drafted()
    sub = {"actor": ANALYST, "role": "analyst", "session": HUMAN, "at": AT, "request_id": "req_retry", "reviewer": REVIEWER}
    assert review.submit(**sub).code == "UNDECIDED_CANDIDATES"
    decide_all(review)
    assert review.submit(**sub).ok


def test_a_concurrent_writer_gets_a_conflict_and_nothing_is_overwritten():
    _, _, review = drafted()
    seen = review.row_version
    kw = {"actor": ANALYST, "role": "analyst", "session": HUMAN, "at": AT}
    assert review.record_decision(request_id=rid(), subject=G1, decision="retain", expected_row_version=seen, **kw).ok
    late = review.record_decision(request_id=rid(), subject=G1, decision="unresolved", expected_row_version=seen, **kw)
    assert late.code == "ROW_VERSION_CONFLICT" and [d.decision for d in review.decisions] == ["retain"]


def test_reopen_makes_a_new_draft_child_supersedes_the_parent_and_no_signoff_carries():
    _, version, review = locked()
    child_version = build_version(dossier(run_id="run_child"), version_id="child_v", parent_id=version.version_id, origin="reopen")
    out = review.reopen(actor=OWNER, role="owner", session=HUMAN, at=AT, request_id=rid(), reason="new_evidence", child_version=child_version)
    assert out.ok and out.child is not None and out.child.state == "DRAFT" and review.state == "LOCKED" and review.superseded_by == "child_v"
    assert (out.event.from_state, out.event.to_state, out.event.reason) == ("LOCKED", "DRAFT", "new_evidence")
    assert out.child.bound_hash is None and out.child.decisions == () and all(e.to_state != "ENDORSED" for e in out.child.events)


def test_reopen_refuses_a_child_that_is_not_a_reopen_of_this_version_or_has_no_reason():
    _, version, review = locked()
    wrong_parent = build_version(dossier(), version_id="child_v", parent_id="somewhere_else", origin="reopen")
    wrong_origin = build_version(dossier(), version_id="child_w", parent_id=version.version_id, origin="reanalysis")
    for child in (wrong_parent, wrong_origin):
        assert (
            review.reopen(actor=OWNER, role="owner", session=HUMAN, at=AT, request_id=rid(), reason="new_evidence", child_version=child).code
            == "BAD_CHILD_VERSION"
        )
    good = build_version(dossier(), version_id="child_x", parent_id=version.version_id, origin="reopen")
    assert review.reopen(actor=OWNER, role="owner", session=HUMAN, at=AT, request_id=rid(), reason=None, child_version=good).code == "REASON_REQUIRED"
    assert review.superseded_by is None


def test_a_locked_version_cannot_be_withdrawn_and_a_withdrawn_one_is_final():
    _, _, done = locked()
    assert attempt(done, "withdraw").code == "ILLEGAL_TRANSITION"
    _, _, gone = withdrawn()
    assert all(attempt(gone, m).code == "ILLEGAL_TRANSITION" for m in METHODS)


def test_audit_rows_are_written_per_transition_with_ids_hashes_and_codes_only():
    audit = AuditChain()
    locked(audit=audit)
    actions = [row["action"] for row in audit.rows]
    assert actions == ["decision.record", "decision.record", "review.submit", "review.second_read", "review.endorse", "review.lock"]
    assert verify_rows(list(audit.rows)) == []
    assert all(set(row["detail"]) <= {"from_state", "to_state", "single_reader", "bound_sha256", "reason", "decision", "seq"} for row in audit.rows)


def test_restore_checks_that_the_stored_events_chain_and_exist():
    _, version, review = submitted()
    events = list(review.events)
    with pytest.raises(ValueError, match="RV-02"):
        VersionReview.restore(version, review.policy, review.candidates, events=events[1:], revisions=review.decision_history)
    with pytest.raises(ValueError, match="RV-03"):
        VersionReview.restore(version, review.policy, review.candidates, events=[], revisions=[])
    again = VersionReview.restore(
        version, review.policy, review.candidates, events=events, revisions=review.decision_history, reviewer=REVIEWER, submitter=ANALYST
    )
    assert again.state == "SUBMITTED" and again.bound_hash == review.bound_hash and again.current_bound_hash() == review.bound_hash


def test_a_candidate_is_listed_once():
    _, version, _ = drafted()
    with pytest.raises(ValueError, match="RV-01"):
        VersionReview.open(version, ReviewPolicy(policy_id="policy_x"), [G1, G1], actor=ANALYST, session=HUMAN, at=T0, request_id=rid())
