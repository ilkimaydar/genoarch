"""SB5-01: the 5a annotation sidecar, built from the text of a pinned `phenotype.hpoa` (header-driven) under decisions SB5-D1 and SB5-D8.

Per disease the sidecar keeps every non-NOT phenotype row with its source database, evidence code, onset, reference and raw frequency (SB5 section 4,
5a item 1), and
lists NOT rows as annotated-absent, never counted (item 2). It is a second artefact: the S01 index is untouched (SB5-D8, structural default).

Decision SB5-D1 (flag LICENCE and OWNER; the HPO licence page was not read, so `licence_status` is UNVERIFIED): IEA rows are kept in a local sidecar,
where 5a labels them by
evidence code, and left out of a hosted or exported one. The spec's pilot figures for what that costs (median distinct OMIM terms 12 to 9, diseases
under five terms 24.2
percent to 33.9 percent) are measured on the real file; `iea_effect` computes the same two quantities on whatever sidecar it is given.

The text comes from the caller (a pinned file read elsewhere, a fixture in the tests); this module opens no file. The column names are those the SB5
pilot printed from the
pinned file (`database_id`, `disease_name`, `qualifier`, `hpo_id`, `reference`, `evidence`, `onset`, `frequency`, `sex`, `modifier`, `aspect`,
`biocuration`); the parser reads
the header line of the text it is given and needs only the eight it uses. Not built: the Orphadata product 4 parser (its XML format, and the new
format of the December 2026
release, are not read: UNVERIFIED), disease-level onset from the clinical-course aspect, and the browser shards.
"""

from __future__ import annotations

import re
import statistics
from collections.abc import Mapping, Sequence
from typing import Any, Literal, Optional

from genoarch_reconcile.models_sb5 import AnnRow

from ._base import SYNTHETIC_NOTICE, Short, Strict
from .defaults import DEFAULT_SETTINGS, ExtSettings, assumed_all

REQUIRED_COLUMNS = ("database_id", "qualifier", "hpo_id", "reference", "evidence", "onset", "frequency", "aspect")
SOURCES = ("OMIM", "ORPHA", "DECIPHER")  # the three database prefixes the pilot printed for phenotype rows
EVIDENCE = ("IEA", "PCS", "TAS")  # the three evidence codes the pilot printed
ATTRIBUTION = (
    "Human Phenotype Ontology consortium and Köhler 2014, as S05 section 3 names them; release date shown; files and relations not altered; "
    "licence terms UNVERIFIED"
)
_HPO = re.compile(r"^HP:[0-9]{7}$")
_DISEASE = re.compile(r"^(OMIM|ORPHA|DECIPHER):\d+$")


class HpoaError(ValueError):
    """The text is not a usable annotation table. The message names columns or counts, never row content."""


def parse_hpoa(text: str) -> list[dict[str, str]]:
    """Rows of the table as dictionaries keyed by the header line. Lines that start with `#` and the synthetic notice line are skipped; a row with the
    wrong number of
    fields is not returned (the caller sees the count through `build_sidecar`)."""
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#") and ln.strip() != SYNTHETIC_NOTICE]
    if not lines:
        raise HpoaError("the table has no header line")
    header = lines[0].split("\t")
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise HpoaError("the header lacks the columns: " + ", ".join(missing))
    rows = []
    for ln in lines[1:]:
        fields = ln.split("\t")
        if len(fields) == len(header):
            rows.append(dict(zip(header, fields)))
        else:
            rows.append({"__malformed__": "1"})
    return rows


class Sidecar(Strict):
    annotation_release: Short
    source_sha256: Optional[str] = None
    hosted: bool
    iea_policy_applied: str
    diseases: dict[str, list[AnnRow]]
    annotated_absent: dict[str, list[str]]
    counts: dict[str, int]
    attribution: str = ATTRIBUTION
    licence_status: str = "UNVERIFIED"
    flags: list[str] = []
    default_assumed: list[dict[str, Any]]
    research_use_only: Literal[True] = True


