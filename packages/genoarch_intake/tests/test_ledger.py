"""The intake ledger, the declines, the restart plan and the technology-era table (S19 backlog task 4). All cases and tables are SYNTHETIC.

The shipped era table has no boundary year (none could be verified). Tests that need a boundary build a table whose years are invented here; they make
no claim about any technology.
"""
import copy
import dataclasses
import random
import typing

import pytest
import yaml
from genoarch_intake import ledger
from genoarch_intake.engine import triage
from genoarch_intake.ledger import (
    DEFAULT_ERA_PATH,
    ITEM_ORDER,
    METHODS,
    STAGE_ORDER,
    UNDECLINABLE_KEYS,
    DeclineRecord,
    assess_era,
    build_ledger,
    compile_era_table,
    default_era_table,
    is_suppressed,
    load_era_table,
    partition_requests,
    restart_plan,
)
from genoarch_intake.table import TableError
from pydantic import ValidationError

from ._cases import blob, imported_top_level, triaged, variant, variant_ops


def entry(led, key, subject=None):
    (found,) = [e for e in led.answers if e.key == key and e.subject == subject]
    return found.answer


def decline(key, subject=None):
    return DeclineRecord(key=key, subject=subject)


# a SYNTHETIC case with several open items: ancestry, T02 year and build, parents and the sample items unknown
GAPS = [
    ["set", "intake.ancestry_status", "NOT_DECLARED"], ["set", "case.prior_tests.1.report_year", None], ["set", "case.prior_tests.1.genome_build", "UNKNOWN"],
    ["set", "intake.family.parents_available", "UNKNOWN"], ["set", "intake.samples.parent_dna", "UNKNOWN"],
    ["set", "intake.samples.resampling_possible", "UNKNOWN"],
]


def gappy():
    case, intake, result = triaged(*GAPS)
    return case, intake, result


# ---- the era table ---------------------------------------------------------------------------------------------------------------------
def era_doc():
    return yaml.safe_load(DEFAULT_ERA_PATH.read_text(encoding="utf-8"))


def era_text(doc):
    return yaml.safe_dump(doc, sort_keys=False)


def synthetic_era(year=2020, status="VERIFIED", method="EXOME"):
    """SYNTHETIC: the shipped table with one invented boundary year on one method (no claim about any technology)."""
    doc = era_doc()
    doc["profile"] = "synthetic-test"
    for row in doc["methods"]:
        if row["method"] == method:
            row.update(superseded_before_year=year, status=status, source="SYNTHETIC test source" if status == "VERIFIED" else None)
    return compile_era_table(era_text(doc))


def test_the_shipped_era_table_has_the_verified_trigger_and_no_boundary_year():
    table = default_era_table()
    assert table.profile == "s19-era-v0" and table.as_of == "2026-12-23"
    assert set(table.rows) == set(METHODS) and len(METHODS) == 16
    assert table.has_boundaries is False and table.verified_rows == ()
    assert all(row.status == "UNVERIFIED" and row.superseded_before_year is None and row.source is None for row in table.rows.values())
    assert "AT22" in table.trigger_source and len(table.unverified) >= 1


def test_the_era_table_reads_the_trigger_as_applying_to_the_five_sequencing_methods_only():
    applies = {m for m, row in default_era_table().rows.items() if row.applies is True}
    assert applies == {"TARGETED_PANEL", "EXOME", "GENOME_SHORT_READ", "GENOME_LONG_READ", "RNA_SEQ"}
    assert {m for m, row in default_era_table().rows.items() if row.applies is None} == {"OTHER", "UNKNOWN"}


def test_the_era_table_loads_the_same_from_the_file_and_the_cache_and_its_digest_is_stable():
    first = default_era_table()
    assert default_era_table() is first
    assert load_era_table(DEFAULT_ERA_PATH).digest == first.digest
    assert first.digest.startswith("sha256:") and len(first.digest) == 71
    assert synthetic_era().digest != first.digest


def test_the_era_table_methods_are_the_methods_of_the_case_schema():
    from genoarch_schema.case import Method

    assert METHODS == typing.get_args(Method)


