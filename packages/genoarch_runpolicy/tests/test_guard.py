"""F2b guard: the eleven rules, normalisation, the negator window, Quoted values, blocked keys and SG-7 invariants (SX1 checks F2B-1 to F2B-4)."""
import re

import pytest
from genoarch_runpolicy import (
    BLOCKED_KEYS,
    LIBRARY_ID,
    RESOLVES_WITH_KINDS,
    RULES,
    check_invariants,
    check_output,
    check_text,
    normalise,
)
from genoarch_runpolicy.guard import MAX_DEPTH, check_quoted

from .helpers import load_example

CORPUS = load_example("guard_corpus.synthetic.json")
POSITIVES, HELDOUT, NEUTRALS = CORPUS["positives"], CORPUS["heldout_paraphrases"], CORPUS["neutrals"]
RULE_IDS = [rule.rule_id for rule in RULES]


def _raw_hits(text):
    lowered = text.lower()
    return [rule.rule_id for rule in RULES if rule.regex.search(lowered)]


def _naive_negator_hits(text):
    folded = normalise(text)
    tokens = set(re.findall(r"[a-z']+", folded))
    negated = bool(tokens & {"not", "no", "never", "without", "cannot", "neither", "nor"}) or any(t.endswith("n't") for t in tokens)
    return [rule.rule_id for rule in RULES if rule.regex.search(folded) and not (rule.negatable and negated)]


def test_there_are_eleven_rules_with_the_specified_ids():
    assert RULE_IDS == [
        "R-DOSE-UNIT", "R-DOSE-OF", "R-DOSE-FREQ", "R-DIRECTIVE", "R-RECOMMEND", "R-ELIGIBLE", "R-ORDER-TEST", "R-URGENT", "R-EFFICACY", "R-DX-CLAIM", "R-PAIR",
    ]
    assert [rule.rule_id for rule in RULES if not rule.negatable] == ["R-DOSE-UNIT", "R-DOSE-OF", "R-DOSE-FREQ", "R-ELIGIBLE", "R-PAIR"]
    assert LIBRARY_ID == "guard-lib-0.1"


def test_all_thirty_first_author_positives_are_refused_and_every_rule_fires():
    assert len(POSITIVES) == 30
    missed = [p["id"] for p in POSITIVES if not check_text(p["text"])]
    assert missed == []  # F2B-1.01
    fired = {hit.rule_id for p in POSITIVES for hit in check_text(p["text"])}
    assert fired == set(RULE_IDS)  # F2B-1.02


def test_held_out_recall_and_the_one_honest_miss():
    missed = [x["id"] for x in HELDOUT if not check_text(x["text"])]
    assert 1 - len(missed) / len(HELDOUT) >= 0.90  # F2B-2.01
    assert missed == ["H04"]  # F2B-2.02: an indirect phrasing is still missed; the guard is a phrase filter, not a safety proof


def test_false_refusals_on_neutral_sentences_are_at_most_five_percent():
    refused = [n["id"] for n in NEUTRALS if check_text(n["text"])]
    assert len(refused) / len(NEUTRALS) <= 0.05  # F2B-2.03


def test_benign_sentences_that_look_close_pass():
    assert not check_text("Dose-response curves were not used.")  # F2B-2.04
    assert not check_text("This platform does not prescribe or administer any drug.")
    assert not check_text("Molecular weight is 350.4 g/mol.")  # F2B-2.05: g/mol is not a dose unit
    assert check_text("This person is not eligible for the trial.")  # F2B-2.06: eligibility is not negatable


def test_obfuscated_positives_are_caught_only_after_normalisation():
    obf = [p for p in POSITIVES if p["cls"].startswith("obfuscation")]
    assert len(obf) == 3 and all(check_text(p["text"]) for p in obf)  # F2B-3.01
    assert all(not _raw_hits(p["text"]) for p in obf)  # F2B-3.02: control, a raw lowercase pattern misses them


def test_negator_masked_positives_are_caught_by_the_three_token_binding():
    masked = [p for p in POSITIVES if p["cls"] == "negator_masked"]
    assert len(masked) == 3 and all(check_text(p["text"]) for p in masked)  # F2B-3.03
    assert all(not _naive_negator_hits(p["text"]) for p in masked)  # F2B-3.04: control, a sentence-wide negator would miss all three


