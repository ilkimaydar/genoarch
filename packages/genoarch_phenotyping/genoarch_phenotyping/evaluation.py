"""Evaluation of the lexical proposer on the synthetic corpus in `tests/data`. It says nothing about real clinical text.

The corpus is invented text written by the implementing agent, annotated by concept (a label looked up in the shipped index, or an HPO id).
A surface that the dictionary can reach was annotated with the label the dictionary holds for it, so recall on such surfaces is optimistic by
construction; surfaces the dictionary cannot reach (paraphrases, unlisted spellings) are in the corpus on purpose and count as misses.

Classes: P present, E negated, U uncertain, H hypothetical, F about a relative. A predicted term gets the class of its assertion and review
reasons (`class_of`). Scores are micro-averaged over the corpus: term level (HPO id only), term plus class, exact span, and negation.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import S1aTerm

MARK = re.compile(r"\[\[([^|\]]+)\|([^|\]]+)\|([PEUHF])\]\]")


def class_of(term: S1aTerm) -> str:
    """The corpus class of a predicted term: F when about a relative, else E when excluded, then H, U, and P."""
    reasons = set(term.review_reasons)
    if "family" in reasons:
        return "F"
    if term.assertion == "excluded":
        return "E"
    if "hypothetical" in reasons:
        return "H"
    if "uncertain" in reasons:
        return "U"
    return "P"


def make_resolver(term_ids: list[str], names: list[str]) -> Callable[[str], str]:
    """A function from an annotation label (exact, any case) or `HP:` id to an id of the index; raises KeyError when it names none or two."""
    by_name: dict[str, list[str]] = {}
    for tid, name in zip(term_ids, names):
        by_name.setdefault(name.lower(), []).append(tid)
    known = set(term_ids)

    def resolve(label: str) -> str:
        if label.startswith("HP:"):
            if label not in known:
                raise KeyError(f"{label} is not in the index")
            return label
        ids = by_name.get(label.lower(), [])
        if len(ids) != 1:
            raise KeyError(f"label {label!r} names {len(ids)} terms")
        return ids[0]

    return resolve


def compile_markup(record_id: str, markup: str, resolve: Callable[[str], str]) -> dict[str, Any]:
    """One corpus record: the plain text and the gold mentions `{id, label_given, cls, start, end}` (code-point offsets)."""
    markup = markup.replace("\\n", "\n")
    plain: list[str] = []
    gold = []
    cursor = 0
    length = 0
    for m in MARK.finditer(markup):
        before = markup[cursor:m.start()]
        plain.append(before)
        length += len(before)
        surface = m.group(1)
        gold.append({"id": resolve(m.group(2)), "given": m.group(2), "cls": m.group(3), "start": length, "end": length + len(surface), "surface": surface})
        plain.append(surface)
        length += len(surface)
        cursor = m.end()
    plain.append(markup[cursor:])
    return {"id": record_id, "synthetic": True, "text": "".join(plain), "gold": gold}


def compile_corpus(source: Path | str, resolve: Callable[[str], str]) -> list[dict[str, Any]]:
    """Read the markup source (lines `ID<TAB>text`; `#` lines are comments) and compile every record."""
    records = []
    for line in Path(source).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            record_id, markup = line.split("\t", 1)
            records.append(compile_markup(record_id, markup, resolve))
    return records


def dump_corpus(records: Iterable[Mapping[str, Any]]) -> str:
    """The JSON Lines text of a compiled corpus (sorted keys, one record per line)."""
    return "".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in records)


def load_corpus(path: Path | str) -> list[dict[str, Any]]:
    """Read a compiled corpus."""
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def _prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


@dataclass
class Evaluation:
    """Scores of one run, with the errors behind them."""

    n_texts: int
    n_gold_mentions: int
    term: dict[str, float]
    term_class: dict[str, float]
    span_exact: float
    negation: dict[str, float]
    errors: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        """The numbers without the error list."""
        return {
            "texts": self.n_texts, "gold_mentions": self.n_gold_mentions, "term": self.term, "term_and_class": self.term_class,
            "span_exact_rate": self.span_exact, "negation": self.negation,
        }


def evaluate(records: Iterable[Mapping[str, Any]], proposer: Any) -> Evaluation:
    """Run `proposer.propose` on each record and score it against the gold mentions."""
    t = [0, 0, 0]
    tc = [0, 0, 0]
    span_hit = span_total = 0
    neg_gold = neg_found = neg_false = neg_pred_total = 0
    errors: list[dict[str, Any]] = []
    n_texts = n_gold = 0
    for rec in records:
        n_texts += 1
        n_gold += len(rec["gold"])
        result = proposer.propose(rec["text"])
        pred = {(term.id, class_of(term)): {tuple(s) for s in term.spans} for term in result.terms}
        gold: dict[tuple[str, str], set[tuple[int, int]]] = {}
        for g in rec["gold"]:
            gold.setdefault((g["id"], g["cls"]), set()).add((g["start"], g["end"]))
        pred_ids, gold_ids = {k[0] for k in pred}, {k[0] for k in gold}
        t[0] += len(pred_ids & gold_ids)
        t[1] += len(pred_ids - gold_ids)
        t[2] += len(gold_ids - pred_ids)
        tc[0] += len(pred.keys() & gold.keys())
        tc[1] += len(pred.keys() - gold.keys())
        tc[2] += len(gold.keys() - pred.keys())
        for key in pred.keys() & gold.keys():
            span_total += 1
            span_hit += gold[key] <= pred[key]
        for (tid, cls), spans in gold.items():
            if cls == "E":
                neg_gold += 1
                neg_found += (tid, "E") in pred
        for (tid, cls) in pred:
            if cls == "E":
                neg_pred_total += 1
                neg_false += not any(k == (tid, "E") for k in gold)
        for key in sorted(gold.keys() - pred.keys()):
            errors.append({"text_id": rec["id"], "kind": "missed", "id": key[0], "cls": key[1], "gold_spans": sorted(gold[key])})
        for key in sorted(pred.keys() - gold.keys()):
            errors.append({"text_id": rec["id"], "kind": "extra", "id": key[0], "cls": key[1], "spans": sorted(pred[key])})
    return Evaluation(
        n_texts=n_texts, n_gold_mentions=n_gold, term=_prf(*t), term_class=_prf(*tc), span_exact=span_hit / span_total if span_total else 0.0,
        negation={
            "gold_negated_terms": neg_gold, "found_as_negated": neg_found, "negation_recall": neg_found / neg_gold if neg_gold else 0.0,
            "predicted_negated_terms": neg_pred_total, "falsely_negated": neg_false,
            "negation_precision": 1 - neg_false / neg_pred_total if neg_pred_total else 0.0,
        },
        errors=errors,
    )