def test_an_era_table_with_one_method_missing_or_repeated_is_refused():
    doc = era_doc()
    missing = copy.deepcopy(doc)
    missing["methods"] = [r for r in missing["methods"] if r["method"] != "EXOME"]
    with pytest.raises(TableError, match="no row for EXOME"):
        compile_era_table(era_text(missing))
    repeated = copy.deepcopy(doc)
    repeated["methods"].append(dict(repeated["methods"][0]))
    with pytest.raises(TableError, match="listed twice"):
        compile_era_table(era_text(repeated))


def test_an_era_table_must_keep_the_trigger_verified():
    doc = era_doc()
    doc["trigger"]["verified"] = False
    with pytest.raises(TableError, match="trigger"):
        compile_era_table(era_text(doc))


def test_a_verified_row_needs_a_year_and_a_source_and_an_unverified_row_may_have_neither():
    for changes in (dict(status="VERIFIED"), dict(status="VERIFIED", superseded_before_year=2020), dict(status="VERIFIED", source="SYNTHETIC test source")):
        doc = era_doc()
        next(r for r in doc["methods"] if r["method"] == "EXOME").update(changes)
        with pytest.raises(TableError, match="VERIFIED row needs"):
            compile_era_table(era_text(doc))
    assert synthetic_era(status="VERIFIED").rows["EXOME"].superseded_before_year == 2020
    assert synthetic_era(status="UNVERIFIED").verified_rows == ()


def test_a_boundary_year_is_refused_for_a_method_the_trigger_does_not_apply_to():
    for method in ("KARYOTYPE", "OTHER"):
        doc = era_doc()
        next(r for r in doc["methods"] if r["method"] == method).update(superseded_before_year=2015, status="UNVERIFIED")
        with pytest.raises(TableError, match="only makes sense"):
            compile_era_table(era_text(doc))


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(format="other/1"), lambda d: d.update(stage="S01"), lambda d: d.update(reason="OTHER_REASON"),
        lambda d: d.update(as_of="23 Dec 2026"),
        lambda d: d.update(profile="Has Spaces"), lambda d: d.update(extra=1), lambda d: d.update(sources=[]), lambda d: d.update(unverified=[]),
        lambda d: d["methods"][0].update(superseded_before_year=1800), lambda d: d["methods"][0].update(superseded_before_year=2020.5),
        lambda d: d["methods"][0].update(method="NOT_A_METHOD"), lambda d: d["methods"][0].update(status="MAYBE"), lambda d: d["methods"][0].pop("note"),
    ],
)
def test_an_era_table_with_a_wrong_shape_is_refused_and_the_message_names_the_era_table(change):
    doc = era_doc()
    change(doc)
    with pytest.raises(TableError, match="era table"):
        compile_era_table(era_text(doc))


def test_text_that_is_not_an_era_table_is_refused_without_echoing_it():
    for text in ("", "- a\n- b\n", "format: [", "just text"):
        with pytest.raises(TableError, match="era table") as caught:
            compile_era_table(text)
        assert "just text" not in str(caught.value) or text != "just text"


# ---- the era outcome of one test ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("method", METHODS)
def test_the_shipped_table_never_says_superseded(method):
    outcome = assess_era(method, 1995)
    assert outcome.outcome in ("NOT_APPLICABLE", "NOT_COMPUTED")
    assert (outcome.reason is None) == (outcome.outcome == "NOT_APPLICABLE")


