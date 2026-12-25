"""SB9-12: the annotation lookup of the 9b reach engine (LICENCE annotation columns; DEFAULT_ASSUMED under SB9-D2 and OD-056).

IMP39 built the reach engine but took the coding length as an input. SB9 section 4 says coding lengths come from the pinned MANE Select annotation (SF5
pin, local). This module reads such an annotation from a SYNTHETIC tab-separated file and gives the length, the transcript and the pin for a gene, then
runs the IMP39 engine with it. The column names of the real annotation are UNVERIFIED (SB9 section 3), so the file format here is this package's own
minimal one: a first line with the synthetic notice, a header line, one row per gene. The annotation's licence is a reading that stays UNVERIFIED: SB9 section
3 calls it class A and the platform register row L02A-53 gives class B; the stricter is the one to use (interface theme TH09).

The lookup never guesses: no pin, no row, or two rows with different lengths gives no length, and 9b then reports the missing input in its own flags.
Only the two S09 facts of invariant I2 are produced, and `delivery_feasible` stays true or null.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from genoarch_target.models import ExpressionIn
from genoarch_target.s9b_reach import ReachRuleTable, build_reach_map, facts_9b

from .settings import DEFAULT_SETTINGS, SYNTHETIC_NOTICE, DecisionSettings, assumptions

COLUMNS = ("hgnc_id", "ensembl_gene", "transcript_id", "cds_length_nt")  # this package's own minimal format (the real column names are UNVERIFIED)


@dataclass(frozen=True)
class ManeRow:
    hgnc: str
    ensembl: str
    transcript: str
    cds_length_nt: int


@dataclass(frozen=True)
class ManeTable:
    rows: tuple[ManeRow, ...]
    pin: Mapping[str, str] | None


def parse_mane_tsv(text: str, pin: Mapping[str, str] | None) -> ManeTable:
    """Parse the SYNTHETIC annotation file. A wrong first line, a wrong header or a length that is not a positive integer is refused; the message names
    the line number, never the line."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines or lines[0].strip() != SYNTHETIC_NOTICE:
        raise ValueError("the annotation file starts with the synthetic notice")
    if len(lines) < 2 or tuple(lines[1].split("\t")) != COLUMNS:  # a file of the notice line alone has no header (VER22-029)
        raise ValueError("the annotation header is not the expected one")
    rows = []
    for number, line in enumerate(lines[2:], start=3):
        cells = line.split("\t")
        # isdigit() alone admits superscripts and other scripts, which int() then refuses with the cell in its message (VER22-015)
        if len(cells) != len(COLUMNS) or not (cells[3].isascii() and cells[3].isdigit()) or int(cells[3]) < 1:
            raise ValueError(f"annotation line {number} is malformed")
        rows.append(ManeRow(cells[0], cells[1], cells[2], int(cells[3])))
    return ManeTable(tuple(rows), dict(pin) if pin else None)


@dataclass(frozen=True)
class CdsLookup:
    status: str  # found, absent, ambiguous or pin_missing
    cds_length_nt: int | None
    transcript: str | None
    pin: Mapping[str, str] | None


def lookup_cds(table: ManeTable, gene_ids: Sequence[str | None]) -> CdsLookup:
    """The coding length of a gene by its HGNC or Ensembl id. No pin: `pin_missing`. Two rows with different lengths: `ambiguous`. No row: `absent`."""
    if not table.pin or not table.pin.get("version"):
        return CdsLookup("pin_missing", None, None, None)
    wanted = {g for g in gene_ids if g}
    hits = [r for r in table.rows if r.hgnc in wanted or r.ensembl in wanted]
    if not hits:
        return CdsLookup("absent", None, None, table.pin)
    if len({(r.transcript, r.cds_length_nt) for r in hits}) > 1:
        return CdsLookup("ambiguous", None, None, table.pin)
    return CdsLookup("found", hits[0].cds_length_nt, hits[0].transcript, table.pin)


def reach_with_annotation(
    *,
    considered: Sequence[str],
    tissues: Sequence[str],
    rules: ReachRuleTable | None,
    lookup: CdsLookup,
    capacity: int | None,
    expression: Mapping[str, ExpressionIn],
    settings: DecisionSettings = DEFAULT_SETTINGS,
) -> dict[str, Any]:
    """The IMP39 reach engine run with a looked-up coding length. `capacity` is what a person entered; there is no default."""
    block = build_reach_map(considered=considered, tissues=tissues, table=rules, cds=lookup.cds_length_nt, cap=capacity, expression=expression)
    return {
        "block": "reach_with_annotation",
        "lookup": {"status": lookup.status, "transcript": lookup.transcript, "pin": dict(lookup.pin) if lookup.pin else None},
        "reach_map": block,
        "facts": facts_9b(block["cells"], rules, lookup.cds_length_nt, capacity),
        "licence_note": "annotation licence UNVERIFIED: class A in SB9 section 3, class B in register row L02A-53; the stricter reading applies",
        "assumptions": assumptions(settings, "SB9-D2", "OD-056"),
    }


__all__ = ["COLUMNS", "CdsLookup", "ManeRow", "ManeTable", "lookup_cds", "parse_mane_tsv", "reach_with_annotation"]
