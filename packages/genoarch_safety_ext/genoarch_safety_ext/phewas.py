"""PheWAS leftovers (task B6; GWAS Catalog and FinnGen hosts and terms are unread, so fixtures only): locus context and an organ table.

`genoarch_safety.modules.phewas` already applies the rule of S14 4: a row counts only when the variant lies inside the gene and the -log10 p reaches the
threshold; every other row is "locus context" and makes no flag. That module drops those rows from view. This module keeps them in view, as a list
labelled locus context (S14 4 gives the example of a strongest row 15 kb past the end of the gene), so that a reader sees what was set aside and why.

S14 3 sets the FinnGen region to the gene plus or minus 100 kb. S14 10 asks for an organ table; S14 gives none, so none ships (UNVERIFIED). An
`OrganTable` is data that a person supplies: it maps an exact trait text to an organ label, never by similarity, and a trait that is not in it gets no
organ. `OrganTableReader` fills the `organ` field of a row that lacks one, which is the field the base module already reads.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from typing import Any, Mapping, Optional

from genoarch_safety import Params, SourceOutcome, SourceReader, SourceSpec, Subject
from genoarch_safety.sources import SourceReading

from .wording import safe_term_ext

REGION_PADDING_BP = 100_000  # S14 3: the FinnGen region is the gene plus or minus 100 kb
ORGAN_SOURCE_KEYS = ("gwas", "finngen")


def _key(trait: str) -> str:
    return re.sub(r"\s+", " ", trait).strip().casefold()


@dataclass(frozen=True)
class OrganTable:
    """An exact trait text to organ label table, supplied by a person. Empty by default: S14 gives no table."""

    pairs: Mapping[str, str]

    @classmethod
    def from_pairs(cls, pairs: Mapping[str, str]) -> "OrganTable":
        out: dict[str, str] = {}
        for trait, organ in pairs.items():
            if not trait.strip() or not organ.strip() or len(organ) > 80:
                raise ValueError("an organ table row needs a trait and an organ label of at most 80 characters")
            if _key(trait) in out:
                raise ValueError("an organ table lists a trait twice")
            out[_key(trait)] = organ.strip()
        return cls(out)

    def label_for(self, trait: str) -> Optional[str]:
        return self.pairs.get(_key(trait))


EMPTY_ORGAN_TABLE = OrganTable({})


def _num(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("not a number")
    return float(value)


def locus_context(reading: SourceReading, params: Params, *, catalogue: str) -> list[dict[str, Any]]:
    """Rows of a PheWAS answer that make no flag: outside the gene, or inside it but below the threshold. Never a flag, never a finding of absence."""
    start, end = reading.context.get("gene_start"), reading.context.get("gene_end")
    if isinstance(start, bool) or isinstance(end, bool) or not isinstance(start, int) or not isinstance(end, int) or start > end:
        return []
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for row in reading.blocks.get("associations", []):
        pos, mlogp = row.get("pos"), row.get("mlogp")
        if isinstance(pos, bool) or not isinstance(pos, int):
            continue
        try:
            strength = _num(mlogp)
        except ValueError:
            continue
        inside = start <= pos <= end
        if inside and strength >= params.phewas_mlogp_min:
            continue  # this row is a flag in genoarch_safety, not context
        variant, trait = str(row.get("variant", "")), str(row.get("trait", ""))
        if (variant, trait) in seen:
            continue
        seen.add((variant, trait))
        distance = 0 if inside else (start - pos if pos < start else pos - end)
        out.append(
            {
                "catalogue": catalogue,
                "variant": safe_term_ext(variant),
                "trait": safe_term_ext(trait),
                "pos": pos,
                "mlogp": strength,
                "placement": "inside_gene" if inside else "outside_gene",
                "reason": "outside_gene" if not inside else "below_threshold",
                "distance_bp": distance,
                "within_region": distance <= REGION_PADDING_BP,
                "note": "Locus context only: not a flag, and not evidence about the direction of effect on this gene.",
            }
        )
    return sorted(out, key=lambda r: (r["catalogue"], r["variant"], r["trait"]))


class OrganTableReader:
    """Wraps a reader: rows of the GWAS Catalog and FinnGen answers that lack an `organ` field get one from the table when the trait is listed."""

    def __init__(self, inner: SourceReader, table: OrganTable) -> None:
        self._inner = inner
        self._table = table

    def read(self, spec: SourceSpec, subject: Subject, *, as_of: Optional[str]) -> SourceOutcome:
        outcome = self._inner.read(spec, subject, as_of=as_of)
        reading = outcome.reading
        if spec.key not in ORGAN_SOURCE_KEYS or outcome.status != "ASSESSED" or reading is None or not self._table.pairs:
            return outcome
        rows = reading.blocks.get("associations")
        if not isinstance(rows, list):
            return outcome
        new_rows = []
        for row in rows:
            label = self._table.label_for(str(row.get("trait", ""))) if isinstance(row, dict) and "organ" not in row else None
            new_rows.append({**row, "organ": label} if label else row)
        blocks = {**reading.blocks, "associations": new_rows}
        return dataclasses.replace(outcome, reading=dataclasses.replace(reading, blocks=blocks))
