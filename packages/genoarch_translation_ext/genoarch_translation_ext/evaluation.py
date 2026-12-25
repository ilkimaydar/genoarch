"""Scoring helpers for the named acceptance tests (SB13 section 8.2): precision and recall for the 15j match, agreement for the 15k labels, and a
planted-defect catch rate for the 15l audit.

The gold sets themselves are owner work (hand labels by a reviewer, two independent readers); these functions only compute the figures the spec names, so
that a later wave can feed them real labels. Run on synthetic labels they show that the functions work, not how well the rules perform. Research use only.
"""

from __future__ import annotations

from typing import Optional

STRONG = ("high", "medium")


def precision_recall(predicted: dict[str, str], gold: dict[str, bool]) -> dict[str, Optional[float]]:
    """AT-15J: precision and recall for the `high` and `medium` match classes against hand labels. `predicted` maps an NCT id to its match confidence (a
    record that was not matched is absent); `gold` maps every labelled NCT id to True when the record is a true match. None where a denominator is zero."""
    positive = {k for k, v in predicted.items() if v in STRONG and k in gold}
    truth = {k for k, v in gold.items() if v}
    hits = len(positive & truth)
    return {
        "precision": hits / len(positive) if positive else None,
        "recall": hits / len(truth) if truth else None,
        "n_labelled": float(len(gold)),
    }


def agreement(first: dict[str, list[str]], second: dict[str, list[str]]) -> Optional[float]:
    """AT-15K: the share of items on which two readers gave the same set of classes (simple agreement over the items both labelled; no chance
    correction, because the spec names a plain agreement figure). None when the readers share no item."""
    shared = sorted(set(first) & set(second))
    if not shared:
        return None
    same = sum(sorted(set(first[k])) == sorted(set(second[k])) for k in shared)
    return same / len(shared)


def small_classes(labels: dict[str, list[str]], floor: int = 10) -> list[str]:
    """Classes with fewer than `floor` labelled items; the spec reports these and does not claim them (AT-15K)."""
    counts: dict[str, int] = {}
    for classes in labels.values():
        for name in set(classes):
            counts[name] = counts.get(name, 0) + 1
    return sorted(name for name, n in counts.items() if n < floor)


def catch_rate(planted: dict[str, str], observed: dict[str, list[str]]) -> dict[str, float]:
    """AT-15L: for claims with a planted defect (`planted` maps claim id to the reason code) the share whose audit row carries that reason, and for the
    clean claims (ids in `observed` but not in `planted`) the share that were wrongly failed."""
    caught = sum(reason in observed.get(claim, []) for claim, reason in planted.items())
    clean = [claim for claim in observed if claim not in planted]
    false_fail = sum(bool(observed[claim]) for claim in clean)
    return {
        "caught": caught / len(planted) if planted else 1.0,
        "false_fail": false_fail / len(clean) if clean else 0.0,
    }
