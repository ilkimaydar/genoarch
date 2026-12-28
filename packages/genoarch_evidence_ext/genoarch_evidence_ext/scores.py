"""Backlog SB4-03: splice-score retrieval behind a replay fixture, pinned, behind the licence lane gate (sub-step 4b), built under decision SB4:D2.

The sibling package `genoarch_curation` already holds the BYO importer, the pinned score-file reader and the lane gate (`lanes.refusal_reason`). What was left
is the retrieval step itself: asking a lookup service for the splice scores of a list of variants, and doing so only for a source the lane admits.

* The client is an adapter of `genoarch_connectors` (a subclass of the VEP region adapter) that adds the SpliceAI plugin flag. It is only ever shown a recorded
  or SYNTHETIC response: the policy names licence class D (plugin data keep their own terms, S04 section 3.2), and the live transport refuses unless the
  environment says otherwise. How the plugin is requested and where its fields sit in the response are UNVERIFIED (the specification says the score-file
  location is UNVERIFIED); the field names in the SYNTHETIC fixture are this package's pick and are listed in the policy.
* Decision SB4:D2 (DEFAULT_ASSUMED). Default `both_enums` (a): a restricted source is requested only when S04's `licence_mode` and S06's `operator_profile` both
  allow it. The other value, `merged_enum` (b), folds the two into one enum, here read as the licence mode alone. A source the lane refuses is not requested
  at all: the transport is never called.
* Variant strings leave the platform only after the consent check (egress level E2); the caller says so with `egress_gate_passed=True`, as the connectors
  package requires. Without it nothing is sent.
* The response is pinned: its SHA-256 and size are recorded as a `genoarch_resources.Pin`, and the digest is the `sha256` of every score row, as SB4 section 2
  and test A3 require (every score row has a release, a hash and a transcript).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Callable, Mapping, Optional, Sequence

from genoarch_connectors.adapters.base import as_str, require_list, require_mapping
from genoarch_connectors.adapters.ensembl import VEP_POLICY, EnsemblVepRegion
from genoarch_connectors.egress import vep_region_line
from genoarch_connectors.errors import ConnectorError, EgressRefusedError, ParseError
from genoarch_connectors.results import ConnectorResult, format_timestamp
from genoarch_connectors.transports import Transport
from genoarch_connectors.wire import Request, Response, make_request
from genoarch_curation import DEFAULT_SOURCES, S03Variant, ScoreRow, score_variants
from genoarch_curation.lanes import SourceSpec
from genoarch_curation.vocab import LICENCE_MODES, OPERATOR_PROFILES
from genoarch_resources import Pin

from .settings import DEFAULT_SETTINGS, ExtSettings
from .wording import RUO_NOTICE, render

SPLICE_POLICY = replace(
    VEP_POLICY,
    source="Ensembl REST: VEP region with the SpliceAI plugin flag",
    licence_note=(
        "Plugin data keep their own terms (S04 section 3.2): SpliceAI scores are free for academic and not-for-profit use only. Class D (A10 section 4.1)."
    ),
    licence_class="D",
    unverified=VEP_POLICY.unverified
    + (
        "How the SpliceAI plugin is requested from the REST service (the flag below is this package's pick)",
        "Where the plugin scores sit in a response: `spliceai` with the four keys DS_AG, DS_AL, DS_DG and DS_DL is this package's pick "
        "for the SYNTHETIC fixture",
        "The release label of the plugin data (the caller supplies it)",
    ),
)
SPLICE_FLAG = "SpliceAI"
DELTA_KEYS = ("DS_AG", "DS_AL", "DS_DG", "DS_DL")
PIN_PATH = "replay/vep_splice_scores.json"


@dataclass(frozen=True)
class SplicePrediction:
    """One transcript's maximum delta score for the variant at position `index` of the request."""

    index: int
    transcript: str
    delta_max: float


@dataclass(frozen=True, kw_only=True)
class SpliceResult(ConnectorResult):
    """The parsed predictions, in request order, with the provenance envelope."""

    predictions: tuple[SplicePrediction, ...]
    variants_sent: int


class VepSpliceScores(EnsemblVepRegion):
    """`POST /vep/human/region` with the SpliceAI plugin flag: delta scores per transcript for up to 200 variants (replay only; see the module text)."""

    name = "vep.splice_scores"
    policy = SPLICE_POLICY

    def build_request(self, *, variant_keys: Sequence[str], assembly: str, egress_gate_passed: bool = False) -> Request:  # type: ignore[override]
        """The parent's request (egress gate, bounds, region lines) with the plugin flag as a query parameter."""
        base = super().build_request(variant_keys=variant_keys, assembly=assembly, egress_gate_passed=egress_gate_passed)
        return make_request("POST", base.url, params={SPLICE_FLAG: "1"}, headers=dict(base.headers), body=base.body)

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> SpliceResult:  # type: ignore[override]
        """Align results to the lines sent by position and read the plugin's four delta keys per transcript; a score outside 0 to 1 is a ParseError."""
        items = require_list(self._json(response, request), "VEP response")
        lines = require_list(json.loads(request.body or b"{}").get("variants"), "request variants")
        if len(items) != len(lines):
            raise ParseError("VEP returned a different number of results than variants sent")
        predictions: list[SplicePrediction] = []
        for index, (line, raw) in enumerate(zip(lines, items)):
            item = require_mapping(raw, "VEP result")
            echoed = item.get("input")
            if isinstance(echoed, str) and echoed.split() != str(line).split():
                raise ParseError("a VEP result does not match the variant sent at its position")
            for consequence in item.get("transcript_consequences", []):
                scores = consequence.get("spliceai") if isinstance(consequence, dict) else None
                transcript = as_str(consequence.get("transcript_id")) if isinstance(consequence, dict) else ""
                if not isinstance(scores, dict) or not transcript:
                    continue
                values = [scores.get(k) for k in DELTA_KEYS]
                if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1 for v in values):
                    raise ParseError("a splice delta score is missing or outside 0 to 1")
                predictions.append(SplicePrediction(index, transcript, float(max(values))))
        envelope = self._envelope(request, response, retrieved_at, returned_count=len(predictions), total_count=len(lines))
        return SpliceResult(**envelope, predictions=tuple(predictions), variants_sent=len(lines))


