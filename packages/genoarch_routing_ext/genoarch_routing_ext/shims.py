"""Integration shims: the shapes this package reads from stages that have no usable package in the repository.

Each class is named after the stage it stands in for and lists only the keys that this package reads. They are type hints, not validators: the functions that
take them check their own input and refuse what does not fit. When a stage package exists, replace the shim with the package's own model.

| Shim | Stands in for | Read by |
| --- | --- | --- |
| `S03Hit` | one hit of the S03 output for a case (read as qualifying when de novo and past the S03 filters: an IMP66 reading) | `cohort_intake` |
| `S16KinshipPair` | a relatedness row of S16 and Step 2 (a kinship coefficient for two case references) | `cohort_intake` |
| `S01SimilarityTables` | a pairwise Resnik call that `genoarch_phenotyping` does not ship: information content and ancestors per term | `match_worksheet` |
| `SL08MatchRecord` | the SL08 task 15 match record, whose shape is not in the repository (UNVERIFIED) | `match_worksheet` |
| `S19ReportedVariants` | the S19 reported variants: `{variant id: signed class}` | `reclass_monitor` |
"""

from __future__ import annotations

from typing import Any, Dict, List, TypedDict


class S03Hit(TypedDict, total=False):
    gene_symbol: str
    kind: str
    de_novo: bool
    filters_passed: bool


class S16KinshipPair(TypedDict):
    a: str
    b: str
    kinship: float


class S01SimilarityTables(TypedDict):
    ic: Dict[str, float]
    ancestors: Dict[str, List[str]]


class SL08MatchRecord(TypedDict, total=False):
    match_id: str
    node: str
    genes: List[str]
    hpo: List[str]
    inheritance: str
    variant_same: Any
    inheritance_consistent: Any
    payload_sha256: str
    node_score: float


S19ReportedVariants = Dict[str, str]

__all__ = ["S01SimilarityTables", "S03Hit", "S16KinshipPair", "S19ReportedVariants", "SL08MatchRecord"]