def build_sidecar(
    rows: Sequence[Mapping[str, str]],
    *,
    annotation_release: str,
    hosted: bool = False,
    source_sha256: Optional[str] = None,
    settings: ExtSettings = DEFAULT_SETTINGS,
) -> Sidecar:
    """The sidecar of one pinned table. Phenotype rows (aspect P) only; NOT rows go to `annotated_absent`; rows with an unknown source prefix,
    evidence code, term id or
    disease id are dropped and counted (`dropped_*` in `counts`), never repaired. The IEA policy of D1 for this copy (hosted or local) decides whether
    IEA rows stay."""
    policy = settings.iea_policy_hosted if hosted else settings.iea_policy_local
    diseases: dict[str, list[AnnRow]] = {}
    absent: dict[str, list[str]] = {}
    counts = {
        "rows_read": 0,
        "phenotype_rows": 0,
        "kept": 0,
        "not_rows": 0,
        "iea_rows_dropped": 0,
        "dropped_malformed": 0,
        "dropped_unknown_source": 0,
        "dropped_unknown_evidence": 0,
        "dropped_bad_term": 0,
        "other_aspects_skipped": 0,
    }
    seen: set[tuple[str, ...]] = set()
    for r in rows:
        counts["rows_read"] += 1
        if "__malformed__" in r:
            counts["dropped_malformed"] += 1
            continue
        if r["aspect"] != "P":
            counts["other_aspects_skipped"] += 1
            continue
        counts["phenotype_rows"] += 1
        disease = r["database_id"].strip()
        if not _DISEASE.match(disease):
            counts["dropped_unknown_source"] += 1
            continue
        if not _HPO.match(r["hpo_id"].strip()):
            counts["dropped_bad_term"] += 1
            continue
        if r["qualifier"].strip() == "NOT":
            absent.setdefault(disease, []).append(r["hpo_id"].strip())
            counts["not_rows"] += 1
            continue
        if r["evidence"].strip() not in EVIDENCE:
            counts["dropped_unknown_evidence"] += 1
            continue
        if r["evidence"].strip() == "IEA" and policy == "exclude":
            counts["iea_rows_dropped"] += 1
            continue
        onset = r["onset"].strip()
        row = AnnRow(
            source_db=disease.split(":")[0],
            hpo_id=r["hpo_id"].strip(),
            qualifier="",
            evidence=r["evidence"].strip(),
            frequency=r["frequency"].strip(),
            onset=onset if _HPO.match(onset) else None,
            reference=r["reference"].strip(),
        )
        fingerprint = (disease, row.hpo_id, row.evidence, row.frequency, row.reference)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        diseases.setdefault(disease, []).append(row)
        counts["kept"] += 1
    flags = [f"DROPPED:{k.removeprefix('dropped_')}" for k, v in counts.items() if k.startswith("dropped_") and v]
    return Sidecar(
        annotation_release=annotation_release,
        source_sha256=source_sha256,
        hosted=hosted,
        iea_policy_applied=policy,
        diseases={k: diseases[k] for k in sorted(diseases)},
        annotated_absent={k: sorted(set(absent[k])) for k in sorted(absent)},
        counts=counts,
        flags=flags,
        default_assumed=assumed_all(("SB5-D1", "SB5-D8"), settings),
    )


def rows_for_sources(sidecar: Sidecar, source_ids: Sequence[str]) -> list[AnnRow]:
    """The union of the rows of every source id of a hypothesis (S05 `source_ids`, MONDO-merged: OMIM, ORPHA and DECIPHER rows; SB5 section 4, 5a item
    2), in id order. An id the
    sidecar does not hold contributes nothing. The result is what `S5aInput.annotations` takes."""
    out: list[AnnRow] = []
    for sid in sorted(set(source_ids)):
        out.extend(sidecar.diseases.get(sid, []))
    return out


def iea_effect(sidecar: Sidecar, min_terms: int = 5) -> dict[str, dict[str, Optional[float]]]:
    """What leaving IEA rows out does, per source database, for a sidecar that still holds them: the median number of distinct terms and the share of
    diseases under
    `min_terms` distinct terms, with and without IEA rows. Diseases with no row left count as zero terms. It is the spec's pilot measure on the data
    it is given."""
    out: dict[str, dict[str, Optional[float]]] = {}
    for source in SOURCES:
        ids = [d for d in sidecar.diseases if d.startswith(source + ":")]
        if not ids:
            continue
        with_iea = [len({r.hpo_id for r in sidecar.diseases[d]}) for d in ids]
        without = [len({r.hpo_id for r in sidecar.diseases[d] if r.evidence != "IEA"}) for d in ids]
        out[source] = {
            "n_diseases": float(len(ids)),
            "median_with_iea": float(statistics.median(with_iea)),
            "median_without_iea": float(statistics.median(without)),
            "share_below_min_with_iea": round(sum(n < min_terms for n in with_iea) / len(ids), 4),
            "share_below_min_without_iea": round(sum(n < min_terms for n in without) / len(ids), 4),
        }
    return out


__all__ = ["ATTRIBUTION", "EVIDENCE", "HpoaError", "REQUIRED_COLUMNS", "SOURCES", "Sidecar", "build_sidecar", "iea_effect", "parse_hpoa", "rows_for_sources"]
