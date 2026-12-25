"""The UDPINT code system for assay methods (S19 task 2, first half; owner decision D-S19-4).

S19 section 4.4 maps a prior test to a Phenopacket `measurement` whose `assay` is an OBI class or `UDPINT:METHOD_*`. Section 3 says what the OLS4 checks of
2026-12-23 found: five OBI classes (exome, whole-genome, RNA-seq, array CGH, methylation array); searches for targeted panel, Sanger and karyotype returned
unrelated classes; the MLPA and array-analysis queries errored and were not retried. Those methods therefore use this local code system, and every
ontology mapping is UNVERIFIED. This module restates that reading as data and does not search OLS: the spec names the classes but not their identifiers,
so no OBI identifier is written here.

The case model has one word for arrays, `CMA`, and none for array CGH alone. The spec lists an array CGH class as found and also says the array-analysis query
errored; which of the two the `CMA` word should carry is not in the spec, so `CMA` takes the errored status (UNVERIFIED, to settle with D-S19-4).

The code system is the project's own by default (DEFAULT_ASSUMED, D-S19-4); its licence is UNVERIFIED. The published file is `data/udpint.json`; a test
checks that it equals `publish_text()`.
"""
from __future__ import annotations

import re
from typing import Any, Literal, get_args

from genoarch_schema import canonical_json
from genoarch_schema.case import Method

from .policy import DEFAULT_POLICY, AdapterPolicy

SYSTEM = "UDPINT"
VERSION = "0.1.0"
METHODS: tuple[str, ...] = get_args(Method)
CODE_PATTERN = re.compile(r"^UDPINT:METHOD_[A-Z0-9_]+$")
OntologyStatus = Literal["OBI_CLASS_REPORTED_FOUND", "SEARCHED_NO_MATCH", "SEARCH_ERRORED", "NOT_SEARCHED"]
# S19 section 3, read on 2026-12-23 by the spec author; the pairing of a found class with one of our method words is mine (UNVERIFIED)
STATUS_OF: dict[str, OntologyStatus] = {
    "EXOME": "OBI_CLASS_REPORTED_FOUND",
    "GENOME_SHORT_READ": "OBI_CLASS_REPORTED_FOUND",
    "RNA_SEQ": "OBI_CLASS_REPORTED_FOUND",
    "METHYLATION": "OBI_CLASS_REPORTED_FOUND",
    "TARGETED_PANEL": "SEARCHED_NO_MATCH",
    "SANGER_SINGLE_GENE": "SEARCHED_NO_MATCH",
    "KARYOTYPE": "SEARCHED_NO_MATCH",
    "MLPA_OR_TARGETED_CNV": "SEARCH_ERRORED",
    "CMA": "SEARCH_ERRORED",
}
STATUS_TEXT = {
    "PROJECT_OWNED": "DEFAULT_ASSUMED D-S19-4: a local code system owned by the project",
    "OWNER_UNDECIDED": "D-S19-4 is open: who owns this code system has not been decided",
}


def code_for(method: str) -> str:
    """The UDPINT code of a method word of the case model; a word outside the model is refused."""
    if method not in METHODS:
        raise ValueError("this is not a method word of the case model")
    return f"{SYSTEM}:METHOD_{method}"


def ontology_status(method: str) -> OntologyStatus:
    """What the OLS4 checks of S19 section 3 found for the method; NOT_SEARCHED for a method the spec does not mention."""
    return STATUS_OF.get(method, "NOT_SEARCHED")


def uses_local_code(method: str) -> bool:
    """True when the Phenopacket `assay` carries the UDPINT code: every method without a reported OBI class."""
    return ontology_status(method) != "OBI_CLASS_REPORTED_FOUND"


def code_system_problems() -> list[str]:
    """Problems of the code table: a method without a code, a repeated code or a code outside the pattern (an empty list means none)."""
    codes = [code_for(m) for m in METHODS]
    problems = [f"bad code {c}" for c in codes if not CODE_PATTERN.match(c)]
    problems += ["repeated code" for c in set(codes) if codes.count(c) > 1]
    problems += [f"status for an unknown method {m}" for m in STATUS_OF if m not in METHODS]
    return problems


def code_system_document(policy: AdapterPolicy = DEFAULT_POLICY) -> dict[str, Any]:
    """The code system as a JSON-like document: one concept per method word, in the order of the case model."""
    return {
        "system": SYSTEM,
        "version": VERSION,
        "status": STATUS_TEXT[policy.udpint_status],
        "licence": "UNVERIFIED",
        "source": "S19 sections 3 and 4.4 (OLS4 checks of 2026-12-23, as the spec reports them; not repeated here)",
        "obi_identifiers": "UNVERIFIED: the spec names the classes, not their identifiers",
        "concepts": [{"code": code_for(m), "method": m, "ontology_status": ontology_status(m), "assay_is_local_code": uses_local_code(m)} for m in METHODS],
    }


def publish_text(policy: AdapterPolicy = DEFAULT_POLICY) -> str:
    """The canonical JSON text of the code system, with a final line feed (the content of `data/udpint.json`)."""
    return canonical_json(code_system_document(policy)) + "\n"
