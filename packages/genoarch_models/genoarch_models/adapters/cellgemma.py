"""CellGemma adapter: perturbation description plus control-state expression in, ranked up and down genes out.

What the plan files say about the model (DS02 note "Model inputs - CellGemma", read 2026-12-23 from the Hub model card of google/cellgemma-e4b):

* the prompt is a fixed preamble, then a perturbation description (the card lists a drug with name, SMILES and concentration with units; a gene
  knockdown with a knowledge-graph sentence; a cytokine; or a clinical treatment);
* the source expression is the top 1,000 expressed genes of the control state: pseudobulked, protein-coding, library-size normalised, log1p, upper-case
  HGNC symbols; a mean global prediction line follows;
* the output is a ranking of residual differentially expressed genes marked up or down, then dataset-specific expression decoders;
* sampling: temperature 0.7, up to 8,192 new tokens;
* the card limits: not for clinical use, experimental validation required, and the decoders do not transfer across normalisation or technology.

What this adapter admits is narrower than the card (SCOPE02-002; S12 admits curated database identifiers only, S13 refuses dose, patient or response wording):
a drug is named by a ChEMBL identifier, a gene knockdown or a cytokine by a gene symbol. There is no structure string (SMILES), no concentration or
other dose, and no clinical-treatment kind in the input model; an unknown key is refused. An identifier is checked for its shape only: this adapter
looks nothing up and runs no model.

Everything else here is UNVERIFIED: the verbatim preamble (so this adapter never renders a prompt; the runner that holds the weights does), the request and
response keys (this package's own names) and the output token spelling (`+GENE` and `-GENE` is this adapter's reading of "marked up or down").
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Literal, Mapping, Optional, Tuple

from pydantic import Field, field_validator, model_validator

from .._base import ShortText, StrictModel
from ..credentials import CredentialSource
from ..envelope import RequestEnvelope, ResponseEnvelope
from ..errors import AdapterInputError, ResponseParseError
from ..vocab import CallMode
from .base import AdapterDescription, ModelAdapter, check_free_text, reject_unknown_keys, require_keys, require_mapping

DECODERS: Tuple[str, ...] = ("tahoe", "l1000", "emeraldbay", "sciplex", "nadig", "replogle", "vcc", "norman", "parse", "dong", "tisch")
PERTURBATION_TYPES: Tuple[str, ...] = ("drug", "gene_knockdown", "cytokine")  # no clinical-treatment kind (S12 and S13 admission)
GENE_SYMBOL = r"^[A-Z][A-Z0-9._-]{0,24}$"
CHEMBL_ID = r"^CHEMBL[1-9][0-9]{0,9}$"  # the shape of a ChEMBL identifier; whether it exists is not checked here
MAX_CONTROL_GENES = 1000  # "the top 1,000 expressed genes of the control state" (DS02 note)
SAMPLING = {"temperature": 0.7, "max_new_tokens": 8192}  # from the model card as read by DS02
ROUTE = "rank_perturbation_effects"


class GeneValue(StrictModel):
    symbol: str = Field(pattern=GENE_SYMBOL)
    value: float = Field(ge=0, allow_inf_nan=False)


class Perturbation(StrictModel):
    """Identifiers only (S12 and S13 admission): `name` is a ChEMBL identifier for a drug and an upper-case gene symbol for a knockdown or a cytokine."""

    kind: Literal["drug", "gene_knockdown", "cytokine"]
    name: str = Field(min_length=1, max_length=64)
    kg_sentence: Optional[ShortText] = None  # the knowledge-graph sentence the card asks for with a knockdown

    @model_validator(mode="after")
    def _name_fits_the_kind(self) -> "Perturbation":
        if self.kind == "drug":
            if re.fullmatch(CHEMBL_ID, self.name) is None:
                raise ValueError("a drug perturbation is named by a ChEMBL identifier such as CHEMBL25 and nothing else (S12 and S13 admit identifiers only)")
        elif re.fullmatch(GENE_SYMBOL, self.name) is None:
            raise ValueError("a gene knockdown or a cytokine is named by an upper-case gene symbol and nothing else (S13 admits identifiers only)")
        if self.kind != "gene_knockdown" and self.kg_sentence is not None:
            raise ValueError("a knowledge-graph sentence belongs to a gene knockdown")
        return self


class CellGemmaInput(StrictModel):
    """The input the platform must assemble. The three normalisation flags are the caller's declaration of what was done to the control state."""

    perturbation: Perturbation
    control_genes: Tuple[GeneValue, ...] = Field(min_length=1, max_length=MAX_CONTROL_GENES)
    pseudobulk: bool
    library_size_normalised: bool
    log1p: bool
    decoder: Optional[Literal["tahoe", "l1000", "emeraldbay", "sciplex", "nadig", "replogle", "vcc", "norman", "parse", "dong", "tisch"]] = None
    decoder_assay_normalisation_matches: Optional[bool] = None
    global_prior_line: Optional[ShortText] = None
    top_k: int = Field(default=20, ge=1, le=200)  # a limit of this platform's own, not of the model

    @field_validator("control_genes")
    @classmethod
    def _unique_symbols(cls, genes: Tuple[GeneValue, ...]) -> Tuple[GeneValue, ...]:
        if len({gene.symbol for gene in genes}) != len(genes):
            raise ValueError("a gene symbol appears twice")
        return genes

    @model_validator(mode="after")
    def _normalisation_checked(self) -> "CellGemmaInput":
        if not (self.pseudobulk and self.library_size_normalised and self.log1p):
            raise ValueError("the control state must be pseudobulked, library-size normalised and log1p transformed (DS02 CellGemma note)")
        if self.decoder is not None and self.decoder_assay_normalisation_matches is not True:
            raise ValueError("a decoder needs the caller to confirm that the assay normalisation matches the decoder's training assay (A2 section 2.2)")
        return self


