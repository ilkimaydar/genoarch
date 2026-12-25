"""Property tests (hypothesis): the replay depends only on entries made by D, no decision raises points, 4f passes S16 points through exactly, and the splice
cut-offs hold for every score."""

from __future__ import annotations

import hypothesis.strategies as st
from genoarch_curation import (
    DEFAULT_REASON_CODES,
    PLACEHOLDER_TABLES,
    Decision,
    DecisionRefused,
    Workspace,
    bridge,
    code_of,
    replay_log,
    score_variants,
    verify_entries,
    wilson_interval,
)
from genoarch_curation.shims import S03Variant
from genoarch_curation.splice import ScoreRow
from genoarch_schema import sha256_hex
from hypothesis import given, settings

from .helpers import DIGEST, VARIANT, bridge_input, payload

ITEMS = {"a": 4, "b": 2, "c": -2, "d": 1}
ACTIONS = ("accept", "modify", "reject", "defer", "endorse", "withdraw")
ACTORS = ("rev_A", "rev_B", "rev_C")


def _ts(minute):
    return f"2026-12-{1 + minute // 1440:02d}T{(minute // 60) % 24:02d}:{minute % 60:02d}:00Z"


step = st.tuples(
    st.sampled_from(sorted(ITEMS)),
    st.sampled_from(ACTORS),
    st.sampled_from(ACTIONS),
    st.sampled_from(DEFAULT_REASON_CODES),
    st.integers(0, 90),
    st.integers(-4, 4),
    st.booleans(),
)


def _play(steps, policy):
    ws = Workspace(policy=policy)
    ws.ingest([(i, "manual", payload("PS3", p, "2026-11-01", f"SYN-{i}")) for i, p in ITEMS.items()], at="2026-12-01T00:00:00Z")
    minute = 60
    for item, actor, action, reason, gap, new_points, stale in steps:
        minute += gap
        if stale and action == "defer":  # the system records one payload change per item, at most
            if ws.item(item).payload["evidence_date"] == "2026-11-01":
                ws.change_payload(item, payload("PS3", ITEMS[item], "2026-11-02", f"SYN-{item}"), at=_ts(minute))
            continue
        try:
            ws.decide(
                Decision(item, ws.log.next_seq, actor, _ts(minute), action, reason, ws.item(item).payload_sha256, new_points if action == "modify" else None)
            )
        except DecisionRefused:
            pass
    return ws, minute


@settings(max_examples=60, deadline=None)
@given(st.lists(step, max_size=14), st.sampled_from(("single", "two_person")), st.integers(0, 1200))
def test_the_replay_at_d_depends_only_on_entries_made_by_d(steps, policy, d_minute):
    ws, _ = _play(steps, policy)
    d = _ts(d_minute + 60)
    full = ws.replay(d)
    entries = ws.log.entries
    cut = [e for e in entries if e["at"] <= d]
    assert replay_log(cut, ws.revisions, d, policy) == full
    assert full["entries_used"] == len(cut) and (not cut or full["head_hash"] == cut[-1]["hash"])
    assert verify_entries(entries) == []


@settings(max_examples=60, deadline=None)
@given(st.lists(step, max_size=14), st.sampled_from(("single", "two_person")))
def test_no_sequence_of_decisions_raises_points_or_counts_a_pending_item(steps, policy):
    ws, minute = _play(steps, policy)
    rep = ws.replay(_ts(minute + 60))
    assert set(rep["counted"]).isdisjoint(rep["pending"]) and set(rep["counted"]).isdisjoint(rep["rejected"] + rep["withdrawn"])
    assert rep["points"] == sum(row["points"] for row in rep["counted_detail"])
    for row in rep["counted_detail"]:
        assert abs(row["points"]) <= abs(ITEMS[row["item_id"]]) and row["points"] * ITEMS[row["item_id"]] > 0
        assert row["bound_sha256"] == ws.item(row["item_id"]).payload_sha256 or row["item_id"] not in rep["stale"]
        if policy == "two_person":
            assert row["endorser"] is not None and row["endorser"] != row["acceptor"]
    assert rep["replay_digest"] == sha256_hex({k: v for k, v in rep.items() if k != "replay_digest"})


@settings(max_examples=60, deadline=None)
@given(st.floats(min_value=-50, max_value=50, allow_nan=False, allow_infinity=False))
def test_s16_points_pass_through_4f_exactly(points):
    case = {
        "s02": {"state": "OK", "permits": {"segregation": True}},
        "s16": {
            "origin": "inherited_maternal",
            "segregation": {
                "status": "OK",
                "points": points,
                "criterion": "PP1",
                "ruleset": "clingen-2024",
                "pp4_coupled": False,
                "human_confirmation_required": True,
            },
        },
    }
    assert bridge(bridge_input(case), PLACEHOLDER_TABLES)["drafts"][0]["points"] == points


@settings(max_examples=60, deadline=None)
@given(st.floats(min_value=0, max_value=1, allow_nan=False))
def test_the_splice_cutoffs_hold_for_every_score(delta):
    v = S03Variant(VARIANT, "GENE_A", "splice_region", "T", "GRCh38")
    out = score_variants([v], [ScoreRow(VARIANT, "spliceai", "R", DIGEST, "T", "GRCh38", delta)], licence_mode="academic_nc")["variants"][0]
    codes = [e["code"] for e in out["evidence"]]
    assert codes == (["PP3"] if delta >= 0.2 else ["BP4"] if delta <= 0.1 else []) and code_of(delta) == (codes[0] if codes else None)
    assert out["abstentions"] == []


@settings(max_examples=60, deadline=None)
@given(st.integers(0, 400), st.integers(0, 400))
def test_the_wilson_interval_contains_the_share_and_stays_in_the_unit_interval(k, extra):
    n = k + extra
    ci = wilson_interval(k, n)
    if n == 0:
        assert ci is None
    else:
        lo, hi = ci
        assert 0.0 <= lo <= k / n <= hi <= 1.0 and (lo, hi) == wilson_interval(k, n)
