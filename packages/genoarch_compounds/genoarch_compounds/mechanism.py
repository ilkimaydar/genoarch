"""Approved and clinical-stage drugs by mechanism (S11 M2) and direction compatibility (S11 M3, backlog B7 and B8).

The direction table is the spec's "my pick, reviewer sign-off": it needs a pharmacologist's review before any use beyond research display (backlog B8).
US status comes only from Drugs@FDA (first approval and marketing status), never from an Open Targets stage, which can mean a withdrawal or another
country's approval (S11 M2). Mechanism rows with no PubMed or PMC reference are flagged weak.
"""

from typing import Dict, List, Optional, Sequence

from . import vocab
from .models import DrugsFdaRecord, Maturity, MechanismRow, UsStatus

STATUS_NOT_ASOF = "status_not_asof"  # S11 section 6: the marketing-status history cannot be rebuilt under an as-of date
WEAK_MECHANISM_FLAG = "weak_mechanism_reference"  # S11 M2: a mechanism row with no PubMed or PMC reference (flag name: UNVERIFIED, proposed here)


def action_direction(action_type: Optional[str]) -> str:
    """The direction an action type moves the target: `decrease`, `increase` or `unknown` (PARTIAL AGONIST, MODULATOR and the rest are unknown)."""
    if action_type is None:
        return "unknown"
    return vocab.ACTION_TO_DIRECTION.get(action_type.strip().upper(), "unknown")


def direction_match(need: str, action_type: Optional[str]) -> str:
    """`compatible`, `opposed` or `unknown` for S09's direction `need` (`increase` or `decrease`). A measured active with no mechanism record is unknown."""
    if need not in vocab.DIRECTIONS:
        raise ValueError("S09 direction must be increase or decrease")
    moved = action_direction(action_type)
    if moved == "unknown":
        return "unknown"
    return "compatible" if moved == need else "opposed"


def is_weak(row: MechanismRow) -> bool:
    """True when the mechanism row cites no PubMed or PMC reference."""
    return not any(ref.startswith(("PMID:", "PMC")) for ref in row.mechanism_refs)


def mechanisms_by_compound(rows: Sequence[MechanismRow], *, share_alike_on: bool) -> Dict[str, MechanismRow]:
    """One mechanism row per compound. Class C rows are dropped while the share-alike lane is off (S11 acceptance test 6). If a compound has several
    rows, the one with the highest max_phase wins, then the one with a reference, then the first by action type, so the choice never depends on order."""
    chosen: Dict[str, MechanismRow] = {}
    for row in rows:
        if row.licence_class == "C" and not share_alike_on:
            continue
        current = chosen.get(row.compound)
        if current is None or _rank(row) > _rank(current):
            chosen[row.compound] = row
    return chosen


def _rank(row: MechanismRow) -> tuple:
    return (row.max_phase if row.max_phase is not None else -1, 0 if is_weak(row) else 1, row.action_type or "")


def us_status(record: Optional[DrugsFdaRecord], as_of: Optional[str]) -> Optional[UsStatus]:
    """The `maturity.us` block from a Drugs@FDA record. With an as-of date, an approval dated after it is not shown, and the marketing status is the
    fixed word `status_not_asof` because the history of a status is not reconstructable (S11 section 6)."""
    if record is None:
        return None
    if as_of is not None and record.first_approval > as_of:
        return None
    status = STATUS_NOT_ASOF if as_of is not None else (record.marketing_status or "not_stated")
    return UsStatus(application=record.application, first_approval=record.first_approval, status=status)


def maturity_for(compound: str, mechanisms: Dict[str, MechanismRow], fda: Dict[str, DrugsFdaRecord], as_of: Optional[str]) -> Maturity:
    """The `maturity` block of one compound: highest clinical phase from its mechanism row and US status from Drugs@FDA."""
    mech = mechanisms.get(compound)
    return Maturity(max_phase=mech.max_phase if mech else None, us=us_status(fda.get(compound), as_of))


def fda_by_compound(records: Sequence[DrugsFdaRecord]) -> Dict[str, DrugsFdaRecord]:
    """One Drugs@FDA record per compound: the earliest first approval, then the application number (so the choice never depends on order)."""
    chosen: Dict[str, DrugsFdaRecord] = {}
    for record in records:
        current = chosen.get(record.compound)
        if current is None or (record.first_approval, record.application) < (current.first_approval, current.application):
            chosen[record.compound] = record
    return chosen


def needs_existing_compound(modalities_supported: Sequence[str]) -> bool:
    """S11 M3: the step runs only if S09's supported modalities hold an inhibitor, potentiation or offset row."""
    return any(row in vocab.COMPOUND_MODALITY_ROWS for row in modalities_supported)


def mechanism_flags(compounds: Sequence[str], mechanisms: Dict[str, MechanismRow]) -> Dict[str, List[str]]:
    """Flags per compound for context and listed rows."""
    return {c: ([WEAK_MECHANISM_FLAG] if c in mechanisms and is_weak(mechanisms[c]) else []) for c in compounds}
