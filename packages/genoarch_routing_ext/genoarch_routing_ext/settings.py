"""The choices that the specifications leave to the owner, each in one named settings object (R13 brief item 9).

Every object below holds ONE owner decision. Its default is the specification's recommended default; the decision ids are the ones the specifications or the
decision register (DEC01) use. A task built under a default stamps `default_note(...)` into its output, with the label `DEFAULT_ASSUMED`; once the caller
holds a value other than the default the label reads `CALLER_SET`, as in the sibling packages (VER22-007). The owner has not decided any of them. A test per
object shows that another value changes the output.

Where the specifications name no decision id, the id is written `NO_ID` plus the task, and the note says UNVERIFIED.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, ClassVar, Dict, Tuple

from genoarch_routing.common import RoutingError

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
CALLER_SET = "CALLER_SET"
UNVERIFIED = "UNVERIFIED"


def default_note(task_id: str, decision_ids: Tuple[str, ...], choice: str, source: str, *, label: str = DEFAULT_ASSUMED) -> Dict[str, Any]:
    """The label that every output built under a recommended default carries: task, decision ids, the choice taken and where the default is written.
    `label` is `DEFAULT_ASSUMED` for the default and `CALLER_SET` when the caller chose another value."""
    return {
        "label": label,
        "task_id": task_id,
        "decision_ids": list(decision_ids),
        "choice": choice,
        "source": source,
        "owner_decision": "not made",
    }


def _label_of(policy: Any) -> str:
    """`DEFAULT_ASSUMED` while every field of the policy holds the default of its class, `CALLER_SET` once the caller chose another value."""
    return DEFAULT_ASSUMED if all(getattr(policy, f.name) == f.default for f in fields(policy)) else CALLER_SET


def _note(policy: Any, task_id: str, choice: str, source: str) -> Dict[str, Any]:
    return default_note(task_id, policy.decision_ids, choice, source, label=_label_of(policy))


def _check(value: str, allowed: Tuple[str, ...], name: str) -> None:
    if value not in allowed:
        raise RoutingError(name + " is not one of its allowed values")


@dataclass(frozen=True)
class AttestationPolicy:
    """S08 task 2, D-S08-1 (OD-048): who may attest. Option A (default): the signed-in investigator, with wording hash, expiry and revocation."""

    decision_ids: ClassVar[Tuple[str, ...]] = ("D-S08-1", "OD-048")
    OPTIONS: ClassVar[Tuple[str, ...]] = ("signed_in_investigator", "clinician_only")
    ROLES: ClassVar[Dict[str, Tuple[str, ...]]] = {"signed_in_investigator": ("investigator",), "clinician_only": ("clinician",)}
    who_may_attest: str = "signed_in_investigator"

    def __post_init__(self) -> None:
        _check(self.who_may_attest, self.OPTIONS, "who_may_attest")

    @property
    def roles(self) -> Tuple[str, ...]:
        return self.ROLES[self.who_may_attest]

    def note(self, task_id: str = "S08-02") -> Dict[str, Any]:
        return _note(
            self, task_id, "attestation by " + self.who_may_attest, "DEC01 OD-048 option A; wording review by counsel and IRB is pending"
        )


@dataclass(frozen=True)
class AlertPolicy:
    """S08 task 10, OWNER: email provider and DPA (A9). No decision id is named in the specification (UNVERIFIED).

    Default: notices stay in the application (`inapp`, the S08 `watch.notify` default). `email` only writes a draft file; no provider is named and
    nothing is sent.
    """

    decision_ids: ClassVar[Tuple[str, ...]] = ("NO_ID_S08_10_EMAIL_PROVIDER_DPA",)
    OPTIONS: ClassVar[Tuple[str, ...]] = ("inapp", "email")
    channel: str = "inapp"
    digest_cadence: str = "iso_week"  # SB7 section 4 8h: one digest per ISO week; S08 names a digest without a cadence

    def __post_init__(self) -> None:
        _check(self.channel, self.OPTIONS, "channel")
        _check(self.digest_cadence, ("iso_week",), "digest_cadence")

    def note(self, task_id: str = "S08-10") -> Dict[str, Any]:
        return _note(
            self,
            task_id,
            "channel " + self.channel + ", digest per " + self.digest_cadence,
            "S08 section 2 (watch.notify default) and section 4.6; email provider and DPA: UNVERIFIED",
        )


@dataclass(frozen=True)
class CuratorPolicy:
    """S08 task 11, LICENCE: the ClinGen SOP and its terms were not read (UNVERIFIED). A person may record which SOP version they applied."""

    decision_ids: ClassVar[Tuple[str, ...]] = ("NO_ID_S08_11_CLINGEN_SOP_LICENCE",)
    sop_version_recorded_by_person: Any = None

    def note(self, task_id: str = "S08-11") -> Dict[str, Any]:
        choice = (
            "SOP not read here; worksheet is blank for a person"
            if self.sop_version_recorded_by_person is None
            else "a person recorded the SOP version they apply"
        )
        return _note(self, task_id, choice, "S08 section 4.5 and backlog 11 (LICENCE); fixture only")


@dataclass(frozen=True)
class WithdrawalPolicy:
    """S08 task 14, OWNER and legal review; OD-144 (SU1 D07) and OD-013. Option A (default): mark the export
    withdrawn by the user's word and notify the researcher."""

    decision_ids: ClassVar[Tuple[str, ...]] = ("OD-144", "OD-013")
    OPTIONS: ClassVar[Tuple[str, ...]] = ("mark_and_notify", "mark_notify_and_draft_note")
    note_mode: str = "mark_and_notify"

    def __post_init__(self) -> None:
        _check(self.note_mode, self.OPTIONS, "note_mode")

    def note(self, task_id: str = "S08-14") -> Dict[str, Any]:
        return _note(
            self, task_id, self.note_mode, "DEC01 OD-144 option A now, option B after counsel (OD-013); every text is a draft pending legal review"
        )


