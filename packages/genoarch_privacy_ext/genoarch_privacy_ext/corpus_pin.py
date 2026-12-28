"""Pin, verify and date the reference corpus (SF3 task F3-07, sections 4.4 and 6).

`genoarch_privacy.corpus` holds the index and a builder that samples a local Phenopacket Store extraction. What it does not hold, and this module adds:

* `CorpusPin`: the identity of a corpus (id, date, content hash, size, source kind, licence status) as data, so a report's `resources` can be checked
  against it;
* `closure_problems`: the check that every record is ancestor-closed under the corpus's own ontology (SF3 section 4.4: a record is consistent with a view when
  each released term equals or is an ancestor of one of its terms, which is only sound when the stored sets are closed);
* `select_as_of`: "as of D" reruns use the nearest earlier corpus release (SF3 section 6);
* `label_status`: a `reduced` label expires with its corpus id and is recomputed at each export, at an S08 reanalysis and when the governance record
  changes (SF3 section 6).

Licence (F3-07 is flagged "licence: data terms"): the terms of the Phenopacket Store data are not read here, so the licence status of every pin is
`UNVERIFIED` (`LICENCE_STATUS_DEFAULT`, DEFAULT_ASSUMED), and the only corpus used in this package is the SYNTHETIC fixture of `genoarch_privacy`. A pin built
from a real extraction is for local use and is never committed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Optional, Union

from genoarch_privacy import PrivacyReport, build_corpus_from_store
from genoarch_privacy.corpus import BuildStats, CorpusIndex, IndexOntology, SliceOntology

from ._common import LICENCE_STATUS_DEFAULT, assumption_stamp

RECOMPUTE_EVENTS = ("export", "reanalysis", "record_change")  # SF3 section 6: when a `reduced` label is recomputed
SOURCE_KINDS = ("synthetic_fixture", "local_extraction")
MAX_PROBLEMS_SHOWN = 5


@dataclass(frozen=True)
class CorpusPin:
    corpus_id: str
    corpus_date: str
    sha256: str
    size: int
    source_kind: str
    licence_status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "corpus_id": self.corpus_id,
            "corpus_date": self.corpus_date,
            "sha256": self.sha256,
            "size": self.size,
            "source_kind": self.source_kind,
            "licence_status": self.licence_status,
            "assumed": assumption_stamp("LICENCE-F3-07"),
        }


@dataclass(frozen=True)
class LabelStatus:
    valid: bool
    reasons: tuple[str, ...]


def pin_of(corpus: CorpusIndex, *, source_kind: str = "synthetic_fixture", licence_status: str = LICENCE_STATUS_DEFAULT) -> CorpusPin:
    """The pin of a corpus. `licence_status` defaults to UNVERIFIED (F3-07 is licence-flagged); another value is the owner's reading, not ours."""
    if source_kind not in SOURCE_KINDS:
        raise ValueError("source_kind is one of " + ", ".join(SOURCE_KINDS))
    return CorpusPin(corpus.corpus_id, corpus.corpus_date, corpus.sha256, corpus.size, source_kind, licence_status)


def closure_problems(corpus: CorpusIndex) -> list[str]:
    """Why the corpus is not ancestor-closed, as short sentences with opaque record ids; empty when it is. Unknown terms are counted, never guessed at."""
    problems: list[str] = []
    unknown = 0
    ontology: Union[SliceOntology, IndexOntology] = corpus.ontology
    for record in corpus.records:
        if not record.own <= record.closed:
            problems.append(f"record {record.id}: an own term is missing from the closed set")
            continue
        for term in sorted(record.own):
            closure = ontology.closure_of(term)
            if closure is None:
                unknown += 1
            elif not closure <= record.closed:
                problems.append(f"record {record.id}: the ancestors of {term} are not all in the closed set")
                break
    if unknown:
        problems.append(f"{unknown} own term(s) are unknown to the ontology of the corpus")
    return problems


