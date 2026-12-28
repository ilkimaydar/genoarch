"""Identifier syntax and the variant-like screen for F1b (SX1 section 3: "syntax only").

The patterns come from the specification's reference file (`sx1_ref.py`: `GENE_ID`, `DISEASE_ID`, `Q_ID`, `VARIANT_LIKE`). The live syntax of an HGNC, MONDO or
ORPHA identifier was not checked against the registries (UNVERIFIED); the crosswalk between gene identifier systems is SF4 task 5, not built here.
Full-string matching is used everywhere, so a trailing newline never passes.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

QUESTION_ID = re.compile(r"q_[0-9a-z]{8,26}")
GENE_ID = re.compile(r"HGNC:[0-9]{1,6}")
DISEASE_ID = re.compile(r"(?:MONDO:[0-9]{7}|ORPHA:[0-9]{1,7})")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

# The reference screen for chrom-pos-ref-alt strings, rsIDs and HGVS bodies (sx1_ref.py VARIANT_LIKE). The connectors package has its own screen
# (`looks_like_variant_string`); importing that package loads its live transport, so only the tests import it, to cross-check the two on the same strings.
_VARIANT_LIKE = re.compile(
    r"(?:^|[^A-Za-z0-9])(?:chr)?(?:[0-9]{1,2}|[XYM])-[0-9]{3,}-[ACGT]+-[ACGT]+(?:$|[^A-Za-z0-9])"
    r"|\brs[0-9]{3,}\b|\b[cgnmp]\.[0-9_*+\-]+",
    re.I,
)

MECHANISMS = ("LoF", "GoF", "DN")  # closed list (SX1 section 2 `mechanism_set`)
MAX_GENES = 50
MAX_DISEASES = 10


def is_gene_id(value: Any) -> bool:
    """True for one HGNC identifier written `HGNC:` and digits, and nothing else."""
    return isinstance(value, str) and GENE_ID.fullmatch(value) is not None


def is_disease_id(value: Any) -> bool:
    """True for one MONDO (seven digits) or ORPHA identifier, and nothing else."""
    return isinstance(value, str) and DISEASE_ID.fullmatch(value) is not None


def is_question_id(value: Any) -> bool:
    """True for `q_` and 8 to 26 lower-case letters or digits, with no variant-like text inside."""
    return isinstance(value, str) and QUESTION_ID.fullmatch(value) is not None and not variant_like(value)


def is_real_date(value: Any) -> bool:
    """True for a calendar date written YYYY-MM-DD (month 13 and day 40 are refused)."""
    if not isinstance(value, str) or ISO_DATE.fullmatch(value) is None:
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def variant_like(text: str) -> bool:
    """True when the screen sees a variant notation in the text (F1B-5: nothing variant-like may leave in a question)."""
    return bool(_VARIANT_LIKE.search(text))
