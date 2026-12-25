"""The rule engine against the 42 ported self-test checks and the behaviours the S19 note requires."""
import copy
import dataclasses

import pytest
from genoarch_intake import synth
from genoarch_intake.engine import EngineError, RuleEngine, triage, triage_raw
from genoarch_intake.table import compile_table, default_table
from genoarch_schema import CaseIntake, CaseSpec, TriageConfig, canonical_json, completeness_triage

CHECKS = {entry["id"]: (entry, case) for entry, case in synth.check_cases()}
ENGINE = RuleEngine()


def ids(kind):
    return [check_id for check_id, (entry, _) in CHECKS.items() if entry["kind"] == kind]


def models(case):
    return CaseSpec.model_validate(case.case), (CaseIntake.model_validate(case.intake) if case.intake is not None else None)


def run(check_id):
    return ENGINE.triage(*models(CHECKS[check_id][1]))


def same_bytes(a, b):
    assert canonical_json(a) == canonical_json(b)


def test_the_42_self_test_checks_are_all_ported():
    kinds = [entry["kind"] for entry, _ in CHECKS.values()]
    assert len(CHECKS) == 42
    assert {kind: kinds.count(kind) for kind in synth.CHECK_KINDS} == {
        "rule_case": 26, "schema_rejection": 6, "ledger": 5, "prior_variant": 3, "determinism": 1, "hash_change": 1,
    }
    assert [e["id"] for e, _ in CHECKS.values()] == [f"C{n:02d}" for n in range(1, 43)]


@pytest.mark.parametrize("check_id", ids("rule_case"))
def test_rule_case_gives_the_expected_verdict_and_flagged_items(check_id):
    entry, _ = CHECKS[check_id]
    result = run(check_id)
    assert result.verdict == entry["verdict"]
    assert set(synth.flagged(result)) == {tuple(pair) for pair in entry["flagged"]}


@pytest.mark.parametrize("check_id", ids("rule_case"))
def test_rule_case_has_the_same_bytes_as_the_shipped_triage(check_id):
    case, intake = models(CHECKS[check_id][1])
    same_bytes(ENGINE.triage(case, intake), completeness_triage(case, intake))


@pytest.mark.parametrize("check_id", ids("schema_rejection"))
def test_schema_rejection_lists_the_path_and_never_the_value(check_id):
    entry, built = CHECKS[check_id]
    result = ENGINE.triage_raw(built.case, built.intake)
    assert result.verdict == "HOLD"
    assert result.abstention is not None and result.abstention.code == "HOLD_SCHEMA"
    assert entry["field"] in result.abstention.fields
    assert entry["secret"] not in result.model_dump_json()
    assert result.checklist == [] and result.spec_hash is None and result.case_id is None


@pytest.mark.parametrize("check_id", ids("ledger"))
def test_ledger_checks(check_id):
    entry, _ = CHECKS[check_id]
    rows = {row.test_id: row for row in run(check_id).ledger}
    for test_id, expected in entry["expect"].items():
        row = rows[test_id]
        for key, value in expected.items():
            if key == "first_restart_stage":
                assert row.rerun[0].restart_stage == value
            elif key == "reasons_include":
                assert set(value) <= {r.reason for r in row.rerun}
            else:
                assert getattr(row, key) == value


@pytest.mark.parametrize("check_id", ids("prior_variant"))
def test_prior_variant_checks(check_id):
    entry, _ = CHECKS[check_id]
    row = run(check_id).prior_variants[0]
    assert row.flags == entry["expect"]["flags"]
    assert row.priority == entry["expect"]["priority"]


def test_two_runs_give_identical_bytes():
    [check_id] = ids("determinism")
    case, intake = models(CHECKS[check_id][1])
    assert canonical_json(ENGINE.triage(case, intake)) == canonical_json(RuleEngine().triage(case, intake))


def test_a_changed_intake_changes_the_intake_hash_but_not_the_spec_hash():
    [check_id] = ids("hash_change")
    base = ENGINE.triage(*models(synth.build_case("base", [])))
    changed = run(check_id)
    assert changed.intake_hash != base.intake_hash
    assert changed.spec_hash == base.spec_hash


def test_a_changed_case_changes_the_spec_hash_but_not_the_intake_hash():
    base = ENGINE.triage(*models(synth.build_case("base", [])))
    changed = ENGINE.triage(*models(synth.build_case("changed", [["set", "case.prior_tests.0.report_year", 2023]])))
    assert changed.spec_hash != base.spec_hash
    assert changed.intake_hash == base.intake_hash


# ---- behaviours of the whole engine ---------------------------------------------------------------------------------------------------
def test_without_an_intake_the_gate_is_unknown_and_the_case_is_held():
    case = CaseSpec.model_validate(synth.base_pair()[0])
    result = ENGINE.triage(case)
    same_bytes(result, completeness_triage(case))
    assert result.verdict == "HOLD" and result.intake_supplied is False
    assert result.abstention is not None and result.abstention.code == "HOLD_F1_GATE"
    assert "R01" in {rule for rule, _ in synth.flagged(result)}


