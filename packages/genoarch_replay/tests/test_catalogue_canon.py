"""The stage catalogue and the canonical form: what a manifest may name, and how every digest in this package is made."""
from __future__ import annotations

import hashlib
import json

import pytest
from genoarch_replay import (
    ALG,
    CANON_LABEL,
    EIGHT_STAGES,
    SYNTHETIC_CATALOGUE,
    StageCatalogue,
    StageInfo,
    UnknownStage,
    canonical_json,
    digest,
    is_case_ref,
    keyed_case_ref,
)
from genoarch_replay.catalogue import GATED_STEPS, NEVER_BATCHED_STEPS
from genoarch_replay.synthetic import SYNTHETIC_ACCOUNT_KEY
from genoarch_schema.canonical import canonical_json as schema_canonical_json
from genoarch_schema.canonical import sha256_hex


def test_the_synthetic_catalogue_holds_59_credits_for_the_eight_stages_and_says_it_is_synthetic():
    assert SYNTHETIC_CATALOGUE.hold_per_case(EIGHT_STAGES) == 59 and len(EIGHT_STAGES) == 8 and "synthetic" in SYNTHETIC_CATALOGUE.source.lower()
    assert all(stage in SYNTHETIC_CATALOGUE for stage in EIGHT_STAGES) and "not_a_stage" not in SYNTHETIC_CATALOGUE
    assert SYNTHETIC_CATALOGUE.get("expression_evidence").credits == 10 and set(SYNTHETIC_CATALOGUE.names()) >= set(EIGHT_STAGES)
    with pytest.raises(UnknownStage):
        SYNTHETIC_CATALOGUE.get("not_a_stage")


def test_batchable_follows_the_step_rules_s12_s13_never_and_s11_only_after_sg4():
    assert NEVER_BATCHED_STEPS == ("S12", "S13") and GATED_STEPS == ("S11",)
    assert not SYNTHETIC_CATALOGUE.batchable("screen_ligand", sg4_passed=True) and not SYNTHETIC_CATALOGUE.batchable("screen_structure", sg4_passed=True)
    assert not SYNTHETIC_CATALOGUE.batchable("repurposing_hypotheses", sg4_passed=False)
    assert SYNTHETIC_CATALOGUE.batchable("repurposing_hypotheses", sg4_passed=True)
    assert SYNTHETIC_CATALOGUE.batchable("variant_frequency", sg4_passed=False)


@pytest.mark.parametrize("rows", [
    [StageInfo("Bad Name", 1)], [StageInfo("ab", 1)], [StageInfo("good_name", -1)], [StageInfo("good_name", True)], [StageInfo("good_name", 1.5)],
    [StageInfo("good_name", 1), StageInfo("good_name", 2)],
])
def test_a_bad_catalogue_row_is_refused_at_construction(rows):
    with pytest.raises(ValueError):
        StageCatalogue(rows, source="test")


def test_digest_is_sha256_of_the_schema_canonical_json_and_the_label_is_stated():
    value = {"b": [1, 2, {"z": None}], "a": "text", "n": 1.5}
    assert digest(value) == sha256_hex(value) == hashlib.sha256(schema_canonical_json(value).encode("utf-8")).hexdigest()
    assert canonical_json(value) == schema_canonical_json(value) and ALG == "sha256" and CANON_LABEL == "sorted-keys-compact-v1"
    assert digest({"a": 1, "b": 2}) == digest({"b": 2, "a": 1}) and digest({"a": 1}) != digest({"a": 2})
    assert json.loads(canonical_json(value)) == value


def test_case_references_have_one_form_and_depend_on_the_key():
    ref = keyed_case_ref("SYN-CASE-0007", SYNTHETIC_ACCOUNT_KEY)
    assert is_case_ref(ref) and not is_case_ref("SYN-CASE-0007") and not is_case_ref("case_XYZ") and not is_case_ref("case_" + "a" * 13) and not is_case_ref(7)
    assert keyed_case_ref("SYN-CASE-0007", SYNTHETIC_ACCOUNT_KEY) == ref != keyed_case_ref("SYN-CASE-0007", b"another synthetic key of enough length")
