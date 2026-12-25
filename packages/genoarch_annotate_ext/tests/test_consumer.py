"""SB2-17: proposed rows for the message register (SI1), cards (SL11) and edits to neighbouring specifications. Data only: nothing is applied."""

import json

import genoarch_annotate_ext.consumer as cs
import pytest
from genoarch_annotate.codes import HGVS_CODES, SB2_MESSAGES
from genoarch_annotate_ext.decisions import ConsumerEditPolicy, DecisionError

SI1_HEADER = "id\tsource spec and section\tcode\texact text\ttrigger\tstep or layer\taudience\tplain-language note"  # the header of the register file


def test_there_are_29_codes_26_hgvs_and_3_panel_and_one_row_and_one_card_each():
    assert len(cs.ALL_CODES) == 29 == len(set(cs.ALL_CODES)) and len(HGVS_CODES) == 26
    assert set(cs.PANEL_CODES) == {"PANEL_NOT_CHOSEN", "PANEL_TERMS_REFUSED", "PANEL_ASOF_REFUSED"}
    rows, cards = cs.si1_rows(), cs.sl11_cards()
    assert [r["code"].split(" ", 1)[1] for r in rows] == list(cs.ALL_CODES) and [c["key"]["code"] for c in cards] == list(cs.ALL_CODES)


def test_proposed_ids_continue_the_register_and_the_start_is_an_owner_value():
    ids = [r["id"] for r in cs.si1_rows()]
    assert ids[0] == "SI1-M175" and ids[-1] == "SI1-M203" and len(set(ids)) == 29
    assert cs.si1_rows(300)[0]["id"] == "SI1-M300"
    bundle = cs.bundle(ConsumerEditPolicy(first_row_number=300))
    assert bundle["si1_rows"][0]["id"] == "SI1-M300" and bundle["default_assumed"][0]["label"] == "OWNER_VALUE_NOT_THE_DEFAULT"
    assert cs.bundle()["si1_rows"][0]["id"] == "SI1-M175" and cs.bundle()["default_assumed"][0]["label"] == "DEFAULT_ASSUMED"


def test_a_start_that_is_not_a_positive_integer_is_refused_and_so_is_applying_the_edits():
    for bad in (0, -5, True, 1.5):
        with pytest.raises(DecisionError):
            ConsumerEditPolicy(first_row_number=bad)
    with pytest.raises(DecisionError):
        ConsumerEditPolicy(applied_by_this_package=True)


def test_exact_text_is_copied_where_the_spec_has_it_and_marked_where_it_does_not():
    for row in cs.si1_rows():
        code = row["code"].split(" ", 1)[1]
        if code in SB2_MESSAGES:
            assert row["exact text"] == SB2_MESSAGES[code]
        else:
            assert row["exact text"] == "[NO EXACT TEXT IN SPEC]"


def test_the_service_codes_say_that_their_wording_is_this_packages_own():
    rows = {r["code"].split(" ", 1)[1]: r for r in cs.si1_rows()}
    assert "own wording (UNVERIFIED)" in rows["HGVS_SERVICE_NO_ANSWER"]["plain-language note"]
    assert rows["PANEL_TERMS_REFUSED"]["step or layer"] == "SB2 (Step 3c)" and rows["HGVS_SYNTAX"]["step or layer"] == "SB2 (Step 3b)"


def test_every_row_fills_every_register_column_and_the_tsv_has_the_register_header():
    rows = cs.si1_rows()
    assert all(all(str(row[c]).strip() for c in cs.SI1_COLUMNS) for row in rows)
    text = cs.to_tsv(rows, cs.SI1_COLUMNS)
    assert text.splitlines()[0] == SI1_HEADER and len(text.splitlines()) == 30 and text == cs.to_tsv(cs.si1_rows(), cs.SI1_COLUMNS)
    assert all(line.count("\t") == 7 for line in text.splitlines())


def test_every_card_has_the_sl11_shape_a_does_not_mean_line_and_none_of_the_forbidden_phrases():
    for card in cs.sl11_cards():
        assert set(card) >= {"key", "a10_reason", "verbatim_parts", "plain"} and set(card["key"]) == {"stage", "code"}
        plain = card["plain"]
        assert {"headline", "what_happened", "not_meaning", "what_would_change_it", "read_more"} <= set(plain)
        assert "not" in plain["not_meaning"].lower() and plain["headline"].strip()
        blob = json.dumps(card).lower()
        for phrase in cs.FORBIDDEN_IN_CARDS:
            assert phrase not in blob, (card["key"], phrase)


def test_cards_for_abstentions_carry_one_of_the_a10_reasons_and_per_item_codes_carry_none():
    from genoarch_schema import AbstentionReason

    allowed = {r.value for r in AbstentionReason}
    for card in cs.sl11_cards():
        assert card["a10_reason"] is None or card["a10_reason"] in allowed
    by_code = {c["key"]["code"]: c for c in cs.sl11_cards()}
    assert by_code["PANEL_NOT_CHOSEN"]["a10_reason"] and by_code["HGVS_SYNTAX"]["a10_reason"] is None
    assert by_code["PANEL_TERMS_REFUSED"]["a10_reason"] is None and "denial codes" in by_code["PANEL_TERMS_REFUSED"]["a10_reason_status"]
    assert by_code["PANEL_NOT_CHOSEN"]["a10_reason_status"].startswith("proposed")


def test_the_twelve_edits_are_listed_as_proposed_and_none_is_applied():
    edits = cs.consumer_edits()
    assert [e["id"] for e in edits] == ["SB2-C%d" % i for i in range(1, 13)]
    assert {e["status"] for e in edits} == {"proposed, not applied"}


def test_the_bundle_is_plain_data_and_byte_stable():
    one, two = json.dumps(cs.bundle(), sort_keys=True), json.dumps(cs.bundle(), sort_keys=True)
    assert one == two and json.loads(one)["codes"] == 29 and json.loads(one)["notice"].startswith("Research use only")
