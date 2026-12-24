"""The detection pipeline: folding, placeholder masking, overlap resolution, chunking, the language gate and the residual (UNRESOLVED) detector."""
import pytest
from genoarch_privacy.constants import CHUNK_CHARS
from genoarch_privacy.detect import (
    ENGLISH_FUNCTION_WORDS,
    FILL,
    MIN_FUNCTION_WORD_RATIO,
    PLACEHOLDER,
    TIER,
    detect_text,
    fold_text,
    language_problem,
    mask_placeholders,
    resolve,
    split_chunks,
)
from genoarch_privacy.hits import CLASS_PRIORITY, Hit
from genoarch_privacy.residual import ACCESSION_CONTEXT, DIGIT_RUN

from ._helpers import AT, detections, redacted_at_e0


def hit(start, end, cls, rule, action="replace", detector="rule"):
    return Hit(start, end, cls, detector, action, rule)


# --- folding ---


def test_fold_keeps_the_length_and_maps_look_alikes_to_ascii():
    text = "\uff11\uff12\uff13 \u0661\u0662 \u2013 a\u00a0b \u2212 \u00e9"
    folded = fold_text(text)
    assert len(folded) == len(text)
    assert folded == "123 12 - a b - \u00e9"


@pytest.mark.parametrize(
    ("text", "surface"),
    [
        ("Call 555\u20130100 now", "555\u20130100"),
        ("Call\u00a0555-0100", "555-0100"),
        ("Phone: \uff15\uff15\uff15-\uff10\uff11\uff10\uff10", "\uff15\uff15\uff15-\uff10\uff11\uff10\uff10"),
        ("MRN\u00a01234567", "MRN\u00a01234567"),
        ("MRN \u0661\u0662\u0663\u0664\u0665\u0666\u0667", "MRN \u0661\u0662\u0663\u0664\u0665\u0666\u0667"),
    ],
)
def test_look_alike_characters_do_not_hide_an_identifier(syn_ctx, text, surface):
    assert any(d[0] == surface and d[1] in ("CONTACT", "ID") for d in detections(syn_ctx, text))


def test_the_report_text_keeps_the_original_characters_outside_the_spans(syn_ctx):
    assert redacted_at_e0(syn_ctx, "Seizures \u2013 onset: MRN\u00a01234567.") == "Seizures \u2013 onset: [ID_1]."


# --- placeholders ---


@pytest.mark.parametrize(
    "text", ["[NAME_1]", "[DATE_12: day 3]", "[DATE_3: 2026]", "[DATE_4: no year]", "[DATE_5: day -14]", "[UNRESOLVED_2]", "[URL_IP_1]", "[ID_9999]"],
)
def test_a_placeholder_is_recognised(text):
    assert PLACEHOLDER.fullmatch(text)


@pytest.mark.parametrize(
    "text",
    [
        "[NAME_]", "[NAME_1", "[FOO_1]", "[name_1]", "[NAME_1234567]", "NAME_1", "[AGE_1]",
        # text dressed as a placeholder: only the three date suffixes the redaction step writes are placeholders
        "[NAME_1: Jane Smith]", "[ID_3: MRN 4455667]", "[DATE_2: pat.test" + AT + "ex.org]", "[DATE_1: day x]", "[DATE_1: 20266]", "[DATE_1: ]",
        "[DATE_1: day]", "[DATE_1: no  year]", "[PLACE_1: day 3]", "[DATE_1:day 3]", "[DATE_1: day 3\n]",
    ],
)
def test_a_near_miss_is_not_a_placeholder(text):
    assert PLACEHOLDER.fullmatch(text) is None


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("Seen [NAME_1: Jane Smith] today", "Jane Smith"),
        ("Seen [ID_3: MRN 4455667] today", "4455667"),
        ("Seen [DATE_2: pat.test" + AT + "ex.org] today", "pat.test"),
        ("Seen [CONTACT_1: 555-0100] today", "555-0100"),
        ("Seen [DATE_1: 2026-03-14] today", "2026-03-14"),
    ],
)
def test_text_dressed_as_a_placeholder_does_not_hide_an_identifier(syn_ctx, text, secret):
    assert secret not in redacted_at_e0(syn_ctx, text)