@dataclass(frozen=True)
class TargetPolicy:
    """SB7-D1: which deposit targets exist at R1. Default: ClinVar only; EGA, dbGaP and DECIPHER checklists wait
    until a person has read each archive's terms."""

    decision_ids: ClassVar[Tuple[str, ...]] = ("SB7-D1",)
    OPTIONS: ClassVar[Tuple[str, ...]] = ("clinvar_only", "all_archives")
    targets: str = "clinvar_only"

    def __post_init__(self) -> None:
        _check(self.targets, self.OPTIONS, "targets")

    def note(self, task_id: str) -> Dict[str, Any]:
        return _note(self, task_id, self.targets, "SB7 section 10, SB7-D1 default")


@dataclass(frozen=True)
class ScopePolicy:
    """SB7-D2: the attestation scope of a deposit. Default: the new scope `repository_deposit` (one attestation per package; the row has no archive id yet,
    so one per archive cannot be told apart, VER22-006)."""

    decision_ids: ClassVar[Tuple[str, ...]] = ("SB7-D2",)
    OPTIONS: ClassVar[Tuple[str, ...]] = ("new_scope", "level2", "level1")
    SCOPE_OF: ClassVar[Dict[str, str]] = {"new_scope": "repository_deposit", "level2": "level2_phenotype_variant", "level1": "level1_terms"}
    option: str = "new_scope"

    def __post_init__(self) -> None:
        _check(self.option, self.OPTIONS, "option")

    @property
    def required_scope(self) -> str:
        return self.SCOPE_OF[self.option]

    def note(self, task_id: str) -> Dict[str, Any]:
        return _note(self, task_id, self.option + " (scope " + self.required_scope + ")", "SB7 section 10, SB7-D2 default")


@dataclass(frozen=True)
class ClassSourcePolicy:
    """SB7-D3: where a deposited class comes from. Default: a copied, active human sign-off class; the alternative drops the class column."""

    decision_ids: ClassVar[Tuple[str, ...]] = ("SB7-D3",)
    OPTIONS: ClassVar[Tuple[str, ...]] = ("copy_signoff", "variant_list_without_class")
    source: str = "copy_signoff"

    def __post_init__(self) -> None:
        _check(self.source, self.OPTIONS, "source")

    def note(self, task_id: str) -> Dict[str, Any]:
        return _note(self, task_id, self.source, "SB7 section 10, SB7-D3 default (D-S17-7 read as the owner's releases only)")


