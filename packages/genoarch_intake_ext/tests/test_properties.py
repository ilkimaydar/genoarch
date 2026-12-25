"""Property tests (hypothesis, skipped when it is not installed): key round trip, L4 order, allow-list matching and event ids.

The examples are derived from a fixed seed and no example database is written, so a run is repeatable and leaves no file behind.
"""
import datetime
import string

import pytest

hypothesis = pytest.importorskip("hypothesis")
from genoarch_intake.bridge import hgvs_g_to_key  # noqa: E402
from genoarch_intake_ext import GeneAllowList, to_next_evidence, to_s08, trigger_events  # noqa: E402
from genoarch_intake_ext.mapper import key_to_hgvs_g  # noqa: E402
from genoarch_routing.triggers import validate_event  # noqa: E402
from genoarch_schema.intake import TriageRequest  # noqa: E402
from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from ._helpers import example_models  # noqa: E402

FIXED = settings(max_examples=60, deadline=None, database=None, derandomize=True)
CONTIGS = [str(n) for n in range(1, 23)] + ["X", "Y"]
BASES = st.text(alphabet="ACGT", min_size=1, max_size=4)


@FIXED
@given(contig=st.sampled_from(CONTIGS), position=st.integers(min_value=1, max_value=10**9), ref=BASES, alt=BASES)
def test_a_plain_key_survives_the_round_trip_through_the_genomic_string(contig, position, ref, alt):
    key = f"{contig}-{position}-{ref}-{alt}"
    text = key_to_hgvs_g(key)
    assert text is not None and text.startswith("chr" + contig + ":g.")
    assert hgvs_g_to_key(text) == key


@FIXED
@given(priorities=st.lists(st.sampled_from(["HIGH", "MEDIUM", "LOW"]), min_size=0, max_size=25))
def test_the_l4_order_is_by_class_then_input_order_and_nothing_is_lost(priorities):
    requests = [TriageRequest(item_code=f"ASK_{n:02d}", rule="R05", priority=p, effect=f"effect {n}") for n, p in enumerate(priorities)]
    codes = [item.detail.split(":")[0] for item in to_next_evidence(requests).items]
    rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    expected = [r.item_code for r in sorted(requests, key=lambda r: rank[r.priority])]  # sorted() is stable
    assert codes == expected


SYMBOLS = st.text(alphabet=string.ascii_uppercase + string.digits, min_size=1, max_size=8)


@FIXED
@given(listed=st.lists(SYMBOLS, max_size=12), token=SYMBOLS)
def test_a_token_is_allowed_exactly_when_it_was_listed(listed, token):
    allow = GeneAllowList.from_symbols("synthetic-genes-1", listed)
    assert allow.allows(token) == (token in listed)
    assert list(allow.symbols) == sorted(set(listed))


@FIXED
@given(day=st.dates(min_value=datetime.date(2000, 1, 1), max_value=datetime.date(2100, 12, 31)), possible=st.booleans())
def test_event_ids_are_distinct_and_every_event_validates_for_any_date(day, possible):
    _case, _intake, result = example_models()
    events = trigger_events(to_s08(result), case_id="case_synth00002", observed_on=day.isoformat(), include_possible=possible)
    assert events and len({e["event_id"] for e in events}) == len(events)
    for event in events:
        validate_event(event)
