"""The information-content table the case scorer reads (spec section 4.2: Resnik similarity over S01's tables).

`IcTable` is a small tree of terms, each with a parent and an information content (IC). It is built from a mapping so that a table can come from
the synthetic example or, later, from S01's pinned HPO table (SX3-04 builds the scorer "over S01's tables"; reading that real table is not done here).
The similarity of two terms is the largest IC among their common ancestors, where a term is its own ancestor.

Rules: O-01 a parent must be a term of the table; O-02 no cycle; O-03 IC is finite and not negative; O-04 IC does not fall from parent to child
(an information content cannot shrink going down the tree: this package's own rule, UNVERIFIED as a requirement of S01); O-05 exactly one root.
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Optional

from pydantic import field_validator

from .common import StrictModel, is_token, object_hash
from .errors import RuleViolation


class OntologyTerm(StrictModel):
    """One term: a label for people, the id of its parent (None for the root) and its information content."""

    label: str
    parent: Optional[str]
    ic: float

    @field_validator("ic")
    @classmethod
    def _ic(cls, value: float) -> float:
        if isinstance(value, bool) or not math.isfinite(value) or value < 0:
            raise RuleViolation("O-03", "information content is finite and not negative", "ic")
        return float(value)


class IcTable:
    """An immutable term tree with information content. Terms are plain ids (`HP:0001250`, `SYN:0011`)."""

    def __init__(self, terms: Mapping[str, Any]) -> None:
        parsed: dict[str, OntologyTerm] = {}
        for term_id, raw in terms.items():
            if not is_token(term_id):
                raise RuleViolation("O-06", "a term id holds letters, digits and _ . : + / - only", "terms")
            parsed[term_id] = raw if isinstance(raw, OntologyTerm) else OntologyTerm.model_validate(raw)
        roots = [term_id for term_id, term in parsed.items() if term.parent is None]
        if len(roots) != 1:
            raise RuleViolation("O-05", "the table has exactly one root", "terms")
        for term_id, term in parsed.items():
            if term.parent is not None:
                if term.parent not in parsed:
                    raise RuleViolation("O-01", "a parent is not a term of the table", "terms")
                if term.ic < parsed[term.parent].ic:
                    raise RuleViolation("O-04", "information content falls from a parent to its child", "ic")
        self._terms = parsed
        self._ancestors: dict[str, tuple[str, ...]] = {}
        for term_id in parsed:
            self._ancestors[term_id] = self._walk(term_id)

    def _walk(self, term_id: str) -> tuple[str, ...]:
        chain: list[str] = []
        current: Optional[str] = term_id
        while current is not None:
            if current in chain:
                raise RuleViolation("O-02", "the parent links form a cycle", "terms")
            chain.append(current)
            current = self._terms[current].parent
        return tuple(chain)

    def __contains__(self, term_id: object) -> bool:
        return term_id in self._terms

    def __len__(self) -> int:
        return len(self._terms)

    def ic(self, term_id: str) -> float:
        """Information content of a term."""
        return self._terms[term_id].ic

    def ancestors(self, term_id: str) -> tuple[str, ...]:
        """The term itself, then its parent, up to the root."""
        return self._ancestors[term_id]

    def similarity(self, first: str, second: str) -> float:
        """Resnik similarity: the largest IC among the common ancestors (a term counts as its own ancestor); 0.0 when none is shared."""
        common = set(self._ancestors[first]) & set(self._ancestors[second])
        return max((self._terms[item].ic for item in common), default=0.0)

    def as_mapping(self) -> dict[str, dict[str, Any]]:
        """The table as plain JSON values, terms in the order given."""
        return {term_id: term.model_dump(mode="json") for term_id, term in self._terms.items()}

    def digest(self) -> str:
        """`sha256:` plus the canonical-JSON hash of the table (the IC pin of a lookup)."""
        return object_hash(self.as_mapping())
