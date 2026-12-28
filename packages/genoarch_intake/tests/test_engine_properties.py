"""Property tests (hypothesis): the engine, the ledger, the restart plan and the hand-off hold their invariants on seeded SYNTHETIC cases."""
import re

from genoarch_intake import synth
from genoarch_intake.engine import RuleEngine
from genoarch_intake.handoff import Handoff, HandoffRequest, TranscriptSnapshotRef
from genoarch_intake.ledger import DeclineRecord, build_ledger, partition_requests, restart_plan
from genoarch_intake.priors import plan_prior_variants
from genoarch_schema import TriageConfig, completeness_triage
from genoarch_schema.intake import RULES
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from ._cases import blob

SETTINGS = settings(max_examples=60, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
SEEDS = st.integers(min_value=0, max_value=2_000_000)
ENGINE = RuleEngine()
KEY = re.compile(r"^(?:[1-9]|1[0-9]|2[0-2]|X|Y|MT)-[1-9][0-9]{0,9}-[ACGT]{1,50}-[ACGT]{1,50}$")
SNAPSHOT = TranscriptSnapshotRef(snapshot_id="SYNTH-SNAPSHOT-38", build="GRCh38", released="2026-01-01")


@SETTINGS
@given(SEEDS)
def test_the_engine_gives_the_shipped_bytes_on_any_seeded_case(seed):
    case, intake = synth.random_case(seed).models()
    assert blob(ENGINE.triage(case, intake)) == blob(completeness_triage(case, intake))


@SETTINGS
@given(SEEDS, st.integers(min_value=1, max_value=8))
def test_the_engine_gives_the_shipped_bytes_under_any_term_threshold(seed, minimum):
    case, intake = synth.random_case(seed).models()
    config = TriageConfig(min_present_terms=minimum)
    assert blob(ENGINE.triage(case, intake, config=config)) == blob(completeness_triage(case, intake, config=config))


@SETTINGS
@given(SEEDS)
def test_a_result_is_deterministic_and_uses_only_known_rules_and_priorities(seed):
    case, intake = synth.random_case(seed).models()
    first, second = ENGINE.triage(case, intake), ENGINE.triage(case, intake)
    assert blob(first) == blob(second)
    assert {item.rule for item in first.checklist} <= set(RULES)
    assert {request.rule for request in first.requests} <= set(RULES)
    assert {request.priority for request in first.requests} <= {"HIGH", "MEDIUM", "LOW"}
    assert first.verdict in {"READY", "READY_WITH_LIMITS", "HOLD"} and (first.abstention is None or first.verdict == "HOLD")


@SETTINGS
@given(SEEDS)
def test_the_ledger_has_one_entry_per_item_and_a_decline_never_changes_the_triage_result(seed):
    case, intake = synth.random_case(seed).models()
    assume(intake is not None)
    result = ENGINE.triage(case, intake)
    plain = build_ledger(case, intake, result)
    keys = [(e.key, e.subject) for e in plain.answers]
    assert len(keys) == len(set(keys))
    open_items = [DeclineRecord(key=e.key, subject=e.subject) for e in plain.ask_next if e.key not in ("f1_gate", "phenotype_terms")]
    declined = build_ledger(case, intake, result, open_items)
    assert not [e for e in declined.ask_next if e.key not in ("f1_gate", "phenotype_terms")]
    assert blob(result) == blob(ENGINE.triage(case, intake))
    open_requests, suppressed = partition_requests(result, declined)
    assert len(open_requests) + len(suppressed) == len(result.requests)
    assert partition_requests(result, plain)[1] == []


@SETTINGS
@given(SEEDS)
def test_the_restart_plan_with_the_shipped_table_adds_no_2a_and_keeps_every_shipped_reason(seed):
    case, intake = synth.random_case(seed).models()
    result = ENGINE.triage(case, intake)
    plan = restart_plan(case, result)
    assert "2a" not in plan.restart_from
    for plan_row, ledger_row in zip(plan.tests, result.ledger):
        assert {(r.reason, r.stage) for r in plan_row.reasons} == {(r.reason, r.restart_stage) for r in ledger_row.rerun}
        assert plan_row.era.outcome in ("NOT_APPLICABLE", "NOT_COMPUTED")


@SETTINGS
@given(SEEDS)
def test_the_prior_variant_plan_ranks_every_reported_variant_once_in_priority_order(seed):
    case, intake = synth.random_case(seed).models()
    result = ENGINE.triage(case, intake)
    plan = plan_prior_variants(result.prior_variants)
    assert sorted(r.variant_id for r in plan) == sorted(v.variant_id for v in result.prior_variants)
    assert [r.rank for r in plan] == list(range(1, len(plan) + 1))
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    assert [order[r.priority] for r in plan] == sorted(order[r.priority] for r in plan)


@SETTINGS
@given(SEEDS)
def test_the_hand_off_gives_one_outcome_per_reported_variant_and_abstains_without_a_snapshot(seed):
    case, intake = synth.random_case(seed).models()
    report = Handoff().run(case, intake)
    reported_variants = [] if intake is None else intake.prior_variants
    assert [o.variant_id for o in report.outcomes] == [v.variant_id for v in reported_variants]
    for outcome, reported in zip(report.outcomes, reported_variants):
        if outcome.status == "PASSED_THROUGH":
            assert reported.hgvs_g is not None and KEY.match(outcome.key)
        elif reported.hgvs_g is None and reported.hgvs_c is not None and reported.hgvs_c.startswith("NM_"):
            assert outcome.code == "HANDOFF_NO_TRANSCRIPT_SNAPSHOT"


class Answers:
    """A SYNTHETIC mapper double that returns the text it was built with."""

    def __init__(self, text):
        self.text = text

    def map_c_to_g(self, request, snapshot):
        return self.text


@SETTINGS
@given(st.one_of(st.none(), st.text(max_size=60), st.integers(), st.binary(max_size=20)))
def test_whatever_a_mapper_answers_the_outcome_is_a_valid_key_or_an_abstention(answer):
    request = HandoffRequest(
        variant_id="V01", test_id="T01", gene="GENEA", hgvs_c="NM_999000001.1:c.1234A>T", hgvs_g=None, reported_assembly="UNKNOWN", target_assembly="GRCh38",
        report_year=2024,
    )
    outcome = Handoff(SNAPSHOT, Answers(answer)).resolve(request)
    assert (outcome.status == "MAPPED") == (outcome.key is not None and KEY.match(outcome.key) is not None)
    assert outcome.status in ("MAPPED", "ABSTAINED")


@SETTINGS
@given(st.from_regex(r"(chr)?[0-9XYM]{1,3}:g\.[0-9]{1,11}[ACGT]{1,3}>[ACGT]{1,3}", fullmatch=True))
def test_a_genomic_string_gives_a_key_that_fits_the_key_format_or_nothing(text):
    from genoarch_intake.bridge import hgvs_g_to_key

    key = hgvs_g_to_key(text)
    assert key is None or KEY.match(key)
