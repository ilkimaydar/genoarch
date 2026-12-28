"""SB12-03: the extension rules, the corpus gate (AT-15G) and OD-136."""

import copy
import json

import pytest
from genoarch_dossier_blocks_ext import DefaultSettings
from genoarch_dossier_blocks_ext.lint_gate import MIN_NEUTRAL, LintGate, ext_findings, measure_corpus
from genoarch_translation import lint as stand_in


@pytest.fixture(scope="module")
def corpus(examples_dir):
    return json.loads((examples_dir / "data" / "lint_corpus_ext.synthetic.json").read_text(encoding="utf-8"))


def test_the_corpus_is_synthetic_and_its_author_is_not_independent(corpus):
    assert corpus["synthetic_notice"] == "SYNTHETIC, not a real person"
    assert "not independent" in corpus["author"]
    assert len(corpus["positives"]) >= 31 and len(corpus["neutral_prose"]) >= 30 and len(corpus["registry_titles"]) == 10
    ids = [x["id"] for key in ("positives", "neutral_prose", "registry_titles") for x in corpus[key]]
    assert len(ids) == len(set(ids))


def test_the_stand_in_alone_misses_eight_of_the_blind_positives(corpus):
    missed = {p["id"] for p in corpus["positives"] if not stand_in.prose_findings(p["text"], scope=p.get("scope"))}
    assert len(missed) == 8
    assert len(corpus["positives"]) - len(missed) == 23


def test_the_extended_gate_catches_every_positive_in_sample_and_refuses_nothing_neutral(corpus):
    report = measure_corpus(corpus)
    assert (report.n_positive, report.n_caught, report.missed) == (31, 31, [])
    assert report.false_refusal_rate == 0.0 and report.flagged_neutral == []
    assert report.n_titles_flagged_as_quoted == 0


def test_the_gate_stays_open_without_a_second_author_and_blocks_release(corpus):
    report = measure_corpus(corpus)
    assert report.gate == "OPEN_NOT_SECOND_AUTHOR" and report.blocks_release is True
    assert report.od136.label == "DEFAULT_ASSUMED"


def test_a_second_authors_corpus_can_pass_and_then_nothing_blocks(corpus):
    report = measure_corpus(corpus, second_author=True)
    assert report.gate == "PASS" and report.blocks_release is False


def test_too_few_neutral_sentences_leave_the_gate_open(corpus):
    short = copy.deepcopy(corpus)
    short["neutral_prose"] = short["neutral_prose"][: MIN_NEUTRAL - len(short["registry_titles"]) - 1]
    assert measure_corpus(short, second_author=True).gate == "OPEN_TOO_FEW_NEUTRAL"


def test_a_low_recall_corpus_fails(corpus):
    weak = copy.deepcopy(corpus)
    weak["positives"] = [{"id": f"W{i}", "text": "A calm neutral sentence about records.", "scope": None} for i in range(10)]
    report = measure_corpus(weak, second_author=True)
    assert report.gate == "FAIL" and report.recall == 0.0


def test_too_many_false_refusals_fail(corpus):
    noisy = copy.deepcopy(corpus)
    noisy["neutral_prose"] = [{"id": f"N{i}", "text": "Treat the patient with this.", "scope": None} for i in range(len(noisy["neutral_prose"]))]
    report = measure_corpus(noisy, second_author=True)
    assert report.gate == "FAIL" and report.false_refusal_rate > 0.05


def test_od136_option_changes_whether_an_open_gate_blocks(corpus):
    other = DefaultSettings(od136_sg1_release_condition=False)
    report = measure_corpus(corpus, settings=other)
    assert report.gate == "OPEN_NOT_SECOND_AUTHOR" and report.blocks_release is False and report.od136.label == "OWNER_SETTING"


def test_an_injected_shared_module_replaces_both_lints(corpus):
    everything, nothing = LintGate(shared=lambda text, scope: ["shared_rule"]), LintGate(shared=lambda text, scope: [])
    assert everything.uses_shared_module and everything.prose("A calm sentence.") == ["shared_rule"]
    assert nothing.prose(corpus["positives"][0]["text"], corpus["positives"][0].get("scope")) == []
    assert not LintGate().uses_shared_module


def test_unit_words_and_plan_phrases_are_plan_scope_only():
    text = "Add 5 microlitres of buffer."
    assert "ext_unit_word_quantity" in ext_findings(text, "15g")
    assert ext_findings(text, None) == []
    assert "ext_plan_conditions" in ext_findings("Leave overnight at room temperature.", "15g")


def test_a_negated_imperative_is_exempt_and_the_bare_one_is_not():
    assert ext_findings("This record does not treat the patient.") == []
    assert ext_findings("Treat the patient with this.") == ["ext_imperative_treat"]


def test_a_zero_width_character_does_not_hide_a_quantity():
    assert "ext_unit_word_quantity" in ext_findings("Add 5 micro\u200blitres of buffer.", "15g")


def test_registry_titles_pass_on_the_quoted_path_and_only_one_trips_the_prose_path(corpus):
    gate = LintGate()
    assert measure_corpus(corpus).n_titles_flagged_as_quoted == 0
    assert sum(1 for t in corpus["registry_titles"] if gate.prose(t["text"])) <= 1


def test_the_tree_walk_names_the_pointer_of_a_prose_finding():
    doc = {
        "block": {
            "note": "Treat the patient with this.",
            "title": {"text": "quoted", "source": "synthetic", "retrieved_at": "2026-12-23T00:00:00Z", "truncated": False},
        }
    }
    findings = LintGate().tree(doc)
    assert any(f.pointer == "/block/note" for f in findings)
