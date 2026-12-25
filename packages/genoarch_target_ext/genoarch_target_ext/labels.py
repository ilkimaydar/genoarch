"""S09 backlog B8: label sets and family-disjoint, time-split folds (offline, SYNTHETIC fixtures only).

S09 section 5 calibrates tier 3 on gene-disease mechanism labels from G2P snapshots, on ClinGen haploinsufficiency scores (3 against 30 and 40, an
independent label) and on the Badonyi and Marsh sets, with folds that are gene-family-disjoint (family is the exchangeable unit) and split in time by
snapshot. The terms of all three sources are unread (LICENCE flag: LIC-G2P, LIC-CLINGEN, LIC-BADONYI-MARSH), so this module reads label records from a
SYNTHETIC fixture only and refuses any file without the exact SYNTHETIC notice. Nothing here fetches a label set.

No randomness: folds come from a fixed greedy rule, so the same records always give the same bytes. A record without a family cannot be placed without
risking leakage, so it is quarantined and counted, never guessed.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from genoarch_schema import sha256_hex
from genoarch_target import vocab

from .defaults import UNVERIFIED_READINGS

SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
SOURCES = {"g2p": "LIC-G2P", "clingen": "LIC-CLINGEN", "badonyi_marsh": "LIC-BADONYI-MARSH"}
HI_LABEL = {3: "sufficient", 30: "recessive_gene", 40: "unlikely"}  # S09 section 3 (Thaxton22 as the spec cites it); other scores give no label
HI_POSITIVE = (3,)
HI_NEGATIVE = (30, 40)
AT2_MIN_GENES = 50  # S09 section 8, AT2: a class with at least 50 held-out genes is checked for coverage
NOVEL_MASKS = tuple(vocab.NOVEL_GENE_MASKS)


class LabelFileError(ValueError):
    """A label file was refused (no SYNTHETIC notice, a malformed record). The message names the rule and the record index, never a value."""


@dataclass(frozen=True)
class LabelRecord:
    """One gene-disease label at gene-disease level (never variant level), with the family the fold rule needs."""

    gene: str
    disease: str
    source: str
    snapshot: str
    family: str | None
    mechanism: str | None = None
    hi_score: int | None = None

    def hi_label(self) -> str | None:
        """The haploinsufficiency label from the ClinGen score (3, 30, 40), None for any other score."""
        return HI_LABEL.get(self.hi_score) if self.hi_score is not None else None


def _check_date(text: Any, index: int) -> str:
    try:
        date.fromisoformat(str(text))
    except ValueError:
        raise LabelFileError(f"record {index}: snapshot must be YYYY-MM-DD") from None
    return str(text)


def parse_records(payload: Mapping[str, Any]) -> list[LabelRecord]:
    """Records from a decoded label file. The notice must be exact; every record is checked; errors never repeat a value."""
    if payload.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise LabelFileError("a label file must carry the exact synthetic_notice; real label sets are not read here (terms unread)")
    out: list[LabelRecord] = []
    for index, raw in enumerate(payload.get("records", [])):
        if not isinstance(raw, Mapping):
            raise LabelFileError(f"record {index}: not an object")
        unknown = set(raw) - {"gene", "disease", "source", "snapshot", "family", "mechanism", "hi_score"}
        if unknown:
            raise LabelFileError(f"record {index}: unknown field")
        if raw.get("source") not in SOURCES:
            raise LabelFileError(f"record {index}: source must be one of {sorted(SOURCES)}")
        if raw.get("mechanism") is not None and raw["mechanism"] not in vocab.CLASSES:
            raise LabelFileError(f"record {index}: mechanism must be one of {list(vocab.CLASSES)} or null")
        score = raw.get("hi_score")
        if score is not None and score not in vocab.SCORE_STATE:
            raise LabelFileError(f"record {index}: hi_score is not a ClinGen dosage score")
        for field in ("gene", "disease"):
            if not isinstance(raw.get(field), str) or not raw[field]:
                raise LabelFileError(f"record {index}: {field} is required")
        out.append(
            LabelRecord(
                gene=raw["gene"],
                disease=raw["disease"],
                source=raw["source"],
                snapshot=_check_date(raw.get("snapshot"), index),
                family=raw.get("family") or None,
                mechanism=raw.get("mechanism"),
                hi_score=score,
            )
        )
    return out


def load_records(text: str) -> list[LabelRecord]:
    """Records from the text of a JSON label file."""
    try:
        payload = json.loads(text)
    except ValueError:
        raise LabelFileError("the label file is not valid JSON") from None
    if not isinstance(payload, Mapping):
        raise LabelFileError("the label file must be a JSON object")
    return parse_records(payload)


def licence_readings(records: Iterable[LabelRecord]) -> list[dict[str, str]]:
    """The open licence readings behind the sources present (all UNVERIFIED), for the report and the tracker."""
    ids = sorted({SOURCES[r.source] for r in records})
    return [{"reading": rid, "status": "UNVERIFIED", "text": UNVERIFIED_READINGS[rid]} for rid in ids]


def label_conflicts(records: Sequence[LabelRecord]) -> list[dict[str, Any]]:
    """Gene-disease pairs on which sources give different mechanism labels; such pairs are held out of calibration labels, not resolved by a vote."""
    by_pair: dict[tuple[str, str], set[str]] = defaultdict(set)
    for r in records:
        if r.mechanism is not None:
            by_pair[(r.gene, r.disease)].add(r.mechanism)
    return [{"gene": g, "disease": d, "mechanisms": sorted(m, key=vocab.CLASSES.index)} for (g, d), m in sorted(by_pair.items()) if len(m) > 1]


# ---- families: the exchangeable unit ---------------------------------------------------------------------------------------------------------------


def merged_families(records: Sequence[LabelRecord]) -> dict[str, str]:
    """Gene -> merged family id. A gene listed under two families joins them (union-find, smallest id is the root), so no gene can sit in two folds."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    gene_family: dict[str, str] = {}
    for r in sorted(records, key=lambda r: (r.gene, r.family or "")):
        if r.family is None:
            continue
        find(r.family)
        if r.gene in gene_family:
            a, b = find(gene_family[r.gene]), find(r.family)
            if a != b:
                parent[max(a, b)] = min(a, b)
        else:
            gene_family[r.gene] = r.family
    return {gene: find(fam) for gene, fam in gene_family.items()}


