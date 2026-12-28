"""The owner decisions this package builds under their recommended default, and the settings object that holds each choice (R13 brief, items 9 and 8).

Every output that depends on one of these choices carries the label `DEFAULT_ASSUMED` and the decision id. The choice sits in one place, `Settings`; a test
for each shows that another value changes the output. The ids and the defaults are the specs' own: S16 sections 2, 3, 4.3, 9 and 12 (D-S16-3, D-S16-4,
D-S16-6, D-S16-8), S17 section 10 (D-S17-1, D-S17-2, D-S17-4, D-S17-6, D-S17-7, D-S17-3) and SF4 section 8 (D-SF4-3). The IFC04 theme rows (TH10, TH16,
TH18, TH21 and others) name the cross-package default that an adapter follows. Nothing here decides for the owner: the default is a stand-in that stays
visible in every output until the owner answers. Research use only.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Mapping, Optional

from .errors import ExtRefused

LABEL = "DEFAULT_ASSUMED"


@dataclass(frozen=True)
class DecisionRecord:
    """One owner decision: where it is written, what the recommended default says (own words), the setting that holds the choice."""

    decision_id: str
    spec: str
    question: str
    default: str
    setting: str


DECISIONS: tuple[DecisionRecord, ...] = (
    DecisionRecord("D-S16-3", "S16 section 3", "exchange format", "Phenopacket Family now, GA4GH Pedigree mapping later", "s16_pedigree_exchange"),
    DecisionRecord(
        "D-S16-4",
        "S16 section 4.3",
        "interface to S04",
        "pre-fill PP1 or BS4 with mandatory human confirmation, fractional points, caps +5.0 and -4.0",
        "s16_prefill_mode",
    ),
    DecisionRecord("D-S16-6", "S16 section 9", "compute tier", "browser first, worker as the fallback", "s16_compute_tier"),
    DecisionRecord(
        "D-S16-8", "S16 section 12", "relatives' data", "browser only, attestation before import, size cap 12, no free text, export off", "s16_relatives_data"
    ),
    DecisionRecord("D-S17-1", "S17 section 10", "dossier core", "share the core with S15 (import, never copy)", "s17_core"),
    DecisionRecord("D-S17-2", "S17 section 10", "who composes the status", "S17 as a pure function, downgrade only", "s17_status_composer"),
    DecisionRecord("D-S17-4", "S17 section 10", "counsel review of notice and wording", "internal use only until reviewed", "s17_outside_use"),
    DecisionRecord("D-S17-6", "S17 section 10", "RO-Crate version", "1.3, falling back to 1.2 if the validator lags", "s17_ro_crate_version"),
    DecisionRecord("D-S17-7", "S17 section 10", "public deposits", "synthetic or aggregate only; the owner presses publish", "s17_deposit_scope"),
    DecisionRecord("D-SF4-3", "SF4 section 8", "status words allowed to leave in an export", "no Diagnosis in any export", "sf4_fragment_status_words"),
)
BY_ID = {d.decision_id: d for d in DECISIONS}

THEMES: dict[str, str] = {  # IFC04_themes.tsv, recommended_default of each theme an adapter of this package follows
    "TH03": "shipped member ids and call words inside the platform; PED digits and 0/1 only at file edges",
    "TH06": "shipped inheritance words (XLD, XLR); one lookup per vocabulary at the edge",
    "TH10": "PinRef at package boundaries; an adapter maps the names",
    "TH11": "one hash function and one canonical form (genoarch_prov) for every digest",
    "TH12": "token action plus detail text at the abstention edge",
    "TH16": "S16 phase 1 (validate) before S03, phase 2 (segregation) after it",
    "TH17": "a segregation permit that is not true blocks the run",
    "TH18": "S16 evidence enters S04 as person-entered evidence with the points mapped to a strength",
    "TH21": "one NextEvidence shape; the adapter raises for an unknown kind; the source Literal is widened by the owner",
    "TH22": "the dossier is the render model; S17's report is its content source",
}

_ALLOWED: dict[str, tuple[str, ...]] = {
    "s16_pedigree_exchange": ("family_now", "pedigree_mapping"),
    "s16_prefill_mode": ("prefill_with_confirmation", "display_only", "jarvik_tiers_only", "clingen_integer_table"),
    "s16_compute_tier": ("browser_first", "worker_only"),
    "s16_relatives_data": ("browser_only", "worker_transfer_attested", "store_pseudonymous_pedigree"),
    "s17_core": ("share", "copy"),
    "s17_status_composer": ("s17_downgrade_only", "none", "s08_reevaluates"),
    "s17_outside_use": ("internal_only_until_reviewed", "reviewed_by_counsel"),
    "s17_ro_crate_version": ("1.3", "1.2", "1.1"),
    "s17_deposit_scope": ("synthetic_or_aggregate_only", "consented_case_data"),
    "sf4_fragment_status_words": ("no_diagnosis", "level2_diagnosis"),
}
NOT_BUILT = {  # allowed owner options whose code is not built here; choosing one is refused, never approximated
    "s16_prefill_mode": ("clingen_integer_table",),  # the ClinGen heuristic table is not in the files read (UNVERIFIED)
    "s16_relatives_data": ("store_pseudonymous_pedigree",),  # needs A10's pedigree field and the tier's retention rule
    "s17_core": ("copy",),
    "s17_status_composer": ("s08_reevaluates", "none"),  # S17 never re-evaluates S05's gate (S17 section 4.2); "none" would hand over no status at all
    "sf4_fragment_status_words": ("level2_diagnosis",),  # level 2 needs S08's consent attestation (SF4 section 4)
}


@dataclass(frozen=True)
class Settings:
    """The choices of the owner decisions, each at the spec's recommended default. `s16_size_cap` is the size cap of D-S16-8 (SF4's outline allows 12)."""

    s16_pedigree_exchange: str = "family_now"
    s16_prefill_mode: str = "prefill_with_confirmation"
    s16_compute_tier: str = "browser_first"
    s16_relatives_data: str = "browser_only"
    s16_size_cap: int = 12
    s17_core: str = "share"
    s17_status_composer: str = "s17_downgrade_only"
    s17_outside_use: str = "internal_only_until_reviewed"
    s17_ro_crate_version: str = "1.3"
    s17_deposit_scope: str = "synthetic_or_aggregate_only"
    sf4_fragment_status_words: str = "no_diagnosis"

    def __post_init__(self) -> None:
        for name, allowed in _ALLOWED.items():
            if getattr(self, name) not in allowed:
                raise ExtRefused("SETTING_VALUE")
        if isinstance(self.s16_size_cap, bool) or not isinstance(self.s16_size_cap, int) or not 1 <= self.s16_size_cap <= 64:
            raise ExtRefused("SETTING_VALUE")


def default_settings() -> Settings:
    """Every decision at its recommended default."""
    return Settings()


def require_built(settings: Settings, *names: str) -> None:
    """Refuse (`OPTION_NOT_BUILT`) when a named setting holds an option whose code is not built here."""
    for name in names:
        if getattr(settings, name) in NOT_BUILT.get(name, ()):
            raise ExtRefused("OPTION_NOT_BUILT")


def assumed(settings: Settings, *decision_ids: str) -> list[dict[str, Any]]:
    """The labels an output carries: one row per decision id with the label DEFAULT_ASSUMED while the choice is the recommended default, else `CHOSEN`.

    `CHOSEN` marks a value that differs from the default: somebody set it, and this package does not know whether the owner decided it.
    """
    rows = []
    for decision_id in sorted(decision_ids):
        record = BY_ID[decision_id]
        value = getattr(settings, record.setting)
        is_default = value == getattr(Settings(), record.setting)
        row: dict[str, Any] = {"decision_id": decision_id, "label": LABEL if is_default else "CHOSEN", "setting": record.setting, "choice": value}
        if decision_id == "D-S16-8":
            row["size_cap"] = settings.s16_size_cap
        rows.append(row)
    return rows


def settings_from(mapping: Optional[Mapping[str, Any]]) -> Settings:
    """Settings from a mapping of setting names to values (unknown names are refused); None gives the defaults."""
    if mapping is None:
        return default_settings()
    known = {f.name for f in fields(Settings)}
    if not isinstance(mapping, Mapping) or set(mapping) - known:
        raise ExtRefused("SETTING_VALUE")
    return Settings(**dict(mapping))


__all__ = ["BY_ID", "DECISIONS", "LABEL", "NOT_BUILT", "THEMES", "DecisionRecord", "Settings", "assumed", "default_settings", "require_built", "settings_from"]
