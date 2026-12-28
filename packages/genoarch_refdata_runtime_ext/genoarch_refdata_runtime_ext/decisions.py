"""Owner decisions built under the spec's recommended default (item 9 of the R13 brief).

Every value here is `DEFAULT_ASSUMED`: the owner has not decided. Each choice sits in one field of `Settings`; for every field that some code reads, a test
shows that another value changes an output. Two fields are recorded, not yet consumed: no code reads `row_date_gate` (D-SF5-4) or `credits_are_quota_units`
(D-SF6-2), so no value of them changes any output (VER20-05; `tests/test_settings_consumption.py` lists them). Decision ids and options come from SF5
section 10 and SF6 sections 4, 6, 9 and 10. Nothing here accepts terms or records a person's choice.
"""

from __future__ import annotations

from dataclasses import dataclass

from ._common import DEFAULT_ASSUMED

OPERATOR_NONCOMMERCIAL = "noncommercial"
OPERATOR_REFUSE_UCSC = "refuse_ucsc"  # D-SF5-1 option (b), "tested as a configuration change"


@dataclass(frozen=True)
class Settings:
    """The decision-dependent choices, each with its decision id and the recommended default as the field default."""

    operator_profile: str = OPERATOR_NONCOMMERCIAL  # D-SF5-1 (a): declare non-commercial research; UCSC chains behind a profile switch
    mirror_classes: tuple[str, ...] = ("A", "B")  # D-SF5-3 (a): mirror classes A and B only
    caid_lookup_patient_variants: str = "never"  # D-SF5-6 (a): never for patient-derived variants
    row_date_gate: float = 0.98  # D-SF5-4 (a): recall and precision both at least 0.98 (the spec's pick); recorded, not yet consumed
    lift_failure_max: float = 0.02  # S02's limit, reused by SF5 section 5
    free_replay_own_runs: bool = True  # D-SF6-6 (b): Free replays its own runs within the retention window
    free_retention_days: int = 30  # SF6 section 6: "Retention bounds replay (Free 30 days)"
    credits_are_quota_units: bool = True  # D-SF6-2 (a): credits are quota units at R1 and R2, no purchase rail; recorded, not yet consumed
    member_cap_credits: int | None = None  # SF6 F6-07 "cap defaults" (owner): no spec figure, so no cap unless set
    kill_switch_on_block: bool = True  # SF6 section 7: "IP blocked: kill switch on that resource"


DEFAULTS = (
    ("D-SF5-1", "a", "operator profile for chain files: non-commercial research behind a profile switch"),
    ("D-SF5-2", "c", "licence class U stays U until a person records class, date and evidence"),
    ("D-SF5-3", "a", "mirror classes A and B only"),
    ("D-SF5-4", "a", "row-date gate: recall and precision both at least 0.98"),
    ("D-SF5-5", "a", "exact, approximate, refused with adapters; RO-Crate 1.3 and Provenance Run Crate 0.6"),
    ("D-SF5-6", "a", "no Allele Registry lookups for patient-derived variants"),
    ("D-SF6-2", "a", "credits are quota units, no purchase rail"),
    ("D-SF6-6", "b", "Free replays its own runs within the 30-day retention; as-of date selection stays paid"),
    ("F6-07 caps", "none", "no member cap unless one is set (the spec gives no figure)"),
    ("F6-04 NCBI", "no key", "3 requests a second; the 10 a second row needs a platform key, which a person must register (not done here)"),
    ("F6-05 D1", "apart", "share-alike responses sit in a separate partition and are never served to another user until a person decides"),
)


def default_labels() -> list[dict[str, str]]:
    """The list of defaults assumed, each labelled DEFAULT_ASSUMED, for READMEs and reports."""
    return [{"decision_id": d, "assumed_choice": c, "meaning": m, "label": DEFAULT_ASSUMED} for d, c, m in DEFAULTS]
