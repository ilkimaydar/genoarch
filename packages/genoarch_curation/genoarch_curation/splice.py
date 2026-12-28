"""Sub-step 4b: non-coding and splice-variant routing, score retrieval, the licence-lane gate and the PP3/BP4 criteria layer (SB4-02 to SB4-04).

The router sends each variant by its VEP location class (SB4 section 4, 4b step 1). Splice-region, synonymous and near-intronic variants are
scored: delta 0.2 or more is PP3 and 0.1 or less is BP4, both Supporting, taken unchanged from Walker 2023 through S04 section 4.2; between the cut-offs
no points. Everything that cannot be scored returns an abstention with a reason and a way to resolve it, never a guess. The retrieval layer reads a
pinned score file from bytes (the layout here is SYNTHETIC; the real SpliceAI file layout is UNVERIFIED) and checks its pin; a bring-your-own (BYO)
file is imported row by row with its provenance. No output field holds a nucleotide string beyond the variant's own key.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from genoarch_interop import is_canonical_key
from genoarch_resources import Pin

from .lanes import DEFAULT_SOURCES, SourceSpec, lane_table, refusal_reason
from .shims import ContractError, S03Variant
from .snapshots import _day
from .vocab import (
    DEFAULT_ROUTES,
    LICENCE_MODES,
    OPERATOR_PROFILES,
    RULE_DATES,
    RUO_NOTICE,
    SLOT_CODES,
    SPLICE_CUTOFFS,
    SPLICE_POINTS,
    make_abstention,
    risk_ledger,
)

_BUILDS = ("GRCh37", "GRCh38")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
SCORE_FILE_HEADER = ("variant", "transcript", "build", "delta_max")  # SYNTHETIC layout of the replay fixtures (not the real SpliceAI layout: UNVERIFIED)


@dataclass(frozen=True)
class ScoreRow:
    """One score for one variant, transcript and source. `sha256` is the digest of the file the row came from (the pinned release or the BYO file)."""

    variant: str
    source: str
    release: str
    sha256: Optional[str]
    transcript: Optional[str]
    build: str
    delta_max: float
    byo: bool = False
    tool: Optional[str] = None
    version: Optional[str] = None
    annotation: Optional[str] = None


def _delta(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        raise ContractError("DELTA_OUT_OF_RANGE", path)
    return float(value)


class PinnedScoreFile:
    """A pinned score file read from bytes. A hash or size mismatch, a changed header or a bad row leaves it empty with a `problem` code, so the run
    continues with `NO_ROW` (SB4 section 7) instead of reading bytes it cannot vouch for."""

    def __init__(self, source: str, release: str, sha256: str, rows: Sequence[ScoreRow], problem: Optional[str] = None) -> None:
        self.source = source
        self.release = release
        self.sha256 = sha256
        self.rows = tuple(rows)
        self.problem = problem

    @classmethod
    def load(cls, source: str, release: str, data: bytes, pin: Pin) -> "PinnedScoreFile":
        digest = hashlib.sha256(data).hexdigest()
        if digest != pin.sha256 or pin.size != len(data):
            return cls(source, release, pin.sha256, (), "HASH_MISMATCH")
        lines = data.decode("utf-8", errors="replace").splitlines()
        if not lines or tuple(lines[0].split("\t")) != SCORE_FILE_HEADER:
            return cls(source, release, digest, (), "SOURCE_SCHEMA_CHANGED")
        rows: List[ScoreRow] = []
        for line in lines[1:]:
            cells = line.split("\t")
            try:
                if len(cells) != 4 or not is_canonical_key(cells[0]) or cells[2] not in _BUILDS:
                    raise ContractError("BAD_ROW", "row")
                rows.append(ScoreRow(cells[0], source, release, digest, cells[1], cells[2], _delta(float(cells[3]), "row")))
            except (ContractError, ValueError):
                return cls(source, release, digest, (), "BAD_ROW")
        return cls(source, release, digest, rows)

    def lookup(self, variant_id: str) -> List[ScoreRow]:
        """Every row of this file for one variant key (one per transcript)."""
        return [r for r in self.rows if r.variant == variant_id]


@dataclass(frozen=True)
class ByoImport:
    """The result of importing a BYO file: kept rows, and for every refused row its position and a code (never the row's content)."""

    rows: Tuple[ScoreRow, ...]
    rejected: Tuple[Dict[str, Any], ...]


def import_byo_scores(records: Iterable[Mapping[str, Any]], *, file_sha256: str) -> ByoImport:
    """Import rows of the contract `byo_scores: [{ variant, tool, version, annotation, build, delta_max }]` (SB4 section 2).

    A row with a bad variant key, an unknown build or a delta outside 0 to 1 is refused with a code. A row with no tool, version or annotation set is
    kept: scoring turns it into `BYO_PROVENANCE_MISSING` (SB4 section 7), so the person is told what is missing. A row may carry `transcript`.
    """
    if not isinstance(file_sha256, str) or not _HEX64.match(file_sha256):
        raise ContractError("NOT_A_DIGEST", "file_sha256")
    kept: List[ScoreRow] = []
    rejected: List[Dict[str, Any]] = []
    for index, rec in enumerate(records):
        code = None
        if not isinstance(rec, Mapping):
            code = "BYO_ROW_NOT_AN_OBJECT"
        elif not is_canonical_key(rec.get("variant")):
            code = "BYO_BAD_VARIANT_KEY"
        elif rec.get("build") not in _BUILDS:
            code = "BYO_BAD_BUILD"
        else:
            try:
                delta = _delta(rec.get("delta_max"), "delta_max")
            except ContractError:
                code = "BYO_BAD_SCORE"
        if code is not None:
            rejected.append({"index": index, "code": code})
            continue
        tool = rec.get("tool")
        kept.append(
            ScoreRow(
                variant=rec["variant"],
                source=str(tool).lower() if tool else "unknown",
                release="byo:" + str(rec.get("version") or "unversioned"),
                sha256=file_sha256,
                transcript=rec.get("transcript"),
                build=rec["build"],
                delta_max=delta,
                byo=True,
                tool=tool or None,
                version=rec.get("version") or None,
                annotation=rec.get("annotation") or None,
            )
        )
    return ByoImport(rows=tuple(kept), rejected=tuple(rejected))


def code_of(delta: float, cutoffs: Mapping[str, float] = SPLICE_CUTOFFS) -> Optional[str]:
    """`PP3` at or above the upper cut-off, `BP4` at or below the lower one, None between them."""
    if delta >= cutoffs["pp3_min"]:
        return "PP3"
    if delta <= cutoffs["bp4_max"]:
        return "BP4"
    return None


def _score_dict(row: ScoreRow, spec: SourceSpec, *, display_only: bool) -> Dict[str, Any]:
    return {
        "source": row.source,
        "release": row.release,
        "sha256": row.sha256,
        "transcript": row.transcript,
        "delta_max": row.delta_max,
        "calibrated": bool(spec.calibrated and not display_only),
    }


def _mode_label(licence_mode: str, operator_profile: str, why: str) -> str:
    return licence_mode if why == "licence_mode" else f"{licence_mode} under the {operator_profile} operator profile"


def score_variant(
    variant: S03Variant,
    rows: Sequence[ScoreRow],
    *,
    licence_mode: str,
    operator_profile: str,
    as_of: Optional[str],
    filled_slots: Sequence[str],
    sources: Mapping[str, SourceSpec],
    routes: Mapping[str, str],
    cutoffs: Mapping[str, float],
    rule_dates: Mapping[str, str],
) -> Dict[str, Any]:
    """The 4b result for one variant (SB4 section 2, `S4bOut.variants[]`), in the order of the reference rules."""
    route = routes[variant.location_class]
    out: Dict[str, Any] = {
        "id": variant.id,
        "location_class": variant.location_class,
        "route": route,
        "scores": [],
        "evidence": [],
        "slots": [],
        "abstentions": [],
        "flags": [],
    }
    if route == "splice_scoring" and as_of and _day(as_of, "as_of") < date.fromisoformat(rule_dates["walker2023"]):
        out["abstentions"].append(make_abstention("RULE_NOT_YET_PUBLISHED", detail="walker2023"))
        return out
    mine = [r for r in rows if r.variant == variant.id]
    admitted = [r for r in mine if r.source in sources and refusal_reason(sources[r.source], licence_mode, operator_profile) is None]
    matched = [r for r in admitted if r.transcript == variant.mane_transcript and r.build == variant.build]
    if route in ("abstain", "display_only"):
        if route == "display_only":  # scores are shown for context only, never calibrated, never given points
            out["scores"] = [_score_dict(r, sources[r.source], display_only=True) for r in matched]
        out["abstentions"].append(make_abstention("NO_PREDICTOR_IN_DOMAIN", detail="NONCODING_CLASS", location_class=variant.location_class))
        return out
    if route == "pvs1_tree":  # S04 section 4.3 owns the PVS1 tree; 4b drafts no PP3 for a canonical splice site
        return out
    out["slots"] = [{"code": c, "state": "person_entered"} for c in SLOT_CODES]
    if not mine:
        out["abstentions"].append(make_abstention("NO_PREDICTOR_IN_DOMAIN", detail="NO_ROW", location_class=variant.location_class))
        return out
    for r in mine:
        if r.byo:
            missing = [k for k in ("tool", "version", "annotation") if not getattr(r, k)]
            if missing:
                out["abstentions"].append(make_abstention("BYO_PROVENANCE_MISSING", detail=",".join(missing), missing=" and ".join(missing)))
                return out
    if not admitted:
        why = refusal_reason(sources[mine[0].source], licence_mode, operator_profile) or "licence_mode"
        out["abstentions"].append(
            make_abstention("LICENCE_DENIED", detail=mine[0].source, predictor=mine[0].source, mode=_mode_label(licence_mode, operator_profile, why))
        )
        return out
    if not matched:
        out["abstentions"].append(make_abstention("NO_PREDICTOR_IN_DOMAIN", detail="TRANSCRIPT_MISMATCH", location_class=variant.location_class))
        return out
    out["scores"] = [_score_dict(r, sources[r.source], display_only=False) for r in matched]
    calibrated = [r for r in matched if sources[r.source].calibrated]
    if not calibrated:
        out["abstentions"].append(make_abstention("NO_PREDICTOR_IN_DOMAIN", detail="UNCALIBRATED_ONLY", location_class=variant.location_class))
        return out
    codes = {code_of(r.delta_max, cutoffs) for r in calibrated}
    if len(codes) > 1:  # rows of one tool that disagree give 0 points
        first, second = calibrated[0], next(r for r in calibrated if code_of(r.delta_max, cutoffs) != code_of(calibrated[0].delta_max, cutoffs))
        out["abstentions"].append(
            make_abstention("PREDICTOR_DISCORDANT", detail=first.source, a=f"{first.source} {first.release}", b=f"{second.source} {second.release}")
        )
        return out
    (code,) = codes
    if code is not None:
        out["evidence"].append({"code": code, "points": SPLICE_POINTS[code]})
        if filled_slots:  # a person-entered RNA slot and PP3/BP4 may describe one effect; a person decides (SB4 section 4, 4b step 4)
            out["flags"].append("OVERLAP_REVIEW")
    return out


def score_variants(
    variants: Sequence[S03Variant],
    rows: Sequence[ScoreRow],
    *,
    licence_mode: str,
    operator_profile: str = "non_commercial_org",
    as_of: Optional[str] = None,
    filled_slots: Optional[Mapping[str, Sequence[str]]] = None,
    sources: Mapping[str, SourceSpec] = DEFAULT_SOURCES,
    routes: Mapping[str, str] = DEFAULT_ROUTES,
    cutoffs: Mapping[str, float] = SPLICE_CUTOFFS,
    rule_dates: Mapping[str, str] = RULE_DATES,
) -> Dict[str, Any]:
    """The 4b output `S4bOut` for a list of variants: per-variant routes, scores, evidence, slots and abstentions, the lane table and the risk ledger.

    `filled_slots` maps a variant key to the slot codes a person has already entered. Raises `ContractError` for an unknown mode, profile or source.
    """
    if licence_mode not in LICENCE_MODES:
        raise ContractError("NOT_IN_LIST", "licence_mode")
    if operator_profile not in OPERATOR_PROFILES:
        raise ContractError("NOT_IN_LIST", "operator_profile")
    if as_of is not None:
        _day(as_of, "as_of")
    for r in rows:
        if r.source not in sources and not (r.byo and not r.tool):  # a BYO row with no tool is told what is missing, not refused as unknown
            raise ContractError("UNKNOWN_SOURCE", "rows.source")
    filled = filled_slots or {}
    results = [
        score_variant(
            v,
            rows,
            licence_mode=licence_mode,
            operator_profile=operator_profile,
            as_of=as_of,
            filled_slots=list(filled.get(v.id, ())),
            sources=sources,
            routes=routes,
            cutoffs=cutoffs,
            rule_dates=rule_dates,
        )
        for v in variants
    ]
    return {
        "variants": results,
        "lane_table": lane_table(sources, operator_profile, run_mode=licence_mode),
        "risk_ledger": risk_ledger(
            "4b",
            calibrated_sources=sorted(n for n, s in sources.items() if s.calibrated),
            cutoffs=dict(cutoffs),
            cutoff_source="Walker 2023 through S04 section 4.2, taken unchanged; the derivation was not read",
        ),
        "notice": RUO_NOTICE,
    }
