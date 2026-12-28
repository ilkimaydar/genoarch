"""The affected set: from the case's HPO terms to weighted tissues and cell types, the stage, the stratum and the coverage per resource (S06 section 4.1;
backlog task 3, the mechanism without the real organ-system table).

Terms map through the bundle's organ-system table (section 4.1 calls for uPheno-style computational definitions where a term has one and a
clinician-reviewed table otherwise; neither is available offline, so the table is an input). Weights follow term information content, 1.0 where the
bundle holds none. `tissue_override` replaces the mapping. Onset terms fix the stage; no onset term fixes `unknown_onset`, which blocks the absence rule
as prenatal and neonatal do. Coverage is the weight share each resource measures. Unmappable or unmeasured tissue is never guessed (section 7).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

from .constants import ABSENCE_BLOCKED_STAGES
from .models import Affected, PhenotypeIn, TissueOverride
from .reference import ReferenceBundle

STAGE_NOTE = "GTEx and HPA tissue data are postnatal: expression absence is not counted as evidence against a mechanism for this onset"
"""The worked example's wording (S06_examples/S06_worked_example.synthetic.json, scenario 1)."""


@dataclass(frozen=True)
class AffectedSet:
    """The result of the mapping, with what the output model does not carry (weights, the stratum and the unmapped terms)."""

    tissues: tuple[str, ...]
    cell_types: tuple[str, ...]
    stage: str
    weights: dict[str, float]
    coverage: dict[str, float]
    mapping: str
    stratum: Optional[str]
    unmapped_terms: tuple[str, ...]

    @property
    def absence_blocked(self) -> bool:
        """True when low expression must not count against a mechanism (section 4.1)."""
        return self.stage in ABSENCE_BLOCKED_STAGES

    @property
    def covered(self) -> bool:
        """True when at least one resource measures some of the affected set."""
        return bool(self.tissues) and any(share > 0 for share in self.coverage.values())

    def to_model(self) -> Affected:
        """The `affected` object of the output."""
        return Affected(
            tissues=self.tissues,
            cell_types=self.cell_types,
            stage=self.stage,
            coverage_weight={k: round(v, 4) for k, v in sorted(self.coverage.items())},
            mapping=self.mapping,
            stage_note=STAGE_NOTE if self.absence_blocked else None,
        )


def stage_of(onset: tuple[str, ...], bundle: ReferenceBundle, override: Optional[TissueOverride]) -> str:
    """The stage label: the override's, else the earliest stage among the mapped onset terms, else `unknown_onset`."""
    if override is not None and override.stage:
        return override.stage
    known = [bundle.stage_table[t] for t in onset if t in bundle.stage_table]
    if not known:
        return "unknown_onset"
    return min(known, key=lambda label: bundle.stage_order.index(label))


def map_affected(phenotype: PhenotypeIn, override: Optional[TissueOverride], bundle: ReferenceBundle) -> AffectedSet:
    """Map a phenotype to the affected set (section 4.1)."""
    weights: dict[str, float] = defaultdict(float)
    cells: dict[str, float] = defaultdict(float)
    systems: dict[str, float] = defaultdict(float)
    unmapped: list[str] = []
    for term in sorted(phenotype.present):
        entry = bundle.organ_table.get(term)
        if entry is None:
            unmapped.append(term)
            continue
        ic = bundle.information_content.get(term, 1.0)
        systems[entry.organ_system] += ic
        for tissue in entry.uberon:
            weights[tissue] += ic / len(entry.uberon)
        for cell in entry.cell_types:
            cells[cell] += ic / len(entry.cell_types)
    mapping = "organ_system_table"
    if override is not None:
        mapping = "tissue_override"
        weights = defaultdict(float, {t: 1.0 for t in override.uberon})
        cells = defaultdict(float, {c: 1.0 for c in override.cell_types})
    total = sum(weights.values())
    shares = {t: w / total for t, w in weights.items()} if total > 0 else {}
    coverage = {
        resource: sum(share for tissue, share in shares.items() if tissue in set(measured)) for resource, measured in sorted(bundle.tissue_coverage.items())
    }
    stratum = min(systems, key=lambda name: (-systems[name], name)) if systems else None
    return AffectedSet(
        tuple(sorted(shares)),
        tuple(sorted(cells)),
        stage_of(phenotype.onset, bundle, override),
        dict(sorted(shares.items())),
        coverage,
        mapping,
        stratum,
        tuple(unmapped),
    )
