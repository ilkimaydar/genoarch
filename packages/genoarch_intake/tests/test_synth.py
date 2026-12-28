"""The synthetic generator: every case is marked and invented, seeds are reproducible, pairwise combinations and golden files are stable."""
import copy
import json

import pytest
from genoarch_intake import synth
from genoarch_intake.engine import RuleEngine
from genoarch_schema import CaseIntake, CaseSpec, canonical_json
from pydantic import ValidationError

from ._golden import assert_golden

ENGINE = RuleEngine()
SEED = 20261223


# ---- labels and hygiene ---------------------------------------------------------------------------------------------------------------
def test_every_case_is_marked_synthetic_and_invented():
    for built in synth.random_cases(SEED, 100) + [p.case for p in synth.pairwise_cases() if p.case] + [b for _, b in synth.check_cases()]:
        envelope = built.envelope()
        assert envelope["_label"] == synth.SYNTH_LABEL and envelope["_label"].startswith("SYNTHETIC")
        assert envelope["format"] == synth.ENVELOPE_FORMAT
        assert built.case["case_id"].startswith("case_synth")
        assert built.case["f1_case_ref"] is None or built.case["f1_case_ref"].startswith("SYNTH")


def test_the_data_file_is_labelled_and_names_no_real_person_or_address():
    text = synth.CHECKS_PATH.read_text(encoding="utf-8")
    assert text.count("SYNTHETIC") >= 3 and chr(64) not in text and "http" not in text.lower()
    assert synth.synthetic_data()["label"].startswith("SYNTHETIC")


def test_generated_envelopes_hold_no_address_or_link():
    text = synth.envelope_text(synth.random_cases(SEED, 200))
    assert chr(64) not in text and "http" not in text.lower()


def test_gene_tokens_and_the_accession_are_made_up():
    pools = synth.synthetic_data()["pools"]
    assert all(g.startswith("GENE") for g in pools["genes"]) and pools["transcript_prefix"].startswith("NM_999")


def test_the_data_file_without_its_label_is_refused(monkeypatch, tmp_path):
    unlabelled = tmp_path / "unlabelled.yaml"
    unlabelled.write_text("label: nothing special\n", encoding="utf-8")
    monkeypatch.setattr(synth, "CHECKS_PATH", unlabelled)
    synth._data.cache_clear()
    try:
        with pytest.raises(synth.SynthError, match="SYNTHETIC label"):
            synth.synthetic_data()
    finally:
        monkeypatch.undo()
        synth._data.cache_clear()
    assert synth.synthetic_data()["label"].startswith("SYNTHETIC")


# ---- seeds ------------------------------------------------------------------------------------------------------------------------
def test_the_same_seed_gives_the_same_case_bytes():
    for seed in (0, 1, 7, 12345, SEED):
        assert canonical_json(synth.random_case(seed).envelope()) == canonical_json(synth.random_case(seed).envelope())


def test_different_seeds_give_different_cases():
    texts = {canonical_json(synth.random_case(seed).envelope()) for seed in range(60)}
    assert len(texts) >= 58


def test_a_seed_is_a_non_negative_integer():
    for bad in (-1, True, 1.5, "3", None):
        with pytest.raises(synth.SynthError):
            synth.random_case(bad)  # type: ignore[arg-type]
    with pytest.raises(synth.SynthError):
        synth.random_cases(1, -1)


def test_generated_cases_validate_with_the_shipped_models():
    for built in synth.random_cases(SEED, 300):
        case, intake = built.models()
        assert isinstance(case, CaseSpec) and (intake is None or isinstance(intake, CaseIntake))
        assert case.case_id == built.case["case_id"]


def test_the_generator_covers_the_interesting_corners():
    cases = synth.random_cases(SEED, 600)
    assert any(c.intake is None for c in cases)
    assert any("names a test the ledger lacks" in " ".join(c.notes) for c in cases)
    assert any(c.notes and c.notes[0].startswith("base with triggers") for c in cases)
    assert {len(c.case["prior_tests"]) for c in cases} >= {0, 1, 2, 3, 4}
    assert {c.case["assembly"] for c in cases} == {None, "GRCh37", "GRCh38"}
    assert {c.case["onset_hpo"] is None for c in cases} == {True, False}