def test_every_outcome_and_reason_is_reachable():
    table = synthetic_era(2020, "VERIFIED")
    unverified = synthetic_era(2020, "UNVERIFIED")
    without_row = dataclasses.replace(table, rows={m: r for m, r in table.rows.items() if m != "RNA_SEQ"})
    seen = {
        ("SUPERSEDED", None): assess_era("EXOME", 2019, table),
        ("NOT_SUPERSEDED", None): assess_era("EXOME", 2020, table),
        ("NOT_APPLICABLE", None): assess_era("KARYOTYPE", 2019, table),
        ("NOT_COMPUTED", "ERA_BOUNDARY_UNVERIFIED"): assess_era("GENOME_SHORT_READ", 2019, table),
        ("NOT_COMPUTED", "ERA_ROW_UNVERIFIED_NOT_USED"): assess_era("EXOME", 2019, unverified),
        ("NOT_COMPUTED", "REPORT_YEAR_UNKNOWN"): assess_era("EXOME", None, table),
        ("NOT_COMPUTED", "METHOD_NOT_SPECIFIC"): assess_era("UNKNOWN", 2019, table),
        ("NOT_COMPUTED", "NO_ERA_ROW"): assess_era("RNA_SEQ", 2019, without_row),
    }
    for (outcome, reason), assessment in seen.items():
        assert (assessment.outcome, assessment.reason) == (outcome, reason)
    assert set(typing.get_args(ledger.EraReason)) == {reason for _, reason in seen if reason}
    assert set(typing.get_args(ledger.EraOutcome)) == {outcome for outcome, _ in seen}


def test_the_boundary_is_strict_a_report_in_the_boundary_year_is_not_superseded():
    table = synthetic_era(2020)
    assert [assess_era("EXOME", y, table).outcome for y in (2018, 2019, 2020, 2021)] == ["SUPERSEDED", "SUPERSEDED", "NOT_SUPERSEDED", "NOT_SUPERSEDED"]


def test_an_unverified_row_is_used_only_when_the_caller_opts_in():
    table = synthetic_era(2020, "UNVERIFIED")
    assert assess_era("EXOME", 2010, table).outcome == "NOT_COMPUTED"
    opted = assess_era("EXOME", 2010, table, allow_unverified=True)
    assert (opted.outcome, opted.threshold_year, opted.row_status) == ("SUPERSEDED", 2020, "UNVERIFIED")


def test_the_assessment_carries_the_inputs_it_used():
    outcome = assess_era("EXOME", 2019, synthetic_era(2020))
    assert (outcome.method, outcome.report_year, outcome.threshold_year, outcome.row_status) == ("EXOME", 2019, 2020, "VERIFIED")


# ---- the declines ----------------------------------------------------------------------------------------------------------------------
def test_the_two_blocking_items_cannot_be_declined():
    assert UNDECLINABLE_KEYS == {"f1_gate", "phenotype_terms"}
    for key in UNDECLINABLE_KEYS:
        with pytest.raises(ValidationError):
            decline(key)


@pytest.mark.parametrize(
    ("key", "subject", "valid"),
    [
        ("test_year", "T01", True), ("test_year", None, False), ("test_year", "V01", False), ("test_year", "T1", False), ("variant_detail", "V01", True),
        ("variant_detail", "T01", False), ("variant_detail", None, False), ("ancestry", None, True), ("ancestry", "T01", False), ("parents", "V01", False),
        ("sample_parent_dna", None, True), ("report_copy", "T02", True), ("test_build", "T99", True),
    ],
)
def test_a_decline_names_the_subject_its_item_needs(key, subject, valid):
    if valid:
        assert DeclineRecord(key=key, subject=subject).key == key
    else:
        with pytest.raises(ValidationError):
            DeclineRecord(key=key, subject=subject)


def test_a_decline_of_an_unknown_item_key_is_refused():
    with pytest.raises(ValidationError):
        DeclineRecord(key="shoe_size")


def test_a_decline_turns_an_unknown_answer_into_declined_and_nothing_else():
    case, intake, result = gappy()
    plain = build_ledger(case, intake, result)
    assert entry(plain, "ancestry") == "UNKNOWN" and entry(plain, "test_year", "T02") == "UNKNOWN"
    led = build_ledger(case, intake, result, [decline("ancestry"), decline("test_year", "T02")])
    assert entry(led, "ancestry") == "DECLINED" and entry(led, "test_year", "T02") == "DECLINED"
    changed = {(a.key, a.subject) for a, b in zip(plain.answers, led.answers) if a.answer != b.answer}
    assert changed == {("ancestry", None), ("test_year", "T02")}
    assert [(d.key, d.subject) for d in led.declined] == [("test_year", "T02"), ("ancestry", None)]
    assert led.notes == []


