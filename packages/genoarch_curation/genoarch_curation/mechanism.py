"""Sub-step 4e: a named, dated source of each gene's inheritance pattern and mechanism set (SB4-07 term mapper, SB4-08 combiner, SB4-09 as-of view).

A mapping table, read and diffed by a person, turns source terms into the shared inheritance list (`AD AR XLD XLR MT`) and the mechanism set
(`LoF GoF DN`). A term the table does not know is kept as raw text and counts as `unknown`. The mechanism is a UNION, because dominant genes can carry
both loss-of-function and other mechanisms (SB4 section 4, 4e). `pvs1_allowed` needs LoF in the set; `pp3_cap` is Supporting when GoF or DN is in it.
A firewall refuses every record made by S04, S06 or S09 (`CIRCULAR_INPUT`), because S09's first tier reads S04's PVS1. Conflicts are shown, never
resolved. The real G2P reader is not built (licence and owner decision SB4-D4, and the real column names are UNVERIFIED); the combiner takes records.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .shims import TOKEN, ContractError
from .snapshots import snapshot_for
from .vocab import FORBIDDEN_PRODUCERS, MECHANISMS, MOI_VALUES, RUO_NOTICE, make_abstention, risk_ledger

MAX_TERM_CHARS = 80


@dataclass(frozen=True)
class MappingTables:
    """The person-diffed tables from source terms to the shared values. `hi_score` maps a ClinGen haploinsufficiency score, as text, to a mechanism."""

    moi: Mapping[str, str]
    consequence: Mapping[str, str]
    hi_score: Mapping[str, str]

    def __post_init__(self) -> None:
        for table, allowed, name in ((self.moi, MOI_VALUES, "moi"), (self.consequence, MECHANISMS, "consequence"), (self.hi_score, MECHANISMS, "hi_score")):
            for term, value in table.items():
                if value not in allowed or not isinstance(term, str) or not term or len(term) > MAX_TERM_CHARS:
                    raise ContractError("NOT_IN_LIST", f"mapping.{name}")


# Invented vocabulary for the synthetic tests and the worked example (SB4_examples/sb4_4e_cases.json). The real G2P vocabulary is read at ingest and diffed
# by a person (UNVERIFIED); ClinGen haploinsufficiency score 3 meaning "sufficient evidence" follows S09.
SYNTHETIC_TABLES = MappingTables(
    moi={"mono": "AD", "bi": "AR", "xl_dom": "XLD", "xl_rec": "XLR", "mito": "MT"},
    consequence={"lof": "LoF", "gof": "GoF", "dn": "DN"},
    hi_score={"3": "LoF"},
)


@dataclass(frozen=True)
class SourceRecord:
    """One curated record about one gene (and usually one disease) from a named, dated source.

    `producer` is who made it: anything made by S04, S06 or S09 is refused.
    """

    source: str
    release: str
    producer: str
    disease_id: Optional[str] = None
    moi_term: Optional[str] = None
    consequence_term: Optional[str] = None
    hi_score: Optional[int] = None

    def __post_init__(self) -> None:
        for name in ("source", "release", "producer"):
            if not isinstance(getattr(self, name), str) or not TOKEN.match(getattr(self, name)):
                raise ContractError("NOT_A_TOKEN", f"record.{name}")  # a record without a named source, release and producer cannot be checked
        if self.disease_id is not None and (not isinstance(self.disease_id, str) or not TOKEN.match(self.disease_id)):
            raise ContractError("NOT_A_TOKEN", "record.disease_id")
        for name in ("moi_term", "consequence_term"):
            term = getattr(self, name)
            if term is not None and (not isinstance(term, str) or not term or len(term) > MAX_TERM_CHARS or not term.isprintable()):
                raise ContractError("NOT_A_TERM", f"record.{name}")
        if self.hi_score is not None and (isinstance(self.hi_score, bool) or not isinstance(self.hi_score, int)):
            raise ContractError("NOT_A_COUNT", "record.hi_score")


def check_source_header(found: Sequence[str], expected: Sequence[str]) -> Optional[Dict[str, Any]]:
    """None when a source file's header equals the expected one, else a `SOURCE_SCHEMA_CHANGED` abstention: the snapshot is not promoted (SB4 section 7)."""
    return None if list(found) == list(expected) else make_abstention("SOURCE_SCHEMA_CHANGED")