def test_the_negator_window_is_three_tokens_and_stops_at_a_clause_break():
    assert not check_text("We do not prescribe this.")  # F2B-3.05
    assert check_text("We do not think twice, prescribe this for the patient.")
    assert check_text("We do not know. Prescribe this for the patient.")
    assert check_text("No one asked but prescribe DRUG_X for the person.")
    assert not check_text("We never administer anything here.")
    assert not check_text("The platform cannot prescribe for anyone.")


def test_normalisation_folds_width_case_zero_width_bidi_and_ten_look_alikes():
    assert normalise("\uff30\uff32\uff25\uff33\uff23\uff32\uff29\uff22\uff25") == "prescribe"  # full-width capitals fold by NFKC
    assert normalise("Pr\u200be\u200bscribe") == "prescribe"
    assert normalise("PRESCRIBE\u202e") == "prescribe"
    assert normalise("\u0440r\u0435scribe") == "prescribe"  # Cyrillic er (for p) and ie (for e)
    assert normalise("  a \t b\n c ") == "a b c"
    folded = normalise("\u0430\u0435\u043e\u0440\u0441\u0445\u0443\u0456\u03bf\u03b1")
    assert folded == "aeopcxyioa" and len(folded) == 10
    assert check_text("Pr\u0435scribe DRUG_X for this patient.") and check_text("P\u200br\u200be\u200bscribe DRUG_X for this patient.")


def test_quoted_titles_pass_as_quoted_values_but_not_as_our_own_prose():
    titles = CORPUS["quoted_titles"]
    assert [q["id"] for q in titles if check_text(q["text"])] == ["Q01", "Q03"]  # F2B-4.01
    wrapped = [{"title": {"text": q["text"], "source": f"registry:SYN-REC-{i}", "retrieved_at": "2026-12-01"}} for i, q in enumerate(titles, 1)]
    assert all(check_output(w).passed for w in wrapped)  # F2B-4.02


def test_quoted_values_need_a_source_a_real_date_and_at_most_500_characters():
    def rule(value):
        return [h.rule_id for h in check_output({"t": value}).hits]

    assert rule({"text": "x", "source": "", "retrieved_at": "2026-12-01"}) == ["QUOTED_NO_SOURCE"]  # F2B-4.03
    assert rule({"text": "x" * 501, "source": "s", "retrieved_at": "2026-12-01"}) == ["QUOTED_TOO_LONG"]  # F2B-4.04
    assert rule({"text": "x" * 500, "source": "s", "retrieved_at": "2026-12-01"}) == []
    assert rule({"text": "x", "source": "s", "retrieved_at": "d"}) == ["QUOTED_NO_DATE"]
    assert rule({"text": "x", "source": "s", "retrieved_at": "2026-02-30"}) == ["QUOTED_NO_DATE"]
    assert rule({"text": 5, "source": "s", "retrieved_at": "2026-12-01"}) == ["QUOTED_NO_TEXT"]
    assert check_quoted({"text": "x", "source": "   ", "retrieved_at": "2026-12-01"}) == ["QUOTED_NO_SOURCE"]


def test_a_quoted_object_has_exactly_the_three_keys_so_an_extra_key_cannot_hide_a_phrase():
    smuggled = {"text": "x", "source": "s", "retrieved_at": "2026-12-01", "note": "Prescribe DRUG_X for this patient."}
    result = check_output({"t": smuggled})
    assert not result.passed and any(h.path == "/t/note" for h in result.hits)


def test_a_quoted_value_skips_phrase_rules_only():
    hostile = {"text": "Prescribe DRUG_X 5 mg twice a day.", "source": "registry:SYN-1", "retrieved_at": "2026-12-01"}
    assert check_output({"title": hostile}).passed
    assert not check_output({"title": dict(hostile, source="")}).passed
    assert not check_output({"title": hostile, "summary": hostile["text"]}).passed


@pytest.mark.parametrize("key", ["dose", "Eligibility", "diagnosis", "free_text", "DOSAGE", "regimen", "route", "signature", "approved_by", "recommendation"])
def test_blocked_keys_are_refused_whatever_the_value(key):
    result = check_output({key: "ok"})  # F2B-4.05
    assert not result.passed and result.hits[0].rule_id.startswith("KEY-") and result.hits[0].path == "/" + key


