"""S06 backlog task 3: the HPO to affected-set mapper with a reviewed-or-draft organ-system table and a tissue coverage map (research use only).

Section 4.1 says: terms map through uPheno-style computational definitions where a term has one, else through a clinician-reviewed organ-system table;
`tissue_override` replaces both; weights follow information content; onset terms fix the stage; coverage is the weight share each dataset measures;
GTEx and HPA count as postnatal-adult, so for prenatal or neonatal onset presence counts and absence never does.

`genoarch_mechanism.affected.map_affected` (IMP28) does the weighting; this module decides which row each term uses (definition, organ-system row, or the
row of its nearest mapped ancestor), keeps the review status of that row, and adds the coverage map. The clinician review is an owner step: under OD-055
(default A, interim label C) a table with no review record is labelled `UNREVIEWED_DRAFT` in every output. Every table here is SYNTHETIC input.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal, Optional

from genoarch_mechanism.affected import AffectedSet, map_affected
from genoarch_mechanism.constants import ABSENCE_BLOCKED_STAGES
from genoarch_mechanism.models import HpoId, PhenotypeIn, TissueOverride
from genoarch_mechanism.reference import OrganTerm, ReferenceBundle
from pydantic import BaseModel, ConfigDict

from .defaults import ASSUMED, AssumedDefaults
from .review import REVIEWED, UNREVIEWED_DRAFT, ReviewRecord, wording_status

POSTNATAL_ONLY = frozenset({"GTEx", "HPA"})
"""S06 section 4.1: "GTEx and HPA count as postnatal-adult". Any other resource has no stated stage domain (UNVERIFIED), so its absence never counts."""
STAGE_STRATUM = "S06"
NOT_APPLICABLE = "NOT_APPLICABLE"


class OrganRow(BaseModel):
    """One row of the organ-system table: the `OrganTerm` of IMP28 plus whether a clinician reviewed it."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    term: OrganTerm
    row_review: Literal["REVIEWED", "UNREVIEWED_DRAFT"] = "UNREVIEWED_DRAFT"


class MappingTables(BaseModel):
    """The inputs of the mapper. `definitions` are uPheno-style computational definitions (their HPO coverage is unmeasured, S06 section 4.1);
    `parents` holds HPO is-a edges for the terms involved (the real ontology is S01's, so a small SYNTHETIC extract is passed in)."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    definitions: dict[HpoId, OrganTerm] = {}
    organ_rows: dict[HpoId, OrganRow] = {}
    parents: dict[HpoId, tuple[HpoId, ...]] = {}


@dataclass(frozen=True)
class CoverageRow:
    """One resource in the coverage map."""

    resource: str
    share: float
    measured: tuple[str, ...]
    stage_domain: str
    absence_counts: bool


@dataclass(frozen=True)
class ExtAffected:
    """The affected set with how each term was mapped, the review state of the table rows used, and the coverage map."""

    affected: AffectedSet
    term_sources: dict[str, str]
    review_status: str
    unreviewed_terms: tuple[str, ...]
    coverage_map: tuple[CoverageRow, ...]
    unmeasured_tissues: tuple[str, ...]
    uncovered_reason: Optional[str]
    labels: tuple[dict[str, str], ...]

    @property
    def tissue_not_covered(self) -> bool:
        """True when section 5's TISSUE_NOT_COVERED applies: nothing mapped, nothing mappable, or no resource measures any of it."""
        return self.uncovered_reason is not None


def _nearest(term: str, tables: MappingTables) -> tuple[Optional[str], Optional[str]]:
    """(source label, ancestor) of the nearest mapped ancestor, breadth first, ties by id; (None, None) when there is none. Cycles are tolerated."""
    seen = {term}
    queue: deque[str] = deque(sorted(tables.parents.get(term, ())))
    while queue:
        current = queue.popleft()
        if current in seen:
            continue
        seen.add(current)
        if current in tables.definitions:
            return "definition", current
        if current in tables.organ_rows:
            return "organ_table", current
        queue.extend(sorted(tables.parents.get(current, ())))
    return None, None


