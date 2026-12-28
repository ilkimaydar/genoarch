"""1b: normalise findings to what the ranker takes: current ids, metadata set aside, no contradictions, flags for what a person should see.

S01 section 4: "Call Genoarch `prepare()` so semantics match the ranker". This module resolves what `prepare()` cannot (obsolete chains with a
reason code, metadata aspects, terms held for review, an id both present and excluded, flags) and then calls `prepare()` on the rest, so that
alternative ids, duplicates, absent terms implied by present ones and present ancestors folded into their most specific present descendant
are exactly what the ranker would do. `s1b.present` and `s1b.absent` are `prepare()`'s `present_used` and `absent_used`, in its order.

Flag ids: the id as it appears in the output lists when the term was kept, otherwise the normalised input id.
"""
from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_core.ontology import normalize_hpo_id
from genoarch_schema import PhenotypeTerm

from . import constants as C
from .aspects import ASPECT_NAMES, AspectTable, load_aspects
from .chains import ReplacedBy, load_replaced_by
from .lexicon import ic6_of
from .models import Abstain, Flag, Folded, Passthrough, S1aResult, S1bResult

_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


@dataclass(frozen=True)
class Finding:
    """One finding offered to 1b: an HPO id in any form `normalize_hpo_id` accepts, whether it is excluded, and the review reasons 1a gave it.

    A finding with review reasons is held back (flagged, not ranked) unless its id is in the `accepted` set of `Normaliser.normalise`."""

    id: str
    excluded: bool = False
    review: tuple[str, ...] = ()


def findings_from_s1a(s1a: S1aResult) -> list[Finding]:
    """The terms of a 1a result as findings, with their review reasons."""
    return [Finding(t.id, excluded=t.assertion == "excluded", review=tuple(t.review_reasons)) for t in s1a.terms]


def findings_from_phenotype_terms(terms: Iterable[PhenotypeTerm]) -> list[Finding]:
    """Typed terms in the `genoarch_schema` (IMP01) case-intake form as findings. They carry confidence 1 and are never held for review."""
    return [Finding(t.hpo_id, excluded=t.status == "excluded") for t in terms]


def _clean(raw: object) -> str:
    return _CONTROL.sub(" ", str(raw)).strip()[: C.MAX_UNRESOLVED_CHARS]


def _antonyms(a: str, b: str) -> bool:
    a, b = a.lower(), b.lower()
    for left, right in C.ANTONYM_PREFIX_PAIRS:
        for x, y in ((left, right), (right, left)):
            if a.startswith(x) and b.startswith(y) and a[len(x):] == b[len(y):]:
                return True
    return False


class Normaliser:
    """1b for one engine. Holds no state between calls."""

    def __init__(self, engine: Any, *, aspects: Optional[AspectTable] = None, replaced_by: Optional[ReplacedBy] = None) -> None:
        self.engine = engine
        self.aspects = aspects if aspects is not None else load_aspects()
        self.replaced_by = replaced_by if replaced_by is not None else load_replaced_by()

    def normalise(self, findings: Iterable[Finding], *, accepted: Collection[str] = ()) -> S1bResult:
        """The s1b block for `findings`. An id present and excluded at once abstains with `CONTRADICTORY_FINDINGS` and withholds the lists."""
        kb = self.engine.kb
        accepted_ids = {normalize_hpo_id(a) for a in accepted}
        flags: set[tuple[str, str]] = set()
        unresolved: list[str] = []
        meta: dict[str, set[str]] = {name: set() for name in ASPECT_NAMES}
        present: set[int] = set()
        absent: set[int] = set()

        for finding in findings:
            tid = normalize_hpo_id(finding.id)
            if tid is None:
                unresolved.append(_clean(finding.id))
                continue
            if finding.review and tid not in accepted_ids:
                flags.add((tid, "family_history" if "family" in finding.review else "low_confidence"))
                continue
            index, status = kb.resolve(tid)
            mapped = status == "alt"
            current = tid
            if index is None:
                chain = self.replaced_by.follow(tid)
                if chain.error is not None:
                    unresolved.append(_clean(finding.id))
                    flags.add((tid, chain.error))
                    continue
                current, mapped = chain.final, chain.final != tid
                hit = self.aspects.classify(current, kb.other_terms)
                if hit is not None:
                    if finding.excluded:
                        flags.add((hit.id, "non_phenotypic_aspect"))
                    else:
                        meta[hit.aspect].add(hit.id)
                        if mapped or hit.mapped_from is not None:
                            flags.add((hit.id, "obsolete_mapped"))
                    continue
                index, status = kb.resolve(current)
                mapped = mapped or status == "alt"
                if status == "not_phenotype":
                    flags.add((current, "non_phenotypic_aspect"))
                    continue
                if index is None:
                    unresolved.append(_clean(finding.id))
                    continue
            if mapped:
                flags.add((kb.term_ids[index], "obsolete_mapped"))
            (absent if finding.excluded else present).add(int(index))

        passthrough = Passthrough(**{name: sorted(meta[name]) for name in ASPECT_NAMES})
        unique_unresolved = list(dict.fromkeys(unresolved))
        both = present & absent
        if both:
            first = min(both, key=lambda i: kb.term_ids[i])
            abstain = Abstain(code=C.ABSTAIN_1B, message=C.MSG_1B.format(term=f"{kb.names[first]} ({kb.term_ids[first]})"))
            return S1bResult(
                present=[], absent=[], passthrough=passthrough, folded=[], flags=self._flags(flags), unresolved=unique_unresolved, abstain=abstain,
            )

        ids = kb.term_ids
        prepared = self.engine.prepare([ids[i] for i in sorted(present)], [ids[i] for i in sorted(absent)])
        used = list(prepared["present_used"])
        folded = [
            Folded(from_=ids[p], into=ids[q]) for p in prepared["present"] if p not in used for q in used if p in kb.anc_sets[q]
        ]
        for e in sorted(absent - set(prepared["absent"])):
            flags.add((ids[e], "absent_implied_by_present"))
        for e in sorted(set(prepared["absent"]) - set(prepared["absent_used"])):
            flags.add((ids[e], "absent_folded"))
        for p in used:
            if ic6_of(kb.ic[p]) < C.OVER_GENERAL_IC6:
                flags.add((ids[p], "over_general"))
        for n, a in enumerate(used):
            for b in used[n + 1:]:
                if set(map(int, kb.parents[a])) & set(map(int, kb.parents[b])) and _antonyms(kb.names[a], kb.names[b]):
                    flags.add((ids[a], "antonym_pair"))
                    flags.add((ids[b], "antonym_pair"))
        return S1bResult(
            present=[ids[p] for p in used], absent=[ids[e] for e in prepared["absent_used"]], passthrough=passthrough, folded=folded,
            flags=self._flags(flags), unresolved=unique_unresolved,
        )

    @staticmethod
    def _flags(flags: set[tuple[str, str]]) -> list[Flag]:
        return [Flag(id=i, code=c) for i, c in sorted(flags)]
