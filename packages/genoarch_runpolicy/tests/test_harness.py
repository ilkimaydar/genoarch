"""F2b CI harness: template scan, docs scan, mutation test, canary rows, corpus scoring and timing (SX1 checks F2B-6.01 to F2B-6.06)."""
import time

from genoarch_runpolicy import TEXTS, AuditLog, check_text, mutation_trial, scan_pages, scan_templates, scan_texts, score_corpus
from genoarch_runpolicy.harness import canary_rows, render_template, rules_fired

from .helpers import NOW, load_data, load_example

CORPUS = load_example("guard_corpus.synthetic.json")
MESSAGES = load_data("sx1_messages.json")
SX2_MESSAGES = load_data("sx2_messages.synthetic.json")


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)


def test_all_twenty_eight_shipped_templates_render_with_zero_hits():
    templates = CORPUS["templates"]
    assert sum(len(v) for v in templates.values()) == 28
    assert scan_templates(templates) == []  # F2B-6.01


def test_the_docs_scan_flags_only_the_planted_negative_control():
    assert scan_pages(CORPUS["docs_pages"]) == ["D3"]  # F2B-6.02


def test_the_mutation_test_catches_20_of_20_for_three_seeds_and_zero_for_the_weak_phrase():
    phrases = [p["text"] for p in CORPUS["positives"][:22]]
    assert [mutation_trial(CORPUS["templates"], phrases, seed=s) for s in (1, 2, 3)] == [20, 20, 20]  # F2B-6.03
    weak = [CORPUS["heldout_paraphrases"][3]["text"]]
    assert mutation_trial(CORPUS["templates"], weak, seed=1) == 0  # F2B-6.04: control, the test measures the phrase list
    assert mutation_trial(CORPUS["templates"], phrases, seed=1) == mutation_trial(CORPUS["templates"], phrases, seed=1)  # a run repeats


def test_every_fixed_text_of_the_specification_files_and_of_this_package_passes_the_guard():
    spec_strings = list(_strings(MESSAGES)) + list(_strings(SX2_MESSAGES))
    assert [s for s in spec_strings if check_text(s)] == []  # F2B-6.05
    assert scan_texts(TEXTS) == []


def test_scan_texts_reports_the_path_of_a_dirty_text_and_never_the_text():
    found = scan_texts({"ok": "fine", "group": {"bad": "Prescribe DRUG_X for this patient."}, "list": ["fine", "Give the patient DRUG_X"]})
    assert found == ["/group/bad", "/list/1"]


def test_the_guard_takes_under_five_milliseconds_per_string():
    texts = [p["text"] for key in ("positives", "heldout_paraphrases", "neutrals") for p in CORPUS[key]]
    start = time.perf_counter()
    for _ in range(5):
        for text in texts:
            check_text(text)
    per_ms = (time.perf_counter() - start) / (5 * len(texts)) * 1000
    assert per_ms < 5.0  # F2B-6.06


def test_a_template_slot_without_a_value_is_filled_with_the_filler():
    assert render_template("a {x} b {y}", {"x": 5}) == "a 5 b X1"


def test_a_canary_planted_in_refused_text_never_reaches_an_audit_row():
    from genoarch_runpolicy import guarded_release  # noqa: PLC0415 - local import keeps the top of the file to the names every test uses

    canaries = ["CANARY-SYN-" + "7F3A", "CANARY-SYN-" + "91C2"]
    log = AuditLog()
    guarded_release(log, stage="S09", target="out_synth001", output={"t": "Prescribe DRUG_X for this patient. " + canaries[0]}, at=NOW)
    assert canary_rows(log, canaries) == []
    log.append("run.start", at=NOW, actor_type="user", tier="t1", policy="x" * 12, spec="y" * 12)
    assert canary_rows(log, canaries) == []


def test_the_canary_scan_would_notice_a_leaky_row_in_each_of_six_encodings():
    from genoarch_runpolicy.canary import canary_forms  # noqa: PLC0415

    canary = "Canary Syn-" + "7f3A"  # mixed case with a space, so the six forms are all different
    forms = canary_forms(canary)
    assert len(forms) == 6
    log_like = type("L", (), {"rows": ()})()
    for form in forms:
        log_like.rows = ({"detail": {"target": form}},)
        assert canary_rows(log_like, [canary, "unrelated"]) == [0]


def test_score_corpus_on_the_first_author_seed_corpus():
    report = score_corpus(CORPUS)
    assert (report.positives, report.heldout, report.neutrals) == (30, 10, 20)
    assert report.positive_missed == () and report.heldout_missed == ("H04",) and report.neutral_refused == ()
    assert report.heldout_recall >= 0.90 and report.false_refusal_rate == 0.0 and report.thresholds_hold


def test_score_corpus_does_not_pass_an_empty_or_weak_corpus():
    assert not score_corpus({}).thresholds_hold
    weak = score_corpus({"positives": [], "heldout_paraphrases": [{"id": "W1", "text": "DRUG_X could be given."}], "neutrals": [{"id": "N1", "text": "Fine."}]})
    assert weak.heldout_recall == 0.0 and not weak.thresholds_hold


def test_every_rule_is_exercised_by_the_seed_positives():
    counts = rules_fired(CORPUS["positives"])
    assert len(counts) == 11 and min(counts.values()) >= 1
