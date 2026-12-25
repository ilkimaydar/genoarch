"""The synthetic note generator and the recall harness (SF3 F3-13).

The recall figures are measured on notes this package's own generator writes, with vocabulary the detectors know. They say nothing about real clinical
text; the specification's floors (0.99 for patterns, 0.95 for names) are targets for a real-text study, and no test here treats them as met.
"""
import json
import math
import re

import pytest
from genoarch_privacy.data import default_dictionaries, load_heldout
from genoarch_privacy.detect import language_problem
from genoarch_privacy.synthetic import (
    AT,
    EMAIL_DOMAINS,
    HARD_NOTES,
    RECALL_FLOORS,
    SEED,
    STANDARD_NOTES,
    clopper_pearson_lower,
    generate_notes,
    recall_report,
    report_text,
)

from ._golden import assert_golden

NOTES = generate_notes()
STANDARD = [n for n in NOTES if n.stratum == "standard"]
HARD = [n for n in NOTES if n.stratum == "hard"]
PATTERN_KINDS = ("age", "date", "email", "id", "phone", "street", "url_ip")
DICTIONARY_KINDS = ("name_dict", "org_dict", "place_dict")
HELDOUT_KINDS = ("name_heldout", "org_heldout", "place_heldout")
SHAPES = {
    "age": r"[0-9]{1,3}(?: y| years old| years|-year-old| months old)?",
    "email": r"[a-z0-9.]+" + re.escape(AT) + r"[a-z.]+",
    "phone": r"555-01[0-9]{2}|\(555\) 010-01[0-9]{2}|555-010-01[0-9]{2}|\+1 555 010 01[0-9]{2}|555\.010\.01[0-9]{2}",
    "id": r"MRN SYN-[0-9]+|MRN: [0-9]{7}|patient id: SYN-[0-9]+|account number SYN[0-9]+|SSN 000-00-[0-9]{4}|record no\. SYN-[0-9]+|[0-9]{9}",
    "url_ip": r"https://example\.org/case/[0-9]+|www\.example\.com/family/[0-9]+|192\.0\.2\.[0-9]+|2001:db8::[0-9a-f]+|example\.net/portal/[0-9]+",
    "street": r"[0-9]{1,3} Sample (?:Street|Avenue|Road|Lane)",
}


# --- the generator -------------------------------------------------------------------------------------------------------------------------------


def test_the_default_set_has_a_thousand_standard_notes_and_a_hundred_hard_ones():
    assert (STANDARD_NOTES, HARD_NOTES) == (1000, 100)
    assert (len(STANDARD), len(HARD)) == (1000, 100) and len(NOTES) >= 300


def test_the_same_seed_gives_the_same_notes_and_another_seed_gives_other_ones():
    again = generate_notes()
    assert [(n.id, n.text, n.truth, n.distractors) for n in again] == [(n.id, n.text, n.truth, n.distractors) for n in NOTES]
    other = generate_notes(50, 5, seed=SEED + 1)
    assert [n.text for n in other[:50]] != [n.text for n in NOTES[:50]]
    assert generate_notes(50, 5) == generate_notes(50, 5)


def test_a_smaller_set_is_a_prefix_of_the_standard_notes():
    small = generate_notes(30, 4)
    assert [n.text for n in small[:30]] == [n.text for n in NOTES[:30]]
    assert len(small) == 34 and [n.stratum for n in small[30:]] == ["hard"] * 4


def test_note_ids_are_unique_and_say_the_stratum():
    ids = [n.id for n in NOTES]
    assert len(ids) == len(set(ids))
    assert all(n.id.startswith({"standard": "std_", "hard": "hard_"}[n.stratum]) for n in NOTES)


def test_every_truth_span_lies_inside_its_note_and_spans_do_not_overlap():
    for note in NOTES:
        previous = 0
        for truth in sorted(note.truth, key=lambda t: t.start):
            assert previous <= truth.start < truth.end <= len(note.text), note.id
            previous = truth.end
        for distractor in note.distractors:
            assert 0 <= distractor.start < distractor.end <= len(note.text)
            assert not any(t.start < distractor.end and distractor.start < t.end for t in note.truth), note.id


@pytest.mark.parametrize("kind", sorted(SHAPES))
def test_the_truth_spans_of_a_pattern_kind_have_the_shape_of_that_kind(kind):
    surfaces = [n.text[t.start:t.end] for n in STANDARD for t in n.truth if t.kind == kind]
    assert len(surfaces) >= 299
    assert all(re.fullmatch(SHAPES[kind], s) for s in surfaces), [s for s in surfaces if not re.fullmatch(SHAPES[kind], s)][:5]


def test_every_kind_the_notes_carry_is_one_the_report_knows():
    kinds = {t.kind for n in NOTES for t in n.truth}
    hard = {"date_spelled", "email_spelled", "id_spaced", "name_lowercase_family", "name_zero_width", "phone_spelled"}
    assert kinds == {*PATTERN_KINDS, *DICTIONARY_KINDS, *HELDOUT_KINDS, *hard}
    assert {d.kind for n in NOTES for d in n.distractors} == {"eponym", "gene", "measurement"}


