"""`admit` shows the case id and the kind of an envelope only when they have a known form, and a non-mapping input is refused, not an exception.

Finding VER24-IMP81-006. The docstring of `Admission` says its problems carry no values; the id and the kind are shown to the person, so they get the same rule.
"""

import copy
import json

import pytest
from genoarch_collab_training_ext import COMPOSITION_KINDS, ExtSettings, admit
from genoarch_training import demo_cases_dir

from ._helpers import fixture_json

CANARY = "CANARY" + "QZ7 Jane Doe"
BASE = json.loads((demo_cases_dir() / "demo_case_SYNTH-0002.synthetic.json").read_text(encoding="utf-8"))
SIGNED = {"status": "signed", "reviewer_ref": "acct_reviewer", "at": "2026-12-25"}
ARABIC_INDIC_DIGITS = "SYNTH-" + "\u0660\u0661\u0662\u0663"


@pytest.mark.parametrize(
    "case_id",
    [CANARY, "<b>x</b>", "SYNTH-0002\n", ARABIC_INDIC_DIGITS, "synth-0002", "SYNTH-00002", "SYNTH-0002 and more", "", 5, None, ["SYNTH-0002"], {"a": 1}],
)
def test_a_case_id_that_is_not_a_known_form_is_never_shown(case_id):
    out = admit({"case_id": case_id, "kind": "A_profile_sample"})
    assert out.verdict == "refused" and out.case_id == "unparsed"
    assert CANARY not in repr(out) and "<b>" not in repr(out) and "\n" not in out.case_id


@pytest.mark.parametrize("kind", [CANARY, "<i>x</i>", "A_profile_sample\n", "a_profile_sample", "", 5, None, ["A_profile_sample"]])
def test_a_kind_that_is_not_one_of_the_known_kinds_is_never_shown(kind):
    out = admit({"case_id": "SYNTH-0002", "kind": kind})
    assert out.verdict == "refused" and out.kind == "unparsed" and out.case_id == "SYNTH-0002"
    assert CANARY not in repr(out) and "<i>" not in repr(out)


def test_the_three_known_kinds_and_the_two_known_id_forms_are_still_shown():
    assert admit(BASE).case_id == "SYNTH-0002" and admit(BASE).kind == "A_profile_sample"
    stand_in = fixture_json("kind_b_stand_in.synthetic.json")
    refused = admit(stand_in)
    assert (refused.verdict, refused.case_id, refused.kind) == ("refused", "PMID_0000000_synth1", "B_published_phenopacket")
    signed = {**stand_in, "human_review": SIGNED}
    admitted = admit(signed, ExtSettings(gallery_composition="A_plus_B"))
    assert (admitted.verdict, admitted.case_id, admitted.kind) == ("admitted", "PMID_0000000_synth1", "B_published_phenopacket")
    every_kind = {k for kinds in COMPOSITION_KINDS.values() for k in kinds}
    assert every_kind == {"A_profile_sample", "B_published_phenopacket", "C_spiked_genotype"}
    for kind in every_kind:
        assert admit({"case_id": "SYNTH-0002", "kind": kind}).kind == kind


def test_a_refusal_for_a_case_that_fails_the_lint_still_names_the_known_id():
    broken = copy.deepcopy(BASE)
    broken["accuracy_claims_allowed"] = True
    out = admit(broken)
    assert out.verdict == "refused" and out.case_id == "SYNTH-0002" and out.kind == "A_profile_sample"


@pytest.mark.parametrize("not_a_mapping", [None, [], [CANARY], CANARY, 5, b"x"])
def test_an_input_that_is_not_a_mapping_is_refused_with_one_fixed_line(not_a_mapping):
    out = admit(not_a_mapping)  # type: ignore[arg-type]
    assert (out.verdict, out.case_id, out.kind) == ("refused", "unparsed", "unparsed")
    assert len(out.problems) == 1 and CANARY not in repr(out)
    assert out.labels[0].decision_id == "D-SL11-1"
