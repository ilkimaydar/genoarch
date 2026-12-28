"""Obsolete ids and their `replaced_by` chains.

S01 section 4: "obsolete ids follow replaced_by chains of at most five hops". A chain longer than that is an error with a reason code, not
a silent drop. The table is `data/replaced_by.json` (one hop per obsolete id, from an HPO release file). The shipped index already maps
alternative and obsolete ids it knew at build time; this module adds the hop limit and the reason codes, and covers ids the index does not know.
"""
from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from . import constants as C
from .hpo_tables import REPLACED_BY_FORMAT

DATA_DIR = Path(__file__).resolve().parent / "data"


@dataclass(frozen=True)
class ChainResult:
    """`final` is the id to use (the input when no replacement applies or on error); `hops` counts the replacements followed;
    `error` is one of `replaced_chain_too_long`, `replaced_by_cycle`, `obsolete_no_replacement`, or None."""

    final: str
    hops: int
    error: Optional[str] = None


class ReplacedBy:
    """Follow obsolete ids to their current replacement."""

    def __init__(self, replaced_by: Mapping[str, str], without_replacement: Iterable[str] = (), max_hops: int = C.MAX_REPLACED_BY_HOPS) -> None:
        self.replaced_by = dict(replaced_by)
        self.without_replacement = frozenset(without_replacement)
        self.max_hops = max_hops

    def __len__(self) -> int:
        return len(self.replaced_by)

    def follow(self, hp_id: str) -> ChainResult:
        """Follow `hp_id` through the table: at most `max_hops` replacements, no repeated id, and the last id must not be an obsolete id
        that names no replacement."""
        current = hp_id
        seen = {current}
        hops = 0
        while current in self.replaced_by:
            current = self.replaced_by[current]
            hops += 1
            if current in seen:
                return ChainResult(hp_id, hops, "replaced_by_cycle")
            if hops > self.max_hops:
                return ChainResult(hp_id, hops, "replaced_chain_too_long")
            seen.add(current)
        if current in self.without_replacement:
            return ChainResult(hp_id, hops, "obsolete_no_replacement")
        return ChainResult(current, hops)


def load_replaced_by(path: Path | str | None = None) -> ReplacedBy:
    """Read `replaced_by.json` (the shipped table when `path` is None)."""
    doc = json.loads(Path(path or DATA_DIR / "replaced_by.json").read_text(encoding="utf-8"))
    if doc.get("format") != REPLACED_BY_FORMAT:
        raise ValueError("not a replaced-by table")
    return ReplacedBy(doc["replaced_by"], doc.get("obsolete_without_replacement", ()))
