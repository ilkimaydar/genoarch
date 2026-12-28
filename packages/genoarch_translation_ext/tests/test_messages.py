"""The exact texts (SB13 section 5): fill, exactness, research-use wording, closed resolves_with values, and readability."""

import pytest
from genoarch_translation_ext import messages as M
from genoarch_translation_ext import vocab as V

from .helpers import fk_grade

FILL = {
    "pathway": "expanded access",
    "gene": "GENE_A",
    "country": "UK",
    "element": "natural history",
    "block": "the trial table",
    "reasons": "x",
    "n": 3,
    "key": "nct_id",
}


def test_eight_abstentions_four_refusals_and_eight_fixed_texts_exist():
    assert len(M.ABSTENTIONS) == 8 and len(M.REFUSALS) == 4
    assert set(M.FIXED) == {"person_note", *[f for f in V.FIXED_IDS if f not in V.SB12_FIXED_IDS]}


@pytest.mark.parametrize("code", sorted(M.ABSTENTIONS))
def test_each_abstention_fills_exactly_and_ends_with_the_research_use_sentence(code):
    entry = M.abstention(code, **FILL)
    assert entry["code"] == code and entry["message"].endswith("Research use only.")
    assert "{" not in entry["message"]
    assert set(entry["resolves_with"]) <= set(V.RESOLVE) and entry["resolves_with"]


def test_a_missing_placeholder_or_unknown_code_is_an_error_not_a_guess():
    with pytest.raises(KeyError):
        M.abstention("S15H-NO_MECHANISM")
    with pytest.raises(KeyError):
        M.abstention("S15H-UNKNOWN")


def test_the_two_refusals_that_belong_to_this_spec_start_as_the_spec_says():
    assert M.refusal("S15L-REFUSE-AUDIT", n=3).startswith("Dossier not shared: 3 claims failed the source check.")
    assert M.refusal("S15M-REFUSE-ATTESTATION").startswith("Export not made: a level 2 export needs a consent attestation")
    assert M.refusal("S15L-REFUSE-AUDIT", n=1).endswith("Nothing was exported.") and M.refusal("S15M-REFUSE-ATTESTATION").endswith("Nothing was exported.")


def test_no_text_orders_or_ranks_or_names_a_verdict():
    banned = ("best", "should", "recommend", "adequate", "sufficient", "diagnos", "eligible")
    texts = [t for t, _ in M.ABSTENTIONS.values()] + list(M.REFUSALS.values()) + list(M.FIXED.values())
    for text in texts:
        assert not any(word in text.lower() for word in banned), text


def test_resolves_with_values_name_evidence_classes_with_no_ordering_verb():
    for _, resolves in M.ABSTENTIONS.values():
        assert all(not value.startswith(("first_", "then_", "prioritise_")) for value in resolves)


def test_readability_proxy_every_text_scores_grade_nine_or_lower():
    texts = [t for t, _ in M.ABSTENTIONS.values()] + list(M.REFUSALS.values()) + list(M.FIXED.values())
    worst = max((fk_grade(t), t[:50]) for t in texts if len(t.split()) >= 25)
    assert worst[0] <= 9.0, worst


def test_the_research_use_notice_is_the_exact_s15_text():
    assert M.RUO_NOTICE.startswith("RESEARCH USE ONLY \u2014 NOT FOR CLINICAL USE")
    assert "not intended to diagnose, cure, mitigate, treat or prevent any disease" in M.RUO_NOTICE
    assert M.RUO_NOTICE.endswith("See the Data Handling Statement.")