def test_both_blocking_rules_missing_gives_the_gate_abstention_first():
    built = synth.build_case("both", [["set", "intake.f1_gate", "CLOSED"], ["set", "case.phenotype_terms", []], ["set", "case.variants", []]])
    result = ENGINE.triage(*models(built))
    assert {"R01", "R02"} <= {rule for rule, _ in synth.flagged(result)}
    assert result.abstention.code == "HOLD_F1_GATE"
    assert [r.priority for r in result.requests[:2]] == ["HIGH", "HIGH"]


def test_requests_are_unique_sorted_and_name_the_subject():
    ops = [
        ["set", "case.prior_tests.0.result", "VUS_ONLY"], ["set", "case.prior_tests.1.result", "VUS_ONLY"],
        ["set", "intake.family.parents_available", "UNKNOWN"],
    ]
    built = synth.build_case("gaps", ops)
    result = ENGINE.triage(*models(built))
    codes = [r.item_code for r in result.requests]
    assert codes == sorted(codes, key=lambda c: ({"HIGH": 0, "MEDIUM": 1, "LOW": 2}[next(r.priority for r in result.requests if r.item_code == c)], c))
    assert len(codes) == len(set(codes))
    assert {"ASK_PRIOR_VARIANTS:T01", "ASK_PRIOR_VARIANTS:T02", "ASK_PARENTS"} <= set(codes)
    assert result.feeds.s05["open_request_codes"] == codes


@pytest.mark.parametrize(
    ("config", "ops", "rule", "expected"),
    [
        (TriageConfig(min_present_terms=6), [], "R04", True),
        (TriageConfig(min_present_terms=5), [], "R04", False),
        (TriageConfig(review_stale_after_years=3), [["set", "intake.phenotyping.last_review_year", 2024]], "R06", False),
        (TriageConfig(review_stale_after_years=2), [["set", "intake.phenotyping.last_review_year", 2024]], "R06", True),
    ],
)
def test_configuration_constants_change_the_result_like_the_shipped_triage(config, ops, rule, expected):
    case, intake = models(synth.build_case("config", ops))
    result = ENGINE.triage(case, intake, config=config)
    assert (rule in {r for r, _ in synth.flagged(result)}) is expected
    same_bytes(result, completeness_triage(case, intake, config=config))


def test_the_acmg_year_constant_moves_the_flag():
    ops = [{"$ops": "vus_listed"}]
    case, intake = models(synth.build_case("acmg", ops))
    early = ENGINE.triage(case, intake, config=TriageConfig(pre_acmg_year=2024))
    late = ENGINE.triage(case, intake, config=TriageConfig(pre_acmg_year=2023))
    assert "REPORTED_AT_OR_BEFORE_ACMG_2015" in early.prior_variants[0].flags
    assert "REPORTED_AT_OR_BEFORE_ACMG_2015" not in late.prior_variants[0].flags


def test_a_prior_variant_naming_a_test_the_ledger_lacks_is_held_by_schema():
    ops = [{"$ops": "vus_listed"}, ["set", "intake.prior_variants.0.test_id", "T07"]]
    case, intake = models(synth.build_case("dangling", ops))
    result = ENGINE.triage(case, intake)
    same_bytes(result, completeness_triage(case, intake))
    assert result.abstention.code == "HOLD_SCHEMA" and result.abstention.fields == ["prior_variants.0.test_id"]
    assert result.case_id == case.case_id and result.spec_hash == case.spec_hash() and result.intake_hash is not None
    assert result.checklist == [] and result.requests == [] and result.feeds.s01 == {}


def test_dangling_paths_sort_as_text_and_stop_at_twenty():
    variants = []
    for number in range(1, 26):
        variants.append({**synth.synthetic_data()["fragments"]["v01"], "variant_id": f"V{number:02d}", "test_id": "T09", "gene": f"GENE{number}"})
    ops = [["set", "case.prior_tests.0.result", "VUS_ONLY"], ["set", "intake.prior_variants_status", "LISTED"], ["set", "intake.prior_variants", variants]]
    case, intake = models(synth.build_case("many", ops))
    result = ENGINE.triage(case, intake)
    same_bytes(result, completeness_triage(case, intake))
    fields = result.abstention.fields
    assert len(fields) == 20 and fields == sorted(fields)
    assert fields[:3] == ["prior_variants.0.test_id", "prior_variants.1.test_id", "prior_variants.10.test_id"]


def test_triage_raw_agrees_with_the_shipped_function_on_good_and_bad_input():
    good = synth.build_case("good", [])
    bad = synth.build_case("bad", [["set", "intake.f1_gate", "MAYBE"], ["set", "case.created_year", "2026"]])
    for built in (good, bad):
        same_bytes(ENGINE.triage_raw(built.case, built.intake), __import__("genoarch_schema").triage_raw(built.case, built.intake))
    assert ENGINE.triage_raw(good.case, None).abstention.code == "HOLD_F1_GATE"
    assert ENGINE.triage_raw(bad.case, bad.intake).abstention.code == "HOLD_SCHEMA"


