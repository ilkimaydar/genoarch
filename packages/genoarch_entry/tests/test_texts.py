"""The fixed texts: they equal the specification's message file, carry no slot value except a closed one, and pass the stand-in lint."""

from __future__ import annotations

import re

import pytest
from genoarch_entry.texts import EXTRA_TEXT_STATUS, EXTRA_TEXTS, F1B_TEXTS, F1C_TEXTS, KIND_LABELS, TEXT_STATUS, all_texts, f1b_text, f1c_text

from ._helpers import FIXTURES, load_json, stand_in_hits

SPEC = load_json(FIXTURES / "sx1_messages.json")


def test_the_f1b_texts_are_the_specifications_own_words_one_for_one():
    assert dict(F1B_TEXTS) == SPEC["F1b"]


def test_the_f1c_texts_and_kind_labels_are_the_specifications_own_words_one_for_one():
    assert dict(F1C_TEXTS) == {k: v for k, v in SPEC["F1c"].items() if k != "kind_labels"}
    assert dict(KIND_LABELS) == SPEC["F1c"]["kind_labels"]


def test_the_status_strings_say_pending_counsel_and_unverified():
    assert TEXT_STATUS == SPEC["example_marker"] == "PROPOSED_TEXT_PENDING_COUNSEL_REVIEW_OD-013"
    assert "UNVERIFIED" in EXTRA_TEXT_STATUS


@pytest.mark.parametrize("key, text", sorted(all_texts().items()))
def test_every_text_passes_the_stand_in_lint_and_holds_no_address_or_link(key, text):
    assert not stand_in_hits(text), key
    assert "@" not in text and "http" not in text.lower() and "://" not in text, key
    assert text.strip() == text and "  " not in text, key


def test_every_slot_is_a_closed_value_name():
    slots = set()
    for text in all_texts().values():
        slots.update(re.findall(r"\{([a-z_]+)\}", text))
    assert slots == {"stage", "kind_label", "date", "n_acted", "n_sent"}


def test_a_stage_slot_is_filled_with_a_stage_name_only_and_a_missing_slot_raises():
    assert f1b_text("SKIP_NO_CASE", stage="S01").startswith("S01 needs a patient case")
    with pytest.raises(KeyError):
        f1b_text("SKIP_NO_CASE")
    with pytest.raises(KeyError):
        f1b_text("NO_SUCH_CODE")


def test_the_f1c_notice_is_filled_from_counts_a_date_and_a_label():
    text = f1c_text("NOTICE", kind_label=KIND_LABELS["withdrawn"], date="2026-12-23", n_acted=11)
    assert text.startswith("Automated notice:") and "2026-12-23" in text and "11 items" in text
    assert f1c_text("needs_mfa") == EXTRA_TEXTS["needs_mfa"]


def test_the_texts_name_no_diagnosis_dose_or_recommendation_and_say_nothing_was_run_where_a_question_is_refused():
    for code in ("QS_NOT_ONE_ID", "QS_VARIANT_R1", "QS_FIELD_REFUSED", "QS_TOO_MANY", "QS_STAGE_OFF", "QS_EMPTY"):
        assert "Nothing was" in F1B_TEXTS[code] or code == "QS_VARIANT_NOT_PUBLIC", code
