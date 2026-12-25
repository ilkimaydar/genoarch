"""Licence conflicts for a stage: which of its resources may not be used, or not yet, for a given intended use.

Two layers feed ``Register.licence_conflicts``:

* field checks, derived from the columns every row has (licence class, commercial use, status, kind, redistribution). They
  cover every row of every register, so a dataset row that no curated rule mentions is still checked. Their ``rule_id`` is
  ``FIELD:<code>`` and their ``source_row`` is the resource's own register row;
* curated rules from ``data/licence_rules.tsv``, each citing the L02A or L02B row it restates.

Findings are information for a person or a planner, not legal advice. Every default fails closed: an id that is not in the
register is a BLOCK, an unknown licence class blocks commercial use, redistribution and third-party access.
"""

import re
from typing import Callable, Dict, Iterable, List, Sequence, Tuple

from .enums import CommercialUse, Cost, IntendedUse, Kind, LicenceClass, Severity, Status
from .models import Conflict, Resource
from .rules import Rule

_RESTRICTED_FOR_SHARING = (
    LicenceClass.NONCOMMERCIAL_ONLY,
    LicenceClass.ACADEMIC_ONLY,
    LicenceClass.RESTRICTED_DUA,
    LicenceClass.PAID,
    LicenceClass.UNKNOWN,
)
_DIGITS = re.compile(r"(\d+)")


def natural_key(text: str) -> Tuple[Tuple[int, object], ...]:
    """Sort key that puts ``L02A-2`` before ``L02A-10`` and is total (ties broken by the raw text)."""
    parts = tuple((0, int(chunk)) if chunk.isdigit() else (1, chunk.lower()) for chunk in _DIGITS.split(text) if chunk != "")
    return parts + ((2, text),)


def _conflict(resource: Resource, use: IntendedUse, severity: Severity, code: str, message: str) -> Conflict:
    return Conflict(resource_id=resource.id, source_row=resource.id, rule_id=f"FIELD:{code}", severity=severity, code=code, message=message, intended_use=use)


def unregistered(resource_id: str, use: IntendedUse) -> Conflict:
    """The conflict for an id that has no register row: no resource without a row."""
    return Conflict(
        resource_id=resource_id,
        source_row=None,
        rule_id="FIELD:UNREGISTERED_RESOURCE",
        severity=Severity.BLOCK,
        code="UNREGISTERED_RESOURCE",
        message=f"{resource_id} has no row in the register, so its terms are unknown; add and verify a row first.",
        intended_use=use,
    )


def _status_checks(resource: Resource, use: IntendedUse) -> List[Conflict]:
    found: List[Conflict] = []
    if resource.status is Status.REJECTED:
        found.append(_conflict(resource, use, Severity.BLOCK, "REJECTED_ROW", "The register rejected this resource; see the row's evidence note."))
    elif resource.status is Status.RESTRICTED_OWNER_ACTION:
        found.append(
            _conflict(
                resource,
                use,
                Severity.OWNER_DECISION,
                "OWNER_ACTION_PENDING",
                "A person has to decide or agree to terms before this is used; the code never does.",
            ),
        )
    elif resource.status is Status.CANDIDATE:
        severity = Severity.NOTE if use is IntendedUse.RESEARCH else Severity.BLOCK
        found.append(
            _conflict(
                resource, use, severity, "TERMS_NOT_VERIFIED", "The terms have not been read from the provider's own page, so nothing may rely on them yet."
            )
        )
    return found


def _research_checks(resource: Resource, use: IntendedUse) -> List[Conflict]:
    found: List[Conflict] = []
    if resource.licence_class is LicenceClass.UNKNOWN:
        found.append(
            _conflict(
                resource,
                use,
                Severity.OWNER_DECISION,
                "LICENCE_UNRESOLVED",
                "The licence class is unresolved (class U); a person records class, date and evidence.",
            )
        )
    if resource.licence_class is LicenceClass.ACADEMIC_ONLY:
        found.append(_conflict(resource, use, Severity.NOTE, "ACADEMIC_STATUS_REQUIRED", "Use is limited to academic users; confirm the user qualifies."))
    if resource.cost is Cost.PAID or resource.licence_class is LicenceClass.PAID:
        found.append(_conflict(resource, use, Severity.OWNER_DECISION, "PAID_RESOURCE", "The resource is paid; a person approves the spend."))
    return found


