"""Sub-step 4c: the gene-disease validity and dosage resolver (SB3 sections 2, 4c, 5, 6 and 7; backlog SB3-08 to SB3-10).

One resolver reads one pinned GenCC table and one dosage snapshot per run, so a tier cannot differ between steps. It lists every assertion with its submitter
and dates, gives a headline equal to the lowest graded tier (my pick, SB3), a state, the three conflict levels of [DI22], a flag for S04 and a gate hint for 9d.
Tiers are expert assertions: nothing numeric is calibrated, and the flag never changes any points. UNKNOWN is an answer, not a refutation, and never holds.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from pydantic import field_validator

from .common import RUO_NOTICE, Abstention, Strict, check_date_field, digest_of, dump, is_digest, make_abstention, parse_date

ORDER: Tuple[str, ...] = ("No Known Disease Relationship", "Refuted Evidence", "Disputed Evidence", "Limited", "Moderate", "Strong", "Definitive")
HIGH = frozenset({"Moderate", "Strong", "Definitive"})
LOW = frozenset({"Limited", "Disputed Evidence", "Refuted Evidence"})
UNGRADED_TERMS = frozenset({"Supportive", "Animal Model Only"})
UNMAPPED = "UNMAPPED"
SYNONYMS: Dict[str, str] = {
    "definitive": "Definitive",
    "strong": "Strong",
    "moderate": "Moderate",
    "limited": "Limited",
    "disputed evidence": "Disputed Evidence",
    "disputed": "Disputed Evidence",
    "refuted evidence": "Refuted Evidence",
    "refuted": "Refuted Evidence",
    "no known disease relationship": "No Known Disease Relationship",
    "animal model only": "Animal Model Only",
    "supportive": "Supportive",
}
GATE: Dict[str, str] = {"OK": "PASS", "UNKNOWN": "PASS_WITH_NOTICE", "UNGRADED": "PASS_WITH_NOTICE", "CONFLICT": "HOLD", "LIMITED_OR_BELOW": "HOLD"}
SEVERITY: Dict[str, int] = {"OK": 1, "UNGRADED": 2, "LIMITED_OR_BELOW": 3, "CONFLICT": 4}
GENCC_BETA = date(2020, 12, 1)  # GenCC database beta launched December 2020 [DI22]; the day is UNVERIFIED
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
_TOKEN32 = re.compile(r"^[A-Za-z0-9_.:-]{1,32}$")
UNKNOWN_MESSAGE = "No curated gene-disease assertion was found in GenCC (release {date}). The gene may be uncurated or novel; this is not a refutation."
MT_NOTE = " A missing row says nothing about a mitochondrial gene: GenCC coverage of MT genes is UNVERIFIED."
CONFLICT_MESSAGE = "Submitters disagree about {gene} and {disease} ({tiers}); no single tier is shown."


# ----------------------------------------------------------------------------- rules (same rules as the SB3 example checks)
def normalise_term(text: str) -> str:
    """A GenCC classification term in the evidence set; anything else, likelihood words such as Confirmed included, is `UNMAPPED` and never guessed."""
    return SYNONYMS.get(re.sub(r"\s+", " ", text.strip().lower()), UNMAPPED)


def pair_state(terms: Sequence[str]) -> str:
    """UNKNOWN (no row), UNGRADED (only Supportive or Animal Model Only), CONFLICT (a high tier with a low one), LIMITED_OR_BELOW or OK.

    `No Known Disease Relationship` counts as low here, which extends the [DI22] level definition (my extension, as in the SB3 example checks)."""
    graded = [t for t in terms if t in ORDER]
    if not terms:
        return "UNKNOWN"
    if not graded:
        return "UNGRADED"
    high = any(t in HIGH for t in graded)
    low = any(t in ORDER[:4] for t in graded)
    return "CONFLICT" if (high and low) else ("LIMITED_OR_BELOW" if low else "OK")


def headline_of(terms: Sequence[str]) -> Optional[str]:
    """The lowest graded tier, or None when nothing is graded."""
    graded = [t for t in terms if t in ORDER]
    return min(graded, key=ORDER.index) if graded else None


def _has_conflict(terms: Sequence[str]) -> bool:
    found = set(terms)
    return bool(found & HIGH) and bool(found & LOW)


# ----------------------------------------------------------------------------- models
class GenCCRow(Strict):
    """One assertion row of a GenCC-shaped table. Column names of the real file beyond the first three are UNVERIFIED (SB3 section 3)."""

    gene: str
    disease: str
    moi: str
    submitter: str
    term: str
    evaluated: str
    submitted: Optional[str] = None
    pmids: Tuple[str, ...] = ()

    @field_validator("gene", "disease", "submitter")
    @classmethod
    def _names(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError("gene, disease and submitter are short identifiers")
        return value

    @field_validator("moi")
    @classmethod
    def _moi(cls, value: str) -> str:
        if not _TOKEN32.match(value):
            raise ValueError("moi is a short token")
        return value

    @field_validator("term")
    @classmethod
    def _term(cls, value: str) -> str:
        if not 0 < len(value) <= 64:
            raise ValueError("term is a short classification word")
        return value

    @field_validator("evaluated")
    @classmethod
    def _evaluated(cls, value: str) -> str:
        parse_date(value, "evaluated")
        return value

    @field_validator("submitted")
    @classmethod
    def _submitted(cls, value: Optional[str]) -> Optional[str]:
        return check_date_field(value, "submitted")

    @field_validator("pmids")
    @classmethod
    def _pmids(cls, value: Tuple[str, ...]) -> Tuple[str, ...]:
        if any(not re.match(r"^[0-9]{1,9}$", p) for p in value):
            raise ValueError("a PMID is 1 to 9 digits")
        return value


class PinInfo(Strict):
    """Identity of one pinned file: pin label, Last-Modified date (SF5 section 4.6: released_at for GenCC) and SHA-256."""

    pin: str
    last_modified: str
    sha256: str

    @field_validator("last_modified")
    @classmethod
    def _date(cls, value: str) -> str:
        parse_date(value, "last_modified")
        return value

    @field_validator("sha256")
    @classmethod
    def _digest(cls, value: str) -> str:
        if not is_digest(value):
            raise ValueError("sha256 must be 64 lower-case hex characters")
        return value


class ArchivedTable(Strict):
    """An archived GenCC snapshot (SF5 section 4.6 weekly archive): its pin date, identity and rows. Only such a pin makes an as-of answer `exact`."""

    pin_date: str
    pin: PinInfo
    rows: Tuple[GenCCRow, ...]

    @field_validator("pin_date")
    @classmethod
    def _date(cls, value: str) -> str:
        parse_date(value, "pin_date")
        return value


class DosageEntry(Strict):
    """ClinGen dosage fields for one gene. The value vocabulary of `hi` and `ts` is UNVERIFIED in SB3, so they are carried as short tokens."""

    hi: Optional[str] = None
    ts: Optional[str] = None
    date_last_evaluated: Optional[str] = None

    @field_validator("hi", "ts")
    @classmethod
    def _tokens(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not _TOKEN32.match(value):
            raise ValueError("hi and ts are short tokens")
        return value

    @field_validator("date_last_evaluated")
    @classmethod
    def _date(cls, value: Optional[str]) -> Optional[str]:
        return check_date_field(value, "date_last_evaluated")


class DosageSnapshot(Strict):
    """One dosage snapshot per run (read once through S20-07 in the plan; here injected)."""

    pin: str
    sha256: str
    snapshot_date: str
    genes: Dict[str, DosageEntry]

    @field_validator("snapshot_date")
    @classmethod
    def _date(cls, value: str) -> str:
        parse_date(value, "snapshot_date")
        return value

    @field_validator("sha256")
    @classmethod
    def _digest(cls, value: str) -> str:
        if not is_digest(value):
            raise ValueError("sha256 must be 64 lower-case hex characters")
        return value


class ValidityStore(Strict):
    """Everything the resolver reads: the current table and its pin, archived tables, the dosage snapshot, and whether a row-date filter was admitted.

    `row_filter_admitted` stays False until `reconstruction.admit_row_filter` has seen a passing reconstruction test (SF5 section 4.3, SB3 section 6)."""

    rows: Tuple[GenCCRow, ...]
    pin: PinInfo
    dosage: Optional[DosageSnapshot] = None
    archives: Tuple[ArchivedTable, ...] = ()
    row_filter_admitted: bool = False

    def unmapped_terms(self) -> List[str]:
        """Raw terms of the current table that do not map to the evidence set (acceptance test A3 wants none), sorted."""
        return sorted({r.term for r in self.rows if normalise_term(r.term) == UNMAPPED})


class GeneRef(Strict):
    """One gene asked about, by HGNC id or symbol as the table writes it."""

    hgnc: str

    @field_validator("hgnc")
    @classmethod
    def _name(cls, value: str) -> str:
        if not _NAME.match(value):
            raise ValueError("hgnc is a short identifier")
        return value


class Context(Strict):
    """Optional disease and mode of inheritance that narrow which pairs count (SB3 section 4c Flag, gate, dosage)."""

    disease: Optional[str] = None
    moi: Optional[str] = None


class S4cParams(Strict):
    """SB3 section 2 `params`; `snapshot_gap_days_limit` is SF5's limit, whose value was not read: None means no warning."""

    exclude_submitters: Tuple[str, ...] = ()
    snapshot_gap_days_limit: Optional[int] = None


