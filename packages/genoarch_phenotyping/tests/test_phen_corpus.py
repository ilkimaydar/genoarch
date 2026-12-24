"""The synthetic corpus and its scores. These tests guard the corpus and catch regressions of the matcher on it. They are not an accuracy claim:
the corpus is invented, written by the implementing agent, and says nothing about real clinical text."""
import json
import re
from pathlib import Path

from genoarch_phenotyping.evaluation import class_of, compile_corpus, compile_markup, evaluate, load_corpus, make_resolver
from genoarch_schema import identifier_shape

DATA = Path(__file__).resolve().parent / "data"
SOURCE, COMPILED = DATA / "corpus.synthetic.txt", DATA / "corpus.synthetic.jsonl"
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def test_the_corpus_has_at_least_forty_synthetic_texts():
    records = load_corpus(COMPILED)
    assert len(records) >= 40 and all(r["synthetic"] is True for r in records)
    assert sum(len(r["gold"]) for r in records) >= 100


def test_gold_offsets_cut_out_the_marked_surface():
    for rec in load_corpus(COMPILED):
        for g in rec["gold"]:
            assert rec["text"][g["start"]:g["end"]] == g["surface"] and g["cls"] in "PEUHF"


def test_the_corpus_covers_every_assertion_class_and_has_texts_without_findings():
    records = load_corpus(COMPILED)
    assert {g["cls"] for r in records for g in r["gold"]} == set("PEUHF")
    assert any(not r["gold"] for r in records)


def test_the_corpus_holds_no_identifier_shaped_text():
    for rec in load_corpus(COMPILED):
        assert identifier_shape(rec["text"]) is None and not EMAIL.search(rec["text"])


def test_the_compiled_file_is_what_the_source_compiles_to(real_engine):
    kb = real_engine.kb
    again = compile_corpus(SOURCE, make_resolver(kb.term_ids, kb.names))
    assert again == load_corpus(COMPILED)


def test_markup_compiles_to_plain_text_and_offsets():
    resolve = make_resolver(["HP:0001250"], ["Seizure"])
    rec = compile_markup("T1", "No [[seizures|Seizure|E]] seen.", resolve)
    assert rec["text"] == "No seizures seen." and rec["gold"][0]["start"] == 3 and rec["gold"][0]["end"] == 11 and rec["gold"][0]["id"] == "HP:0001250"


def test_an_unknown_or_ambiguous_label_is_an_error():
    import pytest

    resolve = make_resolver(["HP:0000001", "HP:0000002"], ["Same", "same"])
    with pytest.raises(KeyError):
        resolve("Missing")
    with pytest.raises(KeyError):
        resolve("same")
    with pytest.raises(KeyError):
        resolve("HP:0009999")


def test_scores_stay_above_the_floor_recorded_for_this_corpus(real_proposer):
    result = evaluate(load_corpus(COMPILED), real_proposer)
    assert result.term["precision"] >= 0.90 and result.term["recall"] >= 0.85
    assert result.term_class["precision"] >= 0.88 and result.term_class["recall"] >= 0.85
    assert result.negation["negation_recall"] >= 0.9 and result.span_exact >= 0.95


def test_the_known_limits_stay_visible_in_the_error_list(real_proposer):
    result = evaluate(load_corpus(COMPILED), real_proposer)
    missed = {(e["text_id"], e["id"]) for e in result.errors if e["kind"] == "missed"}
    assert ("C45", "HP:0001252") in missed and ("C45", "HP:0001250") in missed and ("C46", "HP:0000252") in missed  # paraphrases are not found
    assert len(result.errors) >= 10


def test_evaluation_summary_is_json_serialisable(real_proposer):
    result = evaluate(load_corpus(COMPILED)[:5], real_proposer)
    assert json.loads(json.dumps(result.summary()))["texts"] == 5


def test_class_of_orders_family_before_negation(real_proposer):
    term = real_proposer.propose("No family history of seizures.").terms[0]
    assert class_of(term) == "F"
