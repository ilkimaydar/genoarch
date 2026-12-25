"""AlphaGenome 2 API adapter: one variant, a 1 Mb window and a tissue and cell-type condition in, per-track scores out.

What the plan files say (DS02 note "Model inputs - AlphaGenome", read 2026-12-23 from the provider repositories and the Nature paper):

* inputs: chromosome, position, reference bases, alternate bases; a 1 Mb interval (the client constant is SEQUENCE_LENGTH_1MB); a condition that pairs a
  tissue ontology term with a cell-type ontology term (for example one UBERON id with one CL id);
* the reference assembly is not stated in the text DS02 read, so this adapter never defaults it: the caller supplies it (UNVERIFIED);
* free of charge for non-commercial use through the API; the outputs are for non-commercial use only, must not train other models and must
  not drive clinical decisions;
* each researcher supplies their own key; the platform must not pool keys or serve one key to many users (SL06 section 4.9 rule `byok_required`).

UNVERIFIED: the chromosome naming convention, whether the position is 0- or 1-based, the join format of the condition, the request and response keys
(this package's own names) and the model or version string the API reports.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Literal, Mapping, Optional

from pydantic import Field, model_validator

from .._base import StrictModel
from ..credentials import CredentialSource
from ..envelope import RequestEnvelope, ResponseEnvelope
from ..errors import AdapterInputError, ResponseParseError
from ..vocab import CallMode, CredentialKind
from .base import AdapterDescription, ModelAdapter, reject_unknown_keys, require_keys, require_mapping

ROUTE = "predict_variant_effect"
CHROMOSOME = r"^(?:chr)?(?:[1-9]|1[0-9]|2[0-2]|X|Y|M|MT)$"
BASES = r"^[ACGT]{1,1000}$"  # the 1,000-base cap is this package's own bound
ASSEMBLY = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,23}$"
OUTPUT_TYPE = r"^[A-Za-z0-9][A-Za-z0-9_ .:-]{0,63}$"


class AlphaGenomeInput(StrictModel):
    chromosome: str = Field(pattern=CHROMOSOME)
    position: int = Field(ge=1, le=300_000_000)
    ref: str = Field(pattern=BASES)
    alt: str = Field(pattern=BASES)
    assembly: str = Field(pattern=ASSEMBLY)
    window: Literal["SEQUENCE_LENGTH_1MB"] = "SEQUENCE_LENGTH_1MB"
    tissue_term: str = Field(pattern=r"^UBERON:[0-9]{7}$")
    cell_type_term: str = Field(pattern=r"^CL:[0-9]{7}$")

    @model_validator(mode="after")
    def _a_real_change(self) -> "AlphaGenomeInput":
        if self.ref == self.alt:
            raise ValueError("ref and alt are the same")
        return self


class AlphaGenomeAdapter(ModelAdapter):
    adapter_name = "alphagenome"
    model_id = "alphagenome2_api"
    routes = (ROUTE,)
    required_credential = CredentialKind.SESSION_USER_KEY
    execution = "keyed API called with the end user's own session key, non-commercial organisations only; this adapter calls nothing"
    unverified_keys = (
        "request.payload.* (this package's own key names; the API's request format was not read)",
        "request.payload.assembly (the supported assemblies were not stated in the text read)",
        "request.payload.condition (the join format of the two ontology terms was not read)",
        "response.body.tracks, response.body.variant_impact (own names; the API's response format was not read)",
    )
    input_fields = ("chromosome", "position", "ref", "alt", "assembly", "window", "tissue_term", "cell_type_term")
    output_fields = ("tracks", "variant_impact")

    def describe(self) -> AdapterDescription:
        return self._describe(("A session key of the end user is required for every call; the platform never holds or pools one (SL06 4.9).",))

    def validate_input(self, raw: Mapping[str, Any]) -> AlphaGenomeInput:
        return self._validate(AlphaGenomeInput, raw)

    def prepare_request(
        self,
        validated: Any,
        *,
        retrieval_date: str,
        model_revision: Optional[str] = None,
        credential: Optional[CredentialSource] = None,
        call_mode: CallMode = CallMode.PLATFORM_CALL,
        synthetic: bool = False,
    ) -> RequestEnvelope:
        if not isinstance(validated, AlphaGenomeInput):
            raise AdapterInputError("<input>: expected the output of validate_input")
        payload: Dict[str, Any] = {
            "task": ROUTE,
            "variant": {"chromosome": validated.chromosome, "position": validated.position, "reference_bases": validated.ref, "alternate_bases": validated.alt},
            "assembly": validated.assembly,
            "interval": validated.window,
            "condition": {"tissue_term": validated.tissue_term, "cell_type_term": validated.cell_type_term},
        }
        return self._build_request(
            ROUTE, payload, retrieval_date=retrieval_date, model_revision=model_revision, credential=credential, call_mode=call_mode, synthetic=synthetic
        )

    def parse_response(self, body: Mapping[str, Any], request: RequestEnvelope) -> ResponseEnvelope:
        data = require_mapping(body)
        require_keys(data, ("tracks",))
        reject_unknown_keys(data, ("tracks", "variant_impact"))
        tracks = data["tracks"]
        if not isinstance(tracks, list) or not tracks:
            raise ResponseParseError("tracks must be a non-empty list")
        out: List[Dict[str, Any]] = []
        for index, track in enumerate(tracks):
            if not isinstance(track, Mapping):
                raise ResponseParseError(f"tracks[{index}] is not an object")
            require_keys(track, ("output_type", "ref_value", "alt_value"))
            reject_unknown_keys(track, ("output_type", "ref_value", "alt_value"))
            kind, ref_value, alt_value = track["output_type"], track["ref_value"], track["alt_value"]
            if not isinstance(kind, str) or not re.fullmatch(OUTPUT_TYPE, kind):
                raise ResponseParseError(f"tracks[{index}].output_type is not a plain label")
            for name, value in (("ref_value", ref_value), ("alt_value", alt_value)):
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise ResponseParseError(f"tracks[{index}].{name} is not a finite number")
            out.append({"output_type": kind, "ref_value": float(ref_value), "alt_value": float(alt_value), "delta": float(alt_value) - float(ref_value)})
        impact = data.get("variant_impact")
        if impact is not None and (isinstance(impact, bool) or not isinstance(impact, (int, float)) or not math.isfinite(impact)):
            raise ResponseParseError("variant_impact is not a finite number")
        result = {"tracks": out, "variant_impact": None if impact is None else float(impact)}
        return self._response(request, result, labels=("model_generated", "non_commercial_only", "no_ml_training", "research_use_only", "not_a_verdict"))
