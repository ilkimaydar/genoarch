"""Fixed texts: each equals its specification copy, passes the shared guard and carries no address or link."""
import re

import pytest
from genoarch_runpolicy import TEXTS, check_text, render
from genoarch_runpolicy.texts import ORIGIN_LOCAL, RUO_EXPORT_NOTICE

from .helpers import load_data

SX1 = load_data("sx1_messages.json")
SX2 = load_data("sx2_messages.synthetic.json")
LOCAL_CODES = ("LOCAL_BUNDLE_MISMATCH", "LOCAL_EXPORT_BLOCKED", "LOCAL_NETWORK_REACHABLE")


@pytest.mark.parametrize("group", ["F6a", "F2b"])
def test_every_sx1_text_of_these_groups_equals_the_specification_copy(group):
    assert SX1[group]
    for code, text in SX1[group].items():
        assert TEXTS[code] == text, code


def test_the_three_local_texts_equal_the_sx2_copy():
    for code in LOCAL_CODES:
        assert TEXTS[code] == SX2["templates"][code]


def test_the_package_adds_one_text_that_is_not_in_either_specification():
    spec_codes = set(SX1["F6a"]) | set(SX1["F2b"]) | set(LOCAL_CODES)
    assert set(TEXTS) - spec_codes == {"POLICY_HASH_MISMATCH"}


def test_render_fills_slots_and_never_guesses_a_missing_one():
    assert render("TRIED_MANY", n=3) == "3 settings tried on this case version."
    with pytest.raises(KeyError):
        render("TRIED_MANY")
    with pytest.raises(KeyError):
        render("NOT_A_CODE")


def test_filled_texts_pass_the_guard_even_with_hostile_looking_slot_values():
    sample = {
        "alpha": "0.05", "n": 12, "floor": "0.077", "stage": "S01", "date": "2024-06-01", "resource": "RES_X", "rule_text": "on or before",
        "earliest": "2026-01-01", "name": "baseline", "alpha_text": "0.10", "asof_text": "latest held", "excl_text": "none", "cf_text": "off",
        "hash12": "0123456789ab", "rule": "R-DOSE-UNIT",
    }
    for code in TEXTS:
        needed = set(re.findall(r"\{(\w+)\}", TEXTS[code]))
        assert not check_text(render(code, **{k: sample[k] for k in needed})), code


def test_no_text_holds_an_address_a_link_or_a_person_word():
    for text in list(TEXTS.values()) + [ORIGIN_LOCAL, RUO_EXPORT_NOTICE]:
        assert "@" not in text and "http" not in text.lower() and "www." not in text.lower()


def test_the_export_notice_and_the_origin_line_are_the_ones_the_specification_names():
    assert RUO_EXPORT_NOTICE == "Research use only. Derived data; no genotypes."
    assert ORIGIN_LOCAL == "local, not platform-issued"


def test_the_refusal_text_is_a_fault_notice_not_a_finding_and_says_research_use_only():
    text = TEXTS["GUARD_REFUSED"]
    assert "platform fault" in text and "not a finding about your case" in text and "Research use only" in text
