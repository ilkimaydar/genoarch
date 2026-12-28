"""Size bins, class bins and strata (S20 §5: caller reliability by type and size; the `risk_ledger.stratum` string `CNV|loss|rubric`).

Only the 50 bp floor is from the spec (§2). The other bin edges in `constants.SIZE_BIN_EDGES` are a pick (UNVERIFIED). No decision in this package depends
on a bin: the
bins label counts, strata and harness tables.
"""

from __future__ import annotations

from typing import Optional

from .constants import GAIN_TYPES, LOSS_TYPES, SIZE_BIN_EDGES


def size_bin(size: int) -> str:
    """Label of the size bin: `<50`, `50-999`, `1000-9999`, ..., `1000000+` (edges in `SIZE_BIN_EDGES`)."""
    if size < SIZE_BIN_EDGES[0]:
        return f"<{SIZE_BIN_EDGES[0]}"
    for lo, hi in zip(SIZE_BIN_EDGES, SIZE_BIN_EDGES[1:]):
        if lo <= size < hi:
            return f"{lo}-{hi - 1}"
    return f"{SIZE_BIN_EDGES[-1]}+"


def direction(svtype: str) -> Optional[str]:
    """`loss` for DEL, `gain` for DUP, None for every other type (the 2020 standard scores loss and gain only, S20 §5)."""
    if svtype in LOSS_TYPES:
        return "loss"
    if svtype in GAIN_TYPES:
        return "gain"
    return None


def class_bin(svtype: str) -> str:
    """`CNV` for a copy-number loss or gain (DEL, DUP), `SV` for INV, INS and BND."""
    return "CNV" if direction(svtype) is not None else "SV"


def stratum(svtype: str, method: str = "rubric") -> str:
    """The stratum string of S20 ex `risk_ledger`: class, direction (or the type in lower case) and method, joined by `|` (`CNV|loss|rubric`)."""
    return "|".join((class_bin(svtype), direction(svtype) or svtype.lower(), method if direction(svtype) is not None else "no_class"))
