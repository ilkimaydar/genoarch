"""GenCC pair store, open-only filter, pin and hash, dosage through the S20 snapshot, and a resolver wrapper (backlog SB3-08, owner decision SB3-D3).

The reader and the resolver themselves are `genoarch_mito_validity` (`read_gencc_tsv`, `run_4c`); this module adds what SB3-08 still asked for. GenCC
is CC0 with attribution requested and OMIM excluded (SB3 section 3, L02A-10), but PanelApp-submitted rows sit inside GenCC and their terms are an open
licence question (L02A-13, SB3-D3). Under the recorded default (DEFAULT_ASSUMED, SB3-D3) an open-only run drops rows whose submitter name holds a marker such as
`panelapp`; the real submitter strings are UNVERIFIED, so the markers are a setting. No real GenCC file is read here: tables arrive as text or as rows.
"""

from __future__ import annotations

from typing import Dict, List, Literal, Mapping, Optional, Sequence, Tuple

from genoarch_mito_validity import (
    Abstention,
    ArchivedTable,
    Context,
    DosageEntry,
    DosageSnapshot,
    GenCCRow,
    PinInfo,
    S4cInput,
    S4cOutput,
    S4cParams,
    ValidityStore,
    digest_of,
    dump,
    headline_of,
    make_abstention,
    normalise_term,
    pair_state,
    run_4c,
)
from genoarch_svcnv import AsOfRefused, SnapshotRef, resolve_snapshot
from genoarch_svcnv import DosageSnapshot as S20DosageSnapshot

from ._base import NOTICE, Strict, check_date, stamp, validate_input
from .assumed import DEFAULT_SETTINGS, AssumptionRow, Settings, assumption_rows


class OpenOnlyReport(Strict):
    """What the open-only step did: whether it ran, the markers, the row counts, the distinct submitter names dropped and the digest of the rows kept."""

    applied: bool
    markers: Tuple[str, ...]
    rows_in: int
    rows_kept: int
    dropped_submitters: Tuple[str, ...]
    kept_digest: str


def filter_open_only(rows: Sequence[GenCCRow], settings: Settings = DEFAULT_SETTINGS) -> Tuple[Tuple[GenCCRow, ...], OpenOnlyReport]:
    """Rows with the restricted submitters left out when `settings.open_only` is true (SB3-D3), and the report. Matching is on lower-case parts of a
    submitter name."""
    markers = tuple(m.lower() for m in settings.restricted_submitter_markers) if settings.open_only else ()
    kept: List[GenCCRow] = []
    dropped: set = set()
    for row in rows:
        if markers and any(marker in row.submitter.lower() for marker in markers):
            dropped.add(row.submitter)
        else:
            kept.append(row)
    report = OpenOnlyReport(
        applied=bool(markers),
        markers=markers,
        rows_in=len(rows),
        rows_kept=len(kept),
        dropped_submitters=tuple(sorted(dropped)),
        kept_digest=digest_of([dump(r) for r in kept]),
    )
    return tuple(kept), report


# ----------------------------------------------------------------------------- pair store
class PairSummary(Strict):
    """One gene-disease-inheritance pair with every assertion counted, the raw terms, the state and the lowest graded tier (the headline)."""

    gene: str
    disease: str
    moi: str
    n_assertions: int
    submitters: Tuple[str, ...]
    terms: Tuple[str, ...]
    state: Literal["OK", "CONFLICT", "LIMITED_OR_BELOW", "UNGRADED", "UNKNOWN"]
    headline: Optional[str]


class PairStore:
    """The rows of one pinned table grouped by (gene, disease, mode of inheritance). Read-only; the same rows always give the same summaries and digest."""

    def __init__(self, rows: Sequence[GenCCRow]) -> None:
        self._rows = tuple(rows)
        groups: Dict[Tuple[str, str, str], List[GenCCRow]] = {}
        for row in self._rows:
            groups.setdefault((row.gene, row.disease, row.moi), []).append(row)
        self._groups = groups

    def __len__(self) -> int:
        return len(self._rows)

    def pairs(self) -> Tuple[PairSummary, ...]:
        """One summary per pair, sorted by gene, disease and mode of inheritance."""
        out: List[PairSummary] = []
        for key in sorted(self._groups):
            rows = self._groups[key]
            terms = [normalise_term(r.term) for r in rows]
            out.append(
                PairSummary(
                    gene=key[0],
                    disease=key[1],
                    moi=key[2],
                    n_assertions=len(rows),
                    submitters=tuple(sorted({r.submitter for r in rows})),
                    terms=tuple(sorted(terms)),
                    state=pair_state(terms),  # type: ignore[arg-type]
                    headline=headline_of(terms),
                )
            )
        return tuple(out)

    def genes(self) -> Tuple[str, ...]:
        """The distinct gene ids, sorted."""
        return tuple(sorted({key[0] for key in self._groups}))

    def counts_by_state(self) -> Dict[str, int]:
        """How many pairs are in each state, sorted by state name."""
        counts: Dict[str, int] = {}
        for pair in self.pairs():
            counts[pair.state] = counts.get(pair.state, 0) + 1
        return dict(sorted(counts.items()))

    def unmapped_terms(self) -> Tuple[str, ...]:
        """Raw terms that do not map to the evidence set, sorted; a release needs none (acceptance test A3)."""
        return tuple(sorted({r.term for r in self._rows if normalise_term(r.term) == "UNMAPPED"}))

    def digest(self) -> str:
        """SHA-256 of the canonical rows, sorted, so the order of the file does not change it."""
        ordered = sorted((dump(r) for r in self._rows), key=lambda d: (d["gene"], d["disease"], d["moi"], d["submitter"], d["term"], d["evaluated"]))
        return digest_of(ordered)