def test_module_functions_use_the_shipped_table_or_the_one_given():
    case, intake = models(synth.build_case("base", []))
    same_bytes(triage(case, intake), completeness_triage(case, intake))
    same_bytes(triage_raw(*(lambda b: (b.case, b.intake))(synth.build_case("base", []))), completeness_triage(case, intake))
    assert triage(case, intake, table=default_table()).verdict == "READY"


def test_the_engine_reads_the_table_not_its_own_rules():
    raw = copy.deepcopy(dict(default_table().raw))
    r05 = next(r for r in raw["rules"] if r["id"] == "R05")
    r05["outcomes"][0]["when"] = "case.onset_hpo != null"  # inverted on purpose
    flipped = RuleEngine(compile_table(raw))
    case, intake = models(synth.build_case("base", []))
    assert ("R05", None) in synth.flagged(flipped.triage(case, intake))
    assert ("R05", None) not in synth.flagged(ENGINE.triage(case, intake))
    assert canonical_json(flipped.triage(case, intake)) != canonical_json(completeness_triage(case, intake))


def test_a_threshold_in_the_table_text_is_used():
    raw = copy.deepcopy(dict(default_table().raw))
    r04 = next(r for r in raw["rules"] if r["id"] == "R04")
    r04["outcomes"][0]["when"] = "n_present > 0 and n_present < config.min_present_terms + 10"
    engine = RuleEngine(compile_table(raw))
    case, intake = models(synth.build_case("base", []))
    assert ("R04", None) in synth.flagged(engine.triage(case, intake))


def test_the_environment_carries_the_phenotype_lists_and_case_variables():
    case, intake = models(synth.build_case("base", []))
    env = ENGINE.environment(case, intake, TriageConfig())
    assert env["case"]["present_phenotypes"] == case.present_phenotypes and env["n_present"] == 5 and env["year"] == 2026
    assert env["review_age"] == 0 and env["sets"]["SEQ_METHODS"] == default_table().sets["SEQ_METHODS"]


def test_case_scope_runs_once_and_test_scope_once_per_test():
    case, intake = models(synth.build_case("base", []))
    env = ENGINE.environment(case, intake, TriageConfig())
    assert len(ENGINE.scope_elements("case", env)) == 1
    assert [e["test"]["test_id"] for e in ENGINE.scope_elements("test", env)] == ["T01", "T02"]
    assert [e["has_raw"] for e in ENGINE.scope_elements("test", env)] == [True, False]


def test_checklist_follows_the_plan_order_with_tests_interleaved():
    result = ENGINE.triage(*models(synth.build_case("base", [])))
    order = [(item.rule, item.subject) for item in result.checklist]
    assert order[:7] == [(f"R0{n}", None) for n in range(1, 8)]
    assert order[7:17] == [("R08", "T01"), ("R09", "T01"), ("R10", "T01"), ("R11", "T01"), ("R20", "T01"),
                           ("R08", "T02"), ("R09", "T02"), ("R10", "T02"), ("R11", "T02"), ("R20", "T02")]
    assert order[17] == ("R12", None)
    assert order[-6:] == [("R14", None), ("R15", None), ("R16", None), ("R17", None), ("R18", None), ("R19", None)]


def test_the_engine_refuses_a_table_that_has_no_default_verdict_or_outcome():
    table = default_table()
    case, intake = models(synth.build_case("base", []))
    with pytest.raises(EngineError, match="no default"):
        RuleEngine(dataclasses.replace(table, verdict=(("HOLD", "BLOCKING"),))).triage(case, intake)
    broken = dataclasses.replace(table.rules["R05"], outcomes=())
    with pytest.raises(EngineError, match="no outcome"):
        RuleEngine(dataclasses.replace(table, rules={**table.rules, "R05": broken})).triage(case, intake)


def test_a_blocking_rule_without_an_abstention_code_is_an_engine_error():
    table = default_table()
    broken = dataclasses.replace(table.rules["R01"], abstention_code=None)
    engine = RuleEngine(dataclasses.replace(table, rules={**table.rules, "R01": broken}))
    case, intake = models(synth.build_case("closed", [["set", "intake.f1_gate", "CLOSED"]]))
    with pytest.raises(EngineError, match="no abstention code"):
        engine.triage(case, intake)


def test_feeds_match_the_shipped_feeds_on_a_busy_case():
    ops = [
        {"$ops": "vus_listed"}, ["set", "case.prior_tests.0.coverage", "UNKNOWN"], ["set", "intake.prior_variants.0.reported_gene_moi", "AR"],
        ["set", "intake.family.pedigree", "DRAWN_ONLY"],
    ]
    case, intake = models(synth.build_case("busy", ops))
    ours, theirs = ENGINE.triage(case, intake), completeness_triage(case, intake)
    assert ours.feeds.s02 == theirs.feeds.s02 and ours.feeds.s02["coverage_unknown_test_ids"] == ["T01"] and ours.feeds.s02["pedigree_declared"] is True
    assert ours.feeds.s04["prior_reports"][0]["report_year"] == 2024
    assert ours.feeds.s08["prior_variant_ids_high"] == theirs.feeds.s08["prior_variant_ids_high"]
    same_bytes(ours, theirs)