def test_a_decline_of_an_item_that_is_already_answered_is_ignored_and_noted():
    case, intake, result = gappy()
    led = build_ledger(case, intake, result, [decline("onset"), decline("test_year", "T01")])
    assert entry(led, "onset") == "ANSWERED" and entry(led, "test_year", "T01") == "ANSWERED"
    assert [(n.code, n.key, n.subject) for n in led.notes] == [("DECLINE_IGNORED_ANSWERED", "onset", None), ("DECLINE_IGNORED_ANSWERED", "test_year", "T01")]
    assert led.declined == []


def test_a_decline_of_an_item_that_does_not_apply_or_whose_test_does_not_exist_is_ignored_and_noted():
    case, intake, result = gappy()
    led = build_ledger(case, intake, result, [decline("test_coverage", "T02"), decline("test_year", "T09"), decline("variant_detail", "V01")])
    codes = {(n.code, n.key, n.subject) for n in led.notes}
    assert codes == {
        ("DECLINE_IGNORED_NOT_APPLICABLE", "test_coverage", "T02"), ("DECLINE_IGNORED_NO_SUCH_SUBJECT", "test_year", "T09"),
        ("DECLINE_IGNORED_NO_SUCH_SUBJECT", "variant_detail", "V01"),
    }
    assert led.declined == []


def test_an_ancestry_declined_in_the_intake_is_declined_without_a_record():
    case, intake, result = triaged(["set", "intake.ancestry_status", "DECLINED"])
    led = build_ledger(case, intake, result)
    assert entry(led, "ancestry") == "DECLINED" and [(d.key, d.subject) for d in led.declined] == [("ancestry", None)]
    assert build_ledger(case, intake, result, [decline("ancestry")]).declined == led.declined


def test_declines_given_twice_or_in_another_order_give_the_same_ledger():
    case, intake, result = gappy()
    records = [decline("ancestry"), decline("test_year", "T02"), decline("parents"), decline("sample_parent_dna")]
    expected = blob(build_ledger(case, intake, result, records))
    assert blob(build_ledger(case, intake, result, records + records)) == expected
    rng = random.Random(7)
    for _ in range(10):
        shuffled = records[:]
        rng.shuffle(shuffled)
        assert blob(build_ledger(case, intake, result, shuffled)) == expected


def test_answers_are_in_item_order_then_subject_order_and_use_only_known_keys():
    case, intake, result = gappy()
    led = build_ledger(case, intake, result)
    positions = [(ITEM_ORDER.index(e.key), e.subject or "") for e in led.answers]
    assert positions == sorted(positions)
    assert len(set(positions)) == len(positions)


def test_the_four_answer_classes_each_occur():
    case, intake, result = triaged(*GAPS, ["set", "case.prior_tests.1.coverage", "NONE"], ["set", "intake.family.affected_relatives", "NONE"])
    led = build_ledger(case, intake, result, [decline("ancestry")])
    assert {a.answer for a in led.answers} == {"ANSWERED", "NONE_DONE", "UNKNOWN", "DECLINED"}
    assert [(a.key, a.subject) for a in led.ask_next] == [(a.key, a.subject) for a in led.answers if a.answer == "UNKNOWN"]


def test_what_has_been_done_is_listed_from_the_prior_testing_ledger():
    case, intake, result = triaged(*variant_ops(variant("V01"), variant("V02", test_id="T02", gene="GENEB")))
    done = build_ledger(case, intake, result).done
    assert (done.tests_status, done.methods, done.variants_status, done.prior_variant_ids) == ("LISTED", ["CMA", "EXOME"], "LISTED", ["V01", "V02"])
    assert [(t.test_id, t.method, t.report_year, t.raw_data_held) for t in done.tests] == [("T01", "EXOME", 2024, True), ("T02", "CMA", 2022, False)]
    assert done.strong_negative_test_ids == sorted(row.test_id for row in result.ledger if row.strong_negative)