def resolve_term(term: str, tables: MappingTables) -> tuple[Optional[OrganTerm], str, str]:
    """(row, source label, review state of the row) for one HPO term: its own definition, its own organ-system row, an ancestor's, or `unmapped`.

    A definition is computational and is not a clinician-reviewed table row, so its review state is `NOT_APPLICABLE`, as is that of an unmapped term.
    """
    if term in tables.definitions:
        return tables.definitions[term], "definition", NOT_APPLICABLE
    if term in tables.organ_rows:
        row = tables.organ_rows[term]
        return row.term, "organ_table", row.row_review
    kind, ancestor = _nearest(term, tables)
    if kind == "definition":
        return tables.definitions[ancestor], f"inherited:{ancestor}", NOT_APPLICABLE  # type: ignore[index]
    if kind == "organ_table":
        row = tables.organ_rows[ancestor]  # type: ignore[index]
        return row.term, f"inherited:{ancestor}", row.row_review
    return None, "unmapped", NOT_APPLICABLE


def coverage_map(affected: AffectedSet, bundle: ReferenceBundle) -> tuple[CoverageRow, ...]:
    """Per resource: weight share measured, which affected tissues it measures, its stage domain and whether its absence may count at this stage."""
    rows = []
    for resource, share in sorted(affected.coverage.items()):
        measured = tuple(t for t in affected.tissues if t in set(bundle.tissue_coverage.get(resource, ())))
        domain = "postnatal_adult" if resource in POSTNATAL_ONLY else "unknown"
        counts = domain == "postnatal_adult" and affected.stage not in ABSENCE_BLOCKED_STAGES
        rows.append(CoverageRow(resource, round(share, 4), measured, domain, counts))
    return tuple(rows)


def map_phenotype(
    phenotype: PhenotypeIn,
    override: Optional[TissueOverride],
    bundle: ReferenceBundle,
    tables: MappingTables,
    reviews: Iterable[ReviewRecord] = (),
    settings: AssumedDefaults = ASSUMED,
) -> ExtAffected:
    """The affected set under the mapper rules above. Never guesses: a term with no row is listed as `unmapped`, and a case with nothing to map is
    `uncovered` with a reason (`empty_set`, `unmappable` or `unmeasured`)."""
    merged: dict[str, OrganTerm] = {}
    sources: dict[str, str] = {}
    states: dict[str, str] = {}
    for term in sorted(phenotype.present):
        row, source, state = resolve_term(term, tables)
        sources[term], states[term] = source, state
        if row is not None:
            merged[term] = row
    working = bundle.model_copy(update={"organ_table": merged})
    affected = map_affected(phenotype, override, working)
    table_review = wording_status(reviews, [STAGE_STRATUM], settings)
    from_table = [term for term, state in states.items() if state in (REVIEWED, UNREVIEWED_DRAFT)]
    draft = [term for term in from_table if states[term] == UNREVIEWED_DRAFT or table_review == UNREVIEWED_DRAFT]
    if override is not None or not from_table:
        status, draft = NOT_APPLICABLE, []
    else:
        status = UNREVIEWED_DRAFT if draft else REVIEWED
    if override is not None:
        sources = {term: "tissue_override" for term in sources}
    cmap = coverage_map(affected, bundle)
    measured_anywhere = {t for resource in bundle.tissue_coverage.values() for t in resource}
    unmeasured = tuple(t for t in affected.tissues if t not in measured_anywhere)
    reason: Optional[str] = None
    if not affected.tissues:
        reason = "unmappable" if phenotype.present and override is None else "empty_set"
    elif not affected.covered:
        reason = "unmeasured"
    return ExtAffected(affected, sources, status, tuple(draft), cmap, unmeasured, reason, tuple(settings.labels("OD-055")))


def review_summary(ext: ExtAffected) -> Mapping[str, object]:
    """A plain-data view for the example output."""
    return {
        "tissues": list(ext.affected.tissues),
        "stage": ext.affected.stage,
        "term_sources": dict(sorted(ext.term_sources.items())),
        "review_status": ext.review_status,
        "unreviewed_terms": list(ext.unreviewed_terms),
        "coverage": [{"resource": c.resource, "share": c.share, "stage_domain": c.stage_domain, "absence_counts": c.absence_counts} for c in ext.coverage_map],
        "unmeasured_tissues": list(ext.unmeasured_tissues),
        "tissue_not_covered": ext.uncovered_reason,
        "default_assumed": [dict(label) for label in ext.labels],
    }
