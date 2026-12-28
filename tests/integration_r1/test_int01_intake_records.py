"""The records that the browser intake page writes, against the schemas of the page and of the schema package (INT01, cross-module check).

The page (IMP06) writes the S19 reference shape: a ``case_spec`` of schema version 1.0 and a ``case_intake`` that carries the reference and
the earlier-tests ledger. The schema package (IMP01) holds ``CaseSpec`` 2.0 and a ``CaseIntake`` without those keys. This file proves three
things with the three golden files that the page produces (SYNTHETIC):

1. the page's own schema accepts them;
2. the schema package refuses them as they are, for an exact and short list of reasons (a known interface gap, pinned here so that a change on
   either side shows up);
3. with a thin converter (a SHIM that lives only in this test file), the schema package accepts every golden, and its triage verdict equals
   the verdict of the S19 reference output for the same case.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

import pytest
from int01_support import FIXTURES, ROOT

jsonschema = pytest.importorskip("jsonschema")
pytest.importorskip("pydantic")

from genoarch_schema import CaseIntake, CaseSpec, triage_raw  # noqa: E402

PAGE_SCHEMA = ROOT / "web" / "data" / "case_intake.schema.json"

# golden file written by the page -> (S19 reference example with the same case, verdict the S19 reference gives it)
GOLDENS = {
    "golden_complete": ("example_complete", "READY"),
    "golden_incomplete": ("example_incomplete", "READY_WITH_LIMITS"),
    "golden_hold": ("example_hold", "HOLD"),
}
MOVED_OUT_OF_THE_INTAKE_BLOCK = ("f1_case_ref", "prior_tests_status", "prior_tests")  # these live in CaseSpec in the schema package


def golden(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.synthetic.json").read_text(encoding="utf-8"))


def s19_output(example: str) -> dict[str, Any]:
    return json.loads((FIXTURES / "s19" / f"{example}.output.json").read_text(encoding="utf-8"))


def variant_key(hgvs: str) -> str:
    """SHIM: 'chr1:g.100000001A>G' (page) to '1-100000001-A-G' (schema package)."""
    m = re.fullmatch(r"(?:chr)?([0-9XYM]+):g\.(\d+)([ACGT]+)>([ACGT]+)", hgvs)
    assert m, hgvs
    chrom = "MT" if m.group(1) == "M" else m.group(1)
    return f"{chrom}-{m.group(2)}-{m.group(3)}-{m.group(4)}"


def to_schema_package(page_file: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """SHIM: turn the page's ``case_spec`` and ``case_intake`` into the inputs of ``genoarch_schema``. Nothing is guessed: every value comes from
    the page file, except the three that the page does not hold (``case_id``, ``requested_stages``, ``created_year`` taken from the intake year)."""
    page_spec, page_intake = page_file["case_spec"], page_file["case_intake"]
    ref = page_intake["f1_case_ref"]
    terms = [{"hpo_id": t, "status": "present"} for t in page_spec["present_phenotypes"]]
    terms += [{"hpo_id": t, "status": "excluded"} for t in page_spec["absent_phenotypes"]]
    spec = {
        "schema_version": "2.0",
        # letters only, because CS-11 refuses long digit runs; the page makes only f1_case_ref, not a case_id
        "case_id": "case_" + "".join(chr(97 + int(c, 16) % 26) for c in hashlib.sha256(ref.encode("utf-8")).hexdigest()[:16]),
        "created_year": page_intake["intake_year"],
        "f1_case_ref": ref,
        "phenotype_terms": terms,
        "onset_hpo": page_spec["onset_hpo"],
        "sex": page_spec["sex"],
        "assembly": page_spec["assembly"],
        "inheritance_models": [page_spec["inheritance"]],
        "variants": [{"key": variant_key(v)} for v in page_spec["variants"]],
        "prior_tests_status": page_intake["prior_tests_status"],
        "prior_tests": page_intake["prior_tests"],
        "requested_stages": ["s01"],  # the page does not set requested_stages (its schema says so)
    }
    intake = {k: v for k, v in page_intake.items() if k not in MOVED_OUT_OF_THE_INTAKE_BLOCK}
    return spec, intake


@pytest.mark.parametrize("name", sorted(GOLDENS))
def test_the_page_schema_accepts_what_the_page_writes(name):
    schema = json.loads(PAGE_SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    errors = [e.message for e in jsonschema.Draft202012Validator(schema).iter_errors(golden(name))]
    assert errors == []


@pytest.mark.parametrize("name", sorted(GOLDENS))
def test_the_schema_package_refuses_the_page_records_as_they_are_for_a_known_reason(name):
    """Interface gap 1 (pinned): the page writes CaseSpec 1.0 lite and keeps three keys in the intake block that CaseSpec 2.0 holds."""
    page = golden(name)
    with pytest.raises(Exception) as spec_error:
        CaseSpec.model_validate(page["case_spec"])
    spec_problems = {".".join(map(str, e["loc"])) + ":" + e["type"] for e in spec_error.value.errors()}
    expected = {"schema_version:literal_error", "case_id:missing", "created_year:missing", "requested_stages:missing", "present_phenotypes:extra_forbidden"}
    assert expected <= spec_problems
    with pytest.raises(Exception) as intake_error:
        CaseIntake.model_validate(page["case_intake"])
    intake_problems = {".".join(map(str, e["loc"])) + ":" + e["type"] for e in intake_error.value.errors()}
    assert intake_problems == {f"{key}:extra_forbidden" for key in MOVED_OUT_OF_THE_INTAKE_BLOCK}


@pytest.mark.parametrize("name", sorted(GOLDENS))
def test_with_the_converter_shim_the_schema_package_accepts_the_page_records_and_agrees_on_the_verdict(name):
    page = golden(name)
    spec, intake = to_schema_package(page)
    CaseSpec.model_validate(spec)
    CaseIntake.model_validate(intake)
    example, expected_verdict = GOLDENS[name]
    reference = s19_output(example)
    assert reference["verdict"] == expected_verdict
    result = triage_raw(spec, intake)
    assert result.verdict == expected_verdict, (name, result.verdict, expected_verdict)
    assert (result.abstention is None) == (reference["abstention"] is None)
    assert result.f1_case_ref == reference["case_ref"]


def test_the_converter_changes_nothing_that_the_page_wrote():
    """The shim only renames, moves and wraps; it must not drop a phenotype, a variant or a test."""
    for name in GOLDENS:
        page = golden(name)
        spec, intake = to_schema_package(page)
        assert [t["hpo_id"] for t in spec["phenotype_terms"] if t["status"] == "present"] == page["case_spec"]["present_phenotypes"]
        assert [t["hpo_id"] for t in spec["phenotype_terms"] if t["status"] == "excluded"] == page["case_spec"]["absent_phenotypes"]
        assert len(spec["variants"]) == len(page["case_spec"]["variants"])
        assert spec["prior_tests"] == page["case_intake"]["prior_tests"]
        assert set(intake) | set(MOVED_OUT_OF_THE_INTAKE_BLOCK) == set(page["case_intake"])