@dataclass(frozen=True)
class CohortPolicy:
    """SB7-D4: 8e locality. Default: a local single-account cohort; hosted pooling needs a consent registry and counsel and is not built."""

    decision_ids: ClassVar[Tuple[str, ...]] = ("SB7-D4",)
    OPTIONS: ClassVar[Tuple[str, ...]] = ("local_single_account", "hosted_pooling")
    locality: str = "local_single_account"
    related_classes: Tuple[str, ...] = (
        "duplicate_or_mz",
        "first_degree",
        "second_degree",
    )  # IMP66 pick (UNVERIFIED): the spec says families are flagged, not at which degree

    def __post_init__(self) -> None:
        _check(self.locality, self.OPTIONS, "locality")

    def note(self, task_id: str) -> Dict[str, Any]:
        return _note(self, task_id, self.locality, "SB7 section 10, SB7-D4 default (read the tool LICENSE files first)")


@dataclass(frozen=True)
class ImporterPolicy:
    """SB7-D4 (read tool LICENSE files first) for SB7-09. The files were NOT read here, so the status stays UNVERIFIED unless a person records the reading."""

    decision_ids: ClassVar[Tuple[str, ...]] = ("SB7-D4",)
    tool_licences_read_by_person: bool = False

    def note(self, task_id: str = "SB7-09") -> Dict[str, Any]:
        choice = (
            "tool LICENSE files read by a person (recorded, not checked here)" if self.tool_licences_read_by_person else "tool LICENSE files unread: UNVERIFIED"
        )
        return _note(self, task_id, choice, "SB7 sections 3 and 10 (LICENCE); tables only, tools run in a separate process")


@dataclass(frozen=True)
class WorksheetPolicy:
    """SB7-D6: 8g and SL08 task 15. Default: fold import and triage states into one record, keeping ranking, follow-ups, drafts and outcomes in 8g."""

    decision_ids: ClassVar[Tuple[str, ...]] = ("SB7-D6",)
    OPTIONS: ClassVar[Tuple[str, ...]] = ("fold", "two_models")
    model: str = "fold"

    def __post_init__(self) -> None:
        _check(self.model, self.OPTIONS, "model")

    def note(self, task_id: str = "SB7-13") -> Dict[str, Any]:
        return _note(self, task_id, self.model, "SB7 section 10, SB7-D6 default")


@dataclass(frozen=True)
class ReclassPolicy:
    """SB7-D7: the 8h reclassification monitor. Default: R2, built first, local only. Pulling it into R1 is valid only if S08-07 is in the R1 slice."""

    decision_ids: ClassVar[Tuple[str, ...]] = ("SB7-D7",)
    OPTIONS: ClassVar[Tuple[str, ...]] = ("R2", "R1_local_only")
    release_slice: str = "R2"

    def __post_init__(self) -> None:
        _check(self.release_slice, self.OPTIONS, "release_slice")

    def note(self, task_id: str = "SB7-17") -> Dict[str, Any]:
        return _note(self, task_id, self.release_slice, "SB7 section 10, SB7-D7 default")


DEFAULT_ATTESTATION = AttestationPolicy()
DEFAULT_ALERTS = AlertPolicy()
DEFAULT_CURATOR = CuratorPolicy()
DEFAULT_WITHDRAWAL = WithdrawalPolicy()
DEFAULT_TARGETS = TargetPolicy()
DEFAULT_SCOPE = ScopePolicy()
DEFAULT_CLASS_SOURCE = ClassSourcePolicy()
DEFAULT_COHORT = CohortPolicy()
DEFAULT_IMPORTER = ImporterPolicy()
DEFAULT_WORKSHEET = WorksheetPolicy()
DEFAULT_RECLASS = ReclassPolicy()