def lane_refusal(spec: SourceSpec, licence_mode: str, operator_profile: str, settings: ExtSettings = DEFAULT_SETTINGS) -> Optional[str]:
    """None when the lane admits the source under decision SB4:D2, else the gate that refuses it. Default `both_enums`: mode and operator profile.
    Value `merged_enum`: the licence mode alone. An unknown mode or profile always refuses."""
    if licence_mode not in LICENCE_MODES or licence_mode not in spec.modes:
        return "licence_mode"
    if operator_profile not in OPERATOR_PROFILES:
        return "operator_profile"
    if settings.value("SB4:D2") == "both_enums" and operator_profile not in spec.operator_profiles:
        return "operator_profile"
    return None


def rows_from_result(result: SpliceResult, variant_keys: Sequence[str], *, release: str, build: str = "GRCh38", source: str = "spliceai") -> list[ScoreRow]:
    """Score rows for `genoarch_curation.score_variants`: one per prediction, carrying the release, the response digest and the transcript."""
    digest = result.content_hash.split(":", 1)[1]
    return [
        ScoreRow(variant=variant_keys[p.index], source=source, release=release, sha256=digest, transcript=p.transcript, build=build, delta_max=p.delta_max)
        for p in result.predictions
    ]


def _finish(out: dict[str, Any], retrieval: dict[str, Any], stamp: list[dict[str, Any]]) -> dict[str, Any]:
    """Add the retrieval block and the decision stamp, and replace the sibling's notice with this package's notice. The sibling's risk-ledger entry stays
    (SB4 sections 2 and 5: the entry of each row says what is guaranteed; review VER21-013)."""
    out = dict(out)
    out["retrieval"] = retrieval
    out["notice"] = RUO_NOTICE
    out["decisions"] = stamp
    return out


def retrieve_splice_scores(
    variants: Sequence[S03Variant],
    transport: Transport,
    *,
    clock: Callable[[], datetime],
    licence_mode: str,
    operator_profile: str = "non_commercial_org",
    release: str,
    egress_gate_passed: bool = False,
    as_of: Optional[str] = None,
    settings: ExtSettings = DEFAULT_SETTINGS,
    sources: Mapping[str, SourceSpec] = DEFAULT_SOURCES,
) -> dict[str, Any]:
    """Ask the replay transport for splice scores and run the 4b criteria layer on them. The source gate runs first and a refused source sends nothing; the
    egress gate runs next. The output is the 4b output of the sibling package plus a `retrieval` block (request key, content digest, origin, pin) and the
    decision stamp for SB4:D2."""
    keys = [v.id for v in variants]
    spec = sources["spliceai"]
    stamp = settings.stamps("SB4:D2")
    if settings.value("SB4:D2") == "merged_enum" and operator_profile in OPERATOR_PROFILES:
        operator_profile = "non_commercial_org"  # one merged enum: the licence mode alone decides (a reading of option (b); see the module text)
    refusal = lane_refusal(spec, licence_mode, operator_profile, settings)
    if refusal is not None:
        out = score_variants(variants, [], licence_mode=licence_mode, operator_profile=operator_profile, as_of=as_of, sources=sources)
        message = render("SOURCE_NOT_ADMITTED", source="spliceai", mode=licence_mode)
        return _finish(out, {"requested": False, "code": "SOURCE_NOT_ADMITTED", "gate": refusal, "message": message}, stamp)
    adapter = VepSpliceScores()
    try:
        request = adapter.build_request(variant_keys=keys, assembly="GRCh38", egress_gate_passed=egress_gate_passed)
    except EgressRefusedError:
        out = score_variants(variants, [], licence_mode=licence_mode, operator_profile=operator_profile, as_of=as_of, sources=sources)
        return _finish(out, {"requested": False, "code": "EGRESS_GATE_NOT_PASSED", "message": render("EGRESS_GATE_NOT_PASSED")}, stamp)
    try:
        response = transport.send(request)
        result = adapter.parse_response(request, response, retrieved_at=format_timestamp(clock()))
    except ConnectorError as error:
        out = score_variants(variants, [], licence_mode=licence_mode, operator_profile=operator_profile, as_of=as_of, sources=sources)
        return _finish(out, {"requested": True, "code": "NO_ROW", "error_kind": type(error).__name__, "message": render("NO_SCORE_FIELD")}, stamp)
    rows = rows_from_result(result, keys, release=release)
    out = score_variants(variants, rows, licence_mode=licence_mode, operator_profile=operator_profile, as_of=as_of, sources=sources)
    pin = Pin(path=PIN_PATH, sha256=result.content_hash.split(":", 1)[1], size=len(response.body))
    retrieval = {
        "requested": True,
        "code": "OK",
        "origin": result.origin,
        "request_key": result.request_key,
        "content_hash": result.content_hash,
        "release": release,
        "pin": {"path": pin.path, "sha256": pin.sha256, "size": pin.size},
        "licence_class": result.licence_class,
        "returned": result.returned_count,
    }
    return _finish(out, retrieval, stamp)


def region_lines(variant_keys: Sequence[str]) -> list[str]:
    """The region lines of a request (for the tests and fixture writers)."""
    return [vep_region_line(k) for k in variant_keys]
