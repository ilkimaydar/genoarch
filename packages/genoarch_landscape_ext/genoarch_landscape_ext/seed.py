"""Treatable seed (task B6, spec sections 3, 4.5 and 6, test T2): read a keyed table, check it against a second keying, compare it with a held-out list.

LICENCE flag: the seed is Tables 2 and 3 of an article that the spec reads as CC BY 4.0; the owner has not confirmed that (D-S21-5), and the tables were
not read in this build. Nothing here contains a real table: the example is SYNTHETIC and the real contents are UNVERIFIED. The layout of the real tables
(which of the two tables holds which kind of therapy, the evidence-level scale) is UNVERIFIED; `SEED_COLUMNS` is a stand-in. The evidence level is stored
verbatim as text and is never mapped to another stage's scale (spec 4.5).

Decision D-S21-5 (OD-088) is built under its recommended default `static_dated_table` (label DEFAULT_ASSUMED): a static table dated to the end of its literature
search and flagged on every row. `drop_seed` removes the route; `maintained_feed` needs a third party and is refused here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Sequence

from genoarch_landscape.vocab import SEED_EARLIEST_ASOF

from .defaults import Settings
from .orphadata import FormatError, normalise_orpha_id

SEED_COLUMNS = ("row_id", "orpha_id", "disorder", "therapy", "evidence_level", "source_table")  # UNVERIFIED layout
SPEC_SEED_SIZE = 116  # spec section 3: 116 disorders in Tables 2 and 3 (the SYNTHETIC example holds far fewer)
SEED_LITERATURE_END = "2021-01"  # spec section 3 and 6: literature to early 2021; the example fixture of the spec uses 2021-01
SOURCE_TABLES = ("2", "3")  # spec section 3: Tables 2 and 3


@dataclass(frozen=True)
class SeedRow:
    row_id: str
    orpha_id: str
    disorder: str
    therapy: str
    evidence_level: str
    source_table: str


def parse_seed(body: bytes) -> tuple[SeedRow, ...]:
    """Parse a keyed seed table (tab-separated, header first). Raises `FormatError` with a closed code; identifiers and row ids must be unique."""
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise FormatError("not_utf8") from None
    lines = [line for line in text.replace("\r\n", "\n").split("\n") if line != ""]
    if not lines or tuple(lines[0].split("\t")) != SEED_COLUMNS:
        raise FormatError("columns_changed")
    rows: list[SeedRow] = []
    ids: set[str] = set()
    row_ids: set[str] = set()
    for line in lines[1:]:
        fields = [f.strip() for f in line.split("\t")]
        if len(fields) != len(SEED_COLUMNS) or not all(fields):
            raise FormatError("bad_row")
        row_id, orpha, disorder, therapy, level, table = fields
        oid = normalise_orpha_id(orpha)
        if table not in SOURCE_TABLES:
            raise FormatError("bad_source_table")
        if oid in ids or row_id in row_ids:
            raise FormatError("duplicate")
        ids.add(oid)
        row_ids.add(row_id)
        rows.append(SeedRow(row_id, oid, disorder, therapy, level, table))
    if not rows:
        raise FormatError("no_rows")
    return tuple(rows)


@dataclass(frozen=True)
class SecondKeying:
    """The second-person check: two people key the table independently and every difference is listed for a third look."""

    agree: bool
    only_first: tuple[str, ...]
    only_second: tuple[str, ...]
    differences: tuple[tuple[str, str], ...]  # (orpha_id, field name); the values are not copied


def second_person_check(first: Sequence[SeedRow], second: Sequence[SeedRow]) -> SecondKeying:
    """Compare two keyings by Orphanet number and field. The result names fields, not values, so a typo in third-party text is not spread."""
    a, b = {r.orpha_id: r for r in first}, {r.orpha_id: r for r in second}
    differences = []
    for oid in sorted(set(a) & set(b)):
        for name in ("row_id", "disorder", "therapy", "evidence_level", "source_table"):
            if getattr(a[oid], name) != getattr(b[oid], name):
                differences.append((oid, name))
    only_first, only_second = tuple(sorted(set(a) - set(b))), tuple(sorted(set(b) - set(a)))
    return SecondKeying(not (differences or only_first or only_second), only_first, only_second, tuple(differences))


@dataclass(frozen=True)
class HeldOutComparison:
    """Spec test T2 style: overlap of the seed with a held-out list (the spec names a 95-disorder newborn-screening list, not read here). A rate is
    reported, not judged."""

    n_seed: int
    n_held_out: int
    in_both: tuple[str, ...]
    held_out_not_in_seed: tuple[str, ...]
    share_of_held_out_in_seed: Optional[float]


def held_out_comparison(seed_ids: Sequence[str], held_out_ids: Sequence[str]) -> HeldOutComparison:
    """Set comparison by Orphanet number."""
    seed, held = set(seed_ids), set(held_out_ids)
    both = tuple(sorted(seed & held))
    return HeldOutComparison(len(seed), len(held), both, tuple(sorted(held - seed)), (len(both) / len(held)) if held else None)


def completeness(rows: Sequence[SeedRow]) -> dict[str, Any]:
    """How the table compares with the size the spec reports (116). A shorter table is reported, not repaired. A longer table is reported as not complete too:
    that reading is a pick, not a spec rule (no document decides it; UNVERIFIED), kept so that nothing counts as complete by accident (VER27-012)."""
    return {"n": len(rows), "spec_n": SPEC_SEED_SIZE, "complete": len(rows) == SPEC_SEED_SIZE}


def to_replay_seed(rows: Sequence[SeedRow], settings: Settings = Settings()) -> Optional[dict[str, Any]]:
    """The `seed` block that the engine reads (row id, Orphanet number, evidence level verbatim, literature end), or None when the policy drops the seed.

    `static_dated_table` is the recommended default (D-S21-5). The therapy text is not passed on: the engine states records and sources, never a therapy name.
    """
    if settings.seed_policy == "drop_seed":
        return None
    if settings.seed_policy == "maintained_feed":
        raise NotImplementedError("a maintained feed needs the maintainers of the table (a human act, D-S21-5); nothing is built for it")
    return {
        "literature_end": SEED_LITERATURE_END,
        "rows": [{"row_id": r.row_id, "orpha_id": r.orpha_id, "source_level": r.evidence_level} for r in rows],
    }


def leakage_guard_date() -> str:
    """The first as-of date for which the seed may answer (spec section 6: 2021-02), as text."""
    return SEED_EARLIEST_ASOF.isoformat()
