"""AlphaMissense lookup adapter: a local, precomputed table, not a model call.

AlphaMissense has no weights and no API in the plan files: it is a downloadable table of precomputed scores (A2 section 2.1; L02B-001, CC BY 4.0, the v3
Zenodo record). This adapter therefore has the same contract as the others but its transport is a local table lookup (`LocalTableTransport`). The table
shipped with this package is SYNTHETIC (invented rows for tests); the real table is never bundled.

UNVERIFIED: the provider's column names, its score range and its class labels were not read in the files this layer is built from, so the adapter uses its
own names (`score`, `class_label`) and does not range-check the score. The coordinate base and the assembly naming are the caller's responsibility.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Mapping, Optional, Tuple

from pydantic import Field, model_validator

from .._base import StrictModel
from ..credentials import CredentialSource
from ..envelope import RequestEnvelope, ResponseEnvelope
from ..errors import AdapterInputError, ResponseParseError, TransportError
from ..transport import TransportRequest, TransportResponse, load_fixture
from ..vocab import CallMode
from .alphagenome import ASSEMBLY, BASES, CHROMOSOME
from .base import AdapterDescription, ModelAdapter, reject_unknown_keys, require_keys, require_mapping

ROUTE = "lookup_variant_score"
CLASS_LABEL = r"^[a-z][a-z0-9_]{1,47}$"
FIXTURE = "alphamissense_table.synthetic.json"


class AlphaMissenseInput(StrictModel):
    chromosome: str = Field(pattern=CHROMOSOME)
    position: int = Field(ge=1, le=300_000_000)
    ref: str = Field(pattern=BASES)
    alt: str = Field(pattern=BASES)
    assembly: str = Field(pattern=ASSEMBLY)

    @model_validator(mode="after")
    def _a_real_change(self) -> "AlphaMissenseInput":
        if self.ref == self.alt:
            raise ValueError("ref and alt are the same")
        return self


class LocalTableTransport:
    """Looks a variant up in an in-memory table. It cannot leave the process, so it is exempt from the network switch."""

    in_process = True
    synthetic = True

    def __init__(self, rows: List[Mapping[str, Any]]) -> None:
        self._rows: Dict[Tuple[str, int, str, str, str], Mapping[str, Any]] = {}
        for row in rows:
            key = (str(row["chromosome"]), int(row["position"]), str(row["ref"]), str(row["alt"]), str(row["assembly"]))
            self._rows[key] = {"score": row["score"], "class_label": row["class_label"]}

    @classmethod
    def from_fixture(cls, file_name: str = FIXTURE) -> "LocalTableTransport":
        data = load_fixture(file_name)
        rows = data.get("rows")
        if not isinstance(rows, list):
            raise TransportError("a table fixture needs a rows list")
        return cls(rows)

    def send(self, request: TransportRequest) -> TransportResponse:
        variant = request.payload.get("variant", {})
        assembly = str(request.payload.get("assembly"))
        key = (str(variant.get("chromosome")), int(variant.get("position", 0)), str(variant.get("ref")), str(variant.get("alt")), assembly)
        found = self._rows.get(key)
        if found is None:
            return TransportResponse(status=200, body={"found": False})
        return TransportResponse(status=200, body={"found": True, "score": found["score"], "class_label": found["class_label"]})

    def __repr__(self) -> str:
        return f"LocalTableTransport(rows={len(self._rows)})"


class AlphaMissenseAdapter(ModelAdapter):
    adapter_name = "alphamissense"
    model_id = "alphamissense_v3"
    routes = (ROUTE,)
    execution = "local precomputed table (no model, no API); the transport is a table lookup"
    unverified_keys = (
        "request.payload.* (this package's own key names)",
        "response.body.score, response.body.class_label (own names; the provider's column names, score range and class labels were not read)",
    )
    input_fields = ("chromosome", "position", "ref", "alt", "assembly")
    output_fields = ("found", "score", "class_label")

    def describe(self) -> AdapterDescription:
        return self._describe(("The shipped table is SYNTHETIC; the real table is downloaded by the owner, cited and attributed (CC BY 4.0).",))

    def validate_input(self, raw: Mapping[str, Any]) -> AlphaMissenseInput:
        return self._validate(AlphaMissenseInput, raw)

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
        if not isinstance(validated, AlphaMissenseInput):
            raise AdapterInputError("<input>: expected the output of validate_input")
        payload: Dict[str, Any] = {
            "task": ROUTE,
            "variant": {"chromosome": validated.chromosome, "position": validated.position, "ref": validated.ref, "alt": validated.alt},
            "assembly": validated.assembly,
        }
        return self._build_request(
            ROUTE, payload, retrieval_date=retrieval_date, model_revision=model_revision, credential=credential, call_mode=call_mode, synthetic=synthetic
        )

    def parse_response(self, body: Mapping[str, Any], request: RequestEnvelope) -> ResponseEnvelope:
        data = require_mapping(body)
        require_keys(data, ("found",))
        found = data["found"]
        if not isinstance(found, bool):
            raise ResponseParseError("found must be true or false")
        labels = ("precomputed_table", "not_clinically_validated", "attribution_required", "research_use_only")
        if not found:
            reject_unknown_keys(data, ("found",))
            return self._response(request, {"found": False, "score": None, "class_label": None}, labels=labels + ("no_record",))
        require_keys(data, ("score", "class_label"))
        reject_unknown_keys(data, ("found", "score", "class_label"))
        score, label = data["score"], data["class_label"]
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
            raise ResponseParseError("score is not a finite number")
        if not isinstance(label, str) or not re.fullmatch(CLASS_LABEL, label):
            raise ResponseParseError("class_label is not a plain lower-case label")
        return self._response(request, {"found": True, "score": float(score), "class_label": label}, labels=labels)