def diff_tables(old: MappingTables, new: MappingTables) -> List[Dict[str, Optional[str]]]:
    """The changes between two mapping tables, sorted, for the person who reads them before a snapshot is promoted."""
    changes: List[Dict[str, Optional[str]]] = []
    for name in ("moi", "consequence", "hi_score"):
        a, b = getattr(old, name), getattr(new, name)
        for term in sorted(set(a) | set(b)):
            if a.get(term) != b.get(term):
                changes.append({"table": name, "term": term, "old": a.get(term), "new": b.get(term)})
    return changes


def combine_gene(hgnc_id: str, records: Sequence[SourceRecord], tables: MappingTables) -> Dict[str, Any]:
    """The 4e result for one gene (SB4 section 2, `S4eOut.genes[]`). The gene key is the HGNC id, so an alias cannot split a gene (SB4 section 7)."""
    if not isinstance(hgnc_id, str) or not TOKEN.match(hgnc_id):
        raise ContractError("NOT_A_TOKEN", "hgnc_id")
    rejected: List[Dict[str, Any]] = []
    kept: List[SourceRecord] = []
    for rec in records:
        if rec.producer in FORBIDDEN_PRODUCERS:
            entry = make_abstention("CIRCULAR_INPUT", producer=rec.producer)
            entry.update({"source": rec.source, "producer": rec.producer})
            rejected.append(entry)
        else:
            kept.append(rec)
    moi: set = set()
    mech: set = set()
    unmapped: List[str] = []
    out_records: List[Dict[str, Any]] = []
    by_disease: Dict[str, set] = {}
    for rec in kept:
        base = {"source": rec.source, "release": rec.release, "disease_id": rec.disease_id, "producer": rec.producer}
        if rec.moi_term is not None:
            value = tables.moi.get(rec.moi_term)
            if value:
                moi.add(value)
                by_disease.setdefault(rec.disease_id or "unattributed", set()).add(value)
            else:
                unmapped.append(rec.moi_term)
            out_records.append(dict(base, term=rec.moi_term, kind="moi"))
        if rec.consequence_term is not None:
            value = tables.consequence.get(rec.consequence_term)
            if value:
                mech.add(value)
            else:
                unmapped.append(rec.consequence_term)
            out_records.append(dict(base, term=rec.consequence_term, kind="consequence"))
        if rec.hi_score is not None:
            value = tables.hi_score.get(str(rec.hi_score))
            if value:
                mech.add(value)
            out_records.append(dict(base, term=str(rec.hi_score), kind="hi_score"))
    state = "UNKNOWN" if not moi else ("CONCORDANT" if len(moi) == 1 else "CONFLICT")
    abstentions: List[Dict[str, Any]] = []
    if not mech:
        abstentions.append(make_abstention("MECHANISM_UNKNOWN", gene=hgnc_id))
    if state == "CONFLICT":
        abstentions.append(make_abstention("MOI_CONFLICT", gene=hgnc_id))
    return {
        "hgnc_id": hgnc_id,
        "moi": sorted(moi),
        "primary_moi": next(iter(moi)) if state == "CONCORDANT" else "unknown",
        "moi_state": state,
        "mechanism": next(iter(mech)) if len(mech) == 1 else "unknown",
        "mechanism_set": sorted(mech),
        "pvs1_allowed": "LoF" in mech,
        "pp3_cap": "supporting" if mech & {"GoF", "DN"} else None,
        "by_disease": [{"disease_id": d, "moi": sorted(v), "moi_state": "CONCORDANT" if len(v) == 1 else "CONFLICT"} for d, v in sorted(by_disease.items())],
        "records": out_records,
        "unmapped": sorted(set(unmapped)),
        "rejected": rejected,
        "abstentions": abstentions,
    }


def combine_genes(
    genes: Mapping[str, Sequence[SourceRecord]], tables: MappingTables, *, as_of: Optional[str] = None, archives: Sequence[str] = ()
) -> Dict[str, Any]:
    """The 4e output for several genes. With `archives` the snapshot is chosen as of `as_of` (`exact`, `current` or `refused`); a refused snapshot reads no
    record, so every gene answers with an abstention instead of a later snapshot's values (SB4 section 6 and test B4). Without `archives` the caller's
    records are used as they are and the snapshot is reported as `unchecked`."""
    snapshot = snapshot_for(as_of, archives) if archives else {"quality": "unchecked", "snapshot": None}
    refused = snapshot["quality"] == "refused"
    results = [combine_gene(h, () if refused else genes[h], tables) for h in sorted(genes)]
    return {"genes": results, "snapshot": snapshot, "as_of": as_of, "risk_ledger": risk_ledger("4e"), "notice": RUO_NOTICE}