def split_missing_family(records: Sequence[LabelRecord]) -> tuple[list[LabelRecord], list[LabelRecord]]:
    """(records with a family, records without one). The second list is quarantined: family-disjointness cannot be shown for it."""
    have = [r for r in records if r.family is not None]
    return have, [r for r in records if r.family is None]


def family_disjoint_folds(records: Sequence[LabelRecord], n_folds: int = 5) -> dict[str, Any]:
    """Assign whole families to folds with a fixed greedy rule: families by size (largest first, then id), each to the currently smallest fold (lowest index
    on a tie). Returns folds (records as dicts), quarantined records and the counts. Raises ValueError for fewer than two folds."""
    if n_folds < 2:
        raise ValueError("at least two folds are needed")
    have, missing = split_missing_family(records)
    fam_of_gene = merged_families(have)
    groups: dict[str, list[LabelRecord]] = defaultdict(list)
    for r in have:
        groups[fam_of_gene[r.gene]].append(r)
    sizes = [0] * n_folds
    folds: list[list[LabelRecord]] = [[] for _ in range(n_folds)]
    fold_of_family: dict[str, int] = {}
    for fam in sorted(groups, key=lambda f: (-len(groups[f]), f)):
        target = min(range(n_folds), key=lambda i: (sizes[i], i))
        fold_of_family[fam] = target
        folds[target].extend(sorted(groups[fam], key=lambda r: (r.gene, r.disease, r.source, r.snapshot)))
        sizes[target] += len(groups[fam])
    return {
        "n_folds": n_folds,
        "fold_of_family": dict(sorted(fold_of_family.items())),
        "folds": [[asdict(r) for r in fold] for fold in folds],
        "fold_sizes": sizes,
        "quarantined_no_family": [asdict(r) for r in missing],
        "n_records": len(records),
    }