class S4cInput(Strict):
    """SB3 section 2 `S4cInput`."""

    as_of: Optional[str] = None
    genes: Tuple[GeneRef, ...]
    context: Context = Context()
    params: S4cParams = S4cParams()

    @field_validator("as_of")
    @classmethod
    def _as_of(cls, value: Optional[str]) -> Optional[str]:
        return check_date_field(value, "as_of")


class Assertion(Strict):
    """One submitter's assertion inside a pair, with the term as normalised."""

    submitter: str
    term: str
    evaluated: str
    submitted: Optional[str]
    pmids: Tuple[str, ...]


class PairOut(Strict):
    """One gene-disease-inheritance pair. `levels` are [gene, gene and mode of inheritance, the pair] conflict flags of [DI22]."""

    disease_mondo: str
    moi: str
    assertions: Tuple[Assertion, ...]
    headline: Optional[str]
    state: Literal["OK", "CONFLICT", "LIMITED_OR_BELOW", "UNGRADED"]
    levels: Tuple[bool, bool, bool]
    asof: Literal["exact", "approximate", "current"]


class DosageOut(Strict):
    """Dosage fields of a gene as read from the snapshot."""

    hi: Optional[str]
    ts: Optional[str]
    date_last_evaluated: Optional[str]


class S04Flag(Strict):
    """What S04 shows beside a variant: the worst pair's state and headline, the number of pairs counted and a message. Never changes points."""

    state: Literal["OK", "CONFLICT", "LIMITED_OR_BELOW", "UNKNOWN", "UNGRADED"]
    headline: Optional[str]
    pair_count: int
    worst_pair: Optional[Tuple[str, str]]
    message: str