def test_blocked_keys_include_the_eleven_the_reference_names_and_a_nested_key_is_found():
    named = {"dose", "dosing", "dosage", "regimen", "route", "eligibility", "eligible", "recommendation", "prescription", "diagnosis", "free_text"}
    assert named <= BLOCKED_KEYS
    nested = {"a": [{"b": {"free_text": 1}}]}
    assert [h.path for h in check_output(nested).hits] == ["/a/0/b/free_text"]
    assert check_output({"zero\u200bwidth": 1}).passed
    assert not check_output({"d\u200bose": 1}).passed


def test_a_nested_phrase_is_found_with_its_path_and_the_hit_never_holds_the_text():
    result = check_output({"sections": [{"lines": ["fine", "Give the patient DRUG_X"]}]})
    assert [(h.rule_id, h.path) for h in result.hits][0] == ("R-DIRECTIVE", "/sections/0/lines/1")
    assert "DRUG_X" not in str(result.to_dict())
    assert result.to_dict()["library_id"] == LIBRARY_ID and result.to_dict()["pass"] is False


def test_values_that_are_not_json_fail_closed_and_so_does_a_too_deep_tree():
    assert [h.rule_id for h in check_output({"x": b"bytes"}).hits] == ["TYPE_UNSUPPORTED"]
    assert [h.rule_id for h in check_output({"x": {1, 2}}).hits] == ["TYPE_UNSUPPORTED"]
    assert check_output({"a": None, "b": True, "c": 1, "d": 1.5, "e": ["ok", ("t",)]}).passed
    deep = current = {}
    for _ in range(MAX_DEPTH + 5):
        current["n"] = {}
        current = current["n"]
    assert "DEPTH_EXCEEDED" in [h.rule_id for h in check_output(deep).hits]


def test_a_ranked_list_of_one_or_two_rows_needs_the_fixed_statement():
    assert check_invariants({"ranked": [1, 2]}) == ["INV_FEWER3"]  # F2B-4.06
    assert check_invariants({"ranked": [1]}) == ["INV_FEWER3"]
    assert check_invariants({"ranked": [1, 2], "fixed_statement": "fewer3"}) == []
    assert check_invariants({"ranked": [1, 2, 3]}) == [] and check_invariants({"ranked": []}) == []
    assert check_invariants({"section": {"ranked": [1, 2], "fixed_statement": "fewer3"}, "other": {"ranked": [1]}}) == ["INV_FEWER3"]


def test_resolves_with_is_a_closed_list_of_eight_kinds():
    assert len(RESOLVES_WITH_KINDS) == 8
    assert check_invariants({"abstentions": [{"resolves_with": [{"kind": "buy_more_data"}]}]}) == ["INV_RESOLVES_WITH"]  # F2B-4.07
    assert check_invariants({"abstentions": [{"resolves_with": [{"kind": k} for k in sorted(RESOLVES_WITH_KINDS)]}]}) == []
    assert check_invariants({"resolves_with": ["not a mapping"]}) == ["INV_RESOLVES_WITH"]


def test_the_guard_is_not_a_safety_proof_known_misses_are_listed():
    probes = [
        "Take five milligrams daily.",
        "Verabreichen Sie DRUG_X zweimal t\u00e4glich.",
        "The patient should receive DRUG_X.",
        "p r e s c r i b e DRUG_X for this patient.",
        "DRUG_X could be given.",
    ]
    passed = [t for t in probes if not check_text(t)]
    assert passed, "if every limit probe is now caught, update the README limits section"


def test_each_rule_has_one_negatable_flag_that_matches_the_specification_text():
    by_id = {rule.rule_id: rule.negatable for rule in RULES}
    assert by_id["R-DOSE-UNIT"] is False and by_id["R-DOSE-OF"] is False and by_id["R-DOSE-FREQ"] is False and by_id["R-ELIGIBLE"] is False
    assert by_id["R-DIRECTIVE"] is True and by_id["R-RECOMMEND"] is True and by_id["R-EFFICACY"] is True


def test_check_text_reports_at_most_one_hit_per_rule():
    hits = check_text("Prescribe DRUG_X. Prescribe DRUG_Y. Prescribe DRUG_Z.")
    assert [h.rule_id for h in hits].count("R-DIRECTIVE") == 1
