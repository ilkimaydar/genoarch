"""Input side of 1b (S01-05 leftovers): the findings of a case from its typed terms and its text, and the confidence of each term.

genoarch_phenotyping's `Normaliser` already does the normalisation itself (alternative and obsolete ids, aspect partition, folding, flags, the
contradiction rules). What S01 section 2 adds on the input side is handled here:
* `hpo_terms` with `excluded` and `source` ("user" or "phenopacket") become findings with confidence 1 and are never held for review;
* when the text yields too few terms but terms were typed, the typed terms stay open (S01 section 7: "direct term entry stays open");
* each ranked term gets the confidence that the marginalisation (S01-12) draws it with.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any, Optional

from genoarch_core.ontology import normalize_hpo_id
from genoarch_phenotyping import Finding, S1aResult, findings_from_s1a

from .models import HpoTermInput, S01Input


def findings_from_hpo_terms(terms: Iterable[HpoTermInput]) -> list[Finding]:
    """Typed or imported terms as findings: confidence 1, never held for review, `excluded` as given."""
    return [Finding(t.id, excluded=t.excluded) for t in terms]


def text_is_usable(s1a: Optional[S1aResult]) -> bool:
    """True when 1a ran and did not abstain."""
    return s1a is not None and s1a.abstain is None


def findings_for_case(inp: S01Input, s1a: Optional[S1aResult]) -> list[Finding]:
    """Findings that go to 1b: the typed terms, plus the text's terms unless 1a abstained (an abstaining 1a found too few to trust)."""
    typed = findings_from_hpo_terms(inp.hpo_terms)
    from_text = findings_from_s1a(s1a) if text_is_usable(s1a) and s1a is not None else []
    seen: set[tuple[str, bool, tuple[str, ...]]] = set()
    merged: list[Finding] = []
    for finding in [*typed, *from_text]:
        key = (finding.id, finding.excluded, finding.review)
        if key not in seen:
            seen.add(key)
            merged.append(finding)
    return merged


def gate_view_of_text(inp: S01Input, s1a: Optional[S1aResult]) -> Optional[S1aResult]:
    """The 1a block the gate should see: the block itself, except that an abstaining 1a does not stop a run that has typed terms (S01 section 7)."""
    if s1a is not None and s1a.abstain is not None and inp.hpo_terms:
        return None
    return s1a


def final_id(engine: Any, normaliser: Any, raw_id: str) -> Optional[str]:
    """The id a finding ends up as in the index (alternative ids and replaced_by chains followed), or None when it cannot be placed."""
    tid = normalize_hpo_id(raw_id)
    if tid is None:
        return None
    index, _status = engine.kb.resolve(tid)
    if index is None:
        chain = normaliser.replaced_by.follow(tid)
        if chain.error is not None:
            return None
        index, _status = engine.kb.resolve(chain.final)
        if index is None:
            return None
    return str(engine.kb.term_ids[index])


def confidence_tables(
    engine: Any, normaliser: Any, inp: S01Input, s1a: Optional[S1aResult], accepted: Sequence[str] = (),
) -> tuple[dict[str, float], dict[str, float]]:
    """Confidence by final id for present terms and for excluded terms. Typed terms are 1; a text term keeps its 1a confidence; where both give
    the same id the larger value stands. Terms held for review are left out unless accepted (they are not ranked either)."""
    present: dict[str, float] = {}
    absent: dict[str, float] = {}
    accepted_ids = {normalize_hpo_id(a) for a in accepted}

    def put(table: dict[str, float], raw_id: str, conf: float) -> None:
        key = final_id(engine, normaliser, raw_id)
        if key is not None:
            table[key] = max(conf, table.get(key, 0.0))

    for term in inp.hpo_terms:
        put(absent if term.excluded else present, term.id, 1.0)
    if text_is_usable(s1a) and s1a is not None:
        for term in s1a.terms:
            if term.needs_review and normalize_hpo_id(term.id) not in accepted_ids:
                continue
            put(absent if term.assertion == "excluded" else present, term.id, float(term.conf))
    return present, absent
