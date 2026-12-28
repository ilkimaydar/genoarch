"""AlphaFold Server hand-off adapter: builds the input file and the hand-off steps, and nothing else.

AlphaFold Server is a web tool that runs AlphaFold 3 for non-commercial use. Its documented job format is a JSON file (DS02 note "Model inputs - AlphaFold
Server", read 2026-12-23 from the provider repositories). The plan files rule out any platform call: A2 section 1 says "no API", OD-022 default (a) is to
accept no results, and A13 section C says the sequence leaves the platform for Google when the researcher submits it. So this adapter

* checks the entities against what the README allows (20 standard amino acids; DNA A, T, G, C; RNA A, U, G, C; 19 listed ligand codes; 10 listed ions),
* writes a job file in a canonical, byte-stable form and the steps the researcher follows,
* never submits, signs in, polls, accepts a result or accepts a terms screen, and its `parse_response` always refuses: there is no response to parse.

The job file uses this package's own key names except for the two the README documents (the dialect label `alphafoldserver` and format
version 1): the provider's key names were not read (UNVERIFIED), so the hand-off tells the researcher to compare the file with a request file
returned by the server before submitting.
Chemical modifications are not supported because their code names are not in the files read. The ion names are the README's words; how the file spells
them is UNVERIFIED.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Literal, Mapping, Optional, Tuple, Union

from genoarch_schema.canonical import sha256_hex
from pydantic import Field, field_validator, model_validator

from .._base import IsoDate, Sha256Prefixed, ShortText, StrictModel, Text
from ..credentials import CredentialSource
from ..envelope import RequestEnvelope, ResponseEnvelope
from ..errors import AdapterInputError, ResponseParseError
from ..gate import EndUserContext, OperatorProfile, can_call
from ..vocab import CallMode
from .base import AdapterDescription, ModelAdapter, check_free_text

ROUTE = "prepare_job_file"
DIALECT = "alphafoldserver"  # documented by the README
FORMAT_VERSION = 1  # documented by the README
HAND_OFF_REVISION = "hand_off_not_executed"
PROTEIN_LETTERS = frozenset("ACDEFGHIKLMNPQRSTVWY")  # the 20 standard amino acids
DNA_LETTERS = frozenset("ATGC")
RNA_LETTERS = frozenset("AUGC")
LIGAND_CODES: Tuple[str, ...] = (
    "ADP", "ATP", "AMP", "GTP", "GDP", "FAD", "NAD", "NAP", "NDP", "HEM", "HEC", "PLM", "OLA", "MYR", "CIT", "CLA", "CHL", "BCL", "BCB",
)
ION_NAMES: Tuple[str, ...] = ("magnesium", "zinc", "chloride", "calcium", "sodium", "manganese", "potassium", "iron", "copper", "cobalt")
TEMPLATE_DATE_MIN = "1976-01-01"  # lower limit stated by the README
TEMPLATE_DATE_MAX = "2025-02-03"  # upper limit at the time of reading (the date of the last PDB download used for templates)
SOFT_TOKEN_LIMIT = 5000  # A2's "5,000 tokens per job": a secondary-source figure (UNVERIFIED), used only for a warning
COPIES_MAX = 100  # this package's own bound

BANNER = (
    "Non-commercial use only. Output may be used only by universities, non-profits, research institutes, educational, journalism and government "
    "bodies; it must not be shared with any commercial organisation except by scientific publication, open-source release or journalism; no "
    "decisions that affect health or individual rights; no training or distillation of similar models; show the output-terms notice and cite the "
    "AlphaFold 3 paper whenever output is distributed (AlphaFold 3 output terms last modified 2024-11-09, L02B-017). The server's own terms were "
    "not read by this platform."
)
STEPS: Tuple[str, ...] = (
    "Read the AlphaFold Server terms yourself before submitting. The platform has not read them and never accepts a terms or consent screen for you.",
    "Use your own account at AlphaFold Server and only for non-commercial work at an eligible body (university, non-profit, research institute, educational, "
    "journalism or government). Do not share an account or queue jobs for other people: quotas are per person.",
    "The key names in the job file are this platform's own: the provider's key names were not read. Start one job in the web interface and compare "
    "this file with the request file that comes back inside its result zip before you submit this one.",
    "Submit the job yourself. The platform never signs in, submits, polls or fetches a result for you.",
    "Keep the result with you. The platform does not accept, cache or re-serve it (OD-022 default a), and it must not feed docking or screening steps here.",
    "Wherever you share a result, show the output-terms notice and cite the AlphaFold 3 paper (Abramson et al. 2024).",
)


class ProteinEntity(StrictModel):
    type: Literal["protein"]
    sequence: str = Field(min_length=1, max_length=5000)
    copies: int = Field(default=1, ge=1, le=COPIES_MAX)

    @field_validator("sequence")
    @classmethod
    def _standard_amino_acids(cls, value: str) -> str:
        if not set(value) <= PROTEIN_LETTERS:
            raise ValueError("a protein sequence may hold only the 20 standard amino acids, in capitals")
        return value


class DnaEntity(StrictModel):
    type: Literal["dna"]
    sequence: str = Field(min_length=1, max_length=5000)
    copies: int = Field(default=1, ge=1, le=COPIES_MAX)

    @field_validator("sequence")
    @classmethod
    def _bases(cls, value: str) -> str:
        if not set(value) <= DNA_LETTERS:
            raise ValueError("a DNA strand may hold only A, T, G and C")
        return value


class RnaEntity(StrictModel):
    type: Literal["rna"]
    sequence: str = Field(min_length=1, max_length=5000)
    copies: int = Field(default=1, ge=1, le=COPIES_MAX)

    @field_validator("sequence")
    @classmethod
    def _bases(cls, value: str) -> str:
        if not set(value) <= RNA_LETTERS:
            raise ValueError("an RNA strand may hold only A, U, G and C")
        return value


class LigandEntity(StrictModel):
    type: Literal["ligand"]
    code: Literal[
        "ADP", "ATP", "AMP", "GTP", "GDP", "FAD", "NAD", "NAP", "NDP", "HEM", "HEC", "PLM", "OLA", "MYR", "CIT", "CLA", "CHL", "BCL", "BCB"
    ]
    copies: int = Field(default=1, ge=1, le=COPIES_MAX)


class IonEntity(StrictModel):
    type: Literal["ion"]
    name: Literal["magnesium", "zinc", "chloride", "calcium", "sodium", "manganese", "potassium", "iron", "copper", "cobalt"]
    copies: int = Field(default=1, ge=1, le=COPIES_MAX)


Entity = Union[ProteinEntity, DnaEntity, RnaEntity, LigandEntity, IonEntity]


class AlphaFoldJobInput(StrictModel):
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}$")
    entities: Tuple[Entity, ...] = Field(min_length=1, max_length=40)
    seeds: Tuple[int, ...] = Field(default=(), max_length=10)  # the README recommends an empty list (one random seed)
    template_mode: Literal["default", "off", "date_cap"] = "default"
    template_date_cap: Optional[IsoDate] = None

    @field_validator("seeds")
    @classmethod
    def _seeds_non_negative(cls, value: Tuple[int, ...]) -> Tuple[int, ...]:
        if any(seed < 0 for seed in value):
            raise ValueError("a seed is not negative")
        return value

    @model_validator(mode="after")
    def _template_rules(self) -> "AlphaFoldJobInput":
        if self.template_mode == "date_cap":
            if self.template_date_cap is None:
                raise ValueError("template_mode date_cap needs template_date_cap")
            if not TEMPLATE_DATE_MIN <= self.template_date_cap <= TEMPLATE_DATE_MAX:
                raise ValueError(f"template_date_cap must lie within {TEMPLATE_DATE_MIN} and {TEMPLATE_DATE_MAX} (README limits at the time of reading)")
        elif self.template_date_cap is not None:
            raise ValueError("template_date_cap is used only with template_mode date_cap")
        return self


class HandOffPackage(StrictModel):
    """Everything the researcher needs to submit the job themselves. Nothing was executed."""

    executed: Literal[False] = False
    job_file_name: ShortText
    # 40 entities of 5,000 residues are about 300 KB of JSON, so `Text` (1,200 characters) would crash on a real job
    job_file_text: str = Field(min_length=1, max_length=1_000_000)
    job_file_sha256: Sha256Prefixed
    instructions: Tuple[Text, ...]
    banner: Text
    warnings: Tuple[Text, ...] = ()
    token_estimate_lower_bound: int
    link_out: ShortText = "AlphaFold Server (the provider's website; the address is not recorded in this layer, the platform's interface holds the link)"


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:48] or "job"


def _entity_record(entity: Entity) -> Dict[str, Any]:
    return {key: value for key, value in entity.model_dump(mode="json").items()}


def token_lower_bound(entities: Tuple[Entity, ...]) -> int:
    """Residues and bases times copies. The provider's token rule was not read (UNVERIFIED), so ligands and ions are not counted: this is a lower bound."""
    total = 0
    for entity in entities:
        if isinstance(entity, (ProteinEntity, DnaEntity, RnaEntity)):
            total += len(entity.sequence) * entity.copies
    return total


