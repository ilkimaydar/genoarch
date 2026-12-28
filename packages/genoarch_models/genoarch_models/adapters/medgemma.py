"""MedGemma 2 adapter: text tasks for the platform's early and late steps, with every candidate flagged for validation.

What the plan files say (DS02 note "Model inputs - MedGemma", DS04-050, L02B-034 and L02B-035):

* MedGemma 2 is open weights under the Health AI Developer Foundations (HAI-DEF) terms, not Apache-2.0 and not the Gemma terms; the weights are gated and
  access follows once the owner accepts the terms on the Hub; serving the model to other users is Distribution, so the terms and a copy of the agreement
  pass on to the end user (SL06 `per_user_terms`) and the owner decides the indemnity position (OD-039);
* the model is not clinical-grade; use that could make Google a medical-device manufacturer is barred;
* the platform uses it for candidate HPO terms from free text (steps 1 and 1a), literature evidence summaries (step 5) and drafting report text (step 15);
* the model was not shown to do HPO extraction well (A8): its candidates are suggestions that must be checked against the ontology.

UNVERIFIED: the prompt format and context length (the card is gated), the request and response keys (this package's own names).
Free text is refused when it looks like an e-mail address, a secret or a personal identifier. Fixtures are SYNTHETIC.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Mapping, Optional

from pydantic import Field

from .._base import StrictModel
from ..credentials import CredentialSource
from ..envelope import RequestEnvelope, ResponseEnvelope
from ..errors import AdapterInputError, ResponseParseError
from ..vocab import CallMode
from .base import AdapterDescription, ModelAdapter, check_free_text, reject_unknown_keys, require_mapping

TASKS = ("hpo_candidate_terms", "literature_summary", "report_draft")
HPO_ID = r"^HP:[0-9]{7}$"
MAX_TEXT = 8000  # this package's own bound: the context length was not readable (card gated)
MAX_OUTPUT_TEXT = 8000


class MedGemmaInput(StrictModel):
    task: Literal["hpo_candidate_terms", "literature_summary", "report_draft"]
    text: str = Field(min_length=1, max_length=MAX_TEXT)
    max_candidates: int = Field(default=20, ge=1, le=50)  # used by the HPO task only


class MedGemmaAdapter(ModelAdapter):
    adapter_name = "medgemma"
    model_id = "medgemma2"
    routes = TASKS
    execution = "self-hosted open weights run by the platform's own GPU job after the owner accepted the HAI-DEF gate; this adapter runs nothing"
    unverified_keys = (
        "request.payload.* (this package's own key names; the prompt format is unreadable because the card is gated)",
        "response.body.candidates, response.body.text (own names)",
    )
    input_fields = ("task", "text", "max_candidates")
    output_fields = ("task", "candidates", "text", "duplicates_dropped", "truncated")

    def describe(self) -> AdapterDescription:
        return self._describe(("Candidates are suggestions: every id must be validated against the ontology release before use.",))

    def validate_input(self, raw: Mapping[str, Any]) -> MedGemmaInput:
        validated = self._validate(MedGemmaInput, raw)
        check_free_text(validated.text, "text")
        return validated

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
        if not isinstance(validated, MedGemmaInput):
            raise AdapterInputError("<input>: expected the output of validate_input")
        payload: Dict[str, Any] = {"task": validated.task, "text": validated.text}
        if validated.task == "hpo_candidate_terms":
            payload["max_candidates"] = validated.max_candidates
        return self._build_request(
            validated.task, payload, retrieval_date=retrieval_date, model_revision=model_revision, credential=credential, call_mode=call_mode,
            synthetic=synthetic,
        )

    def parse_response(self, body: Mapping[str, Any], request: RequestEnvelope) -> ResponseEnvelope:
        data = require_mapping(body)
        task = request.route
        if task == "hpo_candidate_terms":
            return self._parse_candidates(data, request)
        reject_unknown_keys(data, ("text",))
        text = data.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_OUTPUT_TEXT:
            raise ResponseParseError("text must be a non-empty string within the length bound")
        try:
            check_free_text(text, "text")
        except AdapterInputError:
            raise ResponseParseError("the generated text trips an identifier screen") from None
        result = {"task": task, "text": text, "word_count": len(text.split())}
        return self._response(request, result, labels=("model_generated", "needs_human_review", "not_clinical_grade", "research_use_only"))

    def _parse_candidates(self, data: Mapping[str, Any], request: RequestEnvelope) -> ResponseEnvelope:
        reject_unknown_keys(data, ("candidates",))
        raw = data.get("candidates")
        if not isinstance(raw, list):
            raise ResponseParseError("candidates must be a list")
        limit = int(request.payload.get("max_candidates", 20))
        seen = set()
        candidates: List[Dict[str, Any]] = []
        dropped = 0
        for index, item in enumerate(raw):
            if not isinstance(item, Mapping):
                raise ResponseParseError(f"candidates[{index}] is not an object")
            reject_unknown_keys(item, ("term_id", "label", "span"))
            term_id, label, span = item.get("term_id"), item.get("label"), item.get("span")
            if not isinstance(term_id, str) or not re.match(HPO_ID, term_id):
                raise ResponseParseError(f"candidates[{index}].term_id is not of the form HP:0000000")
            if not isinstance(label, str) or not label.strip() or len(label) > 240:
                raise ResponseParseError(f"candidates[{index}].label is not a short text")
            if span is not None and (not isinstance(span, str) or len(span) > 240):
                raise ResponseParseError(f"candidates[{index}].span is not a short text")
            if term_id in seen:
                dropped += 1
                continue
            seen.add(term_id)
            candidates.append({"term_id": term_id, "label": label, "span": span, "validated": False})
        truncated = len(candidates) > limit
        result = {"task": "hpo_candidate_terms", "candidates": candidates[:limit], "duplicates_dropped": dropped, "truncated": truncated}
        return self._response(
            request, result,
            labels=("model_generated", "needs_ontology_validation", "needs_human_review", "not_clinical_grade", "research_use_only"),
        )
