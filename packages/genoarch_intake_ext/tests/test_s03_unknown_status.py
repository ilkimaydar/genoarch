"""VER19-009: an S19 ancestry status that the S03 table does not hold gives None and a coded abstention, never a KeyError that names the token.

Latent today (the statuses of the shipped triage are a closed set), but a new status in a later release would otherwise stop the S03 feed with the token in the
message.
"""
import pytest
from genoarch_intake_ext import AdapterPolicy, to_s03
from genoarch_intake_ext.s03 import ancestry_source

from ._helpers import triaged

SENTINEL = "SENTINEL_STATUS_VALUE"


def result_with_status(status):
    _case, _intake, result = triaged()
    feeds = result.feeds.model_copy(update={"s03": {**result.feeds.s03, "ancestry_status": status}})
    return result.model_copy(update={"feeds": feeds})


@pytest.mark.parametrize("status", [SENTINEL, "", "declared_self", "SOMETHING_ELSE", "DECLARED_SELF "])
def test_a_status_the_table_does_not_hold_has_no_word(status):
    assert ancestry_source(status) is None
    assert ancestry_source(status, AdapterPolicy(ancestry_from_lab="AS_UNKNOWN")) is None


def test_a_status_that_is_not_text_has_no_word_either():
    assert ancestry_source(None) is None  # type: ignore[arg-type]
    assert ancestry_source(["DECLARED_SELF"]) is None  # type: ignore[arg-type]


def test_the_feed_abstains_with_the_shape_code_and_never_repeats_the_status():
    feed = to_s03(result_with_status(SENTINEL))
    assert feed.ancestry_source is None and feed.family is None and feed.prior_negative_test_ids == []
    assert feed.abstention is not None and feed.abstention.code == "ADAPT_FEED_SHAPE"
    assert SENTINEL not in feed.model_dump_json()


def test_the_lab_statement_keeps_its_own_code_and_the_known_statuses_are_unchanged():
    assert to_s03(result_with_status("DECLARED_FROM_LAB")).abstention.code == "ADAPT_ANCESTRY_FROM_LAB_UNMAPPED"
    assert to_s03(result_with_status("DECLARED_FROM_LAB"), AdapterPolicy(ancestry_from_lab="AS_UNKNOWN")).ancestry_source == "unknown"
    assert to_s03(result_with_status("DECLARED_SELF")).ancestry_source == "self"
    assert to_s03(result_with_status("NOT_DECLARED")).ancestry_source == "unknown"
    assert to_s03(result_with_status("DECLINED")).ancestry_source == "unknown"