def test_masking_replaces_placeholders_by_filler_of_the_same_length():
    text = "[NAME_1] met [DATE_2: day 3] near [ID_1]."
    masked = mask_placeholders(text)
    assert len(masked) == len(text)
    assert masked.count(FILL) == len(text) - len(" met  near .")
    assert masked.startswith(FILL) and masked.endswith(FILL + ".")


def test_text_made_only_of_placeholders_finds_nothing(syn_ctx):
    assert detections(syn_ctx, "[NAME_1] and [DATE_2: day 3] and [ID_1] kept") == []


def test_a_name_next_to_a_placeholder_is_still_found(syn_ctx):
    assert ("Pat", "NAME", "replace", "D-NAME") in detections(syn_ctx, "Mother: [NAME_1] saw Pat")


def test_a_url_that_runs_through_a_placeholder_is_cut_around_it_not_dropped(syn_ctx):
    text = "see http://clinic.example.org/[NAME_1]/chart.html now"
    found = detect_text(text, syn_ctx.detect)
    assert [(h.cls, h.rule) for h in found] == [("URL_IP", "R-URL-SCHEME"), ("URL_IP", "R-URL-SCHEME")]
    assert [text[h.start:h.end] for h in found] == ["http://clinic.example.org/", "/chart.html"]


def test_no_hit_ever_covers_a_placeholder(syn_ctx):
    text = "see http://clinic.example.org/[NAME_1]/chart.html and www.example.org/[ID_2]x for [DATE_3: day 4]"
    for h in detect_text(text, syn_ctx.detect):
        assert PLACEHOLDER.search(text[h.start:h.end]) is None


def test_redaction_of_a_url_that_runs_through_a_placeholder_leaves_no_host_behind(syn_ctx):
    out = redacted_at_e0(syn_ctx, "see http://clinic.example.org/[NAME_1]/chart.html now")
    assert "clinic.example.org" not in out
    assert "[NAME_1]" in out


# --- overlap resolution ---


def test_a_weaker_hit_inside_a_stronger_one_is_dropped():
    kept = resolve([hit(2, 5, "NAME", "D-NAME", detector="dict"), hit(0, 9, "ID", "R-ID-LABEL")])
    assert [(h.start, h.end, h.cls, h.rule) for h in kept] == [(0, 9, "ID", "R-ID-LABEL")]


def test_a_weaker_hit_around_a_stronger_one_becomes_their_union():
    kept = resolve([hit(0, 9, "NAME", "D-NAME", detector="dict"), hit(2, 5, "ID", "R-ID-LABEL")])
    assert [(h.start, h.end, h.cls, h.rule) for h in kept] == [(0, 9, "NAME", "M-MERGED")]


def test_a_rule_hit_beats_a_dictionary_hit_inside_it():
    kept = resolve([hit(0, 9, "NAME", "D-NAME", detector="dict"), hit(0, 9, "ID", "R-ID-LABEL")])
    assert [(h.cls, h.rule) for h in kept] == [("ID", "R-ID-LABEL")]


def test_a_title_context_beats_the_guard_over_the_same_word():
    kept = resolve([hit(4, 9, "NAME", "G-EPONYM", action="keep", detector="dict"), hit(4, 9, "NAME", "N-TITLE", detector="dict")])
    assert [(h.rule, h.action) for h in kept] == [("N-TITLE", "replace")]


def test_a_partial_overlap_becomes_the_union_labelled_by_the_longer_hit():
    kept = resolve([hit(0, 5, "NAME", "D-NAME", detector="dict"), hit(3, 9, "ID", "R-ID-LABEL")])
    assert [(h.start, h.end, h.cls, h.rule) for h in kept] == [(0, 9, "ID", "M-MERGED")]


def test_a_union_of_only_unresolved_hits_stays_for_review():
    kept = resolve([hit(0, 5, "UNRESOLVED", "U-UNKNOWN", action="review"), hit(4, 9, "UNRESOLVED", "U-UNKNOWN", action="review")])
    assert [(h.start, h.end, h.action) for h in kept] == [(0, 9, "review")]