def test_a_case_with_no_tests_and_no_variants_has_an_empty_done_list():
    case, intake, result = triaged(
        ["set", "case.prior_tests_status", "NONE_DONE"], ["set", "case.prior_tests", []], ["set", "intake.prior_variants_status", "NONE_REPORTED"],
    )
    led = build_ledger(case, intake, result)
    assert (led.done.tests, led.done.methods, led.done.prior_variant_ids) == ([], [], [])
    assert entry(led, "prior_tests") == "NONE_DONE" and entry(led, "prior_variants") == "NONE_DONE"
    assert not [a for a in led.answers if a.key.startswith("test_")]


def test_the_ledger_does_not_change_its_inputs_and_is_the_same_bytes_every_time():
    case, intake, result = gappy()
    before = (blob(case), blob(intake), blob(result))
    first = blob(build_ledger(case, intake, result, [decline("ancestry")]))
    assert first == blob(build_ledger(case, intake, result, [decline("ancestry")]))
    assert (blob(case), blob(intake), blob(result)) == before


# ---- suppressed requests -----------------------------------------------------------------------------------------------------------
def test_without_declines_every_request_stays_open():
    case, intake, result = gappy()
    open_requests, suppressed = partition_requests(result, build_ledger(case, intake, result))
    assert open_requests == result.requests and suppressed == [] and len(result.requests) >= 4


def test_a_declined_item_moves_its_request_to_the_suppressed_list_and_the_others_stay():
    case, intake, result = gappy()
    led = build_ledger(case, intake, result, [decline("ancestry")])
    open_requests, suppressed = partition_requests(result, led)
    assert [r.rule for r in suppressed] == ["R18"]
    assert [r.rule for r in open_requests] == [r.rule for r in result.requests if r.rule != "R18"]
    assert open_requests + suppressed != [] and sorted(r.item_code for r in open_requests + suppressed) == sorted(r.item_code for r in result.requests)


def test_a_request_covering_several_items_is_suppressed_only_when_every_open_item_is_declined():
    case, intake, result = gappy()
    r17 = [r for r in result.requests if r.rule == "R17"]
    assert r17, "the case leaves sample items open"
    some = build_ledger(case, intake, result, [decline("sample_parent_dna")])
    assert partition_requests(result, some)[1] == []
    every = build_ledger(case, intake, result, [decline("sample_parent_dna"), decline("sample_resampling")])
    assert [r.rule for r in partition_requests(result, every)[1]] == ["R17"]


def test_a_per_test_request_is_suppressed_only_for_the_declined_test():
    case, intake, result = triaged(
        ["set", "case.prior_tests.0.report_year", None], ["set", "case.prior_tests.1.report_year", None],
    )
    assert sorted(r.item_code for r in result.requests if r.rule == "R08") == ["ASK_TEST_YEAR:T01", "ASK_TEST_YEAR:T02"]
    led = build_ledger(case, intake, result, [decline("test_year", "T02")])
    assert [r.item_code for r in partition_requests(result, led)[1]] == ["ASK_TEST_YEAR:T02"]
    assert is_suppressed("R08", "T02", led) and not is_suppressed("R08", "T01", led)


def test_is_suppressed_is_false_for_an_item_that_is_answered_or_for_a_rule_without_items():
    case, intake, result = gappy()
    led = build_ledger(case, intake, result, [decline("ancestry")])
    assert not is_suppressed("R05", None, led) and not is_suppressed("R99", None, led) and is_suppressed("R18", None, led)


def test_a_decline_does_not_change_the_triage_result_the_limit_stays():
    case, intake, result = gappy()
    declined = build_ledger(case, intake, result, [decline("ancestry")])
    assert entry(declined, "ancestry") == "DECLINED"
    assert triage(case, intake).verdict == result.verdict and any(i.rule == "R18" and i.status == "MISSING" for i in result.checklist)


# ---- the restart plan ----------------------------------------------------------------------------------------------------------------
def shipped_reasons(row):
    return [(r.reason, r.restart_stage) for r in row.rerun]


