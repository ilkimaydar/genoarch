"""Which terms are metadata and not phenotypes: the inheritance, onset and clinical-modifier branches of the HPO.

S01 section 4: "only descendants of HP:0000118 reach ranking; inheritance, onset, clinical-course and modifier terms pass through as
metadata". The contract has three keys (`inheritance`, `onset`, `modifier`), so clinical-course terms are reported under `modifier`.
The table is `data/aspects.json`, written by `tools/build_hpo_tables.py` from an HPO release file; the shipped one is release 2026-12-09.
The shipped index is a different release (2026-09-01), so an id that the index does not know can still be recognised here.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .hpo_tables import ASPECTS_FORMAT

DATA_DIR = Path(__file__).resolve().parent / "data"
ASPECT_NAMES = ("inheritance", "onset", "modifier")


@dataclass(frozen=True)
class AspectHit:
    """A metadata term: its aspect, its current id, and the id it was given as when that was an alternative id."""

    aspect: str
    id: str
    mapped_from: Optional[str] = None


class AspectTable:
    """Lookup of metadata terms by id, and by label for alternative ids that the index knows only by name."""

    def __init__(self, release: Optional[str], members: Mapping[str, Mapping[str, str]]) -> None:
        self.release = release
        self.by_id: dict[str, tuple[str, str]] = {}
        for aspect in ASPECT_NAMES:
            for hp_id, label in members.get(aspect, {}).items():
                self.by_id.setdefault(hp_id, (aspect, label))
        labels: dict[str, list[str]] = {}
        for hp_id, (_aspect, label) in self.by_id.items():
            labels.setdefault(label, []).append(hp_id)
        self.by_label = {label: ids[0] for label, ids in labels.items() if len(ids) == 1}

    def __len__(self) -> int:
        return len(self.by_id)

    def classify(self, hp_id: str, other_terms: Mapping[str, str]) -> Optional[AspectHit]:
        """The aspect of `hp_id`, or None. `other_terms` is the index's id-to-label map of terms outside the Phenotypic abnormality
        subtree: an alternative id of a metadata term is in it with the current term's label, and is mapped to the current id by that label."""
        hit = self.by_id.get(hp_id)
        if hit is not None:
            return AspectHit(hit[0], hp_id)
        label = other_terms.get(hp_id)
        current = self.by_label.get(label) if label is not None else None
        if current is not None:
            return AspectHit(self.by_id[current][0], current, hp_id)
        return None


def load_aspects(path: Path | str | None = None) -> AspectTable:
    """Read `aspects.json` (the shipped table when `path` is None)."""
    doc = json.loads(Path(path or DATA_DIR / "aspects.json").read_text(encoding="utf-8"))
    if doc.get("format") != ASPECTS_FORMAT:
        raise ValueError("not an aspects table")
    return AspectTable(doc.get("release"), {aspect: doc.get(aspect, {}) for aspect in ASPECT_NAMES})
