"""Node 2 leftovers (task B10, spec 4.8, 5 and 7): a gene-level ClinVar list through `genoarch_connectors`, a local join for several variants,
settings-aware cut-offs.

The fetch composes the `ncbi.esearch` and `ncbi.esummary` adapters (db=clinvar) behind an injected transport; with a `ReplayTransport` it needs no network,
with the live transport it would refuse unless GENOARCH_ALLOW_NETWORK=1 (never used here). Only a gene symbol leaves the process: the query is
`<symbol>[gene]` (A4 section 2.2 gives this form), and the connectors refuse a variant string in a query. One search and one summary call per gene stay
inside the spec's budget of 1 to 2 requests per gene (spec 9); a gene with more records than one summary call can carry is reported as truncated, which the
engine turns into `not_assessable` (spec 7).

UNVERIFIED readings, all listed in the README: one reported observation is one ClinVar submission (SCV) of the variant record; the variant key of a row is
the canonical SPDI of the record when it has one, else its accession; a record with several molecular consequences contributes its first; the value
spellings are those of the recorded connectors fixture (for example `Likely pathogenic`, `missense variant`), the others are untested; the combined label
of a target with several variants is the label of its largest lower bound (a maximum of lower bounds is again a lower bound; the spec does not say how to
combine variants)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Mapping, Optional, Sequence

from genoarch_connectors import ConnectorError, NcbiESearch, NcbiESummary, Transport, fetch
from genoarch_connectors.adapters.ncbi import MAX_IDS
from genoarch_landscape import templates
from genoarch_landscape.frame import GeneListRow, group_definition, join_gene_list
from genoarch_landscape.sources import ReplaySources, SourceError
from genoarch_landscape.vocab import FRAME_RULES, GROUP_DEFINITIONS, HAPLOSPECIFIC_HINT, HAPLOSPECIFIC_REFS

from .defaults import Settings

CLINVAR_PAGE = MAX_IDS  # records one summary call can carry: 200 (connectors); more records make the list truncated
COUNT_UNIT = "independent_reported_observations"  # spec section 2 `counts.unit`: what a count in a frame counts (the R12 engine writes the same word)
_SYMBOL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
_WHITE = re.compile(r"\s+")


def gene_term(symbol: str) -> str:
    """The ClinVar search term for a gene symbol (A4 section 2.2: `FBN1[gene]`). Anything that is not a plain symbol is refused before it can reach a query."""
    if not isinstance(symbol, str) or not _SYMBOL.match(symbol):
        raise ValueError("a gene symbol must be letters, digits, dot, underscore or hyphen")
    return f"{symbol}[gene]"


def normalise_value(text: str) -> str:
    """Case-folded text with white space as underscores (`Likely pathogenic` becomes `likely_pathogenic`, `missense variant` becomes `missense_variant`)."""
    return _WHITE.sub("_", text.strip().casefold())


def normalise_classification(description: str) -> str:
    """The class spelling the join reads. A combined `Pathogenic/Likely pathogenic` record counts as `likely_pathogenic` (UNVERIFIED spelling of that value)."""
    value = normalise_value(description)
    return "likely_pathogenic" if value == "pathogenic/likely_pathogenic" else value


def rows_from_summaries(records: Sequence[Any]) -> list[GeneListRow]:
    """One row per ClinVar submission of each variant record (spec 4.8: ClinVar records as the proxy of reported observations; UNVERIFIED reading)."""
    rows: list[GeneListRow] = []
    for record in records:
        variant_id = record.canonical_spdi or record.accession_version
        consequence = normalise_value(record.molecular_consequences[0]) if record.molecular_consequences else ""
        classification = normalise_classification(record.germline_classification)
        for record_id in record.scv_ids or (record.accession_version,):
            rows.append(GeneListRow(record_id, variant_id, consequence, classification))
    return rows


@dataclass(frozen=True)
class GeneListFetch:
    """The result of one gene-level fetch. `status` is a component status; a count is never made from a truncated or empty list."""

    symbol: str
    status: str
    truncated: bool
    n_total: int
    rows: tuple[GeneListRow, ...]
    n_requests: int


def fetch_gene_list(symbol: str, transport: Transport, clock: Callable[[], datetime]) -> GeneListFetch:
    """Search ClinVar by gene symbol, then summarise the ids. Empty and truncated lists are `NOT_ASSESSABLE` (spec 7); a transport or parse failure is
    typed, not a zero."""
    try:
        search = fetch(NcbiESearch(), transport, clock=clock, db="clinvar", term=gene_term(symbol), retmax=CLINVAR_PAGE)
        if not search.ids:
            return GeneListFetch(symbol, "NOT_ASSESSABLE", False, search.total_count or 0, (), 1)
        summary = fetch(NcbiESummary(), transport, clock=clock, db="clinvar", ids=list(search.ids))
    except ConnectorError as exc:
        raise SourceError("NOT_ASSESSED_ERROR", type(exc).__name__) from None
    truncated = bool(search.truncated or summary.missing_ids)
    rows = tuple(rows_from_summaries(summary.records))
    return GeneListFetch(symbol, "NOT_ASSESSABLE" if (truncated or not rows) else "ASSESSED", truncated, search.total_count or 0, rows, 2)


class ClinVarTransportSources(ReplaySources):
    """Replay sources whose ClinVar list is asked of the connectors adapters through a transport. The other sources stay replayed from the fixture."""

    def __init__(self, fixture: Mapping[str, Any], transport: Transport, clock: Callable[[], datetime]) -> None:
        super().__init__(fixture)
        self._transport, self._clock = transport, clock
        self.fetches: list[GeneListFetch] = []

    def clinvar_gene_list(self, symbol: str) -> tuple[bool, list[GeneListRow]]:
        got = fetch_gene_list(symbol, self._transport, self._clock)
        self.fetches.append(got)
        return got.truncated, list(got.rows)


def classify(
    group_def: Optional[str], n_variant_observations: Optional[int], n_group_variants: Optional[int], settings: Settings = Settings()
) -> tuple[str, str, str]:
    """Frame label, rule id and basis with the cut-offs of `settings` (D-S21-7). With the default settings this equals `genoarch_landscape.frame.classify`.

    A count is None or a non-negative integer; a boolean, a negative number or any other type is a ValueError that repeats no value (VER23-019)."""
    for given in (n_variant_observations, n_group_variants):
        if given is not None and (isinstance(given, bool) or not isinstance(given, int) or given < 0):
            raise ValueError("a count must be None or a non-negative integer")
    count = {"variant": n_variant_observations, "mechanism_group": n_group_variants}.get(group_def or "")
    if group_def is None or count is None:
        return "not_assessable", FRAME_RULES["not_assessable"], "no_count"
    if count <= settings.individualized_max:
        return "individualized", FRAME_RULES["individualized"], ("absence_in_scope" if count == 0 else "observed_count")
    if count <= settings.cluster_max:
        return "cluster", FRAME_RULES["cluster"], "observed_count"
    return "broader", FRAME_RULES["broader"], "observed_count"


@dataclass(frozen=True)
class VariantCount:
    """Counts for one local variant. Only the position in the input list is kept: the variant itself stays local (spec 4.8, G02-062)."""

    index: int
    n_variant_observations: int
    n_group_variants: int


@dataclass(frozen=True)
class TargetFrame:
    """The frame of one target with any number of local variants. Lower bounds; no variant, no case id."""

    gene: str
    disease_id: str
    group_definition: Optional[str]
    status: str
    per_variant: tuple[VariantCount, ...]
    label: str
    rule_id: str
    basis: str
    n_used: Optional[int]
    hints: tuple[dict[str, Any], ...]
    message: str
    combination_rule: str = "largest_lower_bound"

    def to_plain(self) -> dict[str, Any]:
        """Plain JSON values. `counts` is the block of spec section 2: the unit, the lower-bound flag (always true) and the two counts, each the largest lower
        bound among the variants (the rule that labels the target); no number is written when the frame is not assessable (VER23-011)."""
        return {
            "gene": self.gene,
            "disease": self.disease_id,
            "group_definition": self.group_definition,
            "status": self.status,
            "counts": {
                "status": self.status,
                "unit": COUNT_UNIT,
                "lower_bound": True,
                "n_variant_observations": max((v.n_variant_observations for v in self.per_variant), default=None),
                "n_group_variants": max((v.n_group_variants for v in self.per_variant), default=None),
            },
            "per_variant": [
                {"index": v.index, "n_variant_observations": v.n_variant_observations, "n_group_variants": v.n_group_variants} for v in self.per_variant
            ],
            "frame": {"label": self.label, "rule_id": self.rule_id, "basis": self.basis},
            "n_used": self.n_used,
            "combination_rule": self.combination_rule,
            "hints": [dict(h) for h in self.hints],
            "message": self.message,
        }


def frame_for_target(
    gene: str,
    disease_id: str,
    modalities_supported: Sequence[str],
    variants: Sequence[tuple[str, str]],
    fetched: GeneListFetch,
    retrieved_date: str,
    settings: Settings = Settings(),
) -> TargetFrame:
    """Join every local variant `(id, consequence)` against one gene-level list and label the target.

    One fetch serves all variants of the gene. No supported modality, no variant, or a list that is empty or truncated gives `not_assessable` (node 2 never
    abstains, spec 5). The label comes from the largest count among the variants (a lower bound), with the cut-offs of `settings`."""
    gd = group_definition(modalities_supported)
    assert gd is None or gd in GROUP_DEFINITIONS
    usable = fetched.status == "ASSESSED" and bool(fetched.rows) and bool(variants) and gd is not None
    counted = []
    for index, (variant_id, consequence) in enumerate(variants):
        joined = join_gene_list(fetched.rows, variant_id, consequence)
        counted.append(VariantCount(index, joined.n_variant_observations, joined.n_group_variants))
    counts = tuple(counted)
    best: Optional[int] = None
    if usable:
        best = max((c.n_variant_observations if gd == "variant" else c.n_group_variants) for c in counts)
    label, rule_id, basis = classify(gd, best if gd == "variant" else None, best if gd == "mechanism_group" else None, settings)
    if label == "not_assessable":
        message = templates.fill("frame_not_assessable")
    else:
        phrase = templates.GROUP_PHRASE[gd or ""]
        message = templates.fill("frame", label=label, rule_id=rule_id, group=phrase, n=best, sources="clinvar_gene_list", date=retrieved_date)
    hints = ({"code": HAPLOSPECIFIC_HINT, "refs": list(HAPLOSPECIFIC_REFS)},) if gd == "variant" else ()
    return TargetFrame(gene, disease_id, gd, "ASSESSED" if usable else "NOT_ASSESSABLE", counts if usable else (), label, rule_id, basis, best, hints, message)