def _commercial_checks(resource: Resource, use: IntendedUse) -> List[Conflict]:
    found: List[Conflict] = []
    if resource.commercial_use is CommercialUse.NO:
        found.append(_conflict(resource, use, Severity.BLOCK, "COMMERCIAL_USE_BARRED", "The register records commercial use as not allowed."))
    elif resource.commercial_use is CommercialUse.NEEDS_LICENCE:
        found.append(_conflict(resource, use, Severity.BLOCK, "COMMERCIAL_LICENCE_NEEDED", "Commercial use needs a licence from the provider; none is held."))
    elif resource.commercial_use is CommercialUse.UNKNOWN:
        found.append(_conflict(resource, use, Severity.BLOCK, "COMMERCIAL_USE_UNCLEARED", "Commercial use is not cleared in the register."))
    elif resource.licence_class in (LicenceClass.NONCOMMERCIAL_ONLY, LicenceClass.ACADEMIC_ONLY):
        found.append(
            _conflict(
                resource,
                use,
                Severity.BLOCK,
                "CLASS_CONTRADICTS_COMMERCIAL_FLAG",
                "Commercial use is marked YES but the licence class limits use to non-commercial or academic users.",
            )
        )
    if resource.licence_class is LicenceClass.UNKNOWN and resource.commercial_use is CommercialUse.YES:
        found.append(
            _conflict(
                resource, use, Severity.BLOCK, "LICENCE_UNRESOLVED", "Commercial use is marked YES but the licence class is unresolved (class U, fails closed)."
            )
        )
    if resource.licence_class is LicenceClass.OPEN_SHAREALIKE:
        found.append(
            _conflict(
                resource,
                use,
                Severity.OWNER_DECISION,
                "SHARE_ALIKE_DUTY",
                "Share-alike terms: output built on it may have to carry the same licence; a person decides.",
            )
        )
    if resource.cost is Cost.PAID or resource.licence_class is LicenceClass.PAID:
        found.append(_conflict(resource, use, Severity.OWNER_DECISION, "PAID_RESOURCE", "The resource is paid; a person approves the spend."))
    return found


def _sharing_checks(resource: Resource, use: IntendedUse) -> List[Conflict]:
    found: List[Conflict] = []
    code = "REDISTRIBUTION_NOT_CLEARED" if use is IntendedUse.REDISTRIBUTE else "THIRD_PARTY_ACCESS_NOT_CLEARED"
    if resource.licence_class in _RESTRICTED_FOR_SHARING:
        found.append(
            _conflict(
                resource,
                use,
                Severity.BLOCK,
                code,
                f"Licence class {resource.licence_class} (platform class {resource.platform_class}) "
                "does not clear passing the material on or serving it to others.",
            ),
        )
    if use is IntendedUse.REDISTRIBUTE:
        if resource.licence_class is LicenceClass.OPEN_SHAREALIKE:
            found.append(
                _conflict(
                    resource,
                    use,
                    Severity.OWNER_DECISION,
                    "SHARE_ALIKE_DUTY",
                    "Share-alike terms: what is passed on must carry the same licence; a person decides.",
                )
            )
        if (resource.redistribution or "").strip().upper() == "NO":
            found.append(_conflict(resource, use, Severity.BLOCK, "REDISTRIBUTION_BARRED", "The register records redistribution as not allowed."))
    return found


def _patient_checks(resource: Resource, use: IntendedUse) -> List[Conflict]:
    if resource.kind is Kind.SERVICE:
        return [
            _conflict(
                resource,
                use,
                Severity.BLOCK,
                "PATIENT_DATA_NOT_CLEARED",
                "A hosted service: the register records licence terms, not privacy or data-protection duties, "
                "so sending it patient-derived content is not cleared.",
            )
        ]
    return []


_CHECKS: Dict[IntendedUse, Callable[[Resource, IntendedUse], List[Conflict]]] = {
    IntendedUse.RESEARCH: _research_checks,
    IntendedUse.COMMERCIAL_SERVICE: _commercial_checks,
    IntendedUse.REDISTRIBUTE: _sharing_checks,
    IntendedUse.THIRD_PARTY_ACCESS: _sharing_checks,
    IntendedUse.PATIENT_DATA: _patient_checks,
}


def field_conflicts(resource: Resource, use: IntendedUse) -> List[Conflict]:
    """Checks derived from the fields of one row for one intended use."""
    return _status_checks(resource, use) + _CHECKS[use](resource, use)


def rule_conflicts(resource: Resource, use: IntendedUse, rules: Iterable[Rule]) -> List[Conflict]:
    """Curated rules that cite this row and cover ``use``."""
    return [
        Conflict(
            resource_id=resource.id,
            source_row=rule.source_row,
            rule_id=rule.rule_id,
            severity=rule.severity,
            code=rule.code,
            message=rule.message,
            intended_use=use,
        )
        for rule in rules
        if rule.source_row == resource.id and rule.applies_to(use)
    ]


def sort_conflicts(conflicts: Sequence[Conflict]) -> List[Conflict]:
    """Worst first (BLOCK, OWNER_DECISION, NOTE), then by resource id in natural order, then rule id."""
    return sorted(conflicts, key=lambda c: (c.severity.order, natural_key(c.resource_id), c.rule_id, c.code))
