"""SB9-14: the transcription harness for the 9c criteria table (OWNER SB9-D2 and SB9-D5; LICENCE: the published criteria text is all rights reserved).

IMP39 built the criteria table schema and the staleness test but no way to check a transcription. A person writes the table in their own words (the
published text is not copied: SB9 section 3, "internal until SB9-D5"). This harness checks what a machine can check and leaves the rest to a second person:

* own words: the person computes, on their own copy of the source, the digests of every run of 15 words (`reference_digests`) and passes only those
  digests; a criterion text that shares any 15-word run with the source is reported. The limit comes from the project's quote rule (a quote is under 15 words).
  This catches an exact copy and nothing subtler; a paraphrase check is the second person's reading.
* second-person diff: two independent transcriptions are compared by criterion id on kind, machine test and reference id; wording is not compared (two
  honest transcriptions differ), but identical wording in both is reported as a note.
* version and staleness: the 365-day rule and the as-of boundary of IMP39 are applied and surface as the flags `S09C-CRITERIA_STALE` and a refused as-of.
* external view (SB9-D5 default, DEFAULT_ASSUMED): outside the platform only the category and the criterion ids show; the own-words text stays internal.
  With `sb9_d5_external_view="own_words"` the text is shown (the answer of the guideline's owners is then taken to be recorded; nothing here records it).

A transcription is never signed here: `status` stays `prefill_only`, the state SB9-D2 gives for an unsigned transcription.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Any, Iterable, Mapping

from genoarch_target.s9c_criteria import CriteriaTable, asof_refused, stale

from .settings import DEFAULT_SETTINGS, DecisionSettings, assumptions

SHARED_RUN_LIMIT_WORDS = 14  # the project's quote rule: a quote is under 15 words, so a shared run of 15 words or more is too long
WINDOW = SHARED_RUN_LIMIT_WORDS + 1
DIFF_FIELDS = ("kind", "test", "ref")


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKC", text).lower())


def window_digests(text: str, size: int = WINDOW) -> set[str]:
    """SHA-256 digests of every run of `size` consecutive words of the text (lower case, punctuation ignored). A text shorter than `size` has none."""
    words = _words(text)
    return {hashlib.sha256(" ".join(words[i : i + size]).encode("utf-8")).hexdigest() for i in range(len(words) - size + 1)}


def reference_digests(source_text: str) -> set[str]:
    """What a person runs on their own copy of the published text. Only the digests are kept; the text is never stored by this package."""
    return window_digests(source_text)


def own_words_findings(table: CriteriaTable, reference: Iterable[str]) -> list[str]:
    """Ids of criteria whose text shares at least one 15-word run with the source (by digest). Empty list: none found by this check."""
    ref = set(reference)
    return sorted(row.id for rows in table.approaches.values() for row in rows if window_digests(row.text) & ref)


def criteria_diff(first: CriteriaTable, second: CriteriaTable) -> dict[str, Any]:
    """The second person's diff of two transcriptions of the same criteria. `differences` hold structure; `identical_wording` lists criteria whose text
    is word for word the same in both (a note, since two own-words texts rarely agree exactly)."""
    a = {(ap, r.id): r for ap, rows in first.approaches.items() for r in rows}
    b = {(ap, r.id): r for ap, rows in second.approaches.items() for r in rows}
    diffs: list[dict[str, Any]] = [{"approach": k[0], "id": k[1], "change": "only_in_first"} for k in sorted(set(a) - set(b))]
    diffs += [{"approach": k[0], "id": k[1], "change": "only_in_second"} for k in sorted(set(b) - set(a))]
    same_text = []
    for key in sorted(set(a) & set(b)):
        for name in DIFF_FIELDS:
            if getattr(a[key], name) != getattr(b[key], name):
                diffs.append({"approach": key[0], "id": key[1], "change": "field_differs", "field": name})
        if _words(a[key].text) == _words(b[key].text):
            same_text.append(key[1])
    if (first.source.name, first.source.version, first.source.dated) != (second.source.name, second.source.version, second.source.dated):
        diffs.append({"approach": None, "id": None, "change": "source_differs"})
    return {"differences": diffs, "agree": not diffs, "identical_wording": same_text}


def external_view(subject: Mapping[str, Any] | CriteriaTable, settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """What may be shown outside the platform. A criteria table gives approach and criterion ids; an `oligo_criteria` block gives category and ids.
    No text, no reference id, no source quotation. Under the caller's choice `own_words` the table text is included."""
    if isinstance(subject, CriteriaTable):
        view: dict[str, Any] = {
            "criteria_source": {"name": subject.source.name, "version": subject.source.version, "dated": subject.source.dated},
            "approaches": {ap: [r.id for r in rows] for ap, rows in sorted(subject.approaches.items())},
            "text_included": settings.sb9_d5_external_view == "own_words",
        }
        if view["text_included"]:
            view["texts"] = {r.id: r.text for rows in subject.approaches.values() for r in rows}
        view["assumptions"] = assumptions(settings, "SB9-D5")
        return view
    return {
        "mode": subject["mode"],
        "state": subject["state"],
        "criteria_source": dict(subject["criteria_source"]),
        "approaches": [{"approach": a["approach"], "category": a["category"], "criteria_ids": [c["id"] for c in a["criteria"]]} for a in subject["approaches"]],
        "assumptions": assumptions(settings, "SB9-D5"),
    }


def transcription_report(
    table: CriteriaTable,
    *,
    second: CriteriaTable | None,
    reference: Iterable[str],
    as_of: str,
    newer_known: bool = False,
    settings: DecisionSettings = DEFAULT_SETTINGS,
) -> dict[str, Any]:
    """The harness report for a transcription and, when there is one, the second person's. It never signs; `status` is `prefill_only`."""
    ref = set(reference)
    if settings.sb9_d2_second_person:
        diff: dict[str, Any] = (
            criteria_diff(table, second)
            if second is not None
            else {"differences": None, "agree": None, "identical_wording": [], "missing": "second transcription"}
        )
    else:
        diff = {"skipped": True}
    return {
        "block": "transcription_harness",
        "criteria_source": {"name": table.source.name, "version": table.source.version, "dated": table.source.dated},
        "criteria": sum(len(rows) for rows in table.approaches.values()),
        "own_words": {
            "window_words": WINDOW,
            "findings": {"first": own_words_findings(table, ref), "second": own_words_findings(second, ref) if second is not None else None},
        },
        "second_person_diff": diff,
        "stale": stale(table.source.dated, as_of, newer_known),
        "asof_refused": asof_refused(as_of),
        "status": "prefill_only",
        "signed": False,
        "external_view": external_view(table, settings),
        "assumptions": assumptions(settings, "SB9-D2", "SB9-D5"),
    }


__all__ = [
    "SHARED_RUN_LIMIT_WORDS",
    "WINDOW",
    "criteria_diff",
    "external_view",
    "own_words_findings",
    "reference_digests",
    "transcription_report",
    "window_digests",
]