class CellGemmaAdapter(ModelAdapter):
    adapter_name = "cellgemma"
    model_id = "cellgemma_e4b"
    routes = (ROUTE,)
    execution = "self-hosted open weights run by the platform's own GPU job (A2 section 4, stage 8); this adapter prepares and parses, it runs nothing"
    unverified_keys = (
        "request.payload.* (this package's own key names; the runner's prompt format was not read)",
        "response.body.ranked_tokens (own name; the card says ranked genes marked up or down)",
        "response.body.decoded (own name)",
    )
    input_fields = ("perturbation", "control_genes", "pseudobulk", "library_size_normalised", "log1p", "decoder", "decoder_assay_normalisation_matches",
                    "global_prior_line", "top_k")
    output_fields = ("ranked", "up", "down", "decoded", "decoder")

    def describe(self) -> AdapterDescription:
        return self._describe(("The verbatim preamble was not read (UNVERIFIED); the runner holds the prompt template.",))

    def validate_input(self, raw: Mapping[str, Any]) -> CellGemmaInput:
        validated = self._validate(CellGemmaInput, raw)
        check_free_text(validated.perturbation.name, "perturbation.name")
        if validated.perturbation.kg_sentence is not None:
            check_free_text(validated.perturbation.kg_sentence, "perturbation.kg_sentence")
        if validated.global_prior_line is not None:
            check_free_text(validated.global_prior_line, "global_prior_line")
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
        if not isinstance(validated, CellGemmaInput):
            raise AdapterInputError("<input>: expected the output of validate_input")
        ordered = sorted(validated.control_genes, key=lambda gene: (-gene.value, gene.symbol))  # the most expressed first, ties by symbol
        perturbation = {key: value for key, value in validated.perturbation.model_dump(mode="json").items() if value is not None}
        payload: Dict[str, Any] = {
            "task": ROUTE,
            "perturbation": perturbation,
            "control_state": [{"gene": gene.symbol, "value": gene.value} for gene in ordered],
            "control_state_processing": {"pseudobulk": True, "library_size_normalised": True, "log1p": True},
            "decoder": validated.decoder,
            "global_prior_line": validated.global_prior_line,
            "sampling": dict(SAMPLING),
            "top_k": validated.top_k,
        }
        return self._build_request(
            ROUTE, payload, retrieval_date=retrieval_date, model_revision=model_revision, credential=credential, call_mode=call_mode, synthetic=synthetic
        )

    def parse_response(self, body: Mapping[str, Any], request: RequestEnvelope) -> ResponseEnvelope:
        data = require_mapping(body)
        require_keys(data, ("ranked_tokens",))
        reject_unknown_keys(data, ("ranked_tokens", "decoded"))
        tokens = data["ranked_tokens"]
        if not isinstance(tokens, list) or not tokens:
            raise ResponseParseError("ranked_tokens must be a non-empty list")
        ranked: List[Dict[str, Any]] = []
        seen = set()
        for index, token in enumerate(tokens, start=1):
            if not isinstance(token, str) or len(token) < 2 or token[0] not in "+-":
                raise ResponseParseError(f"ranked_tokens[{index - 1}] is not a signed gene token")
            gene = token[1:]
            if not _is_symbol(gene):
                raise ResponseParseError(f"ranked_tokens[{index - 1}] does not carry an upper-case gene symbol")
            if gene in seen:
                raise ResponseParseError("ranked_tokens names a gene twice")
            seen.add(gene)
            ranked.append({"rank": index, "direction": "up" if token[0] == "+" else "down", "gene": gene})
        decoded = data.get("decoded")
        decoded_out: Optional[Dict[str, Dict[str, float]]] = None
        if decoded is not None:
            decoded_out = _parse_decoded(decoded)
        decoder = request.payload.get("decoder")
        result = {
            "ranked": ranked,
            "up": [item["gene"] for item in ranked if item["direction"] == "up"],
            "down": [item["gene"] for item in ranked if item["direction"] == "down"],
            "decoded": decoded_out,
            "decoder": decoder,
        }
        return self._response(request, result, labels=("model_generated", "experimental_validation_required", "research_use_only"))


def _is_symbol(text: str) -> bool:
    return re.fullmatch(GENE_SYMBOL, text) is not None


def _parse_decoded(decoded: Any) -> Dict[str, Dict[str, float]]:
    if not isinstance(decoded, Mapping):
        raise ResponseParseError("decoded must be an object")
    out: Dict[str, Dict[str, float]] = {}
    for name in sorted(decoded):
        if name not in DECODERS:
            raise ResponseParseError("decoded names a decoder that is not in the documented list")
        values = decoded[name]
        if not isinstance(values, Mapping):
            raise ResponseParseError("a decoded entry must be an object of gene values")
        entry: Dict[str, float] = {}
        for gene in sorted(values):
            value = values[gene]
            if not _is_symbol(str(gene)) or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ResponseParseError("a decoded value must be a finite number under an upper-case gene symbol")
            entry[str(gene)] = float(value)
        out[name] = entry
    return out