class AlphaFoldServerAdapter(ModelAdapter):
    adapter_name = "alphafold_server"
    model_id = "alphafold_server"
    routes = (ROUTE,)
    execution = "hand-off only: builds an input file and instructions; the researcher submits it under their own account; nothing is sent, polled or cached"
    unverified_keys = (
        "request.payload.* (this package's own key names; only the dialect label alphafoldserver and format version 1 are documented)",
        "request.payload.entities.ion name spelling (the README lists ten ions by name; the file's spelling was not read)",
        "request.payload.entities.modifications (not supported: the code names are not in the files read)",
    )
    input_fields = ("name", "entities", "seeds", "template_mode", "template_date_cap")
    output_fields = ("executed", "handoff")

    def describe(self) -> AdapterDescription:
        return self._describe(("Never runs a job, never accepts a result (OD-022 default a); output may not feed docking or screening steps.",))

    def validate_input(self, raw: Mapping[str, Any]) -> AlphaFoldJobInput:
        validated = self._validate(AlphaFoldJobInput, raw)
        check_free_text(validated.name, "name")
        return validated

    def resolve_revision(self, model_revision: Optional[str]) -> str:
        """A hand-off executes nothing, so there is no model revision to pin; a caller-supplied one is still checked."""
        if model_revision is None:
            return HAND_OFF_REVISION
        return super().resolve_revision(model_revision)

    def job_record(self, validated: AlphaFoldJobInput) -> Dict[str, Any]:
        template: Dict[str, Any] = {"mode": validated.template_mode}
        if validated.template_date_cap is not None:
            template["date_cap"] = validated.template_date_cap
        job = {
            "name": validated.name,
            "seeds": list(validated.seeds),
            "entities": [_entity_record(entity) for entity in validated.entities],
            "template_control": template,
        }
        return {"dialect": DIALECT, "version": FORMAT_VERSION, "jobs": [job]}

    def build_handoff(self, validated: AlphaFoldJobInput) -> HandOffPackage:
        record = self.job_record(validated)
        text = json.dumps(record, sort_keys=True, indent=2, ensure_ascii=True) + "\n"
        estimate = token_lower_bound(validated.entities)
        warnings: List[str] = []
        if estimate > SOFT_TOKEN_LIMIT:
            warnings.append(
                f"The job holds at least {estimate} residues and bases; A2 states a 5,000-token limit per job from a secondary source (UNVERIFIED), "
                "so the server may refuse it."
            )
        if validated.template_mode == "default":
            warnings.append("Templates are on: for a fair test against known structures, switch them off or cap their date before the structure's release.")
        return HandOffPackage(
            job_file_name=f"{_slug(validated.name)}.job.json", job_file_text=text, job_file_sha256="sha256:" + sha256_hex(record), instructions=STEPS,
            banner=BANNER, warnings=tuple(warnings), token_estimate_lower_bound=estimate,
        )

    def prepare_request(
        self,
        validated: Any,
        *,
        retrieval_date: str,
        model_revision: Optional[str] = None,
        credential: Optional[CredentialSource] = None,
        call_mode: CallMode = CallMode.HAND_OFF,
        synthetic: bool = False,
    ) -> RequestEnvelope:
        if not isinstance(validated, AlphaFoldJobInput):
            raise AdapterInputError("<input>: expected the output of validate_input")
        if call_mode != CallMode.HAND_OFF:
            raise AdapterInputError("call_mode: AlphaFold Server is hand-off only; the platform never calls it")
        return self._build_request(
            ROUTE, self.job_record(validated), retrieval_date=retrieval_date, model_revision=model_revision, credential=credential, call_mode=call_mode,
            synthetic=synthetic,
        )

    def parse_response(self, body: Mapping[str, Any], request: RequestEnvelope) -> ResponseEnvelope:
        raise ResponseParseError("AlphaFold Server has no API and the platform accepts no result: there is no response to parse (OD-022 default a)")

    def call(
        self,
        raw_input: Mapping[str, Any],
        *,
        operator: OperatorProfile,
        context: EndUserContext,
        retrieval_date: str,
        credential: Optional[CredentialSource] = None,
        transport: Any = None,
        model_revision: Optional[str] = None,
        synthetic: bool = False,
    ) -> ResponseEnvelope:
        """Gate, validate, build the hand-off. The transport argument is accepted for contract symmetry and never used."""
        decision = can_call(self.model_id, operator, context, registry=self.registry)
        if not decision.allowed:
            return self.blocked_response(decision, raw_input=raw_input, retrieval_date=retrieval_date, model_revision=model_revision, synthetic=synthetic)
        validated = self.validate_input(raw_input)
        request = self.prepare_request(
            validated, retrieval_date=retrieval_date, model_revision=model_revision, credential=credential, call_mode=CallMode.HAND_OFF, synthetic=synthetic
        )
        package = self.build_handoff(validated)
        result = {"executed": False, "handoff": package.model_dump(mode="json")}
        return self._response(
            request, result, labels=("hand_off_only", "not_executed", "non_commercial_only", "no_docking_screening", "research_use_only"),
            obligations=tuple(decision.obligations),
        )
