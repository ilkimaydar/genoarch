"""The owner choices behind the adapters, the abstention codes and the DEFAULT_ASSUMED labels.

Every choice that the specifications leave to the owner sits in one `AdapterPolicy`. The defaults are the ones the interface decisions recommend
(IFC04 themes TH17 and TH21, which restate the IFC01 adapter sketches) or the S19 spec names (D-S19-4, D-S19-5). Each default is labelled
DEFAULT_ASSUMED in every output that depends on it (`AdapterPolicy.assumptions`), and a test shows that another value changes the output.

An adapter never turns a missing or held input into a positive result: it returns an `AdapterAbstention` with a fixed message.
"""
from __future__ import annotations

from typing import Literal

from pydantic import model_validator

from ._models import StrictModel

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"

ABSTAIN_MESSAGES: dict[str, str] = {
    "ADAPT_INTAKE_HELD": "The intake is on hold, so nothing is passed to this step.",
    "ADAPT_FEED_SHAPE": "The intake result does not carry the summary this step needs.",
    "ADAPT_ANCESTRY_FROM_LAB_UNMAPPED": (
        "An ancestry statement taken from a laboratory report has no matching word in the annotation step, and no mapping has been chosen."
    ),
    "ADAPT_UNIVERSE_LIST_NOT_MAPPED": "The disease-source list is not the single source the phenotype step takes, and the owner chose to refuse such lists.",
    "ADAPT_S05_VALUES_NOT_PROPOSED": (
        "The owner chose not to propose the source S19 to the reconciliation step, so the intake requests were not added to its list."
    ),
    "ADAPT_S05_SOURCE_NOT_ACCEPTED": "The reconciliation model in use does not accept the source S19 yet.",
    "ADAPT_VALIDATOR_NOT_WIRED": "No validator was supplied, so nothing was checked.",
    "ADAPT_VALIDATOR_NOT_USED": "The owner chose not to use the external validator, so the job is not planned.",
}
AbstainCode = Literal[
    "ADAPT_INTAKE_HELD", "ADAPT_FEED_SHAPE", "ADAPT_ANCESTRY_FROM_LAB_UNMAPPED", "ADAPT_UNIVERSE_LIST_NOT_MAPPED", "ADAPT_S05_VALUES_NOT_PROPOSED",
    "ADAPT_S05_SOURCE_NOT_ACCEPTED", "ADAPT_VALIDATOR_NOT_WIRED", "ADAPT_VALIDATOR_NOT_USED",
]


class AdapterAbstention(StrictModel):
    """A refusal to pass something on: a code and its fixed message."""

    code: AbstainCode
    message: str

    @model_validator(mode="after")
    def _fixed_message(self) -> "AdapterAbstention":
        if self.message != ABSTAIN_MESSAGES[self.code]:
            raise ValueError("an adapter abstention carries the fixed message of its code")
        return self


def abstain(code: AbstainCode) -> AdapterAbstention:
    """The abstention for `code` with its fixed message."""
    return AdapterAbstention(code=code, message=ABSTAIN_MESSAGES[code])


class Assumption(StrictModel):
    """One owner choice that a default stands in for: the setting, the value used, the decision id and where the default comes from."""

    setting: str
    value: str
    decision: str
    label: Literal["DEFAULT_ASSUMED"] = "DEFAULT_ASSUMED"
    basis: str


class AdapterPolicy(StrictModel):
    """The owner choices. The first value of each choice is the default (DEFAULT_ASSUMED)."""

    ancestry_from_lab: Literal["REFUSE", "AS_UNKNOWN"] = "REFUSE"  # TH17, IFC01-X_S19S03: DECLARED_FROM_LAB has no S03 word; the sketch raises on purpose
    other_universe_lists: Literal["ALL", "REFUSE"] = "ALL"  # TH17, IFC01-S01UNIV: S01 takes all or omim; the sketch maps any list but OMIM alone to all
    s05_new_values: Literal["PROPOSE", "REFUSE"] = "PROPOSE"  # TH21, S19 section 5: kind intake_item and source S19 are proposed new values
    udpint_status: Literal["PROJECT_OWNED", "OWNER_UNDECIDED"] = "PROJECT_OWNED"  # D-S19-4: the project owns the local code system
    validator_placement: Literal["CI_ONLY", "NOT_USED"] = "CI_ONLY"  # D-S19-5: the GPL-3.0 validator runs in CI only

    def assumptions(self) -> list[Assumption]:
        """Every default in use, each labelled DEFAULT_ASSUMED with its decision id."""
        rows = [
            ("ancestry_from_lab", self.ancestry_from_lab, "TH17", "IFC04 recommended default (option a) and the IFC01 sketch A17; the mapping is UNVERIFIED"),
            (
                "other_universe_lists",
                self.other_universe_lists,
                "TH17",
                "IFC01 sketch A15; mapping a list other than OMIM alone to all widens the case's own list",
            ),
            (
                "s05_new_values",
                self.s05_new_values,
                "TH21",
                "S19 section 5 proposes the values; the source list of the reconciliation step does not name S19 yet",
            ),
            ("udpint_status", self.udpint_status, "D-S19-4", "S19 section 10 owner decisions; the licence of the code system is UNVERIFIED"),
            (
                "validator_placement",
                self.validator_placement,
                "D-S19-5",
                "S19 sections 3 and 10: GPL-3.0, so CI only; the reading of the licence is UNVERIFIED",
            ),
        ]
        return [Assumption(setting=s, value=v, decision=d, basis=b) for s, v, d, b in rows]


DEFAULT_POLICY = AdapterPolicy()

__all__ = [
    "ABSTAIN_MESSAGES", "AbstainCode", "AdapterAbstention", "AdapterPolicy", "Assumption", "DEFAULT_ASSUMED", "DEFAULT_POLICY", "abstain",
]
