"""SB9-14: the transcription harness for the 9c criteria table (OWNER SB9-D2, SB9-D5; LICENCE: the published text is all rights reserved; DEFAULT_ASSUMED)."""

from __future__ import annotations

import copy
import json

from genoarch_target.s9c_criteria import CriteriaTable
from genoarch_target_sub_ext.settings import CHOICE_LABEL, DEFAULT_LABEL, DEFAULT_SETTINGS
from genoarch_target_sub_ext.transcription import (
    SHARED_RUN_LIMIT_WORDS,
    WINDOW,
    criteria_diff,
    external_view,
    own_words_findings,
    reference_digests,
    transcription_report,
    window_digests,
)

from ._helpers import example_doc

SOURCE = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho"  # 17 invented words, not a real criteria text


def _first() -> CriteriaTable:
    return CriteriaTable(**example_doc()["criteria_table_first"])


def _second() -> CriteriaTable:
    return CriteriaTable(**example_doc()["criteria_table_second"])


def _with_text(criterion_id: str, text: str) -> CriteriaTable:
    data = copy.deepcopy(example_doc()["criteria_table_first"])
    for rows in data["approaches"].values():
        for row in rows:
            if row["id"] == criterion_id:
                row["text"] = text
    return CriteriaTable(**data)


def test_the_window_is_the_quote_limit_plus_one_word():
    assert (SHARED_RUN_LIMIT_WORDS, WINDOW) == (14, 15)


def test_digests_are_hashes_of_runs_and_ignore_case_and_punctuation():
    assert window_digests("too short to have a full run") == set()
    digests = window_digests(SOURCE)
    assert len(digests) == 3 and all(len(d) == 64 and set(d) <= set("0123456789abcdef") for d in digests)
    assert window_digests(SOURCE.upper().replace(" ", ",  ")) == digests
    assert reference_digests(SOURCE) == digests
    assert "alpha" not in "".join(digests)  # only digests are kept, never the words


def test_a_text_that_shares_fifteen_words_with_the_source_is_reported_and_fourteen_words_are_not():
    reference = reference_digests(SOURCE)
    fifteen = " ".join(SOURCE.split()[:15])
    fourteen = " ".join(SOURCE.split()[:14])
    assert own_words_findings(_with_text("SYN-SC1", f"Check that {fifteen} holds."), reference) == ["SYN-SC1"]
    assert own_words_findings(_with_text("SYN-SC1", f"Check that {fourteen} holds."), reference) == []
    assert own_words_findings(_first(), reference) == []


def test_the_example_shows_one_copied_run_in_the_second_transcription_only():
    reference = example_doc()["reference_window_digests"]
    assert own_words_findings(_first(), reference) == [] and own_words_findings(_second(), reference) == ["SYN-SC1"]


def test_the_diff_compares_kind_test_and_reference_not_wording():
    out = criteria_diff(_first(), _second())
    assert out["agree"] is False
    assert out["differences"] == [{"approach": "exon_skipping", "id": "SYN-ES2", "change": "field_differs", "field": "ref"}]
    assert "SYN-ES2" in out["identical_wording"] and len(out["identical_wording"]) == 7  # identical wording is a note, not a difference
    assert criteria_diff(_first(), _first())["differences"] == [] and criteria_diff(_first(), _first())["agree"] is True


def test_the_diff_names_rows_present_in_only_one_transcription_and_a_changed_source():
    data = copy.deepcopy(example_doc()["criteria_table_second"])
    dropped = data["approaches"]["rna_knockdown"].pop()
    data["approaches"]["rna_knockdown"].append({**dropped, "id": "SYN-KD9"})
    data["source"]["version"] = "SYN-2"
    out = criteria_diff(_first(), CriteriaTable(**data))
    changes = {(d["id"], d["change"]) for d in out["differences"]}
    assert (dropped["id"], "only_in_first") in changes and ("SYN-KD9", "only_in_second") in changes and (None, "source_differs") in changes


