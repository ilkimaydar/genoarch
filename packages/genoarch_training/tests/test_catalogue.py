"""The explanation store (B9) and its use (B10, text generation only): coverage, sync with the stage specs, wording rules, card rendering, status labels and
the natural-frequency confidence sentence."""

from __future__ import annotations

import copy
import json

import pytest
from genoarch_qa.constants import A10_REASONS
from genoarch_schema import StageStatus
from genoarch_training import (
    A10_STATUSES,
    Catalogue,
    CatalogueError,
    ReliabilityBin,
    confidence_text,
    coverage_problems,
    load_catalogue,
    load_reliability,
    map_problems,
    natural_frequency_sentence,
    render_card,
    status_label,
    sync_problems,
    unlabelled_statuses,
    wording_problems,
)
from genoarch_training._base import DEFECT_SENTENCE
from genoarch_training.catalogue import BANNED_IN_WHAT_HAPPENED, CATALOGUE_RULES, NO_NEXT_ACTION, NOT_AVAILABLE, PLAIN_PARTS

from ._helpers import RELIABILITY_FILE


def fresh() -> Catalogue:
    return Catalogue(copy.deepcopy(load_catalogue().data))


def find_card(cat: Catalogue, stage: str, code: str) -> dict:
    return next(c for c in cat.cards if c["key"] == {"stage": stage, "code": code})


def test_the_shipped_catalogue_is_complete_consistent_and_readable():
    cat = load_catalogue()
    assert cat.data["_label"].startswith("DRAFT") or "draft" in cat.data["_label"].lower()
    assert coverage_problems(cat) == [] and map_problems(cat) == []
    problems, grades = wording_problems(cat)
    assert problems == [] and max(grades.values()) == 8.9 and len(grades) == 3 * len(cat.cards)
    assert {c["key"]["code"] for c in cat.cards if c["key"]["stage"] == "*"} == set(A10_REASONS)
    assert len([c for c in cat.cards if c.get("source_kind") == "spec_exact"]) == 6


def test_every_catalogue_rule_has_a_negative_test(tmp_path):
    hit: set[str] = set()

    cat = fresh()
    cat.cards.remove(find_card(cat, "*", "below_threshold"))
    hit |= {p.rule for p in coverage_problems(cat)}

    cat = fresh()
    extra = copy.deepcopy(find_card(cat, "*", "below_threshold"))
    extra["key"]["code"] = "made_up_reason"
    cat.cards.append(extra)
    hit |= {p.rule for p in coverage_problems(cat)}

    cat = fresh()
    cat.status_vocabulary["RUNNING"]["label"] = ""
    hit |= {p.rule for p in coverage_problems(cat)}

    cat = fresh()
    cat.cards.append(copy.deepcopy(cat.cards[0]))
    hit |= {p.rule for p in coverage_problems(cat)}

    cat = fresh()
    find_card(cat, "S01.1a", "TOO_LITTLE_TEXT")["plain"]["not_meaning"] = "  "
    hit |= {p.rule for p in coverage_problems(cat)}

    cat = fresh()
    (tmp_path / "S01 - Deep phenotyping and candidate ranking.md").write_text("A different text with none of the strings.", encoding="utf-8")
    hit |= {p.rule for p in sync_problems(cat, tmp_path)}

    cat = fresh()
    find_card(cat, "*", "below_threshold")["plain"]["headline"] = "Your disease is ruled out"
    hit |= {p.rule for p in wording_problems(cat)[0]}

    cat = fresh()
    find_card(cat, "*", "below_threshold")["plain"]["what_happened"] = (
        "Notwithstanding methodological considerations, quantitative operationalisation of "
        "multidimensional phenotypic heterogeneity precludes straightforward interpretation."
    )
    hit |= {p.rule for p in wording_problems(cat)[0]}

    cat = fresh()
    find_card(cat, "S15.refuse", "S15-REFUSE-RUO")["a10_reason"] = "below_threshold"
    hit |= {p.rule for p in map_problems(cat)}

    assert hit == set(CATALOGUE_RULES)


def test_sync_passes_when_the_spec_text_holds_every_verbatim_string_and_flags_a_missing_file(tmp_path):
    cat = load_catalogue()
    by_file: dict[str, list[str]] = {}
    for card in cat.cards:
        if card.get("source_kind") == "spec_exact":
            by_file.setdefault(card["verbatim_source"]["file"], []).extend(card["verbatim_parts"])
    for name, parts in by_file.items():
        (tmp_path / name).write_text("Invented spec text.\n\n" + "\n\n".join(parts) + "\n", encoding="utf-8")
    assert sync_problems(cat, tmp_path) == []
    (tmp_path / "S08 - Unsolved-case routing.md").unlink()
    found = sync_problems(cat, tmp_path)
    assert found and all("spec file not found" in p.message for p in found) and {p.rule for p in found} == {"CT-06"}
    # whitespace and typographic quotes are normalised before the comparison
    (tmp_path / "S08 - Unsolved-case routing.md").write_text(
        "\n".join(" ".join(p.split()).replace("'", "\u2019") + "  " for p in by_file["S08 - Unsolved-case routing.md"]), encoding="utf-8"
    )
    assert sync_problems(cat, tmp_path) == []


