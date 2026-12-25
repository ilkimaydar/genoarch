"""Sub-step 4f: the case-evidence bridge, its gates, its drafts and the needs it states (C1 to C5)."""

from __future__ import annotations

import itertools
import json

import pytest
from genoarch_curation import (
    PLACEHOLDER_TABLES,
    BridgeInput,
    ContractError,
    D4Count,
    Person,
    PointTables,
    S02Gate,
    S03Model,
    S16Evidence,
    S20Evidence,
    bridge,
    explain,
    needs_lint_ok,
    vus_feed,
)
from genoarch_curation.vocab import MESSAGES, RESOLVES_WITH, RULE_DATES, render

from .helpers import VARIANT, bridge_input, load

FIXTURE = load("sb4_4f_cases.json")
CASES = FIXTURE["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_reference_case(case):
    out = bridge(bridge_input(case), PLACEHOLDER_TABLES)
    want = case["expect"]
    assert len(out["drafts"]) == len(want["drafts"])
    for got, exp in zip(out["drafts"], want["drafts"]):
        for key, value in exp.items():
            assert got[key] == value, key
    assert [n["code"] for n in out["needs"]] == want["needs"]
    assert [b["code"] for b in out["blocked"]] == want["blocked"]
    drafted = {d["code"] for d in out["drafts"]}
    assert not drafted & set(want.get("no_codes", []))


def test_the_placeholder_tables_equal_the_reference_tables_and_say_so():
    ref = FIXTURE["placeholder_tables"]
    assert dict(PLACEHOLDER_TABLES.ps2) == ref["PS2"] and dict(PLACEHOLDER_TABLES.pm6) == ref["PM6"]
    assert {str(k): v for k, v in PLACEHOLDER_TABLES.pm3.items()} == ref["PM3"]
    assert PLACEHOLDER_TABLES.ruleset == "PLACEHOLDER_NOT_CLINGEN_SVI"
    assert FIXTURE["rule_dates"]["PS4"] == RULE_DATES["rowlands2024"] and FIXTURE["rule_dates"]["PP1_clingen2024"] == RULE_DATES["biesecker2023"]


def test_the_needs_messages_are_the_reference_templates_and_pass_the_lint():
    for code, text in FIXTURE["needs_templates"].items():
        assert render(code) == text
    for code in RESOLVES_WITH:
        assert needs_lint_ok(MESSAGES[code]), code


def test_every_draft_is_a_draft_with_the_gates_it_passed_and_the_ruleset_it_used():
    for case in CASES:
        for d in bridge(bridge_input(case), PLACEHOLDER_TABLES)["drafts"]:
            assert d["status"] == "draft" and d["draft_id"].startswith("draft_") and all(g["ok"] is True for g in d["gates"] if d["points"] is not None)
            assert d["ruleset"] or (d["code"] == "PS4" and d["points"] is None)  # a PS4 count without a transcribed conversion used no ruleset
            assert "asserted" not in json.dumps(d).lower()


def test_c1_over_all_32_gate_combinations_points_appear_only_when_every_gate_passes():
    names = ("identity", "contamination", "permits", "origin", "level")
    seen_points = 0
    for combo in itertools.product((True, False), repeat=5):
        ok = dict(zip(names, combo))
        state = "OK" if ok["identity"] and ok["contamination"] else ("IDENTITY_FAILURE" if ok["contamination"] else "CONTAMINATION")
        case = {
            "s02": {"state": state, "permits": {"denovo": True if ok["permits"] else "n/a"}},
            "s16": {"origin": "de_novo_candidate" if ok["origin"] else "inherited_maternal", "segregation": {"status": "NOT_APPLICABLE"}},
            "person": {"phenotype_level": "L_mid"} if ok["level"] else {},
        }
        out = bridge(bridge_input(case), PLACEHOLDER_TABLES)
        got = [d["points"] for d in out["drafts"] if d["points"] is not None]
        if all(combo):
            assert got == [2]
            seen_points += 1
        else:
            assert got == [], combo
        if ok["identity"] and ok["contamination"] and ok["permits"] and ok["origin"] and not ok["level"]:
            assert [d["code"] for d in out["drafts"]] == ["PS2"] and out["needs"][0]["code"] == "PHENOTYPE_LEVEL_MISSING"
        elif not (ok["identity"] and ok["contamination"] and ok["permits"] and ok["origin"]):
            assert out["drafts"] == []  # a failed gate before the level gives no draft at all, not even a pointless one
    assert seen_points == 1


def test_c2_s16_points_pass_through_unchanged():
    case = next(c for c in CASES if c["id"] == "f11")
    for value in (3.2, 0.1, 0.30000000000000004, -2.5, 7.999999999999999):
        case["s16"]["segregation"]["points"] = value
        out = bridge(bridge_input(case), PLACEHOLDER_TABLES)
        assert out["drafts"][0]["points"] == value and out["drafts"][0]["code"] == "PP1"
    case["s16"]["segregation"].update({"criterion": "BS4", "points": -1.5})
    assert bridge(bridge_input(case), PLACEHOLDER_TABLES)["drafts"][0]["code"] == "BS4"


def test_c3_no_pp1_or_bs4_draft_for_a_de_novo_candidate_and_a_contradiction_is_blocked_loudly():
    case = {
        "s02": {"state": "OK", "permits": {"denovo": True, "segregation": True}},
        "s16": {
            "origin": "de_novo_candidate",
            "segregation": {
                "status": "OK",
                "points": 2.0,
                "criterion": "PP1",
                "ruleset": "clingen-2024",
                "pp4_coupled": False,
                "human_confirmation_required": True,
            },
        },
        "person": {"phenotype_level": "L_high"},
    }
    out = bridge(bridge_input(case), PLACEHOLDER_TABLES)
    assert [d["code"] for d in out["drafts"]] == ["PS2"] and out["blocked"] == [{"code": "SEGREGATION_ORIGIN_CONFLICT"}]


def test_c5_the_dated_rules_apply_from_their_dates_and_not_before():
    base = {"s02": {"state": "OK", "permits": {"denovo": "n/a", "segregation": True}}, "d4": [{"group": "G1", "count": 3, "status": "confirmed"}]}
    for as_of, blocked in (("2024-09-23", True), ("2024-09-24", False), (None, False)):
        out = bridge(bridge_input({**base, "as_of": as_of}), PLACEHOLDER_TABLES)
        assert [b["code"] for b in out["blocked"]] == (["RULE_NOT_YET_PUBLISHED"] if blocked else []) and bool(out["drafts"]) is (not blocked)
    seg = {"status": "OK", "points": 3.2, "criterion": "PP1", "ruleset": "clingen-2024", "pp4_coupled": True, "human_confirmation_required": True}
    case = {"s02": {"state": "OK", "permits": {"segregation": True}}, "s16": {"origin": "inherited_maternal", "segregation": seg}}
    assert bridge(bridge_input({**case, "as_of": "2023-12-14"}), PLACEHOLDER_TABLES)["blocked"] == [{"code": "RULE_NOT_YET_PUBLISHED"}]
    assert bridge(bridge_input({**case, "as_of": "2023-12-15"}), PLACEHOLDER_TABLES)["drafts"][0]["code"] == "PP1"
    older = {**case, "as_of": "2023-01-01", "s16": {**case["s16"], "segregation": {**seg, "ruleset": "other-ruleset"}}}
    assert bridge(bridge_input(older), PLACEHOLDER_TABLES)["drafts"][0]["code"] == "PP1"  # the date gate is for the 2024 ruleset only


def test_the_person_states_the_values_the_code_never_invents():
    case = next(c for c in CASES if c["id"] == "f08")
    no_count = {**case, "person": {}}
    out = bridge(bridge_input(no_count), PLACEHOLDER_TABLES)
    assert out["drafts"][0]["points"] is None and out["needs"][0]["code"] == "N_TRANS_MISSING"
    unknown_level = {**next(c for c in CASES if c["id"] == "f01"), "person": {"phenotype_level": "L_unlisted"}}
    out = bridge(bridge_input(unknown_level), PLACEHOLDER_TABLES)
    assert out["drafts"][0]["points"] is None and out["needs"][0]["code"] == "PHENOTYPE_LEVEL_MISSING"


def test_ps4_points_need_a_transcribed_conversion_and_its_ruleset_is_named():
    case = next(c for c in CASES if c["id"] == "f14")
    tables = PointTables(ruleset="TEST_ONLY_CONVERSION", ps4_convert=lambda n: 2 if n >= 7 else 1)
    out = bridge(bridge_input(case), tables)
    assert out["drafts"][0]["points"] == 2 and out["drafts"][0]["ruleset"] == "TEST_ONLY_CONVERSION" and out["drafts"][0]["count"] == 7
    bare = bridge(bridge_input(case), PLACEHOLDER_TABLES)["drafts"][0]
    assert bare["points"] is None and bare["ruleset"] is None and bare["gates"][0] == {"gate": "rule_date", "ok": True}


def test_the_second_allele_class_may_come_from_s20_when_s03_has_none():
    case = {
        "s02": {"state": "OK", "permits": {"recessive": True}},
        "s03": {"model": "ar_comp_het", "phase": "trans_confirmed"},
        "s20": {"second_allele_class": "P"},
        "person": {"n_trans": 3},
    }
    assert bridge(bridge_input(case), PLACEHOLDER_TABLES)["drafts"][0]["points"] == 4
    assert bridge(bridge_input({**case, "s20": {}}), PLACEHOLDER_TABLES)["blocked"] == [{"code": "SECOND_ALLELE_UNCLASSED"}]


def test_a_contaminated_sample_blocks_pm3_too():
    case = {
        "s02": {"state": "CONTAMINATION", "permits": {"recessive": False}},
        "s03": {"model": "ar_comp_het", "phase": "trans_confirmed", "second_allele_class": "LP"},
    }
    assert bridge(bridge_input(case), PLACEHOLDER_TABLES)["blocked"] == [{"code": "GATE_IDENTITY"}]


def test_a_draft_id_is_stable_and_differs_by_code():
    a = bridge(bridge_input(CASES[0]), PLACEHOLDER_TABLES)["drafts"][0]["draft_id"]
    assert a == bridge(bridge_input(CASES[0]), PLACEHOLDER_TABLES)["drafts"][0]["draft_id"]
    assert a != bridge(bridge_input(CASES[5]), PLACEHOLDER_TABLES)["drafts"][0]["draft_id"]  # PM6 instead of PS2


def test_the_vus_feed_lists_each_token_once_and_explain_reads_every_entry():
    outs = [bridge(bridge_input(c), PLACEHOLDER_TABLES) for c in CASES]
    feed = vus_feed(outs)
    assert feed == sorted(set(feed)) and {"phenotype_match_level", "parental_genotypes", "count_confirmation"} <= set(feed)
    for out in outs:
        assert len(explain(out)) == len(out["needs"]) + len(out["blocked"])


def test_the_input_models_read_both_the_sb4_shape_and_the_upstream_shape():
    assert S02Gate.from_dict({"abstentions": [{"code": "CONTAMINATION"}], "permits": {}}).state == "CONTAMINATION"
    assert S02Gate.from_dict({"abstentions": [{"code": "IDENTITY_FAILURE"}]}).state == "IDENTITY_FAILURE" and S02Gate.from_dict({}).state == "OK"
    assert S02Gate.from_dict({"state": "OK", "permits": {"denovo": True}}).permit("segregation") == "n/a"
    assert S16Evidence.from_dict({"origin": {"proband_origin": "possible_de_novo"}}).origin == "possible_de_novo"
    assert S20Evidence.from_dict({}).second_allele_class is None and S03Model.from_dict({"model": "ar_comp_het"}).phase is None
    assert D4Count.from_dict({"group": "G1", "count": 0, "status": "confirmed"}).count == 0 and Person.from_dict({}).n_trans is None


@pytest.mark.parametrize(
    "call",
    [
        lambda: S02Gate.from_dict({"state": "MAYBE"}),
        lambda: S02Gate.from_dict({"state": "OK", "permits": {"nonsense": True}}),
        lambda: S02Gate.from_dict({"state": "OK", "permits": {"denovo": "yes"}}),
        lambda: S02Gate.from_dict([]),
        lambda: S16Evidence.from_dict({"origin": "something_else"}),
        lambda: S16Evidence.from_dict({"segregation": {"status": "OK", "points": "3"}}),
        lambda: S16Evidence.from_dict(
            {"segregation": {"status": "OK", "points": 3.0, "criterion": "PP1", "ruleset": "r", "pp4_coupled": "yes", "human_confirmation_required": True}}
        ),
        lambda: S03Model.from_dict({"model": "m", "phase": "sideways"}),
        lambda: S03Model.from_dict({"model": "m", "second_allele_class": "X"}),
        lambda: D4Count.from_dict({"group": "G", "count": -1, "status": "confirmed"}),
        lambda: D4Count.from_dict({"group": "G", "count": True, "status": "confirmed"}),
        lambda: D4Count.from_dict({"group": "G", "count": 1, "status": "maybe"}),
        lambda: Person.from_dict({"n_trans": 0}),
        lambda: Person.from_dict({"phenotype_level": "a b"}),
        lambda: BridgeInput.from_dict({"variant": "not a key", "s02": {"state": "OK"}}),
        lambda: BridgeInput.from_dict({"variant": VARIANT, "gene": "a b", "s02": {}}),
        lambda: BridgeInput.from_dict({"variant": VARIANT, "s02": {}, "as_of": "tomorrow"}),
        lambda: BridgeInput.from_dict({"variant": VARIANT}),
    ],
)
def test_an_input_outside_its_contract_raises_a_contract_error_that_never_echoes_it(call):
    with pytest.raises((ContractError, ValueError)) as caught:
        call()
    if isinstance(caught.value, ContractError):
        assert caught.value.code and caught.value.path and "yes" not in str(caught.value) and "sideways" not in str(caught.value)


def test_from_dict_ignores_unknown_top_level_keys_and_reads_the_json_form():
    data = {
        "variant": VARIANT,
        "gene": "GENE_A",
        "s02": {"state": "OK", "permits": {"denovo": True}},
        "s16": {"origin": "de_novo_candidate"},
        "person": {"phenotype_level": "L_high"},
        "extra_key": {"anything": 1},
    }
    out = bridge(BridgeInput.from_dict(data), PLACEHOLDER_TABLES)
    assert out["variant"] == VARIANT and out["gene"] == "GENE_A" and out["drafts"][0]["points"] == 4 and out["notice"].startswith("Research use only")
    assert out["risk_ledger"] == {"stage": "4f", "guarantee": "none"}