def test_the_external_view_shows_ids_and_never_the_text_by_default():
    view = external_view(_first())
    assert view["text_included"] is False and "texts" not in view
    assert view["approaches"]["exon_skipping"] == ["SYN-ES1", "SYN-ES2", "SYN-ES3"]
    dump = json.dumps(view)
    assert all(row.text not in dump for rows in _first().approaches.values() for row in rows)
    assert view["assumptions"][0]["label"] == DEFAULT_LABEL and view["assumptions"][0]["decision"] == "SB9-D5"


def test_a_caller_choice_of_own_words_adds_the_text_and_changes_the_label():
    view = external_view(_first(), DEFAULT_SETTINGS.with_values(sb9_d5_external_view="own_words"))
    assert view["text_included"] is True and set(view["texts"]) == {r.id for rows in _first().approaches.values() for r in rows}
    assert view["assumptions"][0]["label"] == CHOICE_LABEL


def test_the_external_view_of_an_oligo_block_gives_category_and_ids_only():
    block = {
        "mode": "class",
        "state": "prefill",
        "criteria_source": {"name": "n", "version": "v", "dated": "2026-06-01"},
        "approaches": [
            {
                "approach": "exon_skipping",
                "category": "cannot_assess",
                "criteria": [{"id": "SYN-ES1", "state": "unknown", "ref": "SYN-DOC-1 item 4", "text": "x"}],
            }
        ],
    }
    view = external_view(block)
    assert view["approaches"] == [{"approach": "exon_skipping", "category": "cannot_assess", "criteria_ids": ["SYN-ES1"]}]
    assert "SYN-DOC-1" not in json.dumps(view) and '"x"' not in json.dumps(view)


def test_the_report_never_signs_and_keeps_the_transcription_a_prefill():
    doc = example_doc()
    out = transcription_report(_first(), second=_second(), reference=doc["reference_window_digests"], as_of="2026-12-20")
    assert (out["status"], out["signed"]) == ("prefill_only", False)
    assert out["criteria"] == 8 and out["stale"] is False and out["asof_refused"] is False
    assert out["own_words"]["findings"] == {"first": [], "second": ["SYN-SC1"]} and out["second_person_diff"]["agree"] is False
    assert [(a["decision"], a["label"]) for a in out["assumptions"]] == [("SB9-D2", DEFAULT_LABEL), ("SB9-D5", DEFAULT_LABEL)]


def test_staleness_follows_the_365_day_rule_a_newer_version_and_the_as_of_boundary():
    reference = reference_digests(SOURCE)
    base = {"second": _second(), "reference": reference}
    assert transcription_report(_first(), as_of="2026-12-20", **base)["stale"] is False  # dated 2026-06-01
    assert transcription_report(_first(), as_of="2027-12-20", **base)["stale"] is True
    assert transcription_report(_first(), as_of="2026-12-20", newer_known=True, **base)["stale"] is True
    early = transcription_report(_first(), as_of="2025-01-01", **base)
    assert early["asof_refused"] is True
    assert transcription_report(_first(), as_of="2025-03-25", **base)["asof_refused"] is False


def test_a_missing_second_transcription_is_stated_and_the_choice_to_skip_the_second_person_is_labelled():
    reference = reference_digests(SOURCE)
    missing = transcription_report(_first(), second=None, reference=reference, as_of="2026-12-20")
    assert missing["second_person_diff"]["differences"] is None and missing["second_person_diff"]["missing"] == "second transcription"
    assert missing["own_words"]["findings"]["second"] is None
    skipped = transcription_report(
        _first(), second=_second(), reference=reference, as_of="2026-12-20", settings=DEFAULT_SETTINGS.with_values(sb9_d2_second_person=False)
    )
    assert skipped["second_person_diff"] == {"skipped": True} and skipped["assumptions"][0]["label"] == CHOICE_LABEL