def test_sync_with_the_real_stage_specs_when_the_spec_dir_is_given(spec_root):
    assert sync_problems(load_catalogue(), spec_root) == []


def test_a_malformed_catalogue_is_refused():
    with pytest.raises(CatalogueError):
        Catalogue({"cards": []})
    with pytest.raises(CatalogueError):
        Catalogue(None)  # type: ignore[arg-type]


# The three phrases SL11 section 4.2 names, written out here so that deleting one from the code's own tuple fails this test (the loop below used to walk
# the tuple it was meant to guard, so a deleted phrase also left the test).
SPEC_BANNED_PHRASES = ("ruled out", "healthy", "negative result")


def test_the_phrases_the_spec_bans_are_in_the_banned_list():
    assert set(SPEC_BANNED_PHRASES) <= set(BANNED_IN_WHAT_HAPPENED)


def test_banned_phrases_are_flagged_in_what_happened_too():
    cat = fresh()
    for phrase in sorted(set(BANNED_IN_WHAT_HAPPENED) | set(SPEC_BANNED_PHRASES)):
        card = find_card(cat, "*", "no_evidence_found")
        original = card["plain"]["what_happened"]
        card["plain"]["what_happened"] = f"We found {phrase} here."
        assert any(p.rule == "CT-07" for p in wording_problems(cat)[0]), phrase
        card["plain"]["what_happened"] = original
    assert wording_problems(cat)[0] == []


# ------------------------------------------------------------------------------------------------------------------------------- rendering
def test_a_stage_card_fills_its_placeholders_from_the_stage_fields():
    cat = load_catalogue()
    card = render_card(
        cat, "S08.dossier", "NO_CANDIDATE_REACHES_EVIDENCE", reason="below_threshold", params={"n": 4}, next_action="Add a finding and run again."
    )
    assert card.source == "stage" and card.unfilled == () and card.defect is None and card.notice == ""
    assert "4" in card.what_happened and "Add a finding and run again." in card.what_would_change_it
    assert [name for name, _ in card.parts()] == list(PLAIN_PARTS) and card.verbatim and "{" not in " ".join(text for _, text in card.parts())


def test_a_placeholder_without_a_value_is_shown_as_not_available_and_a_missing_next_step_is_said_plainly():
    cat = load_catalogue()
    card = render_card(cat, "S08.dossier", "NO_CANDIDATE_REACHES_EVIDENCE")
    assert set(card.unfilled) == {"n", "next_action"} and NOT_AVAILABLE in card.what_happened and NO_NEXT_ACTION in card.what_would_change_it
    blank = render_card(cat, "S08.dossier", "NO_CANDIDATE_REACHES_EVIDENCE", params={"n": "  "}, next_action="")
    assert set(blank.unfilled) == {"n", "next_action"}  # an empty string counts as no value; nothing is invented


def test_an_unknown_stage_code_uses_the_generic_card_of_the_reason():
    cat = load_catalogue()
    card = render_card(cat, "S77.something", "NEW_CODE", reason="licence_forbids", detail="a database term", next_action="Use another route.")
    joined = " ".join(text for _, text in card.parts())
    assert card.source == "generic" and "a database term" in joined and "Use another route." in joined and card.unfilled == ()
    upstream = render_card(cat, "S77.something", None, reason="upstream_abstained")
    assert upstream.source == "generic" and upstream.unfilled == ()


def test_no_card_at_all_gives_the_fallback_with_a_defect_to_log():
    cat = load_catalogue()
    card = render_card(cat, "S77.something", "NEW_CODE", reason="not_a_reason", raw_message="raw stage message")
    assert (
        card.source == "fallback"
        and card.notice == DEFECT_SENTENCE
        and card.what_happened == "raw stage message"
        and card.defect
        and "S77.something" in card.defect
    )
    bare = render_card(cat, "S77.something", None)
    assert bare.source == "fallback" and bare.what_happened == "(no message)"


def test_rendering_does_not_change_the_catalogue():
    cat = load_catalogue()
    before = copy.deepcopy(cat.data)
    render_card(cat, "S08.dossier", "NO_CANDIDATE_REACHES_EVIDENCE", params={"n": 1})
    assert cat.data == before