def test_random_raw_cases_fail_validation_exactly_when_they_say_so():
    built = [synth.random_raw_case(n) for n in range(200)]
    invalid = [b for b in built if any(note.startswith("invalid on purpose") for note in b.notes)]
    assert 20 <= len(invalid) <= 90
    for item in invalid:
        with pytest.raises(ValidationError):
            item.models()
    for item in built:
        if item not in invalid:
            item.models()


def test_a_random_raw_case_is_a_random_case_when_not_invalidated():
    for n in range(40):
        raw = synth.random_raw_case(n)
        if not any(note.startswith("invalid on purpose") for note in raw.notes):
            assert raw.case == synth.random_case(n).case and raw.name == synth.random_case(n).name


# ---- operations ------------------------------------------------------------------------------------------------------------------
def test_set_changes_a_dict_key_and_a_list_item_and_leaves_the_input_alone():
    case, intake = synth.base_pair()
    before = copy.deepcopy((case, intake))
    ops = [["set", "case.onset_hpo", None], ["set", "case.prior_tests.1.report_year", 2001], ["set", "intake.extra", 1]]
    new_case, new_intake = synth.apply_ops(case, intake, ops)
    assert new_case["onset_hpo"] is None and new_case["prior_tests"][1]["report_year"] == 2001 and new_intake["extra"] == 1
    assert (case, intake) == before


def test_delete_removes_a_key():
    case, intake = synth.base_pair()
    new_case, _ = synth.apply_ops(case, intake, [["delete", "case.assembly"]])
    assert "assembly" not in new_case


@pytest.mark.parametrize(
    "ops",
    [
        [["set", "other.x", 1]], [["set", "case", 1]], [["set", "case.prior_tests.9.result", "x"]], [["set", "case.nope.deeper", 1]], [["delete", "case.nope"]],
        [["delete", "case.prior_tests.9"]], [["set", "case.prior_tests.x.result", 1]],
    ],
)
def test_operations_that_cannot_be_applied_raise(ops):
    case, intake = synth.base_pair()
    with pytest.raises(synth.SynthError):
        synth.apply_ops(case, intake, ops)


def test_an_operation_on_a_missing_intake_raises():
    case, _ = synth.base_pair()
    with pytest.raises(synth.SynthError, match="no intake"):
        synth.apply_ops(case, None, [["set", "intake.f1_gate", "OPEN"]])


def test_expand_ops_splices_sets_and_resolves_fragments():
    ops = synth.expand_ops([{"$ops": "vus_listed"}, ["set", "case.phenotype_terms", {"$ref": "excluded_only"}]])
    assert [op[1] for op in ops] == ["case.prior_tests.0.result", "intake.prior_variants_status", "intake.prior_variants", "case.phenotype_terms"]
    assert ops[2][2][0]["variant_id"] == "V01" and len(ops[3][2]) == 2


@pytest.mark.parametrize("bad", [[{"$ops": "nope"}], [["set", "case.x", {"$ref": "nope"}]], [["remove", "case.x"]], ["set"], [{"x": 1}]])
def test_expand_ops_refuses_unknown_names_and_shapes(bad):
    with pytest.raises(synth.SynthError):
        synth.expand_ops(bad)


def test_build_case_with_no_ops_is_the_base_and_validates():
    built = synth.build_case("base", [])
    assert (built.case, built.intake) == synth.base_pair()
    built.models()


def test_check_cases_filters_by_kind_and_refuses_an_unknown_kind(monkeypatch):
    assert len(synth.check_cases("rule_case")) == 26 and len(synth.check_cases()) == 42
    data = synth.synthetic_data()
    data["checks"][0]["kind"] = "mystery"
    monkeypatch.setattr(synth, "_data", lambda: data)
    with pytest.raises(synth.SynthError, match="unknown check kind"):
        synth.check_cases()