# ----------------------------------------------------------------------------- dosage through the S20 snapshot
def _token(value: Optional[int]) -> Optional[str]:
    return None if value is None else str(value)


def dosage_from_s20(snapshot: S20DosageSnapshot) -> DosageSnapshot:
    """The one dosage snapshot of a run, read through the S20 resolver's snapshot (SB3-08, S20-07): scores become tokens, dates keep their text when
    they are real dates."""
    genes: Dict[str, DosageEntry] = {}
    for symbol, row in sorted(snapshot.genes.items()):
        try:
            date = check_date(row.date_last_evaluated, "date_last_evaluated")
        except ValueError:
            date = None
        genes[symbol] = DosageEntry(hi=_token(row.hi), ts=_token(row.ts), date_last_evaluated=date)
    return DosageSnapshot(pin=f"{snapshot.resource_id}@{snapshot.version}", sha256=snapshot.digest, snapshot_date=snapshot.released, genes=genes)


def dosage_asof(
    index: Sequence[SnapshotRef], snapshots: Mapping[str, S20DosageSnapshot], as_of: Optional[str]
) -> Tuple[Optional[DosageSnapshot], Optional[Abstention]]:
    """The snapshot for an as-of date: the newest one released on or before it (S20 section 6). No date gives the newest. A date before the first
    snapshot gives an abstention.

    Raises ValueError when the chosen index entry has no snapshot or its digest differs from the snapshot's own.
    """
    if not index:
        return None, make_abstention("DOSAGE_ASOF_REFUSED", "No dosage snapshot is listed, so no dosage fields are shown.", "supply_dosage_snapshot")
    check_date(as_of, "as_of")
    try:
        ref = resolve_snapshot(list(index), as_of) if as_of else sorted(index, key=lambda r: (r.released, r.version))[-1]
    except AsOfRefused:
        return None, make_abstention(
            "DOSAGE_ASOF_REFUSED", "No dosage snapshot is dated on or before the as-of date, so no dosage fields are shown.", "supply_earlier_dosage_snapshot"
        )
    snapshot = snapshots.get(ref.version)
    if snapshot is None or snapshot.digest != ref.digest:
        raise ValueError("the chosen index entry has no snapshot, or its digest differs from the snapshot's own")
    return dosage_from_s20(snapshot), None


# ----------------------------------------------------------------------------- the resolver with guards
class ExtValidityResult(Strict):
    """The 4c output under recorded defaults. `base` is None when a guard abstained before the resolver ran."""

    base: Optional[S4cOutput]
    verdict: Literal["complete", "abstained"]
    abstentions: Tuple[Abstention, ...]
    open_only: OpenOnlyReport
    pair_counts: Dict[str, int]
    assumptions: Tuple[AssumptionRow, ...]
    notice: str
    output_digest: str


def _result(
    base: Optional[S4cOutput], abstentions: Sequence[Abstention], report: OpenOnlyReport, counts: Dict[str, int], rows: Tuple[AssumptionRow, ...]
) -> ExtValidityResult:
    verdict = base.verdict if base is not None else "abstained"
    body = {
        "base": dump(base) if base is not None else None,
        "verdict": verdict,
        "abstentions": [dump(a) for a in abstentions],
        "open_only": dump(report),
        "pair_counts": counts,
        "assumptions": [dump(r) for r in rows],
        "notice": NOTICE,
    }
    return ExtValidityResult(
        base=base,
        verdict=verdict,
        abstentions=tuple(abstentions),
        open_only=report,
        pair_counts=counts,
        assumptions=rows,
        notice=NOTICE,
        output_digest=stamp(body),
    )


def resolve_validity(
    genes: Sequence[str],
    rows: Sequence[GenCCRow],
    pin: PinInfo,
    *,
    as_of: Optional[str] = None,
    context: Optional[Context] = None,
    settings: Settings = DEFAULT_SETTINGS,
    dosage: Optional[DosageSnapshot] = None,
    archives: Sequence[ArchivedTable] = (),
    params: Optional[S4cParams] = None,
    row_filter_admitted: bool = False,
) -> ExtValidityResult:
    """Run the 4c resolver on one pinned table after the open-only step (SB3-D3), with two guards the resolver lacks (review finding VER12-015).

    An empty gene list or an empty table (before or after the open-only step) is an abstention, never a complete run: a missing row must not be read as
    an uncurated gene. Everything else is `run_4c` unchanged.
    """
    assumptions = assumption_rows(settings, ["SB3-D3"])
    kept, report = filter_open_only(rows, settings)
    counts = PairStore(kept).counts_by_state()
    if not genes:
        return _result(None, [make_abstention("GENES_MISSING", "No gene was given, so nothing was resolved.", "supply_genes")], report, counts, assumptions)
    if not kept:
        message = (
            "The table has no rows after the open-only step, so nothing was resolved. This is not a statement about any gene."
            if rows
            else "The table has no rows, so nothing was resolved. This is not a statement about any gene."
        )
        return _result(None, [make_abstention("GENCC_TABLE_EMPTY", message, "supply_gencc_table", "run_without_open_only")], report, counts, assumptions)
    store = ValidityStore(rows=kept, pin=pin, dosage=dosage, archives=tuple(archives), row_filter_admitted=row_filter_admitted)
    data = {
        "as_of": as_of,
        "genes": [{"hgnc": g} for g in genes],
        "context": (context or Context()).model_dump(),
        "params": (params or S4cParams()).model_dump(),
    }
    base = run_4c(validate_input(S4cInput, data), store)
    return _result(base, (), report, counts, assumptions)