def test_status_labels_cover_the_nine_statuses_and_abstained_is_a_result_not_an_error():
    cat = load_catalogue()
    assert set(A10_STATUSES) == {s for s in cat.status_vocabulary if not s.startswith("_")} and len(A10_STATUSES) == 9
    label, sentence = status_label(cat, "ABSTAINED")
    assert label == "Declined to answer" and sentence and "error" not in label.lower()
    with pytest.raises(KeyError):
        status_label(cat, "CANCELLED")
    with pytest.raises(KeyError):
        status_label(cat, "_source")


def test_statuses_of_the_shared_schema_that_the_catalogue_does_not_label_are_reported_not_hidden():
    missing = unlabelled_statuses(load_catalogue(), [s.value for s in StageStatus])
    assert missing == ["CANCELLING", "CANCELLED"]  # report-only: the spec lists nine statuses, genoarch_schema has eleven
    assert unlabelled_statuses(load_catalogue(), ["_source"]) == ["_source"]


# -------------------------------------------------------------------------------------------------------------------------- confidence text
def test_the_natural_frequency_sentence_for_two_bins_of_the_repository_table():
    bins = load_reliability(RELIABILITY_FILE)
    assert len(bins) == 10 and (bins[0].n, bins[0].k) == (1620, 228) and (bins[6].n, bins[6].k) == (251, 187)
    cat = load_catalogue()
    low, caveat = confidence_text(cat, 0.05, bins)
    assert low == "Of 1,620 past test cases where the tool showed 0% to 10% confidence, the top-ranked disease was the right one in 228."
    mid, _ = confidence_text(cat, 0.65, bins)
    assert mid == "Of 251 past test cases where the tool showed 60% to 70% confidence, the top-ranked disease was the right one in 187."
    assert caveat.startswith("These were solved, published cases.") and "lower" in caveat


def test_confidence_edges():
    cat = load_catalogue()
    bins = load_reliability(RELIABILITY_FILE)
    assert "90% to 100%" in confidence_text(cat, 1.0, bins)[0] and "0% to 10%" in confidence_text(cat, 0.0, bins)[0]
    assert "10% to 20%" in confidence_text(cat, 0.1, bins)[0]  # a boundary belongs to the upper bin
    for bad in (-0.01, 1.01, float("nan")):
        with pytest.raises(ValueError):
            confidence_text(cat, bad, bins)
    with pytest.raises(ValueError, match="no reliability bin"):
        confidence_text(cat, 0.5, [ReliabilityBin(0.0, 0.1, 10, 0.5)])


def test_load_reliability_refuses_bad_files(tmp_path):
    def write(rows):
        path = tmp_path / "r.json"
        path.write_text(json.dumps({"reliability_10": rows}), encoding="utf-8")
        return path

    good = {"bin": [0.0, 0.5], "n": 10, "accuracy": 0.5}
    assert load_reliability(write([good]))[0].k == 5
    for bad in (
        [],
        [{"bin": [0.5, 0.1], "n": 10, "accuracy": 0.5}],
        [{"bin": [0.0, 0.5], "n": 0, "accuracy": 0.5}],
        [{"bin": [0.0, 0.5], "n": 5, "accuracy": 1.5}],
        [{"bin": [0.0], "n": 5, "accuracy": 0.5}],
        [{"n": 5, "accuracy": 0.5}],
        [{"bin": [0.0, 1.5], "n": 5, "accuracy": 0.5}],
        "text",
    ):
        with pytest.raises(CatalogueError):
            load_reliability(write(bad))
    with pytest.raises(CatalogueError):
        load_reliability(write([good]), key="missing")


def test_a_sentence_is_generated_from_counts_and_not_from_a_bare_percentage():
    sentence = natural_frequency_sentence(ReliabilityBin(0.2, 0.3, 465, 0.5397849462365591))
    assert sentence == "Of 465 past test cases where the tool showed 20% to 30% confidence, the top-ranked disease was the right one in 251."
    assert sentence.count("%") == 2  # only the two ends of the confidence range; the answer itself is a count
    assert natural_frequency_sentence(ReliabilityBin(0.0, 0.1, 1620, 0.14074074074074075), "{k} of {n} ({lo}-{hi})") == "228 of 1,620 (0%-10%)"


def test_the_explanation_store_quotes_no_headline_accuracy_figure_and_the_lint_agrees():
    from genoarch_qa import check_headline_pair

    text = json.dumps(load_catalogue().data)
    assert "0.613" not in text and "0.658" not in text and check_headline_pair(text) == []
    unpaired = check_headline_pair("The tool reached disease 0.613 on its own papers.")
    assert unpaired and unpaired[0].code == "HEADLINE_WITHOUT_STRICT"
    paired = "Own-paper disease 0.613 and gene 0.658; strict leave-publication-out 0.232 and 0.305."
    assert check_headline_pair(paired) == []
