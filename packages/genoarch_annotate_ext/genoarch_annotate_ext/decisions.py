"""Owner decisions that the specifications leave open, each built only under its recommended default (R13 brief, item 9).

A task that the specification flags OWNER or LICENCE is built here under the default that the decision pack recommends, and every output that depends on
the choice carries a stamp: label `DEFAULT_ASSUMED`, the decision id, the setting and its value. The choice sits in one frozen settings object per
decision. Changing a value changes the output (each module has a test for that), and the stamp then says the value is not the recommended default, so the
label `DEFAULT_ASSUMED` is never printed beside a value somebody else chose.

This module records no decision: an owner answer, a signed term or a licence reading is a human step. A flag that stands for one (`web_terms_recorded`,
`terms_decision_recorded`, `terms_recorded`) only says that the caller holds such a record; the package never creates it and never accepts any terms.

Decision ids come from the specifications (SB2-D1 to SB2-D7, section "Owner decisions" of the SB2 spec) and from the decision pack (OD-009 ancestry
inference, OD-018 gnomAD terms). SB2-03 and SB2-17 carry a LICENCE or OWNER flag with no decision id in the spec; their stamps say so.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any, ClassVar, Dict, Tuple

LABEL = "DEFAULT_ASSUMED"
NOT_DEFAULT_LABEL = "OWNER_VALUE_NOT_THE_DEFAULT"
NO_ID = "NO_DECISION_ID_IN_SPEC"


class DecisionError(ValueError):
    """A setting asks for something the recommended default forbids or that is not built (for example infer-and-store ancestry)."""


@dataclass(frozen=True)
class DecisionRef:
    """Where a decision and its recommended default are written."""

    decision_id: str
    question: str
    default: str
    source: str


class _Setting:
    """Base for the frozen settings objects below. Subclasses are dataclasses and set DECISION."""

    DECISION: ClassVar[DecisionRef]

    def values(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)  # type: ignore[call-overload]

    def is_default(self) -> bool:
        return self == type(self)()

    def stamp(self) -> Dict[str, Any]:
        """The label that goes into every output built under this setting."""
        return {
            "decision_id": self.DECISION.decision_id,
            "label": LABEL if self.is_default() else NOT_DEFAULT_LABEL,
            "question": self.DECISION.question,
            "recommended_default": self.DECISION.default,
            "value": self.values(),
            "source": self.DECISION.source,
        }


# --- S3-10: OD-009 ----------------------------------------------------------------------------------------------------------
OD_009 = DecisionRef(
    "OD-009",
    "Ancestry inference: infer at all, and if so where it lives",
    "A (declared group and declared weights only); B (local-only inference, never stored) later if the evaluation needs it; C (infer and store with "
    "consent) not built",
    "DEC01_answer_template.tsv row OD-009; S03 section 4.4; S3-10 note 'Owner decision: infer ancestry at all'",
)
ANCESTRY_MODES: Tuple[str, ...] = ("declared_only", "local_inference")


@dataclass(frozen=True)
class AncestryPolicy(_Setting):
    """`declared_only` is option A of OD-009; `local_inference` is option B (the result lives in memory for one run and is never stored or exported).

    The two gates are S03 section 4.4's own picks: inference is accepted only if at least 80 percent of the loading sites are present and the top
    probability is at least 0.9; otherwise the ancestry is unknown.
    """

    DECISION: ClassVar[DecisionRef] = OD_009
    mode: str = "declared_only"
    min_site_fraction: float = 0.8
    min_top_probability: float = 0.9

    def __post_init__(self) -> None:
        if self.mode == "infer_and_store":
            raise DecisionError("option C of OD-009 (infer and store with consent) is not built")
        if self.mode not in ANCESTRY_MODES:
            raise DecisionError("mode must be one of: " + ", ".join(ANCESTRY_MODES))
        for value in (self.min_site_fraction, self.min_top_probability):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.0 < value <= 1.0:
                raise DecisionError("the two inference gates must lie in (0, 1]")


# --- S3-04: OD-018 ----------------------------------------------------------------------------------------------------------
OD_018 = DecisionRef(
    "OD-018",
    "gnomAD terms: ODbL share-alike (terms page), MIT (AWS registry) or CC0, and may derived frequency tables be redistributed",
    "A (class C until a person reads the policies page and counsel agrees; redistribute no derived tables), with C (live lookups only, nothing derived "
    "stored) for derived tables",
    "DEC01_decision_pack.md section 3.7; S03 section 3 (licence conflict); IFC04 theme TH09 (the register wins)",
)


@dataclass(frozen=True)
class GnomadTermsPolicy(_Setting):
    """Class C (share-alike) and no derived table kept: the cache lives in memory for one run and cannot be written out."""

    DECISION: ClassVar[DecisionRef] = OD_018
    licence_class: str = "C"
    persist_derived: bool = False
    redistribute_derived: bool = False

    def __post_init__(self) -> None:
        if self.licence_class not in ("A", "B", "C", "D", "U"):
            raise DecisionError("licence_class must be one of A, B, C, D, U")
        if self.redistribute_derived:
            raise DecisionError("this package never redistributes derived frequency tables; that is a counsel decision (OD-018)")


# --- SB2-D1, SB2-D2: the service lane ---------------------------------------------------------------------------------------
SB2_D1 = DecisionRef(
    "SB2-D1",
    "Service lane (validation by a service for strings outside the pinned set)",
    "code ships off (SF4 D-SF4-2 holds), self-hosted worker first; the platform never accepts terms itself",
    "SB2 section 'Owner decisions' SB2-D1 and SB2-D2 (D2 merges D-S17-8); DEC01_decision_map.tsv",
)
SERVICE_DESTINATIONS: Tuple[str, ...] = ("self_hosted_worker", "external_rest")


@dataclass(frozen=True)
class ServicePolicy(_Setting):
    """`service` is off unless a case opts in; the destination is the self-hosted worker unless a recorded acceptance of the public service's web terms
    is supplied by the owner (SB2-D2: VariantValidator is external REST only, never bundled)."""

    DECISION: ClassVar[DecisionRef] = SB2_D1
    service: str = "off"
    destination: str = "self_hosted_worker"
    web_terms_recorded: bool = False

    def __post_init__(self) -> None:
        if self.service not in ("off", "on"):
            raise DecisionError("service must be off or on")
        if self.destination not in SERVICE_DESTINATIONS:
            raise DecisionError("destination must be one of: " + ", ".join(SERVICE_DESTINATIONS))


# --- SB2-D3: the registry ---------------------------------------------------------------------------------------------------
SB2_D3 = DecisionRef(
    "SB2-D3",
    "Meaning of 'registry': local register plus a read-only CAid for public alleles, writing to the public registry, or none",
    "the first option; writing is refused",
    "SB2 section 'Owner decisions' SB2-D3; SB2-C3 (SF5 D-SF5-6 option a)",
)


@dataclass(frozen=True)
class RegistryPolicy(_Setting):
    """`public_only` is the first option of SB2-D3 (the recommended default): a read-only CAid lookup for public alleles, never a write; `off` is the third
    option (none).
    A lookup still needs an egress door that the caller supplies (E2), so the default sends nothing by itself. The write refusal is not a setting: no value
    turns it off."""

    DECISION: ClassVar[DecisionRef] = SB2_D3
    registry_read: str = "public_only"

    def __post_init__(self) -> None:
        if self.registry_read not in ("off", "public_only"):
            raise DecisionError("registry_read must be off or public_only")


# --- SB2-D5: PanelApp -------------------------------------------------------------------------------------------------------
SB2_D5 = DecisionRef(
    "SB2-D5",
    "Panel sources and PanelApp",
    "GenCC-derived and uploaded panels only; the PanelApp adapter is held until the owner or counsel records the terms decision",
    "SB2 section 'Owner decisions' SB2-D5; L02A-13 (blocker for commercial use)",
)


@dataclass(frozen=True)
class PanelSourcePolicy(_Setting):
    """`terms_decision_recorded` is a record somebody else made (owner or counsel). Without it the adapter refuses with PANEL_TERMS_REFUSED."""

    DECISION: ClassVar[DecisionRef] = SB2_D5
    terms_decision_recorded: bool = False


# --- SB2-D6: panel selection and mode ---------------------------------------------------------------------------------------
SB2_D6 = DecisionRef(
    "SB2-D6",
    "Panel selection and mode",
    "suggestions confirmed by the researcher, tier mode, restrict only on explicit confirmation",
    "SB2 section 'Owner decisions' SB2-D6",
)


@dataclass(frozen=True)
class PanelSelectionPolicy(_Setting):
    """A suggestion is never used by itself; restrict mode needs a separate explicit confirmation."""

    DECISION: ClassVar[DecisionRef] = SB2_D6
    mode: str = "tier"
    suggestions_need_confirmation: bool = True

    def __post_init__(self) -> None:
        if self.mode not in ("tier", "restrict"):
            raise DecisionError("mode must be tier or restrict")
        if not self.suggestions_need_confirmation:
            raise DecisionError("option 'automatic' of SB2-D6 is not built: a suggestion needs confirmation")


# --- SB2-D7: the tier rule --------------------------------------------------------------------------------------------------
SB2_D7 = DecisionRef(
    "SB2-D7",
    "Tier rule: the lowest panel entry class that makes a gene eligible for P1 and P2",
    "high",
    "SB2 section 'Owner decisions' SB2-D7; SB2 section 4 (3c step 3)",
)
FLOOR_CLASSES: Tuple[str, ...] = ("high", "moderate", "low")


@dataclass(frozen=True)
class TierRulePolicy(_Setting):
    """`min_entry_class`: high, moderate or any listed (`low`). `not_evaluated` is never a floor: an unevaluated entry is not evidence."""

    DECISION: ClassVar[DecisionRef] = SB2_D7
    min_entry_class: str = "high"

    def __post_init__(self) -> None:
        if self.min_entry_class not in FLOOR_CLASSES:
            raise DecisionError("min_entry_class must be one of: " + ", ".join(FLOOR_CLASSES))


# --- SB2-03: the licence flag, with no decision id in the spec --------------------------------------------------------------
LICENCE_SB2_03 = DecisionRef(
    NO_ID,
    "Terms of the MANE set and of RefSeq sequences (SB2 section 3: UNVERIFIED; SB1-C13 plans the read)",
    "class U (unknown fails closed): a real asset is refused until a person records a terms decision; a SYNTHETIC asset is the only one read",
    "SB2 section 3 and task SB2-03 (flag LICENCE); IFC04 themes TH08 and TH09 (the register wins; U fails closed)",
)


@dataclass(frozen=True)
class AssetTermsPolicy(_Setting):
    DECISION: ClassVar[DecisionRef] = LICENCE_SB2_03
    licence_class: str = "U"
    terms_decision_recorded: bool = False

    def __post_init__(self) -> None:
        if self.licence_class not in ("A", "B", "C", "D", "U"):
            raise DecisionError("licence_class must be one of A, B, C, D, U")


# --- SB2-17: edits to other specifications ----------------------------------------------------------------------------------
OWNER_SB2_17 = DecisionRef(
    NO_ID,
    "Edits to the neighbouring specifications and rows in the message register and the card catalogue",
    "proposed as data and as a patch note; never applied by this package (a person approves each edit)",
    "SB2 section 'Conflicts with neighbouring specifications' SB2-C1 to SB2-C13; task SB2-17 (flag OWNER)",
)


@dataclass(frozen=True)
class ConsumerEditPolicy(_Setting):
    DECISION: ClassVar[DecisionRef] = OWNER_SB2_17
    applied_by_this_package: bool = False
    first_row_number: int = 175  # the register holds 174 rows (SB2-C13); a register that has grown needs a later start

    def __post_init__(self) -> None:
        if self.applied_by_this_package:
            raise DecisionError("this package proposes consumer edits and never applies them")
        if isinstance(self.first_row_number, bool) or not isinstance(self.first_row_number, int) or self.first_row_number < 1:
            raise DecisionError("first_row_number must be a positive integer")


ALL_DECISIONS: Tuple[DecisionRef, ...] = (OD_009, OD_018, SB2_D1, SB2_D3, SB2_D5, SB2_D6, SB2_D7, LICENCE_SB2_03, OWNER_SB2_17)


def stamps(*settings: _Setting) -> Any:
    """The list of stamps for an output, sorted by decision id so the output is byte-stable."""
    return sorted((s.stamp() for s in settings), key=lambda item: item["decision_id"])
