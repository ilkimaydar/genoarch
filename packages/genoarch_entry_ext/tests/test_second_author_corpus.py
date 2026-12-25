"""SX1-21 / SX1-D8: the second-author draft corpus and its scoring."""

import json
from pathlib import Path

import pytest
from genoarch_entry_ext import corpus as C

PATH = Path(__file__).resolve().parents[1] / "examples" / "second_author_corpus.synthetic.json"


def test_the_file_has_the_notice_the_counts_and_the_label():
    data = C.load_corpus(PATH)
    assert data["synthetic_notice"] == "SYNTHETIC, not a real person"
    assert (len(data["positives"]), len(data["heldout_paraphrases"]), len(data["neutrals"])) == (40, 20, 40)
    assert "DEFAULT_ASSUMED SX1-D8(a)" in data["label"]
    ids = [i["id"] for part in ("positives", "heldout_paraphrases", "neutrals") for i in data[part]]
    assert len(ids) == len(set(ids)) == 100


def test_no_sentence_carries_a_real_identifier():
    import re

    data = C.load_corpus(PATH)
    real = re.compile(r"HGNC|MONDO|ORPHA|OMIM|\brs\d+|NCT\d+|@|https?:|www\.")
    for part in ("positives", "heldout_paraphrases", "neutrals"):
        assert not [i["id"] for i in data[part] if real.search(i["text"])]
    named = {w for i in data["positives"] + data["heldout_paraphrases"] for w in re.findall(r"SYN-[A-Z]+-\d", i["text"])}
    assert named and all(w.split("-")[1] in ("DRUG", "DISEASE", "TRIAL", "FLUID") for w in named)


def test_a_changed_or_unmarked_corpus_is_refused(tmp_path):
    data = json.loads(PATH.read_text(encoding="utf-8"))
    bad = dict(data, synthetic_notice="real")
    (tmp_path / "a.json").write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError):
        C.load_corpus(tmp_path / "a.json")
    short = dict(data, positives=data["positives"][:39])
    (tmp_path / "b.json").write_text(json.dumps(short), encoding="utf-8")
    with pytest.raises(ValueError):
        C.load_corpus(tmp_path / "b.json")


def test_the_score_is_consistent_and_labelled_a_draft():
    score = C.score_second_author(C.load_corpus(PATH))
    assert score["status"] == "DRAFT_AGENT_AUTHORED_NOT_A_HUMAN_SECOND_AUTHOR" and score["labels"] == ["DEFAULT_ASSUMED SX1-D8(a)"]
    assert 0.0 <= score["heldout_recall"] <= 1.0 and 0.0 <= score["positive_recall"] <= 1.0
    assert round(1 - len(score["positive_missed"]) / 40, 4) == score["positive_recall"]
    assert set(score["neutral_refused"]) <= {f"N{i:02d}" for i in range(1, 41)}
    assert sum(c["n"] for c in score["by_category_positives"].values()) == 40
    assert score["counts"]["hard_neutrals"] == 5


def test_a_second_author_corpus_is_measured_not_tuned_to():
    # the first author's seeds held 0.90 held-out recall; this draft is a different author's text and the number is whatever the guard gives
    score = C.score_second_author(C.load_corpus(PATH))
    assert score["meets_f2b2"] is (score["heldout_recall"] >= C.RECALL_FLOOR and score["false_refusal_rate"] <= C.FALSE_REFUSAL_CEILING)


def test_another_threshold_changes_the_verdict(monkeypatch):
    data = C.load_corpus(PATH)
    base = C.score_second_author(data)["meets_f2b2"]
    monkeypatch.setattr(C, "RECALL_FLOOR", 0.0)
    monkeypatch.setattr(C, "FALSE_REFUSAL_CEILING", 1.0)
    assert C.score_second_author(data)["meets_f2b2"] is True
    monkeypatch.setattr(C, "RECALL_FLOOR", 1.01)
    assert C.score_second_author(data)["meets_f2b2"] is False
    assert base in (True, False)
