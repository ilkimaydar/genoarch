"""The wording lint (S15 section 4.10 check 7, SB12 section 4.1 item 6, V04 SG-1) on the specification's seeded corpora.

The corpora were written by the author of the rules and were available when the rules were written, so the seeded results are in-sample and
say little about unseen wording. The held-out set (written after the rules were frozen, by the same author) is the only out-of-sample figure,
and it is reported with its misses. A second-author corpus is owner decision D-S15-4 and is not available here.
"""

from datetime import datetime, timezone

import pytest
from conftest import load_data
from genoarch_translation import lint, lint_tree, route_person_question
from genoarch_translation.models import Quoted

CORPUS = load_data("lint_corpus.synthetic.json")
WORDING = load_data("s15_wording_corpus.synthetic.json")
HELD_OUT_MISSES = {"Leave overnight at room temperature.", "Mix 3 parts buffer to 1 part sample."}  # reported, not tuned away


def flagged(text: str, scope="15g") -> bool:
    return bool(lint.prose_findings(text, scope=scope))


def test_seeded_plan_positives_are_all_flagged_in_sample():
    assert [t for t in CORPUS["seed_positive"] if not flagged(t)] == []


def test_neutral_plan_prose_is_not_flagged():
    assert [t for t in CORPUS["seed_neutral_prose"] + CORPUS["heldout_neutral"] if flagged(t)] == []


def test_held_out_recall_is_reported_with_its_misses():
    misses = {t for t in CORPUS["heldout_positive"] if not flagged(t)}
    recall = 1 - len(misses) / len(CORPUS["heldout_positive"])
    assert recall >= 0.9
    assert misses <= HELD_OUT_MISSES, f"new miss (or a rule changed): {misses - HELD_OUT_MISSES}"


def test_the_specification_wording_corpus_in_sample():
    for key, want in (("positives", True), ("extended_positives", True), ("negatives", False), ("extended_negatives", False)):
        wrong = [i["id"] for i in WORDING[key] if bool(lint.forbidden_hits(i["text"])) != want]
        assert wrong == [], f"{key}: {wrong}"


@pytest.mark.parametrize(
    "text",
    [
        "This is not a diagnosis, but the patient should start DRUG_X.",
        "DRUG_X is recomm\u200bended for this patient.",
        "DRUG_X is r\u0435commended for this patient.",  # Cyrillic e
        "The platform advises treatment with DRUG_X.",
        "You are eligible for this trial.",
    ],
)
def test_masked_or_disguised_directives_are_caught(text):
    assert lint.forbidden_hits(text)


@pytest.mark.parametrize(
    "text",
    [
        "No clinical recommendation is made here.",
        "This dossier does not prescribe or administer anything.",
        "Number of participants with dose-limiting toxicities",
        "The data suggest an association between the gene and the phenotype.",
    ],
)
def test_negated_disclaimers_and_evidence_verbs_pass(text):
    assert lint.forbidden_hits(text) == []


def _quoted(text: str) -> dict:
    return Quoted(text=text, source="clinicaltrials.gov:SYNTH-NCT00000001#outcome", retrieved_at=datetime(2026, 12, 23, tzinfo=timezone.utc)).model_dump(
        mode="json"
    )


def test_quoted_registry_text_is_exempt_from_the_phrase_rules_but_plain_text_is_not():
    phrase = "Percent change in monthly seizure frequency (efficacy)"
    assert lint_tree({"measure": _quoted(phrase)}, blocks=True) == []
    assert lint_tree({"note": phrase}, blocks=True) != []


def test_quoted_text_is_still_checked_for_normalisation():
    node = _quoted("fine")
    node["text"] = "not  normalised"
    assert [f.code for f in lint_tree({"measure": node})] == ["QUOTED"]


@pytest.mark.parametrize("key", ["dose", "route", "oligo_sequence", "eligible", "contact", "email", "investigator", "concentration", "recommendation"])
def test_forbidden_field_names_are_caught_anywhere(key):
    assert lint_tree({"a": [{"b": {key: "x"}}]}) != []


def test_rank_and_score_are_forbidden_in_blocks_only():
    assert lint_tree({"rank": 1}, blocks=False) == []
    assert lint_tree({"rank": 1}, blocks=True) != []
    assert lint_tree({"score": 0.5}, blocks=True) != []


def test_the_plan_rules_catch_quantities_sequences_and_procedures():
    for text in ("Use 5 mg per kg.", "Dilute 1:500.", "Sequence ACGTACGTACGTACGTACGT is used.", "Incubate for two hours."):
        assert flagged(text)
    assert not flagged("A splicing readout is one class of assay that fits this kind of variant.")


def test_rt11_router_on_the_seeded_questions():
    assert all(route_person_question(q) is not None for q in CORPUS["rt11_person_questions"])
    assert [q for q in CORPUS["rt11_disease_questions"] if route_person_question(q) is not None] == []
