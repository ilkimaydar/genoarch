"""Shared contract examples and helpers for the schema tests: one valid document per contract model, and model-versus-schema checks."""
import copy
import functools
import json

import jsonschema
import pytest
from genoarch_schema.case import CaseSpec
from genoarch_schema.export import SCHEMA_MODELS, json_schema
from genoarch_schema.intake import CaseIntake, completeness_triage
from genoarch_schema.phenopacket import from_phenopacket
from pydantic import ValidationError

from ._fixtures import FIXTURES, load_cgr
from ._triage_cases import BASE_CASE, BASE_INTAKE, V01

DELETE = object()
HEX = "ab" * 32
PEDIGREE = [{"id": "P", "father": "F", "mother": "M", "sex": "F", "affected": "affected"}, {"id": "F", "sex": "M"}, {"id": "M", "sex": "F"}]
CASE = {**BASE_CASE, "pedigree": PEDIGREE, "variants": [{"key": "1-100000001-A-G", "calls": {"P": "het", "F": "ref", "M": "het"}}]}
INTAKE = {**BASE_INTAKE, "prior_variants_status": "LISTED", "prior_variants": [V01]}
GOV = load_cgr("c1_deidentified")
ABSTENTION = {
    "reason": "no_evidence_found", "detail": "no record found", "code": "S09-ABSTAIN-01", "statistic": {"p": 0.41},
    "resolves_with": [{"action": "buy_credits", "quantity": 3}, {"action": "add_byok_key", "provider": "alphagenome"}],
}
PIN = {"pin_id": 41, "resource_id": "hpo", "version_label": "HPO 2026-09-01", "published_at": "2026-09-01", "date_quality": "release", "sha256": HEX}
STAGE_RESULT = {
    "stage": "phenotype_rank", "version": "1.0.0", "input_hash": HEX, "output_hash": HEX, "determinism_class": "exact", "payload": {"genes": ["GENE1"]},
    "provenance": [PIN],
}
REQUEST = {"governance_id": "gov_synth00001", "stages": ["phenotype_rank"], "ceiling_credits": 120, "byok": ["alphagenome"], "knowledge_asof": "2026-12-01"}
STAGE_RUN = {
    "stage": "phenotype_rank", "version": "1.0.0", "attempt_group": "g1", "attempt": 1, "status": "SUCCEEDED", "determinism_class": "tolerance",
    "tolerance": {"rel": 1e-12}, "seed": 12655672608161816920, "container": "sha256:" + HEX, "input_hash": HEX, "output_hash": HEX, "placement": "t1_api",
    "credits": {"reserved": 2, "settled": 1.5},
}
FAILED_RUN = {**STAGE_RUN, "status": "FAILED", "failure": {"class": "infrastructure", "retryable": True}, "output_hash": None, "determinism_class": "exact",
              "tolerance": None, "credits": {"reserved": 2, "settled": 0}}
RECORD = {
    "run_id": "run_df3125029a50", "status": "PARTIAL", "request": REQUEST, "stage_runs": [FAILED_RUN, {**STAGE_RUN, "attempt": 2}], "resource_pins": [PIN],
    "environment": {"platform": "Linux", "python": "3.13.18"},
}
PACKET_A = json.loads((FIXTURES / "phenopackets" / "phenopacket_a.synthetic.json").read_text(encoding="utf-8"))


def _examples() -> dict:
    case = CaseSpec.model_validate(CASE)
    triage = completeness_triage(case, CaseIntake.model_validate(INTAKE))
    return {
        "CaseSpec": CASE,
        "CaseIntake": INTAKE,
        "GovernanceRecord": GOV,
        "TriageResult": triage.model_dump(mode="json", by_alias=True),
        "Abstention": ABSTENTION,
        "StageResult": STAGE_RESULT,
        "RunRequest": REQUEST,
        "StageRun": STAGE_RUN,
        "RunRecord": RECORD,
        "ImportResult": from_phenopacket(PACKET_A, case_id="case_synth00001", created_year=2026).model_dump(mode="json", by_alias=True),
    }


EXAMPLES = _examples()


def put(base: dict, path: str, value) -> dict:
    """A deep copy of `base` with the dotted path set (integers index lists); `DELETE` removes the key."""
    out = copy.deepcopy(base)
    node = out
    *parents, leaf = path.split(".")
    for part in parents:
        node = node[int(part)] if isinstance(node, list) else node[part]
    key = int(leaf) if isinstance(node, list) else leaf
    if value is DELETE:
        del node[key]
    else:
        node[key] = value
    return out


@functools.lru_cache(maxsize=None)
def _validator(name: str) -> jsonschema.Draft202012Validator:
    return jsonschema.Draft202012Validator(json_schema(name))


def schema_accepts(name: str, data) -> bool:
    return _validator(name).is_valid(data)


def model_accepts(name: str, data) -> bool:
    try:
        SCHEMA_MODELS[name].model_validate(data)
    except ValidationError:
        return False
    return True


def rule_ids_raised(name: str, data) -> set:
    """The error types of a failed validation, with the INV ids the governance invariant error carries in its context."""
    with pytest.raises(ValidationError) as caught:
        SCHEMA_MODELS[name].model_validate(data)
    ids = set()
    for error in caught.value.errors(include_input=False):
        ids.add(error["type"])
        ids.update(str(error.get("ctx", {}).get("rules", "")).split(","))
    return ids - {""}
