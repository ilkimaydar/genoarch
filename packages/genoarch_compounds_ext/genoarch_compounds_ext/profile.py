"""12b selectivity and off-target profile: the per-compound ChEMBL reader and the assembly (SB10-10 and SB10-11; SB10 section 4, "12b").

What a retrieved compound has been measured against, as values with documents and a typed "not measured" state. It never says that a compound is selective,
never says inactive, never sums rows, and sorts targets by symbol, not by any gap. All data come from rows that a caller passes in (an `integration shim` for
the ChEMBL activity, target and document tables; field names follow the SB10 example input and are UNVERIFIED against the live tables). No service is called.

Steps for one compound (SB10 section 4):
1. Rows are kept or counted out by kind: after the as-of year, duplicate, validity-flagged (the four flags of S11 M1), non-human, cell-line or unchecked target,
   other non-single-protein target. Excluded rows are counted, never shown.
2. ChEMBL targets that share a UniProt accession are collapsed. Variant-assay rows never enter the values: a target with only such rows is `VARIANT_ONLY`.
3. The document is the unit (DOI, else PMID, else ChEMBL document). Per target and standard type: documents, median of per-document medians, MAD, formats,
   earliest year. A `>` row has no pChEMBL and stays as `TESTED_WEAKER_THAN` with its relation and value.
4. A paired gap exists only where one document and one assay format report the same standard type for the index target and for the other target.
5. A compound with no row on any other target gets the abstention `NO_MEASURED_PROFILE`; a blank is never a finding.

The ChEMBL-derived rows exist only in the share-alike panel (decision OD-017 and S11-D1, default off): with the panel off the output is the abstention
`NOT_ASSESSED_LICENCE`, with no ChEMBL-derived field. The compound ids come from the working set of the admission gate, never from the data.
"""

import re
from datetime import date
from statistics import median
from typing import Any, Dict, List, Literal, Mapping, Optional, Sequence, Tuple

from genoarch_compounds.documents import document_key
from genoarch_compounds.models import DocumentRef
from pydantic import BaseModel, ConfigDict, Field

from . import contract, registry, vocab
from .defaults import DEFAULTS, Settings, assumption_rows, require_built
from .guard import assert_valid

_ID = r"^[A-Za-z0-9][A-Za-z0-9_.:/#-]{0,127}$"
ROW_TYPES = vocab.STANDARD_TYPES


class _Shim(BaseModel):
    """Integration shim base: reads the fields it names, ignores the rest, and never repeats an input value in an error."""

    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)


class TargetRecord(_Shim):
    """One ChEMBL target: its UniProt accession (None when unmapped), symbol, organism and ChEMBL target type string."""

    uniprot: Optional[str] = Field(default=None, pattern=_ID)
    symbol: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")
    organism: Optional[str] = None
    type: str = Field(pattern=r"^[A-Z][A-Z -]{2,40}$")


class DocumentRecord(_Shim):
    """One document: its year and, when the key is not given directly, its DOI, PMID or ChEMBL document id."""

    year: int = Field(ge=1900, le=2200)
    doi: Optional[str] = Field(default=None, pattern=r"^10\.[0-9]{4,9}/\S+$")
    pmid: Optional[str] = Field(default=None, pattern=r"^[0-9]{1,9}$")
    chembl_document: Optional[str] = Field(default=None, pattern=r"^(CHEMBL[0-9]+|SYN-[A-Z0-9-]+)$")


class ProfileRow(_Shim):
    """One activity row of a compound. `relation` is `=` or `>`; a `<` row is NOT BUILT (the spec gives no status word for it, UNVERIFIED)."""

    row: str = Field(pattern=_ID)
    target: str = Field(pattern=_ID)
    doc: str = Field(pattern=_ID)
    type: Literal["Ki", "Kd", "IC50", "EC50"]
    relation: Literal["=", ">"]
    value_nM: float = Field(gt=0)
    pchembl: Optional[float] = Field(default=None, ge=0.0, le=14.0)
    format: str = Field(pattern=r"^[A-Za-z0-9_ -]{1,64}$")
    variant: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9_.*>-]{1,32}$")
    validity: Optional[str] = None
    dup: bool = False