def verify_pin(corpus: CorpusIndex, pin: CorpusPin) -> list[str]:
    """Differences between a corpus and the pin that was taken of it (empty = the same corpus)."""
    out = []
    for name, have, want in (
        ("corpus_id", corpus.corpus_id, pin.corpus_id),
        ("corpus_date", corpus.corpus_date, pin.corpus_date),
        ("sha256", corpus.sha256, pin.sha256),
        ("size", corpus.size, pin.size),
    ):
        if have != want:
            out.append(f"{name} differs from the pin")
    return out


_AS_OF = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_AS_OF_REFUSAL = "as_of is a calendar date written YYYY-MM-DD"


def select_as_of(corpora: Iterable[CorpusIndex], as_of: str) -> Optional[CorpusIndex]:
    """The corpus with the latest `corpus_date` that is not after `as_of` (ISO dates compare as text), ties broken by the smaller id; None when none
    is that old. An `as_of` that is not a calendar date written YYYY-MM-DD is refused with ValueError (never repeated), not answered with the newest corpus
    (VER19-004)."""
    if not isinstance(as_of, str) or not _AS_OF.fullmatch(as_of):
        raise ValueError(_AS_OF_REFUSAL)
    try:
        date(int(as_of[0:4]), int(as_of[5:7]), int(as_of[8:10]))
    except ValueError:
        raise ValueError(_AS_OF_REFUSAL) from None
    older = [c for c in corpora if c.corpus_date <= as_of]
    if not older:
        return None
    latest = max(c.corpus_date for c in older)
    return min((c for c in older if c.corpus_date == latest), key=lambda c: c.corpus_id)


def label_status(
    report: PrivacyReport,
    corpus: CorpusIndex,
    *,
    governance_hash: str,
    record_version: int,
    event: Optional[str] = None,
) -> LabelStatus:
    """Whether the `reduced` label of a report still stands. An `identifiable` label never expires (it is already the stricter one).

    A `reduced` label is void when the corpus id or hash changed, the governance hash or record version changed, or the event is one at which SF3
    section 6 says the score is recomputed (`export`, `reanalysis`, `record_change`); the caller then runs `assess` again.
    """
    if event is not None and event not in RECOMPUTE_EVENTS:
        raise ValueError("event is one of " + ", ".join(RECOMPUTE_EVENTS))
    if report.label != "reduced":
        return LabelStatus(True, ())
    res = report.resources
    reasons = []
    if res.corpus_id != corpus.corpus_id:
        reasons.append("the reference set was replaced (corpus id differs)")
    elif res.corpus_sha256 != corpus.sha256:
        reasons.append("the reference set changed under the same id (hash differs)")
    if res.governance_hash != governance_hash or res.record_version != record_version:
        reasons.append("the governance record changed")
    if event is not None:
        reasons.append(f"the score is recomputed at {event} (SF3 section 6)")
    return LabelStatus(not reasons, tuple(reasons))


def build_pinned_corpus_from_store(
    directory: Union[str, Path],
    ontology: Union[SliceOntology, IndexOntology],
    *,
    corpus_id: str,
    corpus_date: str,
    step: int = 1,
    limit: Optional[int] = None,
    pattern: str = "*/*.json",
) -> tuple[CorpusIndex, CorpusPin, BuildStats]:
    """`genoarch_privacy.build_corpus_from_store`, then the closure check, then the pin. Raises ValueError when the built corpus is not ancestor-closed.

    `directory` is a local extraction, read only (a test uses SYNTHETIC phenopacket-shaped files). The pin's source kind is `local_extraction`.
    """
    corpus, stats = build_corpus_from_store(directory, ontology, corpus_id=corpus_id, corpus_date=corpus_date, step=step, limit=limit, pattern=pattern)
    problems = closure_problems(corpus)
    if problems:
        raise ValueError("the built corpus is not ancestor-closed: " + "; ".join(problems[:MAX_PROBLEMS_SHOWN]))
    return corpus, pin_of(corpus, source_kind="local_extraction"), stats