class GeneOut(Strict):
    """One gene of the output. `gene_levels` is the gene-wide summary (any group in conflict), the form the SB3 example expects."""

    hgnc: str
    pairs: Tuple[PairOut, ...]
    dosage: Optional[DosageOut]
    s04_flag: S04Flag
    gate_hint: Literal["PASS", "PASS_WITH_NOTICE", "HOLD"]
    gene_levels: Tuple[bool, bool, bool]


class S4cOutput(Strict):
    """SB3 section 2 `S4cOutput` plus the notice and the digest of the body."""

    verdict: Literal["complete", "abstained"]
    abstentions: Tuple[Abstention, ...]
    notices: Tuple[str, ...]
    resources: Dict[str, Any]
    genes: Tuple[GeneOut, ...]
    graph_edges: Tuple[Dict[str, str], ...]
    notice: str
    output_digest: str


# ----------------------------------------------------------------------------- as-of views
def conflict_levels(rows: Sequence[GenCCRow]) -> Tuple[bool, bool, bool]:
    """[level 1, level 2, level 3] of [DI22] Table 2: a high tier against a low one grouped by gene; gene and mode; gene, disease and mode (any group)."""
    result: List[bool] = []
    for keyer in (lambda r: (r.gene,), lambda r: (r.gene, r.moi), lambda r: (r.gene, r.disease, r.moi)):
        groups: Dict[Tuple[str, ...], List[str]] = {}
        for row in rows:
            groups.setdefault(keyer(row), []).append(normalise_term(row.term))
        result.append(any(_has_conflict(terms) for terms in groups.values()))
    return (result[0], result[1], result[2])


def select_view(store: ValidityStore, as_of: Optional[date]) -> Tuple[str, Tuple[GenCCRow, ...], Optional[PinInfo]]:
    """(quality, rows, pin) for an as-of date. `exact` only from an archived pin on or before the date; `approximate` only when a row-date filter was admitted;
    otherwise, and before the database existed, `refused`. Without a date the current table is used (`current`)."""
    if as_of is None:
        return "current", store.rows, store.pin
    if as_of < GENCC_BETA:
        return "refused", (), None
    usable = [a for a in store.archives if parse_date(a.pin_date) <= as_of]
    if usable:
        newest = max(usable, key=lambda a: a.pin_date)
        return "exact", newest.rows, newest.pin
    if store.row_filter_admitted:
        return "approximate", tuple(r for r in store.rows if parse_date(r.evaluated) <= as_of), store.pin
    return "refused", (), None


