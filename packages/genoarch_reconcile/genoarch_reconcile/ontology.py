"""A read-only is-a view of the HPO for 5a, composed with the Step 1 ontology engine.

`OntologyView.from_core` wraps the repository's `genoarch_core.ontology.Ontology` (the Step 1 loader of hp.json) and
`genoarch_phenotyping.ReplacedBy` (obsolete ids followed to a current id, at most five hops). `from_slice` reads the small slice document of the
synthetic examples (`{"terms": {id: [label, [parents]]}}`, SB5_examples/hpo_slice_v2026-09-01.json shape). Nothing here edits the ontology.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from genoarch_phenotyping import ReplacedBy


class OntologyView:
    """Parents, labels and identifier canonicalisation for HPO terms."""

    def __init__(self, parents: Mapping[str, Sequence[str]], labels: Mapping[str, str], alt_ids: Mapping[str, str] | None = None,
                 replaced_by: ReplacedBy | None = None, release: str | None = None) -> None:
        self._parents = {t: tuple(p) for t, p in parents.items()}
        self._labels = dict(labels)
        self._alt = dict(alt_ids or {})
        self._replaced = replaced_by
        self.release = release
        self._memo: dict[str, frozenset[str]] = {}

    @classmethod
    def from_core(cls, ontology: Any, replaced_by: ReplacedBy | None = None) -> OntologyView:
        """Wrap a `genoarch_core.ontology.Ontology` (current terms, `is_a` parents, alternative-id map)."""
        parents = {tid: term.parents for tid, term in ontology.terms.items()}
        labels = {tid: term.name for tid, term in ontology.terms.items()}
        return cls(parents, labels, ontology.alt_map, replaced_by, ontology.version)

    @classmethod
    def from_slice(cls, doc: Mapping[str, Any], replaced_by: ReplacedBy | None = None) -> OntologyView:
        """Build from a slice document; unknown top-level keys (labels, hashes) are ignored."""
        terms = doc["terms"]
        return cls({t: v[1] for t, v in terms.items()}, {t: v[0] for t, v in terms.items()}, None, replaced_by, doc.get("release"))

    def __contains__(self, term_id: object) -> bool:
        return term_id in self._parents

    def resolve(self, term_id: str) -> str | None:
        """The current id for a current, alternative or obsolete id, or None when the term cannot be placed (the caller drops and counts it)."""
        if term_id in self._parents:
            return term_id
        if term_id in self._alt and self._alt[term_id] in self._parents:
            return self._alt[term_id]
        if self._replaced is not None:
            result = self._replaced.follow(term_id)
            if result.error is None and result.final in self._parents:
                return result.final
        return None

    def label(self, term_id: str) -> str:
        return self._labels.get(term_id, term_id)

    def ancestors(self, term_id: str) -> frozenset[str]:
        """The term and every ancestor along `is_a` (cached)."""
        if term_id in self._memo:
            return self._memo[term_id]
        seen = {term_id}
        stack = [term_id]
        while stack:
            for parent in self._parents.get(stack.pop(), ()):
                if parent not in seen:
                    seen.add(parent)
                    stack.append(parent)
        self._memo[term_id] = frozenset(seen)
        return self._memo[term_id]

    def canonicalise(self, ids: Iterable[str]) -> tuple[list[str], int]:
        """Resolve each id; return the resolved list (order kept, duplicates removed) and the number dropped."""
        out: list[str] = []
        dropped = 0
        for raw in ids:
            current = self.resolve(raw)
            if current is None:
                dropped += 1
            elif current not in out:
                out.append(current)
        return out, dropped
