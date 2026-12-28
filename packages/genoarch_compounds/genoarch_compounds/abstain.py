"""Abstention with reasons (S11 section 5; SB10 section 5 for 11e).

An abstention names an A10 reason, a detail code, a fixed message and what would resolve it. A module that abstains returns no ranked list and never turns an
abstention into a positive result. A lane error is not an abstention and is never read as absence: see `assemble.py`.
"""

from typing import Dict, List

from . import templates, vocab
from .models import S11Abstention

_S11_PLACEHOLDERS = ("symbol", "uniprot", "sources", "date", "n")


def resolves_with(code: str) -> List[str]:
    """The fixed `resolves_with` strings of an S11 code, in the order of the registry (S11 section 5; free text in the spec, fixed here)."""
    prefix = f"resolves_with.{code}."
    keys = sorted((key for key in templates.TEMPLATES if key.startswith(prefix)), key=lambda k: int(k.rsplit(".", 1)[1]))
    return [templates.TEMPLATES[key] for key in keys]


def s11_abstention(code: str, **values: object) -> S11Abstention:
    """Build the abstention for an S11 code. `values` fill the message placeholders exactly (no more, no fewer)."""
    if code not in vocab.S11_CODES:
        raise ValueError(f"unknown S11 abstention code {code}")
    message = templates.render(f"messages.{code}", **values)
    return S11Abstention(reason=vocab.S11_CODES[code], detail_code=code, message=message, resolves_with=resolves_with(code))


def choose_code(*, share_alike_off: bool, any_kept_rows: bool, any_below_floor: bool, lane_problem: bool) -> str:
    """Pick the abstention code when no compound is ranked (S11 section 5 table, in this order).

    `lane_problem` is True when a lane is OFF or ERROR. NO_MEASURED_ACTIVES needs every lane that ran to return zero rows and no lane OFF or ERROR; a lane
    that is off for licence gives NOT_ASSESSED_LICENCE and is never reported as absence.
    """
    if not any_kept_rows:
        return "NOT_ASSESSED_LICENCE" if share_alike_off else "NO_MEASURED_ACTIVES"
    if any_below_floor:
        return "EVIDENCE_FLOOR_NOT_MET"
    return "DIRECTION_ALL_OPPOSED"


def abstention_values(symbol: str, uniprot: str, sources: str, date: str, n: int) -> Dict[str, object]:
    """The placeholder values shared by the S11 messages that name a target."""
    return {"symbol": symbol, "uniprot": uniprot, "sources": sources, "date": date, "n": n}