# ----------------------------------------------------------------------------- the stage
def _pair_message(state: str, gene: str, disease: str, head: Optional[str], tiers: Sequence[str], release: str) -> str:
    if state == "CONFLICT":
        return CONFLICT_MESSAGE.format(gene=gene, disease=disease, tiers=", ".join(tiers))
    if state == "LIMITED_OR_BELOW":
        return f"The lowest curated tier for {gene} and {disease} is {head} (GenCC release {release}). The pair is weakly supported; read the assertions."
    if state == "UNGRADED":
        return f"Only Supportive or Animal Model Only assertions exist for {gene} and {disease}, so no tier was graded."
    return f"Lowest curated tier for {gene} and {disease}: {head} (GenCC release {release})."


def _gene_out(ref: GeneRef, rows: Sequence[GenCCRow], ctx: Context, quality: str, release: str, dosage: Optional[DosageOut]) -> GeneOut:
    mine = [r for r in rows if r.gene == ref.hgnc]
    gene_levels = conflict_levels(mine)
    pairs: List[PairOut] = []
    keys = sorted({(r.disease, r.moi) for r in mine})
    for disease, moi in keys:
        if (ctx.disease is not None and disease != ctx.disease) or (ctx.moi is not None and moi != ctx.moi):
            continue
        group = [r for r in mine if (r.disease, r.moi) == (disease, moi)]
        terms = [normalise_term(r.term) for r in group]
        same_moi = [normalise_term(r.term) for r in mine if r.moi == moi]
        assertions = tuple(
            Assertion(submitter=r.submitter, term=normalise_term(r.term), evaluated=r.evaluated, submitted=r.submitted, pmids=tuple(sorted(r.pmids)))
            for r in sorted(group, key=lambda r: (r.submitter, r.evaluated, r.term))
        )
        pairs.append(
            PairOut(
                disease_mondo=disease,
                moi=moi,
                assertions=assertions,
                headline=headline_of(terms),
                state=pair_state(terms),
                levels=(_has_conflict([normalise_term(r.term) for r in mine]), _has_conflict(same_moi), _has_conflict(terms)),
                asof="current" if quality == "current" else quality,
            )
        )
    if not pairs:
        text = UNKNOWN_MESSAGE.format(date=release) + (MT_NOTE if ref.hgnc.startswith("MT-") else "")
        flag = S04Flag(state="UNKNOWN", headline=None, pair_count=0, worst_pair=None, message=text)
        return GeneOut(hgnc=ref.hgnc, pairs=(), dosage=dosage, s04_flag=flag, gate_hint="PASS_WITH_NOTICE", gene_levels=gene_levels)
    worst = max(pairs, key=lambda p: (SEVERITY[p.state], p.disease_mondo, p.moi))
    tiers = sorted({a.term for a in worst.assertions if a.term in ORDER}, key=ORDER.index)
    message = _pair_message(worst.state, ref.hgnc, worst.disease_mondo, worst.headline, tiers, release)
    flag = S04Flag(state=worst.state, headline=worst.headline, pair_count=len(pairs), worst_pair=(worst.disease_mondo, worst.moi), message=message)
    return GeneOut(hgnc=ref.hgnc, pairs=tuple(pairs), dosage=dosage, s04_flag=flag, gate_hint=GATE[worst.state], gene_levels=gene_levels)


