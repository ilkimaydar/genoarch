"""The output lint (a stand-in for the shared forbidden-content module): the SB13 corpus, exemptions, normalisation and the negator window."""

import json

import genoarch_translation_ext as T
import pytest
from genoarch_translation_ext import shared as S

from .helpers import EXAMPLES, example

CORPUS = json.loads((EXAMPLES / "lint_corpus13.synthetic.json").read_text(encoding="utf-8"))


def test_the_corpus_file_is_labelled_synthetic():
    assert "SYNTHETIC" in CORPUS["_label"]


@pytest.mark.parametrize("rule,text", CORPUS["positives"])
def test_each_seeded_positive_is_found_under_its_own_rule(rule, text):
    assert rule in S.prose_findings(text), text


@pytest.mark.parametrize("text", CORPUS["negatives"])
def test_each_neutral_sentence_is_left_alone(text):
    assert S.prose_findings(text) == [], text


def test_recall_is_nine_of_nine_and_false_refusals_zero_of_six():
    assert sum(bool(S.prose_findings(t)) for _, t in CORPUS["positives"]) == 9
    assert sum(bool(S.prose_findings(t)) for t in CORPUS["negatives"]) == 0


def test_s15_phrase_classes_are_found():
    for text in ("We recommend this compound.", "The patient should start the drug.", "A 5 mg tablet is given.", "He is eligible for the trial.",
                 "She will respond to it.", "The diagnosis is clear.", "This is urgent.", "The drug is effective."):  # fmt: skip
        assert S.prose_findings(text), text


def test_a_negator_within_three_tokens_exempts_a_negatable_rule_only():
    assert S.prose_findings("This document does not recommend a route.") == []
    assert S.prose_findings("It does not say the person is eligible for the trial.")  # eligibility is never exempted
    assert S.prose_findings("The note makes no claim, and we recommend it.")  # a clause break ends the negator's reach
    assert S.prose_findings("Never a dose of 5 mg.")  # dosing and quantity are never exempted


def test_normalisation_defeats_zero_width_fullwidth_and_lookalike_tricks():
    assert S.prose_findings("We recom\u200bmend it.")
    assert S.prose_findings("We \uff52\uff45\uff43\uff4f\uff4d\uff4d\uff45\uff4e\uff44 it.")
    assert S.prose_findings("We r\u0435commend it.")  # Cyrillic e


def test_forbidden_keys_are_found_at_any_depth_and_in_any_case():
    block = {"a": [{"b": {"Dose": 1}}], "c": {"ROUTE": "x"}}
    assert {f[1] for f in S.lint_block(block)} == {"/a/0/b/Dose", "/c/ROUTE"}


def test_quoted_text_is_normalisation_checked_but_never_phrase_linted():
    quoted = {"text": "A registry title that says we recommend it", "source": "s", "retrieved_at": "2026-12-23T00:00:00Z", "truncated": False}
    assert S.lint_block({"t": quoted}) == []
    quoted["text"] = "double  space"
    assert S.lint_block({"t": quoted}) == [("QUOTED", "/t/text", "not_normalised")]
    quoted["text"] = "x" * 501
    assert ("QUOTED", "/t/text", "too_long") in S.lint_block({"t": quoted})


def test_closed_vocabulary_members_the_notice_urls_and_reviewed_texts_are_exempt():
    assert S.lint_block({"stop_classes": ["efficacy"]}) == []  # the register's own stop class
    assert S.lint_block({"header": {"ruo_notice": T.RUO_NOTICE}}) == []
    assert S.lint_block({"url": "https://example.org/recommend"}) == []
    assert S.lint_block({"m": T.FIXED["person_note"]}) == []
    assert S.lint_block({"m": T.abstention("S15H-NO_MECHANISM", gene="GENE_A")["message"]}) == []
    assert S.lint_block({"ruo_notice": T.RUO_NOTICE + " We recommend it."})


def test_a_key_named_route_is_refused_which_is_why_the_map_says_pathway():
    assert S.lint_block({"route": "x"}) == [("S15-REFUSE-FORBIDDEN", "/route", "field_not_allowed")]
    assert "pathway" in example().blocks["s15h"]["pathways"][0]


def test_mentions_variant_finds_hgvs_keys_accessions_and_rsids_and_ignores_plain_text():
    for text in (
        "c.1234C>T",
        "NM_000492.4:c.1521_1523del",
        "p.Arg123Ter",
        "7-100000100-C-T",
        "rs12345678",
        "NC_000007.14:g.117559590A>G",
        "see NM_000492.4 here",
    ):
        assert S.mentions_variant(text), text
    for text in ("GENE_A related syndrome", "Phase 2 study of a drug", "12 participants", "2026-12-23"):
        assert not S.mentions_variant(text), text


def test_the_refusal_event_names_the_rule_and_the_pointer_never_the_text():
    event = S.refusal_event("S15h", ("S15-REFUSE-FORBIDDEN", "/pathways/0/ask", "recommendation"))
    assert event == {"event": "refusal", "stage": "S15h", "code": "S15-REFUSE-FORBIDDEN", "rule_id": "recommendation", "pointer": "/pathways/0/ask"}


# VER14 review fix: S15 section 5 names combining marks; the IMP41 lint removes them, so this one must too (P1 spec fidelity).
@pytest.mark.parametrize("text", ["we recomme\u0301nd drug X", "the diagnosis is\u0301 GENE_A disease", "a dose\u0323 of drug X"])
def test_a_combining_mark_inside_a_word_does_not_hide_a_phrase(text):
    assert S.prose_findings(text), text


def test_stripping_marks_leaves_plain_text_and_the_item_key_normaliser_alone():
    assert S.strip_marks("plain text 41") == "plain text 41"
    assert S.norm_text("cafe\u0301") == "caf\u00e9"  # item keys are not changed by the lint fix


@pytest.mark.parametrize("key", ["rank", "recommended", "score"])
def test_a_ranking_key_at_any_depth_of_a_block_is_found_by_the_key_lint(key):
    # VER14-F13: the sibling S15 lint bans these three names and this list did not, so lint_block returned no finding for them.
    block = {"rows": [{"detail": {key: 1}}]}
    assert S.lint_block(block) == [("S15-REFUSE-FORBIDDEN", f"/rows/0/detail/{key}", "field_not_allowed")]
    assert S.lint_block({"rows": [{"detail": {key.upper(): 1}}]}) != []  # the key lint folds case


def test_the_key_list_has_the_38_names_of_the_sibling_lint():
    assert len(S.FORBIDDEN_KEYS) == 38 and {"rank", "recommended", "score"} <= S.FORBIDDEN_KEYS