def test_every_standard_kind_has_at_least_299_examples_so_that_all_successes_would_show_a_lower_bound_of_0_99():
    counts = {}
    for note in STANDARD:
        for truth in note.truth:
            counts[truth.kind] = counts.get(truth.kind, 0) + 1
    assert min(counts.values()) >= 299, counts
    assert clopper_pearson_lower(min(counts.values()), min(counts.values())) >= 0.99


def test_emails_and_addresses_use_reserved_example_domains_and_phones_end_in_a_01xx_line_number():
    for note in NOTES:
        for truth in note.truth:
            surface = note.text[truth.start:truth.end]
            if truth.kind == "email":
                assert surface.rsplit(AT, 1)[1].endswith(EMAIL_DOMAINS)
            if truth.kind == "phone":
                assert re.search(r"555.*01[0-9]{2}$", surface), surface
            if truth.kind == "url_ip":
                assert re.search(r"example\.(?:org|com|net)|192\.0\.2\.|2001:db8", surface), surface
            if truth.kind == "id" and surface.startswith("SSN"):
                assert surface.startswith("SSN 000-"), surface


def test_names_places_and_organisations_come_from_the_synthetic_lists_only():
    known = default_dictionaries()
    held = load_heldout()
    words = known.given_names | known.surnames | {x.lower() for x in (*held["given_names"], *held["surnames"])}
    places = {w for p in known.places for w in p} | {x.lower() for x in held["places"]}
    for note in STANDARD:
        for truth in note.truth:
            surface = note.text[truth.start:truth.end]
            if truth.kind in ("name_dict", "name_heldout"):
                assert all(w.lower() in words for w in re.findall(r"[A-Za-z]+", surface)), surface
            if truth.kind in ("place_dict", "place_heldout"):
                assert surface.lower().split()[0] in places, surface


def test_held_out_names_are_in_no_detector_dictionary():
    known = default_dictionaries()
    held = load_heldout()
    assert not {x.lower() for x in held["given_names"]} & known.given_names
    assert not {x.lower() for x in held["surnames"]} & known.surnames
    assert not {x.lower() for x in held["places"]} & {w for p in known.places for w in p}
    assert not {x.lower() for x in held["orgs"]} & {" ".join(p) for p in known.orgs}


def test_the_notes_say_what_they_are_in_the_data_files():
    for name in ("synthetic_names.json", "synthetic_places.json", "synthetic_orgs.json", "synthetic_heldout.json"):
        from genoarch_privacy.data import DATA_DIR

        document = json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
        assert document["marker"] == "SYNTHETIC_NOT_REAL_DATA" and "SYNTHETIC" in document["note"], name


def test_standard_notes_are_english_prose_the_detectors_read_and_hard_notes_exist_to_slip_past_them():
    assert all(language_problem(n.text, "en") is None for n in STANDARD)
    assert all(re.search(r"[A-Za-z]", n.text) for n in HARD)


def test_every_domain_after_an_at_sign_in_a_note_is_a_reserved_example_domain_and_no_note_holds_a_template_brace():
    for note in NOTES:
        for domain in re.findall(re.escape(AT) + r"([A-Za-z0-9.-]+)", note.text):
            assert domain.rstrip(".").endswith(EMAIL_DOMAINS)
        assert "{" not in note.text and "}" not in note.text


# --- the exact lower bound --------------------------------------------------------------------------------------------------------------------------


def test_the_bound_for_all_successes_is_a_closed_form():
    assert round(clopper_pearson_lower(299, 299), 3) == 0.990
    assert round(clopper_pearson_lower(59, 59), 4) == 0.9505
    assert clopper_pearson_lower(500, 500) == pytest.approx(0.05 ** (1 / 500))
    assert clopper_pearson_lower(1, 1) == pytest.approx(0.05)


def test_the_bound_is_zero_for_no_data_or_no_success():
    assert clopper_pearson_lower(0, 10) == 0.0 and clopper_pearson_lower(5, 0) == 0.0 and clopper_pearson_lower(0, 0) == 0.0


@pytest.mark.parametrize(("successes", "n"), [(1, 2), (5, 10), (50, 60), (98, 100), (499, 500), (3, 1000)])
def test_the_bound_solves_its_defining_equation(successes, n):
    lower = clopper_pearson_lower(successes, n)
    tail = sum(math.comb(n, i) * lower**i * (1 - lower) ** (n - i) for i in range(successes, n + 1))
    assert tail == pytest.approx(0.05, abs=1e-6)
    assert 0.0 < lower < successes / n


def test_the_bound_grows_with_successes_and_with_sample_size():
    assert clopper_pearson_lower(40, 50) < clopper_pearson_lower(45, 50) < clopper_pearson_lower(50, 50)
    assert clopper_pearson_lower(10, 10) < clopper_pearson_lower(100, 100) < clopper_pearson_lower(1000, 1000)
    assert clopper_pearson_lower(95, 100) < clopper_pearson_lower(950, 1000)


