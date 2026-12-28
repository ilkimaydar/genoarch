"""S05-T1 and the DEFAULT_ASSUMED table: the freeze file, the upstream checks R1 and R2, the registration proposal."""

import copy
import json

import pytest
from _ext_util import load, s05_input, s05_resources
from genoarch_reconcile_ext import contract, defaults
from genoarch_reconcile_ext._base import SYNTHETIC_NOTICE, Strict, error_places
from pydantic import ValidationError


def test_every_decision_has_an_id_a_summary_and_known_settings():
    fields = set(defaults.ExtSettings.model_fields)
    ids = [d.decision_id for d in defaults.DECISIONS]
    assert len(ids) == len(set(ids)) == 12
    assert set(ids) == {"S05-T1", "S05-T2", "S05-T8", "S05-T10"} | {f"SB5-D{i}" for i in range(1, 9)}
    for d in defaults.DECISIONS:
        assert set(d.settings) <= fields and d.summary and d.consequence
    # every setting belongs to some decision, so no value can change without a label
    assert {s for d in defaults.DECISIONS for s in d.settings} == fields


def test_assumed_labels_default_and_caller_set_values_differently():
    base = defaults.assumed("SB5-D4")
    assert base == [{"label": "DEFAULT_ASSUMED", "decision_id": "SB5-D4", "setting": "ordering", "value": "cost_class_then_gain"}]
    changed = defaults.assumed("SB5-D4", defaults.DEFAULT_SETTINGS.model_copy(update={"ordering": "gain_per_cost"}))
    assert changed[0]["label"] == "CALLER_SET" and changed[0]["value"] == "gain_per_cost"


def test_structural_decisions_carry_no_setting_and_say_so():
    row = defaults.assumed("SB5-D3")
    assert row == [{"label": "DEFAULT_ASSUMED", "decision_id": "SB5-D3", "setting": None, "value": None}]


def test_unknown_decision_id_is_refused():
    with pytest.raises(KeyError):
        defaults.decision("SB5-D99")


def test_settings_reject_unknown_names_and_values():
    with pytest.raises(ValidationError):
        defaults.ExtSettings(ordering="alphabetical")
    with pytest.raises(ValidationError):
        defaults.ExtSettings(surprise=1)


def test_freeze_file_is_byte_identical_to_the_record_and_has_no_drift():
    assert contract.FREEZE_FILE.read_text(encoding="utf-8") == contract.freeze_text()
    assert contract.check_freeze(contract.load_frozen()) == []
    rec = contract.load_frozen()
    assert rec["status"] == "FROZEN_DRAFT" and rec["signed_off"] is False and rec["label"] == "DEFAULT_ASSUMED" and rec["decision_id"] == "S05-T1"


def test_freeze_drift_is_named_when_a_model_field_or_a_vocabulary_moves():
    rec = copy.deepcopy(contract.load_frozen())
    model = next(iter(rec["models"]))
    rec["models"][model] = rec["models"][model][:-1]
    vocab = next(iter(rec["vocabularies"]))
    rec["vocabularies"][vocab] = rec["vocabularies"][vocab] + ["invented_word"]
    problems = contract.check_freeze(rec)
    assert any(model in p for p in problems) and any(vocab in p for p in problems)


def test_contract_table_covers_the_nine_frozen_models():
    table = contract.contract_table()
    assert len(table) == len(contract.FROZEN_MODELS) == 9
    assert all(rows and all(len(r) >= 2 for r in rows) for rows in table.values())


def test_r1_met_not_met_and_not_checkable():
    inp, res = s05_input(), s05_resources()
    assert contract.check_r1(None, inp.variants, res).status == "NOT_CHECKABLE"
    assert contract.check_r1(inp.phenotype, [], res).status == "MET"
    assert contract.check_r1(inp.phenotype, inp.variants, res.model_copy(update={"gene_disease": []})).status == "NOT_CHECKABLE"
    full = contract.check_r1(inp.phenotype, inp.variants, res)
    ph = inp.phenotype.model_copy(update={"diseases": [d for d in inp.phenotype.diseases if d.id != "SYNTH:0002"]})
    short = contract.check_r1(ph, inp.variants, res)
    assert full.status == "MET" and short.status == "NOT_MET" and any("SYNTHG2" in i for i in short.items)


def test_r2_accepts_mt_keys_and_names_bad_ids_by_place_only():
    ok = contract.check_r2(["1-2000300-T-C", "MT-8993-T-G", "X-100-A-G"], ["G1"], {"G1": ["AD"]})
    assert ok.status == "MET"
    bad = contract.check_r2(["1-2000300-T-C", "rs123", "chr1:5:A>G"], ["G1", "G2"], {"G1": ["AD"]})
    assert bad.status == "NOT_MET"
    assert bad.items == ["id_not_a_key:variants[1]", "id_not_a_key:variants[2]", "no_moi:G2"]
    assert not any("rs123" in i or "chr1" in i for i in bad.items)


def test_registration_is_a_proposal_with_both_conflicts_named():
    reg = contract.a10_registration()
    assert reg.status == "PROPOSED" and reg.stage.stage_id == "reconcile" and reg.stage.credits == 0 and reg.stage.external_calls == 0
    assert reg.proposed_new_reasons == ["inseparable_candidates"]
    assert set(reg.conflicts) == {"PLACEMENT_T1_CPU_NOT_IN_DAG_ENUM", "REASON_NOT_IN_SCHEMA_ENUM:inseparable_candidates"}
    text = contract.registration_text(reg)
    assert "PROPOSED" in text and "inseparable_candidates" in text


def test_registration_without_the_extra_reason_drops_it_and_its_conflict():
    reg = contract.a10_registration(defaults.DEFAULT_SETTINGS.model_copy(update={"propose_inseparable_reason": False}))
    assert reg.proposed_new_reasons == [] and "REASON_NOT_IN_SCHEMA_ENUM:inseparable_candidates" not in reg.conflicts
    assert reg.default_assumed[0]["label"] == "CALLER_SET"


def test_strict_base_forbids_extra_fields_and_hides_values_in_errors():
    class M(Strict):
        a: int

    with pytest.raises(ValidationError) as ei:
        M(a="not a number with SECRET-LOOKING-TEXT", extra=1)
    assert "SECRET-LOOKING-TEXT" not in str(ei.value)
    assert error_places(ei.value) == ["a", "extra"]


def test_examples_carry_the_notice_and_load():
    assert load("worked_case.synthetic.json")["case_id"] == "SYNTH-EXT-0001"
    assert json.loads((s05_input.__globals__["EXAMPLES"] / "worked_case.synthetic.json").read_text())["synthetic_notice"] == SYNTHETIC_NOTICE