class IndexTargetIn(_Shim):
    """The index target: the gene that S09 and S11 worked on, by UniProt accession and symbol."""

    uniprot: str = Field(pattern=_ID)
    symbol: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")


class ProfileInput(_Shim):
    """Everything the reader needs: the release pin, the retrieval date, the index target, the target and document tables and the rows per compound."""

    release_pin: str = Field(pattern=_ID)
    retrieved: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    index_target: IndexTargetIn
    targets: Dict[str, TargetRecord]
    documents: Dict[str, DocumentRecord]
    activities: Dict[str, List[ProfileRow]]


class ProfileError(ValueError):
    """An input the reader cannot use. The message names the rule and never repeats a value."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


_AS_OF = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _as_of_year(as_of: Any) -> Optional[int]:
    """The year of an as-of date, None when there is none. Anything else than a calendar date written YYYY-MM-DD is refused with the closed code
    `AS_OF_NOT_A_DATE`, which never repeats the value (VER22-019)."""
    if not as_of:
        return None
    if not isinstance(as_of, str) or not _AS_OF.fullmatch(as_of):
        raise ProfileError("AS_OF_NOT_A_DATE")
    try:
        date(int(as_of[:4]), int(as_of[5:7]), int(as_of[8:10]))
    except ValueError:
        raise ProfileError("AS_OF_NOT_A_DATE") from None
    return int(as_of[:4])


def doc_key_of(doc_id: str, record: DocumentRecord) -> str:
    """The independence key of a document: DOI, else PMID, else ChEMBL document (the function of `genoarch_compounds`); the table key when none is given."""
    if record.doi or record.pmid or record.chembl_document:
        return document_key(DocumentRef(doi=record.doi, pmid=record.pmid, chembl_document=record.chembl_document))
    return doc_id


def _round(value: float) -> float:
    return round(value, vocab.PCHEMBL_DECIMALS)


def _num(value: float) -> Any:
    """A whole number prints as an integer so a censored value reads 10000 and not 10000.0 (the reference outputs of SB10_examples)."""
    return int(value) if float(value).is_integer() else value


def by_type_block(rows: Sequence[Tuple[ProfileRow, str, int]], mad_min: int = vocab.MAD_MIN_DOCUMENTS) -> List[Dict[str, Any]]:
    """The per-type blocks of rows given as (row, document key, year): documents are the unit, `=` rows with a pChEMBL give the values, others stay censored."""
    blocks = []
    for typ in ROW_TYPES:
        sel = [item for item in rows if item[0].type == typ]
        if not sel:
            continue
        per_doc: Dict[str, List[float]] = {}
        for row, key, _year in sel:
            if row.relation == "=" and row.pchembl is not None:
                per_doc.setdefault(key, []).append(row.pchembl)
        medians = [median(values) for values in per_doc.values()]
        n = len(medians)
        mid = _round(median(medians)) if n else None
        spread = _round(median(abs(v - median(medians)) for v in medians)) if n >= mad_min else None
        censored = sorted(
            ({"relation": r.relation, "value_nM": _num(r.value_nM), "doc_key": key} for r, key, _y in sel if r.relation != "="),
            key=lambda c: (c["doc_key"], c["value_nM"]),
        )
        blocks.append(
            {
                "type": typ,
                "n_independent_documents": n,
                "median_pchembl": mid,
                "mad": spread,
                "formats": sorted({r.format for r, _k, _y in sel}),
                "earliest_year": min(year for _r, _k, year in sel),
                "censored": censored,
            }
        )
    return blocks


def _doc_format_medians(rows: Sequence[Tuple[ProfileRow, str, int]], typ: str) -> Dict[Tuple[str, str], float]:
    cells: Dict[Tuple[str, str], List[float]] = {}
    for row, key, _year in rows:
        if row.type == typ and row.relation == "=" and row.pchembl is not None:
            cells.setdefault((key, row.format), []).append(row.pchembl)
    return {cell: median(values) for cell, values in cells.items()}


def paired_gaps(index_rows: Sequence[Tuple[ProfileRow, str, int]], other_rows: Sequence[Tuple[ProfileRow, str, int]]) -> List[Dict[str, Any]]:
    """Gaps only where one document and one assay format give the same standard type for both targets (SB10 section 4, "Paired gap"). No index, no composite."""
    gaps = []
    for typ in ROW_TYPES:
        mine, theirs = _doc_format_medians(index_rows, typ), _doc_format_medians(other_rows, typ)
        for cell in sorted(set(mine) & set(theirs)):
            gaps.append(
                {
                    "type": typ,
                    "doc_key": cell[0],
                    "format": cell[1],
                    "index_pchembl": _round(mine[cell]),
                    "this_pchembl": _round(theirs[cell]),
                    "diff": _round(mine[cell] - theirs[cell]),
                }
            )
    return gaps


def _classify(row: ProfileRow, target: TargetRecord, year: int, as_of_year: Optional[int]) -> Optional[str]:
    """The exclusion kind of a row, or None when it is kept. The order is the order of the reference outputs of SB10_examples."""
    if as_of_year is not None and year > as_of_year:
        # SB10 section 6: the current release filtered by document_year (approximate, never exact); the cut rule is the reference engine's
        return "after_cutoff"
    if row.dup:
        return "duplicate_rows"
    if row.validity:
        return "validity_flagged"
    if target.organism != vocab.HUMAN_ORGANISM:
        return "non_human"
    if target.type in vocab.CELL_OR_UNCHECKED_TARGETS:
        return "cell_or_unchecked"
    if target.type != vocab.SINGLE_PROTEIN or not target.uniprot:
        return "non_single_protein"
    return None


def profile_compound(
    compound: str,
    rows: Sequence[ProfileRow],
    inp: ProfileInput,
    *,
    as_of_year: Optional[int],
    as_of_date: Optional[str],
    retrieved: str,
    mad_min: int = vocab.MAD_MIN_DOCUMENTS,
) -> Dict[str, Any]:
    """One profile entry (see the module text). Raises ProfileError when a row names a target or document that the tables do not hold."""
    excluded = {kind: 0 for kind in vocab.EXCLUDED_KINDS}
    kept: List[Tuple[ProfileRow, str, int, TargetRecord]] = []
    for row in rows:
        if row.target not in inp.targets or row.doc not in inp.documents:
            raise ProfileError("ROW_REFERENCE_MISSING")
        target, doc = inp.targets[row.target], inp.documents[row.doc]
        kind = _classify(row, target, doc.year, as_of_year)
        if kind:
            excluded[kind] += 1
        else:
            kept.append((row, doc_key_of(row.doc, doc), doc.year, target))
    by_uniprot: Dict[str, List[Tuple[ProfileRow, str, int, TargetRecord]]] = {}
    for item in kept:
        by_uniprot.setdefault(item[3].uniprot or "", []).append(item)
    index_uniprot = inp.index_target.uniprot
    index_rows = [(r, k, y) for r, k, y, _t in by_uniprot.get(index_uniprot, []) if not r.variant]
    entry: Dict[str, Any] = {
        "compound": {"parent_chembl": compound},
        "index_target": {"uniprot": index_uniprot, "symbol": inp.index_target.symbol, "by_type": by_type_block(index_rows, mad_min)},
        "excluded": excluded,
        "targets": [],
        "abstentions": [],
    }
    others = sorted((u for u in by_uniprot if u != index_uniprot), key=lambda u: (by_uniprot[u][0][3].symbol, u))
    for uniprot in others:
        group = by_uniprot[uniprot]
        plain = [(r, k, y) for r, k, y, _t in group if not r.variant]
        flags: List[str] = []
        if plain:
            blocks = by_type_block(plain, mad_min)
            status = "MEASURED" if any(b["n_independent_documents"] >= 1 for b in blocks) else "TESTED_WEAKER_THAN"
            if len(plain) != len(group):
                flags.append("variant_rows_not_counted")
        else:
            blocks, status = [], "VARIANT_ONLY"
            flags.append("variant_assay_only")
        seen, evidence = set(), []
        for row, key, year, _t in sorted(group, key=lambda item: (item[2], item[1], item[0].row)):
            if key not in seen:
                seen.add(key)
                evidence.append({"source": "chembl", "ref": row.row, "doc_key": key, "year": year, "licence_class": "C", "pin": inp.release_pin})
        entry["targets"].append(
            {
                "uniprot": uniprot,
                "symbol": group[0][3].symbol,
                "chembl_targets": sorted({r.target for r, _k, _y, _t in group}),
                "status": status,
                "by_type": blocks,
                "paired_gaps": paired_gaps(index_rows, plain),
                "flags": flags,
                "evidence": evidence,
            }
        )
    if not entry["targets"]:
        entry["abstentions"].append(
            registry.abstention12(
                "NO_MEASURED_PROFILE", "compound", compound=compound, symbol=inp.index_target.symbol, sources="ChEMBL", date=as_of_date or retrieved
            )
        )
    return entry


def build_profile(
    inp: ProfileInput,
    working_set: Sequence[str],
    *,
    settings: Settings = DEFAULTS,
    as_of: Optional[str] = None,
    retrieved: Optional[str] = None,
    mad_min_documents: int = vocab.MAD_MIN_DOCUMENTS,
    panel: Optional[Any] = None,
) -> Dict[str, Any]:
    """The 12b output (SB10 section 2 `Out12b`) for the compounds of the admission working set, as a validated dictionary.

    With the share-alike panel off (decision S11-D1 and OD-017, default off) the output is the abstention `NOT_ASSESSED_LICENCE` and holds no
    ChEMBL-derived field.
    `panel` is an optional safety panel (SB10-13); it is read only when `settings.safety_panel` is `curated`.
    """
    require_built(settings)
    as_of_year = _as_of_year(as_of)
    retrieved = retrieved or inp.retrieved
    if not retrieved:
        raise ProfileError("RETRIEVED_MISSING")
    out: Dict[str, Any] = {
        "stage": vocab.STAGE_PROFILE,
        "verdict": "profiled",
        "notice": registry.notice_for("12b"),
        "asof": {"mode": "approximate", "date": as_of} if as_of else {"mode": "none"},
        "abstentions": [],
        "resources": [{"name": "chembl", "version": inp.release_pin, "retrieved": retrieved, "licence_class": "C"}],
        "risk_ledger": {"stage": vocab.STAGE_PROFILE, "guarantee": "none", "alpha_spent": None},
        "lane": "share_alike_panel" if settings.share_alike_panel else "OFF_LICENCE",
        "compounds": [],
        "default_assumed": assumption_rows(settings, ("share_alike_panel", "parent_release", "safety_panel", "panel_signoff")),
    }
    if not settings.share_alike_panel:
        out["verdict"] = "abstained"
        out["abstentions"].append(registry.abstention12("NOT_ASSESSED_LICENCE", "target"))
        assert_valid("12b", out)
        return out
    if not working_set:
        # an empty set would read as a finished profile with nothing measured (VER22-018); the licence abstention above stays first
        raise ProfileError("WORKING_SET_EMPTY")
    entries = [
        profile_compound(c, inp.activities.get(c, []), inp, as_of_year=as_of_year, as_of_date=as_of, retrieved=retrieved, mad_min=mad_min_documents)
        for c in sorted(set(working_set))
    ]
    if panel is not None and settings.safety_panel == "curated":
        from .panel import apply_panel

        entries = [apply_panel(entry, panel, inp.targets) for entry in entries]
    if entries and not any(entry["targets"] for entry in entries):
        out["verdict"] = "abstained"
        out["abstentions"] = [a for entry in entries for a in entry["abstentions"]]
    else:
        out["compounds"] = entries
    assert_valid("12b", out)
    return out


def validate_input(doc: Mapping[str, Any]) -> ProfileInput:
    """Validate an input document; a failure never repeats a value (the models hide inputs in errors)."""
    return ProfileInput.model_validate(dict(doc))


def model_of(out: Dict[str, Any]) -> contract.Out12b:
    """The typed model of a built output (a second check of shape for callers that want the object)."""
    return contract.Out12b.model_validate(out)