def test_a_looser_level_gives_a_higher_bound():
    assert clopper_pearson_lower(45, 50, alpha=0.10) > clopper_pearson_lower(45, 50, alpha=0.05) > clopper_pearson_lower(45, 50, alpha=0.01)


# --- the report -------------------------------------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def syn_report():
    from genoarch_privacy import make_context, synthetic_label_table

    return recall_report(NOTES, make_context(table=synthetic_label_table()))


def test_the_report_says_plainly_what_it_is_and_is_not(syn_report):
    text = syn_report["what_this_is"]
    assert "synthetic" in text.lower() or "Recall on synthetic notes" in text
    assert "says nothing about real clinical text" in text
    assert syn_report["seed"] == SEED and syn_report["targets_not_claims"] == RECALL_FLOORS == {"pattern": 0.99, "names": 0.95}
    assert syn_report["notes"] == {"standard": 1000, "hard": 100}


def test_the_report_never_says_a_floor_is_met(syn_report):
    dumped = json.dumps(syn_report).lower()
    for word in ("meets", "achieved", "passed", "validated", "certified", "compliant"):
        assert word not in dumped


@pytest.mark.parametrize("kind", PATTERN_KINDS)
def test_pattern_kinds_are_all_removed_in_the_standard_notes(syn_report, kind):
    row = syn_report["kinds"][f"standard/{kind}"]
    assert row["n"] >= 299 and row["removed"] == row["n"] and row["class_correct"] == row["n"]
    assert row["lower_bound_removed_95"] == round(clopper_pearson_lower(row["n"], row["n"]), 4) >= 0.99


@pytest.mark.parametrize("kind", DICTIONARY_KINDS)
def test_dictionary_kinds_are_all_removed_in_the_standard_notes(syn_report, kind):
    row = syn_report["kinds"][f"standard/{kind}"]
    assert row["removed"] == row["n"] and row["class_correct"] == row["n"]


@pytest.mark.parametrize("kind", HELDOUT_KINDS)
def test_held_out_kinds_are_reported_apart_and_their_class_may_differ(syn_report, kind):
    row = syn_report["kinds"][f"standard/{kind}"]
    assert row["n"] >= 250 and row["class_correct"] <= row["removed"] <= row["n"]
    assert row["recall_removed"] == round(row["removed"] / row["n"], 4)


def test_hard_kinds_are_a_separate_stratum_and_are_never_part_of_the_standard_rows(syn_report):
    hard = [k for k in syn_report["kinds"] if k.startswith("hard/")]
    assert len(hard) == 6 and all(not k.startswith("standard/") for k in hard)
    assert all(syn_report["kinds"][k]["n"] >= 10 for k in hard)


def test_each_row_is_consistent(syn_report):
    for name, row in syn_report["kinds"].items():
        assert row["stratum"] == name.split("/")[0] and 0 <= row["class_correct"] <= row["removed"] <= row["n"]
        assert row["recall_class_correct"] <= row["recall_removed"] <= 1.0
        assert row["lower_bound_removed_95"] <= row["recall_removed"] + 1e-9


def test_distractors_are_counted_and_the_altered_rate_is_a_ratio(syn_report):
    assert set(syn_report["distractors"]) == {"eponym", "gene", "measurement"}
    for row in syn_report["distractors"].values():
        assert row["n"] >= 299 and row["altered_rate"] == round(row["altered"] / row["n"], 4)


def test_the_report_text_is_stable_sorted_and_ends_with_a_newline(syn_report):
    text = report_text(syn_report)
    assert text.endswith("\n") and not text.endswith("\n\n")
    assert json.loads(text) == syn_report
    assert report_text(syn_report) == text
    assert text.index('"distractors"') < text.index('"kinds"') < text.index('"seed"')


def test_a_note_set_of_one_hundred_gives_the_same_rows_twice():
    from genoarch_privacy import make_context, synthetic_label_table

    ctx = make_context(table=synthetic_label_table())
    small = generate_notes(100, 10)
    assert report_text(recall_report(small, ctx)) == report_text(recall_report(small, ctx))


def test_the_recall_report_over_the_repository_label_table_matches_its_golden_file(real_ctx):
    report = recall_report(NOTES, real_ctx)
    assert_golden("recall_report.json", report_text(report))
    for kind in (*PATTERN_KINDS, *DICTIONARY_KINDS, *HELDOUT_KINDS):
        assert report["kinds"][f"standard/{kind}"]["removed"] == report["kinds"][f"standard/{kind}"]["n"], kind


def test_the_golden_file_says_what_the_numbers_are(real_ctx):
    from ._golden import GOLDEN_DIR

    golden = json.loads((GOLDEN_DIR / "recall_report.json").read_text(encoding="utf-8"))
    assert "says nothing about real clinical text" in golden["what_this_is"]
    assert golden["targets_not_claims"] == {"names": 0.95, "pattern": 0.99}


def test_eponym_gene_and_measurement_distractors_survive_under_the_repository_label_table(real_ctx):
    report = recall_report(NOTES, real_ctx)
    for kind in ("eponym", "gene", "measurement"):
        assert report["distractors"][kind]["altered"] == 0, kind
