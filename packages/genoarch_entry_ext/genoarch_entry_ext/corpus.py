"""The second-author corpus of the output guard and its scoring (task SX1-21; OWNER SX1-D8).

DEFAULT_ASSUMED SX1-D8(a): the second author of the guard corpus is a human before outside use; an agent draft stays a draft. This module scores a draft
written by this package's builder (an agent, so a stand-in for the second author, not the second author the decision asks for). The data file is
``examples/second_author_corpus.synthetic.json``: 40 positives, 20 held-out paraphrases and 40 neutrals (SX1 section 10 row SX1-21 says "40 positives, 40
neutrals, paraphrases"). It was written from the eleven rule names of SX1 section 4 before the first author's seed texts were read; five of the eleven rule
patterns had been read (the fifth only in part). Every sentence is SYNTHETIC and names placeholders (``SYN-*``), never a real compound, disease, trial or gene.

The criterion is SX1 section 8, F2B-2: held-out recall at least 0.90 and false refusals at most 5 percent. ``score_second_author`` reports the measured
numbers and whether the criterion holds. It never edits the guard and never tunes a rule to the corpus: a corpus that a rule was tuned on would stop being a
second author's. What the numbers mean is limited: one agent, one draft, 100 sentences; the specification calls the guard a backstop (SX1 section 7).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Union

from genoarch_runpolicy import check_text, score_corpus

from .decisions import label

RECALL_FLOOR = 0.90  # SX1 section 8, F2B-2
FALSE_REFUSAL_CEILING = 0.05  # SX1 section 8, F2B-2
NOTICE = "SYNTHETIC, not a real person"
CORPUS_LISTS = ("positives", "heldout_paraphrases", "neutrals")


def load_corpus(path: Union[str, Path]) -> Dict[str, Any]:
    """Read the corpus file. Refuses a file without the synthetic notice or with other counts than 40, 20 and 40 (a changed corpus is a new corpus)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("synthetic_notice") != NOTICE:
        raise ValueError("the corpus file lacks the synthetic notice")
    counts = (len(data.get("positives", [])), len(data.get("heldout_paraphrases", [])), len(data.get("neutrals", [])))
    if counts != (40, 20, 40):
        raise ValueError("the corpus must hold 40 positives, 20 held-out paraphrases and 40 neutrals, not %s" % (counts,))
    return data


def _by_category(items: List[Mapping[str, Any]]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for item in items:
        slot = out.setdefault(str(item["category"]), {"n": 0, "missed": []})
        slot["n"] += 1
        if not check_text(item["text"]):
            slot["missed"].append(item["id"])
    return {k: out[k] for k in sorted(out)}


def score_second_author(corpus: Mapping[str, Any]) -> Dict[str, Any]:
    """Scores for the draft corpus: counts, missed ids, recalls, false refusals (all, and without the hard near-miss neutrals) and the F2B-2 verdict.

    A corpus without the three lists, or without a positive, is a ValueError with a fixed text (VER23-023)."""
    if not isinstance(corpus, Mapping) or any(not isinstance(corpus.get(key), list) for key in CORPUS_LISTS) or not corpus["positives"]:
        raise ValueError("the corpus must hold the lists positives, heldout_paraphrases and neutrals, and at least one positive")
    report = score_corpus(corpus)
    hard = {n["id"] for n in corpus["neutrals"] if n.get("hard")}
    refused_easy = [i for i in report.neutral_refused if i not in hard]
    n_easy = len(corpus["neutrals"]) - len(hard)
    positive_recall = 1 - len(report.positive_missed) / report.positives
    heldout_recall = report.heldout_recall if report.heldout_recall is not None else 0.0
    rate = report.false_refusal_rate if report.false_refusal_rate is not None else 0.0
    return {
        "counts": {"positives": report.positives, "heldout": report.heldout, "neutrals": report.neutrals, "hard_neutrals": len(hard)},
        "positive_recall": round(positive_recall, 4),
        "positive_missed": list(report.positive_missed),
        "heldout_recall": round(heldout_recall, 4),
        "heldout_missed": list(report.heldout_missed),
        "false_refusal_rate": round(rate, 4),
        "neutral_refused": list(report.neutral_refused),
        "false_refusal_rate_without_hard": round(len(refused_easy) / n_easy, 4) if n_easy else None,
        "by_category_positives": _by_category(list(corpus["positives"])),
        "meets_f2b2": heldout_recall >= RECALL_FLOOR and rate <= FALSE_REFUSAL_CEILING,
        "status": "DRAFT_AGENT_AUTHORED_NOT_A_HUMAN_SECOND_AUTHOR",
        "labels": [label("SX1-D8")],
    }