def family_time_split(records: Sequence[LabelRecord], cutoff: str) -> dict[str, Any]:
    """Time split by snapshot with family disjointness: test = snapshots after the cutoff; train = snapshots at or before it whose merged family has no test
    record. Train records that share a family with the test set are dropped and counted, never moved. The cutoff itself belongs to train."""
    date.fromisoformat(cutoff)
    have, missing = split_missing_family(records)
    fam_of_gene = merged_families(have)
    test = [r for r in have if r.snapshot > cutoff]
    test_families = {fam_of_gene[r.gene] for r in test}
    early = [r for r in have if r.snapshot <= cutoff]
    train = [r for r in early if fam_of_gene[r.gene] not in test_families]
    dropped = [r for r in early if fam_of_gene[r.gene] in test_families]
    key = lambda r: (r.gene, r.disease, r.source, r.snapshot)  # noqa: E731
    return {
        "cutoff": cutoff,
        "train": [asdict(r) for r in sorted(train, key=key)],
        "test": [asdict(r) for r in sorted(test, key=key)],
        "dropped_for_family_overlap": [asdict(r) for r in sorted(dropped, key=key)],
        "quarantined_no_family": [asdict(r) for r in missing],
        "test_families": sorted(test_families),
    }


def class_gene_counts(records: Iterable[Mapping[str, Any] | LabelRecord]) -> dict[str, int]:
    """Distinct genes per mechanism class (records without a mechanism label are not counted)."""
    seen: dict[str, set[str]] = defaultdict(set)
    for r in records:
        gene = r.gene if isinstance(r, LabelRecord) else r["gene"]
        mech = r.mechanism if isinstance(r, LabelRecord) else r.get("mechanism")
        if mech:
            seen[mech].add(gene)
    return {c: len(seen.get(c, set())) for c in vocab.CLASSES}


def at2_eligible_classes(test_records: Iterable[Mapping[str, Any] | LabelRecord], minimum: int = AT2_MIN_GENES) -> dict[str, bool]:
    """Which classes have enough held-out genes for the AT2 coverage check (S09 section 8: at least 50). Fewer is reported, never pooled."""
    counts = class_gene_counts(test_records)
    return {c: counts[c] >= minimum for c in vocab.CLASSES}


def majority_baseline(train: Iterable[Mapping[str, Any]], test: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The majority-class baseline of S09 section 8 on one split: the most frequent train class (ties by class order) and its share among labelled test rows."""
    counts = Counter(r["mechanism"] for r in train if r.get("mechanism"))
    labelled = [r for r in test if r.get("mechanism")]
    if not counts or not labelled:
        return {"majority_class": None, "n_test": len(labelled), "hits": 0, "note": "not scored: no train labels or no labelled test rows"}
    top = max(counts.values())
    major = next(c for c in vocab.CLASSES if counts.get(c) == top)
    hits = sum(1 for r in labelled if r["mechanism"] == major)
    return {"majority_class": major, "n_test": len(labelled), "hits": hits, "note": "arithmetic on SYNTHETIC rows; no accuracy claim"}


def novel_gene_mask(evidence: Mapping[str, Any], label_sources: Sequence[str] = tuple(SOURCES)) -> dict[str, Any]:
    """The novel-gene stratum (S09 section 5): tier 1, tier 2 and the HI label are masked, and any feature derived from a label source is dropped."""
    masked = {k: v for k, v in evidence.items() if k not in NOVEL_MASKS and k != "features"}
    features = evidence.get("features", {})
    kept = {n: f for n, f in features.items() if not set(f.get("derived_from", ())) & set(label_sources)}
    dropped = sorted(set(features) - set(kept))
    masked["features"] = kept
    masked["masked_fields"] = sorted(k for k in evidence if k in NOVEL_MASKS)
    masked["dropped_features"] = dropped
    return masked


def folds_digest(folds: Mapping[str, Any]) -> str:
    """Hex digest of the canonical JSON of a fold object (for the byte-stability test and the run record)."""
    return sha256_hex(dict(folds))