def test_with_the_shipped_table_the_plan_equals_the_shipped_ledger_reasons():
    case, intake, result = triaged(["set", "case.prior_tests.0.method", "GENOME_SHORT_READ"])
    plan = restart_plan(case, result)
    assert [t.test_id for t in plan.tests] == [row.test_id for row in result.ledger]
    for plan_row, ledger_row in zip(plan.tests, result.ledger):
        assert sorted((r.reason, r.stage) for r in plan_row.reasons) == sorted(shipped_reasons(ledger_row))
        assert "2a" not in plan_row.restart_from
    assert plan.era_table_digest == default_era_table().digest and plan.allow_unverified_eras is False
    assert plan.era_outcomes == {"NOT_APPLICABLE": 1, "NOT_COMPUTED": 1}


def test_a_synthetic_superseded_row_adds_the_2a_reason_and_only_for_the_test_it_applies_to():
    case, intake, result = triaged(["set", "case.prior_tests.0.report_year", 2018])
    plan = restart_plan(case, result, synthetic_era(2020))
    first, second = plan.tests
    assert first.era.outcome == "SUPERSEDED" and ("TECHNOLOGY_ERA_SUPERSEDED", "2a") in [(r.reason, r.stage) for r in first.reasons]
    assert first.restart_from[0] == "2a" and second.era.outcome == "NOT_APPLICABLE" and "2a" not in second.restart_from
    assert plan.earliest == "2a" and plan.restart_from[0] == "2a" and plan.era_outcomes == {"NOT_APPLICABLE": 1, "SUPERSEDED": 1}


def test_a_report_after_the_boundary_adds_no_2a_reason():
    case, intake, result = triaged()
    plan = restart_plan(case, result, synthetic_era(2020))
    assert plan.tests[0].era.outcome == "NOT_SUPERSEDED" and "2a" not in plan.tests[0].restart_from


def test_an_unverified_row_adds_the_2a_reason_only_when_the_caller_opts_in():
    case, intake, result = triaged(["set", "case.prior_tests.0.report_year", 2018])
    table = synthetic_era(2020, "UNVERIFIED")
    assert "2a" not in restart_plan(case, result, table).restart_from
    opted = restart_plan(case, result, table, allow_unverified_eras=True)
    assert opted.allow_unverified_eras is True and "2a" in opted.restart_from


def test_reasons_and_stages_follow_the_stage_order_2a_s01_s03_s04():
    assert STAGE_ORDER == ("2a", "S01", "S03", "S04")
    case, intake, result = triaged(["set", "case.prior_tests.0.report_year", 2018], *variant_ops(variant("V01")))
    plan = restart_plan(case, result, synthetic_era(2020))
    for row in plan.tests:
        ranks = [STAGE_ORDER.index(r.stage) for r in row.reasons]
        assert ranks == sorted(ranks)
        assert row.restart_from == sorted(set(row.restart_from), key=STAGE_ORDER.index)
    assert plan.restart_from == sorted(set(plan.restart_from), key=STAGE_ORDER.index)


def test_a_case_with_no_prior_tests_has_an_empty_plan():
    case, intake, result = triaged(["set", "case.prior_tests_status", "NONE_DONE"], ["set", "case.prior_tests", []])
    plan = restart_plan(case, result)
    assert plan.tests == [] and plan.restart_from == [] and plan.earliest is None and plan.era_outcomes == {}


def test_the_plan_is_the_same_bytes_every_time():
    case, intake, result = triaged(["set", "case.prior_tests.0.report_year", 2018])
    assert blob(restart_plan(case, result, synthetic_era(2020))) == blob(restart_plan(case, result, synthetic_era(2020)))


def test_the_module_imports_nothing_that_reads_the_clock_the_environment_or_the_network():
    assert not imported_top_level(ledger) & {"datetime", "time", "os", "socket", "urllib", "requests", "http", "subprocess", "random"}


def test_a_case_without_an_intake_has_no_ledger_and_the_error_says_so():
    case, intake, result = triaged()
    with pytest.raises(ValueError, match="needs an intake"):
        build_ledger(case, None, result)
