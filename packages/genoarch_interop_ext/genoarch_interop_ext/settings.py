"""Owner decisions of SF4 (flag OWNER) built under the spec's recommended default, and the label every such output carries.

SF4 section 4.3 and 4.4 name six owner decisions. Each one is a field of `Settings`; the default is the spec's recommended value, and every output that
depends on a decision lists it as `{"decision", "value", "basis"}` with `basis` DEFAULT_ASSUMED when the value is the recommended one and CALLER_SET when
the caller chose another. A value that is not built (an option the spec lists but this package does not implement) raises `OptionNotBuilt`; a value
the spec does not list raises the same error with another code. Nothing here reads the environment or the clock.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
CALLER_SET = "CALLER_SET"


class OptionNotBuilt(ValueError):
    """A decision value that is unknown (`E_OPTION_UNKNOWN`) or listed by the spec but not built (`E_OPTION_NOT_BUILT`). The message names no input."""

    def __init__(self, code: str, decision_id: str):
        super().__init__(f"{code}: {decision_id}")
        self.code = code
        self.decision_id = decision_id


@dataclass(frozen=True)
class Decision:
    """One owner decision: its settings field, the options the spec lists, the recommended value and the options this package builds."""

    decision_id: str
    field: str
    allowed: tuple[Any, ...]
    recommended: Any
    built: tuple[Any, ...]
    summary: str


DECISIONS: dict[str, Decision] = {
    d.decision_id: d
    for d in (
        Decision(
            "D-SF4-1",
            "casespec_shape",
            ("A", "B", "C"),
            "A",
            ("A",),
            "shape of CaseSpec v2: A widen in place, B restricted Phenopacket Family plus extension, C keep v1",
        ),
        Decision(
            "D-SF4-2",
            "identifier_policy",
            ("default", "ensembl_gene_key", "mondo_disease_key", "public_rest_hgvs"),
            "default",
            ("default", "ensembl_gene_key", "mondo_disease_key"),
            "identifiers: variant key plus assembly, HGNC gene key, disease CURIE as given with a MONDO cross-reference, offline validation only",
        ),
        Decision(
            "D-SF4-3",
            "status_words",
            ("a", "b", "c"),
            "a",
            ("a",),
            "status words allowed to leave: a none beyond UNSOLVED, b one level-2 hypothesis, c S19 mapping",
        ),
        Decision(
            "D-SF4-4",
            "ro_crate_version",
            ("1.3", "1.2", "1.1"),
            "1.3",
            ("1.3", "1.2", "1.1"),
            "RO-Crate version, falling back to 1.2 when a validator rejects 1.3",
        ),
        Decision("D-SF4-6", "deprecation_notice_months", (6, 12, 24), 12, (6, 12, 24), "months of notice before a deprecated field or route is removed"),
    )
}


@dataclass(frozen=True)
class Settings:
    """The owner-decision values in force. The defaults are the spec's recommended values (labelled DEFAULT_ASSUMED in every output)."""

    casespec_shape: str = "A"
    identifier_policy: str = "default"
    status_words: str = "a"
    ro_crate_version: str = "1.3"
    deprecation_notice_months: int = 12

    def value(self, decision_id: str) -> Any:
        """The value of one decision."""
        return getattr(self, DECISIONS[decision_id].field)

    def basis(self, decision_id: str) -> str:
        """DEFAULT_ASSUMED when the value is the spec's recommended one, else CALLER_SET."""
        return DEFAULT_ASSUMED if self.value(decision_id) == DECISIONS[decision_id].recommended else CALLER_SET

    def require(self, *decision_ids: str) -> None:
        """Raise `OptionNotBuilt` unless every named decision holds a value the spec lists and this package builds."""
        for decision_id in decision_ids:
            decision, value = DECISIONS[decision_id], self.value(decision_id)
            if value not in decision.allowed:
                raise OptionNotBuilt("E_OPTION_UNKNOWN", decision_id)
            if value not in decision.built:
                raise OptionNotBuilt("E_OPTION_NOT_BUILT", decision_id)

    def label(self, *decision_ids: str) -> list[dict[str, str]]:
        """`[{decision, value, basis}]` for the named decisions, in the order given; every output that used a decision carries this list."""
        return [{"decision": d, "value": str(self.value(d)), "basis": self.basis(d)} for d in decision_ids]


DEFAULT_SETTINGS = Settings()

__all__ = ["CALLER_SET", "DECISIONS", "DEFAULT_ASSUMED", "DEFAULT_SETTINGS", "Decision", "OptionNotBuilt", "Settings"]
