"""F6d, the import-side re-check on the hosted platform (SX2 section 4, F6d item 5; task SX2-16).

On import the platform re-runs F3 `assess`, validates the level-1 profile and checks the seal; the origin of the export reads "local, not platform-issued".

INTEGRATION SHIMS. Two of the three checks belong to other steps and are injected, so nothing is faked here:
  * `assess` is the F3 privacy check (the package `genoarch_privacy` has `assess`, but it takes a full privacy request with a governance block that only the
    importing service can build). It is called as `assess(export)` and returns a list of finding codes; an empty list is a pass.
  * `verify_seal` is the F6c record verifier (IMP33's step, not in this package). It is called as `verify_seal(run_record)` and returns True or False.
    Only the value True is a pass: any other return (a report object, None, a number, a string) reads `failed`, so a verifier that returns a report and
    is passed in without an adapter fails closed and never passes by being truthy (INT09-008). The adapter from a report to a bool is the orchestrator's.
The profile check is built here: `check_export` without canaries (the importing side does not hold the local case).

An export is `accepted` only when the profile check passes, `assess` ran and passed, and the seal was checked and verified. A check that was not supplied
reads `not_checked` and the export is not accepted: nothing here treats a missing check as a pass. Accepted does not mean valid or reproduced; it means that
this import's own checks found nothing.
"""
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional, Sequence, Tuple

from .export import ExportFinding, check_export
from .texts import ORIGIN_LOCAL

Assess = Callable[[Mapping[str, Any]], Sequence[str]]
VerifySeal = Callable[[Mapping[str, Any]], bool]


@dataclass(frozen=True)
class ImportReport:
    """Result of the import re-check. `origin` is always the local origin line; each of the three checks is `passed`, `failed` or `not_checked`."""

    accepted: bool
    origin: str
    profile_status: str
    assess_status: str
    seal_status: str
    findings: Tuple[ExportFinding, ...] = ()
    assess_codes: Tuple[str, ...] = ()


def recheck_import(export: Mapping[str, Any], *, assess: Optional[Assess] = None, verify_seal: Optional[VerifySeal] = None) -> ImportReport:
    """Run the three import checks on a level-1 export that came from a local run."""
    findings = tuple(check_export(export))
    profile_status = "passed" if not findings else "failed"
    assess_codes: Tuple[str, ...] = ()
    if assess is None:
        assess_status = "not_checked"
    else:
        assess_codes = tuple(assess(export))
        assess_status = "passed" if not assess_codes else "failed"
    record = export.get("run_record") if isinstance(export, Mapping) else None
    if verify_seal is None or not isinstance(record, Mapping):
        seal_status = "not_checked"
    else:
        seal_status = "passed" if verify_seal(record) is True else "failed"
    accepted = profile_status == "passed" and assess_status == "passed" and seal_status == "passed"
    return ImportReport(accepted, ORIGIN_LOCAL, profile_status, assess_status, seal_status, findings, assess_codes)