# ---- pairwise ---------------------------------------------------------------------------------------------------------------------
def test_there_is_a_trigger_for_each_of_the_twenty_rules_and_one_case_for_each():
    assert synth.trigger_rules() == [f"R{n:02d}" for n in range(1, 21)]
    for built in synth.single_trigger_cases():
        rule = built.name.removeprefix("SINGLE_")
        result = ENGINE.triage(*built.models())
        assert synth.trigger_flag(rule) in synth.flagged(result)


def test_there_are_190_pairs_and_the_documented_ones_are_exactly_those_that_cannot_be_set_at_once():
    pairs = synth.pairwise_cases()
    assert len(pairs) == 190 and len({p.pair for p in pairs}) == 190
    masked = set()
    for pair in pairs:
        if pair.case is None:
            assert pair.note
            masked.add(pair.pair)
            continue
        flagged = set(synth.flagged(ENGINE.triage(*pair.case.models())))
        if not {synth.trigger_flag(pair.pair[0]), synth.trigger_flag(pair.pair[1])} <= flagged:
            masked.add(pair.pair)
    documented = synth.documented_incompatible()
    assert masked == set(documented) and len(documented) == 12
    assert all(len(reason) > 20 for reason in documented.values())


def test_a_pair_name_and_note():
    pair = synth.pairwise_cases()[0]
    assert pair.name == "PAIR_R01_R02" and pair.case is not None and pair.case.name == "PAIR_R01_R02"
    unbuilt = next(p for p in synth.pairwise_cases() if p.case is None)
    assert unbuilt.pair[0] == "R07" and "cannot be applied after" in unbuilt.note


def test_pairwise_golden_file():
    assert_golden("pairwise.tsv", synth.pairwise_golden_text(ENGINE.triage_raw))


def test_random_cases_golden_file():
    assert_golden("random_cases.tsv", synth.random_golden_text(ENGINE.triage_raw, 7, 60))


def test_the_golden_text_is_the_same_on_a_second_run_byte_for_byte():
    assert synth.pairwise_golden_text(ENGINE.triage_raw) == synth.pairwise_golden_text(RuleEngine().triage_raw)
    assert synth.random_golden_text(ENGINE.triage_raw, 3, 20) == synth.random_golden_text(RuleEngine().triage_raw, 3, 20)


def test_golden_lines_have_five_columns_and_known_words():
    lines = synth.pairwise_golden_text(ENGINE.triage_raw).splitlines()
    assert lines[0].startswith("#") and len(lines) == 191
    words = {line.split("\t")[1] for line in lines[1:]}
    assert words == {"composed", "masked", "not_built"}
    assert all(len(line.split("\t")) == 5 for line in lines[1:])


# ---- reading results and the command line ----------------------------------------------------------------------------------------
def test_flagged_text_lists_subjects():
    result = ENGINE.triage(*synth.build_case("two", [["set", "case.prior_tests.0.data_available", []]]).models())
    assert synth.flagged_text(result) == "R11:T01,R20:T01"
    assert synth.flagged_text(ENGINE.triage(*synth.build_case("none", []).models())) == "-"
    assert synth.result_digest(result).startswith("sha256:") and len(synth.result_digest(result)) == 71


def test_the_command_line_writes_json_lines(capsys):
    assert synth.main(["random", "5", "3"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 3 and all(json.loads(line)["_label"] == synth.SYNTH_LABEL for line in lines)
    assert synth.main(["pairwise"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 183  # 190 pairs, 7 of which cannot be built


@pytest.mark.parametrize("argv", [[], ["random"], ["random", "1"], ["random", "a", "2"], ["pairwise", "extra"], ["other"]])
def test_the_command_line_refuses_other_arguments(capsys, argv):
    assert synth.main(argv) == 2
    assert "usage" in capsys.readouterr().err
