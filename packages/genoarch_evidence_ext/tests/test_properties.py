"""Property tests (fixed seed through the profile in conftest.py; max_examples 50)."""

from __future__ import annotations

import re
import string

import pytest
from genoarch_curation import SYNTHETIC_TABLES

pytest.importorskip("hypothesis")
from genoarch_evidence_ext import (  # noqa: E402
    PREDICTOR_ROWS,
    RunContext,
    Transcription,
    WordingError,
    abstention,
    band_level,
    combine_from_reads,
    confirm_tables,
    diff_transcriptions,
    find_forbidden,
    gate_use,
    read_g2p_snapshot,
    render,
)
from hypothesis import given  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from .helpers import g2p_input  # noqa: E402

TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
DAYS = st.dates(min_value=__import__("datetime").date(2024, 1, 1), max_value=__import__("datetime").date(2027, 12, 31)).map(lambda d: d.isoformat())


@given(st.text(alphabet=string.ascii_letters + string.digits + " _.:/+<>=,;()-", max_size=40))
def test_render_never_returns_a_refused_word(value):
    try:
        text = render("NO_ROW_FOR_GENE", gene=value, release="v1")
    except WordingError:
        return
    assert find_forbidden(text) == []


@given(st.lists(st.text(alphabet=string.ascii_lowercase + "_", min_size=1, max_size=60), max_size=4))
def test_resolves_with_entries_are_action_tokens_or_the_record_is_refused(tokens):
    try:
        record = abstention("NO_ROW_FOR_GENE", tokens, gene="GENE_A", release="v1")
    except WordingError:
        assert not all(TOKEN.match(t) for t in tokens)
        return
    assert all(TOKEN.match(t) for t in record["resolves_with"])


@given(st.sampled_from(sorted(PREDICTOR_ROWS)), st.booleans(), st.booleans(), st.sampled_from([None, "2026-12-11"]))
def test_open_only_never_allows_a_class_d_predictor(name, charging, persists, as_of):
    decision = gate_use(name, RunContext("open_only", charging=charging, persists_derived_points=persists, as_of=as_of))
    assert not decision.allowed or decision.licence_class in ("A", "B")


@given(st.floats(min_value=0, max_value=1), st.floats(min_value=0, max_value=1))
def test_banding_never_gives_a_lower_level_to_a_higher_score(a, b):
    cutoffs = [(0.2, "L_low"), (0.5, "L_mid"), (0.8, "L_high")]
    rank = {None: 0, "L_low": 1, "L_mid": 2, "L_high": 3}
    low, high = sorted((a, b))
    assert rank[band_level(low, cutoffs)] <= rank[band_level(high, cutoffs)]


tables = st.dictionaries(st.sampled_from(["L_low", "L_mid", "L_high"]), st.sampled_from([1, 2, 4]), max_size=3)


@given(tables, tables)
def test_the_difference_count_is_symmetric_and_equal_copies_confirm(left, right):
    a = Transcription("rev_A", "SYN-CITE-1", "2026-12-01", left, {}, {})
    b = Transcription("rev_B", "SYN-CITE-1", "2026-12-02", right, {}, {})
    assert len(diff_transcriptions(a, b)) == len(diff_transcriptions(b, a))
    assert (confirm_tables(a, b)["status"] == "confirmed") == (left == right and bool(left))  # two empty copies agree on nothing (review VER21)


@given(DAYS)
def test_a_snapshot_later_than_the_as_of_date_is_never_read(as_of):
    data, pin = g2p_input()
    reads = [read_g2p_snapshot(data, pin, archive_date=d) for d in ("2025-03-01", "2026-03-01")]
    snapshot = combine_from_reads(reads, SYNTHETIC_TABLES, as_of=as_of)["snapshot"]
    assert snapshot["quality"] == "refused" or snapshot["snapshot"] <= as_of