def run_4c(inp: S4cInput, store: ValidityStore) -> S4cOutput:
    """Resolve validity and dosage for the asked genes from one pinned table. Pure; abstains on an unmapped term, an as-of date it cannot place, an empty gene
    list or a table with no row (an empty table cannot say that a gene is uncurated)."""
    as_of = parse_date(inp.as_of, "as_of") if inp.as_of else None
    quality, view_rows, view_pin = select_view(store, as_of)
    excluded = set(inp.params.exclude_submitters)
    rows = tuple(r for r in view_rows if r.submitter not in excluded)
    resources: Dict[str, Any] = {
        "gencc": {
            "pin": store.pin.pin,
            "last_modified": store.pin.last_modified,
            "sha256": store.pin.sha256,
            "mode": quality,
            "excluded_submitters": sorted(excluded),
        },
        "dosage": None,
    }
    abstentions: List[Abstention] = []
    notices: List[str] = []
    if quality == "refused":
        abstentions.append(
            make_abstention(
                "ASOF_NO_SNAPSHOT",
                "GenCC history is not retrievable for this date: no archived pin exists on or before it and no row-date filter has passed "
                "the reconstruction test, so the answer is refused.",
                "archive_pin",
                "pass_reconstruction_test",
            )
        )
        return _finish_4c("abstained", abstentions, notices, resources, [])
    assert view_pin is not None
    resources["gencc"].update({"pin": view_pin.pin, "last_modified": view_pin.last_modified, "sha256": view_pin.sha256})
    if not inp.genes:
        abstentions.append(
            make_abstention("GENES_MISSING", "No gene was asked about, so nothing was resolved. This is not a result for any gene.", "supply_genes")
        )
        return _finish_4c("abstained", abstentions, notices, resources, [])
    # the table the view is read from, before a row-date filter or a submitter exclusion
    table_rows = store.rows if quality in ("current", "approximate") else view_rows
    if not table_rows:
        abstentions.append(
            make_abstention(
                "GENCC_TABLE_EMPTY",
                "The GenCC table for this run holds no row, so no gene was resolved. A gene is called uncurated only when the table has rows "
                "and none names it; this is not a result for any gene.",
                "supply_gencc_table",
            )
        )
        return _finish_4c("abstained", abstentions, notices, resources, [])
    bad = sorted({r.term for r in rows if normalise_term(r.term) == UNMAPPED})
    if bad:
        abstentions.append(
            make_abstention(
                "GENCC_TERM_UNMAPPED", "A GenCC classification term is not in the evidence set, so the release is blocked until a person maps it.", "map_term"
            )
        )
        return _finish_4c("abstained", abstentions, notices, resources, [])
    if inp.params.snapshot_gap_days_limit is not None and as_of is not None:
        gap = (as_of - parse_date(view_pin.last_modified)).days
        if gap > inp.params.snapshot_gap_days_limit:
            notices.append(f"SNAPSHOT_OLD: the GenCC snapshot is {gap} days older than the as-of date")
    dosage_out_for: Dict[str, Optional[DosageOut]] = {}
    if store.dosage is not None and (as_of is None or parse_date(store.dosage.snapshot_date) <= as_of):
        resources["dosage"] = {"pin": store.dosage.pin, "sha256": store.dosage.sha256}
        for ref in inp.genes:
            entry = store.dosage.genes.get(ref.hgnc)
            dosage_out_for[ref.hgnc] = DosageOut(hi=entry.hi, ts=entry.ts, date_last_evaluated=entry.date_last_evaluated) if entry else None
    seen: set = set()
    genes: List[GeneOut] = []
    for ref in inp.genes:
        if ref.hgnc in seen:
            continue
        seen.add(ref.hgnc)
        genes.append(_gene_out(ref, rows, inp.context, quality, view_pin.last_modified, dosage_out_for.get(ref.hgnc)))
    edges = [
        {"from": f"gene:{g.hgnc}", "to": f"disease:{p.disease_mondo}", "relation": "gencc_assertion", "state": p.state, "headline": p.headline or "none"}
        for g in genes
        for p in g.pairs
    ]
    return _finish_4c("complete", abstentions, notices, resources, genes, edges)


def _finish_4c(
    verdict: str,
    abstentions: List[Abstention],
    notices: List[str],
    resources: Dict[str, Any],
    genes: List[GeneOut],
    edges: Optional[List[Dict[str, str]]] = None,
) -> S4cOutput:
    fields: Dict[str, Any] = {
        "verdict": verdict,
        "abstentions": tuple(abstentions),
        "notices": tuple(notices),
        "resources": resources,
        "genes": tuple(genes),
        "graph_edges": tuple(edges or []),
        "notice": RUO_NOTICE,
    }
    body = dump(S4cOutput(output_digest="0" * 64, **fields))
    del body["output_digest"]
    return S4cOutput(output_digest=digest_of(body), **fields)


def s05_headlines(output: S4cOutput) -> List[Dict[str, Optional[str]]]:
    """The view S05 reads: gene, disease, mode of inheritance and headline only. The state is left out so a gene is not penalised twice (SB3 section 4c)."""
    return [{"gene": g.hgnc, "disease": p.disease_mondo, "moi": p.moi, "headline": p.headline} for g in output.genes for p in g.pairs]
