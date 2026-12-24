"""PED intake (SF4 tasks 13 and the crosswalk's PED row): one family of at most 12 people, pseudonymised, with the proband named or unique.

A PED file has one person per line: family id, individual id, father id, mother id, sex, phenotype, and then (in PLINK files) genotype columns. The
columns are read as PLINK writes them: father and mother `0` (or `.`) for a founder, sex `1` male and `2` female, phenotype `2` affected and `1`
unaffected, anything else unknown. These codes are written from memory of the PLINK format (UNVERIFIED), and a value outside them is folded to unknown
and counted, never guessed. Columns after the sixth are dropped unread (their number is reported).

Refusals are codes with fixed messages (no id or value is ever repeated): more than one family, more than 12 people, no unique affected person to take as
proband when none is named, and every pedigree fault of `build_pedigree` (`E_PEDIGREE`). The map from the file's ids to the pseudonyms `P`, `F`, `M`, `S1` ...
is `client_only` and is left out of `repr` and `to_dict`.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Optional, Union

from genoarch_schema import Abstention, AbstentionReason, ResolveWith

from .pedigree import MAX_PEDIGREE, PedigreeError, Person, build_pedigree

PED_CODES: dict[str, tuple[str, tuple[str, ...]]] = {
    "E_PED_INPUT_TYPE": ("the input must be text or an iterable of text lines", ()),
    "E_PED_EMPTY": ("the file has no person rows", ()),
    "E_PED_COLUMNS": ("a person row has fewer than six columns", ()),
    "E_PED_MULTIPLE_FAMILIES": ("the rows name more than one family; send one family per case", ("split_cohort_per_case",)),
    "E_PED_PROBAND_AMBIGUOUS": ("no proband was named and more than one person is affected", ("name_the_proband",)),
    "E_PED_PROBAND_UNKNOWN": ("no proband was named and no person is marked affected", ("name_the_proband",)),
    "E_CAP_PEDIGREE": ("the pedigree has more than 12 people", ("choose_family_members",)),
    "E_PEDIGREE": ("the pedigree cannot be placed (proband missing, repeated id, parent not listed, or a parent loop)", ("fix_pedigree_ids",)),
}
_FOUNDER = ("0", ".")
_SEX = {"1": "M", "2": "F", "0": "unknown"}
_AFFECTED = {"2": "affected", "1": "unaffected", "0": "unknown", "-9": "unknown"}


@dataclass(frozen=True)
class PedClientOnly:
    """The file's ids against the pseudonyms; stays with the caller."""

    id_map: dict[str, str]


@dataclass(frozen=True)
class PedRead:
    """The result of `read_ped`: `members` are CaseSpec `Member` dicts sorted by pseudonym, `ok` is False for a refused file."""

    ok: bool
    code: Optional[str]
    reason: Optional[str]
    members: tuple[dict[str, Any], ...]
    warnings: dict[str, int]
    counts: dict[str, int]
    client_only: PedClientOnly = field(repr=False, default_factory=lambda: PedClientOnly({}))

    @property
    def message(self) -> Optional[str]:
        """The static explanation of a refusal code, or None."""
        return None if self.code is None else PED_CODES[self.code][0]

    def to_dict(self) -> dict[str, Any]:
        """Everything except `client_only`, in a fixed order."""
        return {
            "ok": self.ok, "code": self.code, "reason": self.reason, "members": [dict(m) for m in self.members], "warnings": dict(self.warnings),
            "counts": dict(self.counts),
        }

    def to_abstention(self) -> Abstention:
        """A refused file as IMP01's `Abstention` (reason `input_out_of_domain`). Raises ValueError for a file that was read."""
        if self.code is None:
            raise ValueError("a file that was read is not an abstention")
        return Abstention(
            reason=AbstentionReason.INPUT_OUT_OF_DOMAIN, detail=f"{self.code}: {PED_CODES[self.code][0]}"[:300], code=self.code,
            resolves_with=[ResolveWith(action=action) for action in PED_CODES[self.code][1]],
        )


def _refused(code: str, reason: Optional[str] = None, counts: Optional[Counter] = None) -> PedRead:
    return PedRead(False, code, reason, (), {}, dict(sorted((counts or {}).items())))


def read_ped(source: Union[str, Iterable[str]], *, proband: Optional[str] = None) -> PedRead:
    """Read PED text into a pseudonymous pedigree. `proband` is the file's own id of the proband; without it the unique affected person is taken."""
    if isinstance(source, str):
        lines: Iterable[str] = source.split("\n")
    elif isinstance(source, Iterable) and not isinstance(source, (bytes, bytearray)):
        lines = source
    else:
        return _refused("E_PED_INPUT_TYPE")
    rows: list[list[str]] = []
    counts: Counter = Counter()
    for raw in lines:
        if not isinstance(raw, str):
            return _refused("E_PED_INPUT_TYPE")
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        parts = text.split()
        if not rows and parts[0].lower() in ("fid", "#fid") and counts["header_rows"] == 0:
            counts["header_rows"] += 1
            continue
        if len(parts) < 6:
            return _refused("E_PED_COLUMNS")
        if len(parts) > 6:
            counts["rows_with_extra_columns_dropped"] += 1
        rows.append(parts[:6])
    if not rows:
        return _refused("E_PED_EMPTY")
    if len({r[0] for r in rows}) > 1:
        return _refused("E_PED_MULTIPLE_FAMILIES", counts=counts)
    if len(rows) > MAX_PEDIGREE:
        return _refused("E_CAP_PEDIGREE", counts=counts)
    warnings: Counter = Counter()
    people = []
    for _, iid, pat, mat, sex, pheno in rows:
        if sex not in _SEX:
            warnings["SEX_FOLDED_TO_UNKNOWN"] += 1
        if pheno not in _AFFECTED:
            warnings["AFFECTED_FOLDED_TO_UNKNOWN"] += 1
        people.append(Person(
            key=iid, father=None if pat in _FOUNDER else pat, mother=None if mat in _FOUNDER else mat, sex=_SEX.get(sex, "unknown"),
            affected=_AFFECTED.get(pheno, "unknown"),
        ))
    counts["people"] = len(people)
    chosen = proband
    if chosen is None:
        affected = [p.key for p in people if p.affected == "affected"]
        if len(affected) > 1:
            return _refused("E_PED_PROBAND_AMBIGUOUS", counts=counts)
        if not affected:
            return _refused("E_PED_PROBAND_UNKNOWN", counts=counts)
        chosen = affected[0]
    try:
        built = build_pedigree(people, chosen)
    except PedigreeError as error:
        return _refused(error.code, error.reason, counts)
    return PedRead(True, None, None, tuple(built.members), dict(sorted(warnings.items())), dict(sorted(counts.items())), PedClientOnly(built.id_map))


__all__ = ["PED_CODES", "PedClientOnly", "PedRead", "read_ped"]
