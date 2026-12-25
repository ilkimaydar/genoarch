"""Measured actives (S11 M1, backlog B3 filters and B5 aggregation): row filters, the independence unit, per-compound summaries and the noise baseline.

The filters keep a row only if it is a "=" measurement with a pChEMBL value at or above theta, carries no validity flag, is not a potential duplicate, is not
variant-specific, comes from a lane that is on, and its document is dated before the as-of year (year granularity, conservative: a document year at or
after the year of the as-of date is excluded, as in the reference script of S11_examples). Rows of one document and compound collapse to one median
(first per assay, then per document); the document, not the row, is the unit that is counted.
"""

import math
from collections import defaultdict
from statistics import median
from typing import Dict, List, Optional, Sequence, Tuple

from . import vocab
from .documents import resolve_document_keys, row_id
from .models import Activity, ActivityRow, Evidence, Excluded, S11Params

HUMAN_ORGANISMS = ("Homo sapiens", "human")


def phi(x: float) -> float:
    """The standard normal distribution function."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def noise_floor(median_pchembl: float, n_documents: int, theta: float = vocab.THETA_DEFAULT, sigma: float = vocab.SIGMA_PKI) -> float:
    """S11 section 5 baseline: Phi((median - theta) / (sigma / sqrt(n))). A stand-in for the isotonic `p_repro`, which needs ChEMBL release archives.

    It is not a probability of benefit and not calibrated. sigma is Kramer12's 0.54 pKi (my pick); the spec's section 5 inflates IC50 by 1.25 fold,
    while the worked example of section 2 does not (SYN-D, an IC50 row, reads 0.54): the default follows the worked example and `sigma` can be passed.
    """
    if n_documents < 1:
        raise ValueError("n_documents must be at least 1")
    if sigma <= 0:
        raise ValueError("sigma must be positive")
    return phi((median_pchembl - theta) / (sigma / math.sqrt(n_documents)))


def effective_licence_class(row: ActivityRow, chembl_doc_keys: frozenset, doc_key: str) -> str:
    """The class a row is treated as (S11 section 3): a BindingDB row whose document ChEMBL also holds, or that is ChEMBL-derived, is class C; a
    PubChem-derived BindingDB row names no licence and is class D. Otherwise the class the row carries. It only ever moves towards the stricter class."""
    cls = row.licence_class
    if row.source == "bindingdb":
        if row.provenance == "chembl_derived" or doc_key in chembl_doc_keys:
            cls = "C" if cls in ("A", "B") else cls
        if row.provenance == "pubchem_derived":
            cls = "D"
    return cls


def is_human_system(row: ActivityRow) -> Optional[bool]:
    """True or False when the organism is stated, None when it is not."""
    if row.organism is None:
        return None
    return row.organism in HUMAN_ORGANISMS


def filter_rows(
    rows: Sequence[ActivityRow], params: S11Params, *, share_alike_on: bool, as_of: Optional[str]
) -> Tuple[List[Tuple[ActivityRow, str, str]], List[Excluded]]:
    """Apply the M1 filters. Returns the kept rows as (row, document key, effective class) and the excluded rows with the first reason that applies.

    Reason order (the first match wins): lane_off_licence, class_d_restricted, lane_off_param, not_a_measurement, validity_flag, potential_duplicate,
    after_asof, variant_specific, non_human_system (only with `human_only`), below_theta.
    """
    keys = resolve_document_keys(rows)
    chembl_doc_keys = frozenset(keys[row_id(r)] for r in rows if r.source == "chembl")
    asof_year = int(as_of[:4]) if as_of else None
    kept: List[Tuple[ActivityRow, str, str]] = []
    excluded: List[Excluded] = []
    for row in sorted(rows, key=row_id):
        doc_key = keys[row_id(row)]
        cls = effective_licence_class(row, chembl_doc_keys, doc_key)
        why: Optional[str] = None
        if cls == "C" and not share_alike_on:
            why = "lane_off_licence"
        elif cls == "D":
            why = "class_d_restricted"
        elif row.source == "pubchem" and not params.pubchem:
            why = "lane_off_param"
        elif row.relation != "=" or row.pchembl is None:
            why = "not_a_measurement"
        elif row.validity_flag in vocab.VALIDITY_FLAGS:
            why = "validity_flag"
        elif row.potential_duplicate:
            why = "potential_duplicate"
        elif asof_year is not None and row.year >= asof_year:
            why = "after_asof"
        elif row.variant:
            why = "variant_specific"
        elif params.human_only and is_human_system(row) is False:
            why = "non_human_system"
        elif row.pchembl < params.theta:
            why = "below_theta"
        if why:
            excluded.append(Excluded(ref=row_id(row), compound=row.compound, why=why))
        else:
            kept.append((row, doc_key, cls))
    return kept, excluded


def _mad(values: Sequence[float], centre: float) -> float:
    return median(abs(v - centre) for v in values)


def summarise(
    rows: Sequence[Tuple[ActivityRow, str, str]], *, theta: float = vocab.THETA_DEFAULT, sigma: float = vocab.SIGMA_PKI
) -> Tuple[Activity, List[Evidence]]:
    """One compound's rows (already filtered) to its activity block and its evidence list.

    Rows of one document and one assay give one median; the assay medians of one document give the document value; the median of the document values is
    the summary. MAD is None below two documents (the SB10 12b rule, applied here too: one document has no spread to report).
    """
    if not rows:
        raise ValueError("no rows to summarise")
    by_doc_assay: Dict[Tuple[str, str], List[float]] = defaultdict(list)
    for row, doc_key, _cls in rows:
        by_doc_assay[(doc_key, row.assay)].append(float(row.pchembl))  # type: ignore[arg-type]  # filtered: pchembl is not None
    by_doc: Dict[str, List[float]] = defaultdict(list)
    for (doc_key, _assay), values in sorted(by_doc_assay.items()):
        by_doc[doc_key].append(median(values))
    per_doc = [median(values) for _key, values in sorted(by_doc.items())]
    n = len(per_doc)
    centre = median(per_doc)
    formats = sorted({row.bao_format for row, _k, _c in rows if row.bao_format})
    flags = sorted({"non_human_system" for row, _k, _c in rows if is_human_system(row) is False})
    activity = Activity(
        n_independent_documents=n,
        median_pchembl=round(centre, 2),
        mad=round(_mad(per_doc, centre), 2) if n >= 2 else None,
        formats=formats,
        earliest_year=min(row.year for row, _k, _c in rows),
        flags=flags,
        p_repro=None,
        p_noise=round(noise_floor(centre, n, theta, sigma), 3),
    )
    evidence = [
        Evidence(source=row.source, ref=row.ref, doc_key=doc_key, year=row.year, licence_class=cls, pin=row.pin)  # type: ignore[arg-type]
        for row, doc_key, cls in sorted(rows, key=lambda t: (t[1], row_id(t[0])))
    ]
    return activity, evidence


def collapsed_row_count(rows: Sequence[Tuple[ActivityRow, str, str]]) -> int:
    """Rows beyond one per compound and document (the `duplicate_rows_collapsed` statistic of the reference script)."""
    groups = {(row.compound, doc_key) for row, doc_key, _cls in rows}
    return len(rows) - len(groups)