def test_hits_that_do_not_overlap_are_all_kept_in_text_order():
    kept = resolve([hit(20, 25, "ID", "R-ID-LABEL"), hit(0, 5, "NAME", "D-NAME", detector="dict"), hit(10, 12, "DATE", "T-DATE-ISO")])
    assert [h.start for h in kept] == [0, 10, 20]


def test_no_two_resolved_hits_overlap_and_the_order_of_input_does_not_matter():
    hits = [hit(i * 3, i * 3 + 5, "NAME" if i % 2 else "ID", "D-NAME" if i % 2 else "R-ID-LABEL") for i in range(12)]
    forward = resolve(hits)
    assert forward == resolve(list(reversed(hits)))
    assert all(a.end <= b.start for a, b in zip(forward, forward[1:]))


def test_the_tier_and_priority_tables_cover_every_prefix_and_class():
    assert set(TIER) == {"R", "T", "N", "G", "D", "U", "F", "M"}
    assert set(CLASS_PRIORITY) == {"NAME", "CONTACT", "ID", "DATE", "AGE", "PLACE", "ORG", "UNRESOLVED", "FAMILY", "URL_IP"}
    assert TIER["R"] > TIER["G"] > TIER["D"] > TIER["U"] > TIER["F"]


# --- chunking ---


def test_a_short_text_is_one_chunk():
    assert split_chunks("a" * 50) == [(0, "a" * 50)]


def test_a_long_text_is_cut_at_line_breaks():
    text = ("x" * 99 + "\n") * 5
    chunks = split_chunks(text, 250)
    assert [(o, len(c)) for o, c in chunks] == [(0, 200), (200, 200), (400, 100)]
    assert "".join(c for _o, c in chunks) == text


def test_a_long_line_is_cut_at_a_space_or_at_the_limit():
    spaced = "word " * 100
    assert [len(c) for _o, c in split_chunks(spaced, 120)] == [120, 120, 120, 120, 20]
    assert [len(c) for _o, c in split_chunks("w" * 1000, 400)] == [400, 400, 200]


def test_chunk_offsets_reassemble_the_text():
    text = "".join(f"line {i} with some words\n" for i in range(3000))
    chunks = split_chunks(text)
    assert len(chunks) > 1 and all(len(c) <= CHUNK_CHARS for _o, c in chunks)
    assert all(text[o:o + len(c)] == c for o, c in chunks)
    assert "".join(c for _o, c in chunks) == text


def test_an_identifier_after_a_chunk_boundary_is_found_at_its_true_offset(syn_ctx):
    filler = "Seizures began early in life.\n" * 1000
    text = filler + "MRN 1234567\n" + filler
    found = [h for h in detect_text(text, syn_ctx.detect) if h.cls == "ID"]
    assert len(found) == 1 and text[found[0].start:found[0].end] == "MRN 1234567"
    assert len(text) > CHUNK_CHARS


# --- language gate ---

ENGLISH = (
    "The child was seen in clinic and the mother reported that the seizures had started after the first birthday with no known trigger or fever at the time."
)


def test_english_prose_passes_the_gate():
    assert language_problem(ENGLISH, "en") is None
    assert language_problem(ENGLISH, None) is None
    assert language_problem(ENGLISH, "en-GB") is None


def test_a_language_tag_other_than_english_is_refused():
    assert language_problem(ENGLISH, "fr") == "language_tag"
    assert language_problem("x", "de") == "language_tag"


def test_text_in_another_script_is_refused():
    assert language_problem("\u3053\u3093\u306b\u3061\u306f\u3001\u4e16\u754c " * 20, None) == "script"


def test_text_that_is_not_english_by_its_function_words_is_refused():
    spanish = (
        "la nina tiene convulsiones desde que nacio y el medico dijo que no era grave pero la madre esta preocupada por el desarrollo del lenguaje "
        "y la marcha porque todavia no camina sola y se cae con frecuencia cuando intenta correr con sus hermanos en el jardin de la casa"
    )
    assert language_problem(spanish, None) == "language_ratio"


