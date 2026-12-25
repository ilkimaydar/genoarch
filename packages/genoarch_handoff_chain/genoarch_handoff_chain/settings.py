"""Choices that a spec leaves to the owner and that this package builds under the recommended default of IFC04 (label DEFAULT_ASSUMED).

Each choice sits in one named, frozen object with the decision id (the IFC04 theme) beside it; a test per object shows that another value changes the output.
Nothing here is a threshold taken from a source: where a number would be needed it is None and says UNVERIFIED.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Literal, Optional

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
CALLER_SET = "CALLER_SET"


def assumed_label(policy: Any) -> str:
    """The text that an output carries when a pick of `policy` shaped it: the object's `label` and `decision`, then UNVERIFIED (finding VER18-010).

    It is the form that the reason origins of TH13 use (`DEFAULT_ASSUMED TH13 (UNVERIFIED)`); it is read from the object, so renaming a decision or a label
    there changes every output at once, and it never changes a value of the output it sits beside. The label reads `CALLER_SET` instead of `DEFAULT_ASSUMED`
    once any pick field of the object differs from the default of its class, as in `genoarch_routing_ext` (VER22-007, VER27-006); the decision id and a
    label that the caller set explicitly are printed as given.
    """
    default = type(policy)()
    changed = any(getattr(policy, f.name) != getattr(default, f.name) for f in fields(policy) if f.name not in ("decision", "label"))
    label = CALLER_SET if changed and policy.label == default.label else policy.label
    return f"{label} {policy.decision} (UNVERIFIED)"


@dataclass(frozen=True)
class FrequencyFlagPolicy:
    """Decision TH18 (IFC04 amendment AM10), DEFAULT_ASSUMED: how the three frequency flags S04 reads are set from S03's frequency state.

    S03 section 4.2 says Step 4 receives `pm2_eligible` only for RARE_RESOLVED and "ba1_candidate or bs1_candidate" for COMMON; it does not say which of
    the two. The default reads COMMON (the lower bound of the allele frequency lies above the disorder-specific maximum credible frequency T) as the
    words of BS1, "frequency greater than expected for the disorder" (my reading, UNVERIFIED), so `common_candidate="bs1"`.

    `ba1_floor_lb95` is the stand-alone floor for BA1. No file read in this build states a value, so the default is None (never set from a number); an
    owner who supplies a floor makes a COMMON variant with a higher lower bound a BA1 candidate instead. Exactly one of the two flags is ever set, so
    S04 cannot count one observation twice. A variant that S03 pinned (`frequency_conflict`, the BA1 exception rule of S03 4.2 and S04 4.4) gets neither.
    `include_common` keeps a COMMON variant that S03 removed on frequency alone in the list S04 reads, with its flag (AM10 option a); False keeps it out.
    """

    decision: str = "TH18"
    label: str = DEFAULT_ASSUMED
    common_candidate: Literal["bs1", "ba1", "none"] = "bs1"
    ba1_floor_lb95: Optional[float] = None
    include_common: bool = True


@dataclass(frozen=True)
class ReasonPicks:
    """Decision TH13 (IFC04 theme), DEFAULT_ASSUMED: which A10 reason an abstention code gets when no spec states one.

    Option (a) of TH13 is that each stage owner adds a reason column to its code table and the integration step supplies a per-code table meanwhile;
    the table is `reasons.REASON_REGISTER` and its S03 rows are this object's `s03` field. All picks are UNVERIFIED until the owner confirms them.
    """

    decision: str = "TH13"
    label: str = DEFAULT_ASSUMED
    s03: tuple[tuple[str, str], ...] = (
        ("ANCESTRY_UNDERREPRESENTED", "below_threshold"),
        ("NO_PEDIGREE", "no_evidence_found"),
        ("PEDIGREE_INCONSISTENT", "input_out_of_domain"),
        ("BUILD_UNSUPPORTED", "input_out_of_domain"),
        ("VEP_UNAVAILABLE", "no_evidence_found"),
        ("NO_CALIBRATION_STRATUM", "below_threshold"),
        ("ASOF_UNAVAILABLE", "input_out_of_domain"),
    )


@dataclass(frozen=True)
class PermitPolicy:
    """Decision TH17 (IFC01-S03PERMITS), DEFAULT_ASSUMED: which S02 permit gates which S03 model family.

    S02 section 2 lists the permits (singleton, recessive, denovo, segregation, mito) and S03 section 2 the model families (de_novo, ad_inherited,
    ar_hom, ar_comp_het, xl, mt); no file read states the pairing, so this is a pick (UNVERIFIED): the pairs below follow the names. A family with no
    pair (ad_inherited, xl) is never gated. S02 permits are `true`, `false` or "n/a" (S02 section 2). The IFC04 default says a family is dropped when its permit
    "is false"; S02's own example gives "n/a" to the de novo and segregation permits of a case without parents, and SB4 section 7 blocks anything that is not
    `true` (VER12-008 reports that the S16 package blocks only `false`). The default `drop_when="not_true"` follows the S02 example and SB4;
    `"false_only"` follows
    the literal words of the default. Which one the owner wants is open. A permit key that the S02 object does not list is not `true` either (S02 section 2
    lists all five); `when_missing="drop"` (the default, following SB4 section 7) treats it as not granted and notes `PERMIT_MISSING`, `"keep"` lets the
    family through and still notes it (review VER18, finding VER18-001).
    """

    decision: str = "TH17"
    label: str = DEFAULT_ASSUMED
    drop_when: Literal["not_true", "false_only"] = "not_true"
    when_missing: Literal["drop", "keep"] = "drop"
    family_permit: tuple[tuple[str, str], ...] = (("de_novo", "denovo"), ("ar_hom", "recessive"), ("ar_comp_het", "recessive"), ("mt", "mito"))


@dataclass(frozen=True)
class SegregationPolicy:
    """Decision D-S16-4 (named by VER12-009 and IFC04 theme TH18), DEFAULT_ASSUMED: how an S16 segregation result enters S04.

    S16 gives fractional points (3.2) and two strength labels (`strength_tavtigian`, `strength_jarvik2016_single_family`); S04 takes whole-strength items
    only. The default forwards the label named by `strength_source` and never the points (option (a) of TH18: points mapped to strength). S16 section 7
    gives points for an autosomal-dominant model only; VER12-007 reports that the package also prints points for AR and X-linked runs from a grid it
    labels UNVERIFIED, so `allowed_modes` lists the models whose result may become a draft (my reading of that section, UNVERIFIED).
    """

    decision: str = "D-S16-4"
    label: str = DEFAULT_ASSUMED
    strength_source: Literal["tavtigian", "jarvik"] = "tavtigian"
    allowed_modes: tuple[str, ...] = ("AD",)


DEFAULT_FREQUENCY_POLICY = FrequencyFlagPolicy()
DEFAULT_SEGREGATION_POLICY = SegregationPolicy()
DEFAULT_REASON_PICKS = ReasonPicks()
DEFAULT_PERMIT_POLICY = PermitPolicy()

__all__ = [
    "CALLER_SET", "DEFAULT_ASSUMED", "DEFAULT_FREQUENCY_POLICY", "DEFAULT_PERMIT_POLICY", "DEFAULT_REASON_PICKS", "DEFAULT_SEGREGATION_POLICY",
    "FrequencyFlagPolicy", "PermitPolicy", "ReasonPicks", "SegregationPolicy", "assumed_label",
]