def test_text_with_many_stray_symbols_is_refused_as_noise():
    assert language_problem("\u00a7\u00b6\u00a4\u00a6 " * 60, None) == "noise"


def test_a_short_text_is_never_refused_for_its_word_ratio():
    assert language_problem("Zorg quux blarg.", None) is None
    assert language_problem("", None) is None


def test_the_gate_constants_are_what_the_notes_say():
    assert MIN_FUNCTION_WORD_RATIO == 0.05
    assert {"the", "and", "of", "with"} <= ENGLISH_FUNCTION_WORDS


# --- residual detector ---


@pytest.mark.parametrize("text", ["Zorgbert said hello", "He met Zorgbert", "Zorgbert's notes"])
def test_an_unknown_capitalised_word_goes_to_review(syn_ctx, text):
    found = [d for d in detections(syn_ctx, text) if d[0].startswith("Zorgbert")]
    assert found == [("Zorgbert", "UNRESOLVED", "review", "U-UNKNOWN")]


def test_adjacent_unknown_words_form_one_span(syn_ctx):
    assert ("Zorgbert Quilmane", "UNRESOLVED", "review", "U-UNKNOWN") in detections(syn_ctx, "Then Zorgbert Quilmane left")


@pytest.mark.parametrize("text", ["Seizures began early.", "Hypotonia and microcephaly were noted.", "EEG and MRI were normal."])
def test_ordinary_words_and_acronyms_are_not_flagged(syn_ctx, text):
    assert [d for d in detections(syn_ctx, text) if d[1] == "UNRESOLVED"] == []


@pytest.mark.parametrize(
    "text", ["Stage II disease", "Type AB result", "Seizures began early.", "Hypotonia and microcephaly were noted.", "EEG and MRI were normal."],
)
def test_ordinary_words_acronyms_and_numerals_are_not_flagged_by_the_real_table(real_ctx, text):
    assert [d for d in detections(real_ctx, text) if d[1] == "UNRESOLVED"] == []


@pytest.mark.parametrize("text", ["Reference 123456", "ID 1234567 and 12345678", "value 123456 mg"])
def test_a_six_to_eight_digit_run_goes_to_review(syn_ctx, text):
    found = [d for d in detections(syn_ctx, text) if d[3] == "U-DIGITS"]
    assert found and all(d[1:3] == ("UNRESOLVED", "review") for d in found)


@pytest.mark.parametrize("text", ["OMIM 123456", "PMID 12345678", "gene id 123456", "MONDO:0007254", "HP:0001250", "ORPHA 558", "DOI 10.1000/123456"])
def test_a_public_accession_is_not_an_identifier(syn_ctx, text):
    assert [d for d in detections(syn_ctx, text) if d[3] == "U-DIGITS"] == []


def test_a_five_digit_number_and_a_nine_digit_number_are_handled_by_other_rules(syn_ctx):
    assert detections(syn_ctx, "count 12345 cells") == []
    assert ("123456789", "ID", "replace", "R-ID-LONG") in detections(syn_ctx, "case 123456789 here")


def test_the_digit_and_accession_patterns():
    assert DIGIT_RUN.search("a 123456 b") and DIGIT_RUN.search("a 12345 b") is None and DIGIT_RUN.search("a 123456789 b") is None
    assert ACCESSION_CONTEXT.search("see OMIM ") and ACCESSION_CONTEXT.search("see Pmid:") and ACCESSION_CONTEXT.search("see the ") is None


def test_the_residual_span_of_a_possessive_leaves_the_apostrophe_s_out(syn_ctx):
    text = "Zorgbert" + "\u2019s notes"
    assert ("Zorgbert", "UNRESOLVED", "review", "U-UNKNOWN") in detections(syn_ctx, text)


def test_an_email_in_the_text_is_one_span_not_several(syn_ctx):
    text = "write to quuxly.blarg" + AT + "example.org today"
    assert [d for d in detections(syn_ctx, text) if d[1] != "FAMILY"] == [("quuxly.blarg" + AT + "example.org", "CONTACT", "replace", "R-EMAIL")]
