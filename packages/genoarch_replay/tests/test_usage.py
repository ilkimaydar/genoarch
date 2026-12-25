"""SX2-19, SX2-20 and SX2-21: the group usage rollup, the recharge CSV and the plan preview (acceptance tests E01 to E09)."""
from __future__ import annotations

import csv
import io
from collections import defaultdict

import pytest
from genoarch_replay import (
    Caller,
    CsvWithheld,
    LabelList,
    PreviewModel,
    UsageEvent,
    basic_name_check,
    plan_preview,
    privacy_name_check,
    recharge_csv,
    usage_report,
)
from genoarch_replay.catalogue import EIGHT_STAGES, SYNTHETIC_CATALOGUE
from genoarch_replay.usage import RECHARGE_HEADER, UNLABELLED, UsageError, within_fraction

from ._helpers import FIXTURES, SYNTHETIC_LABEL, header_lines, read_csv_rows

LABELS = {"lab-a": LabelList("lab-a", {"CL-01": "Client one", "CL-02": "Client two"}), "lab-b": LabelList("lab-b", {"CL-01": "Client one"})}
LAB_A, LAB_B = Caller("lab_admin", ("lab-a",)), Caller("lab_admin", ("lab-b",))
INSTITUTION = Caller("institution_admin", ("lab-a", "lab-b"))


def load_events():
    return [UsageEvent(r["event_date"], r["workspace"], r["member"], r["client_label"], r["run_id"], r["stage"], int(r["units"]), r["price_version"],
                       int(r["credits_settled"])) for r in read_csv_rows("f2a_usage_events.synthetic.csv")]


def ledger_totals():
    totals = defaultdict(int)
    for row in read_csv_rows("f2a_ledger.synthetic.csv"):
        totals[row["workspace"]] += -int(row["amount"])
    return dict(totals)


def rollup_of(caller, period="2026-12", events=None, **kw):
    report = usage_report(caller, period, load_events() if events is None else events, LABELS, **kw)
    return report


def test_e01_each_admin_sees_only_their_own_workspace_and_the_institution_sees_both():
    a, b, both = rollup_of(LAB_A), rollup_of(LAB_B), rollup_of(INSTITUTION)
    assert [r.workspace for r in a.rollups] == ["lab-a"] and [r.workspace for r in b.rollups] == ["lab-b"]
    assert [r.workspace for r in both.rollups] == ["lab-a", "lab-b"]
    assert both.rollups[0].total + both.rollups[1].total == a.rollups[0].total + b.rollups[0].total


def test_e02_a_caller_who_is_not_an_admin_is_refused_and_sees_nothing():
    for role in ("analyst", "member", "", "Lab_Admin"):
        report = rollup_of(Caller(role, ("lab-a",)))
        assert report.refused_code == "USAGE_NOT_ADMIN" and report.message == "Usage reports are available to workspace admins only." and report.rollups == ()
    assert not rollup_of(LAB_A).refused_code and rollup_of(LAB_A).message is None


def test_e03_rollup_totals_equal_the_ledger_settles_to_the_credit():
    totals = ledger_totals()
    a, b = rollup_of(LAB_A, ledger_settled=totals), rollup_of(LAB_B, ledger_settled=totals)
    assert (a.rollups[0].total, b.rollups[0].total) == (totals["lab-a"], totals["lab-b"]) and a.ledger_mismatch == () and b.ledger_mismatch == ()


def test_e04_a_dropped_event_makes_the_rollup_differ_flags_it_and_withholds_the_csv():
    events = load_events()
    short = [e for i, e in enumerate(events) if i != 5]
    report = rollup_of(LAB_A, events=short, ledger_settled=ledger_totals())
    assert report.ledger_mismatch == ("lab-a",)
    with pytest.raises(CsvWithheld, match="differs from the ledger"):
        recharge_csv(report.rollups[0], ledger_settled=ledger_totals()["lab-a"])


@pytest.mark.parametrize("workspace,caller", [("lab-a", LAB_A), ("lab-b", LAB_B)])
def test_e05_the_recharge_csv_is_byte_equal_to_the_sx2_fixture_and_holds_no_identifier(workspace, caller):
    rollup = rollup_of(caller, ledger_settled=ledger_totals()).rollups[0]
    text, event = recharge_csv(rollup, ledger_settled=ledger_totals()[workspace], header_comment=SYNTHETIC_LABEL)
    name = f"f2a_recharge_{workspace}_2026-12.synthetic.csv"
    assert text == (FIXTURES / name).read_text(encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO("".join(ln for ln in text.splitlines(True) if not ln.startswith("#")))))
    assert tuple(rows[0]) == RECHARGE_HEADER == ("period", "workspace", "client_label", "stage", "runs", "credits")
    assert sum(int(r["credits"]) for r in rows) == rollup.total and header_lines(name)[0] == "# " + SYNTHETIC_LABEL
    body = "\n".join(ln for ln in text.splitlines() if not ln.startswith("#"))
    for banned in ("run_synth", "case_", "SYN-", "@", "a1", "a2", "a3", "b1", "b2", "b3"):
        assert banned not in body, banned
    assert event.to_dict() == {"action": "usage.export", "detail": {"period": "2026-12", "rows": str(len(rows))}, "outcome": "allowed"}


def test_e06_events_with_no_label_or_a_label_outside_the_list_are_grouped_as_unlabelled():
    a, b = rollup_of(LAB_A).rollups[0], rollup_of(LAB_B).rollups[0]
    assert {r.client_label for r in a.rows} == {"CL-01", "CL-02", UNLABELLED} and {r.client_label for r in b.rows} == {"CL-01", UNLABELLED}
    stray = [UsageEvent("2026-12-03", "lab-b", "b9", "CL-77", "run_x_0001", "variant_frequency", 1, "p1", 3)]
    rows = rollup_of(LAB_B, events=stray).rollups[0].rows
    assert [(r.client_label, r.stage, r.runs, r.credits) for r in rows] == [(UNLABELLED, "variant_frequency", 1, 3)]  # CL-77 is not in lab-b's closed list
    other_ws = [UsageEvent("2026-12-03", "lab-a", "a9", "CL-02", "run_x_0002", "variant_frequency", 1, "p1", 3)]
    assert rollup_of(LAB_B, events=other_ws).empty  # an event of another workspace is not counted in this one


def test_a_zero_credit_event_is_not_usage_and_a_run_counts_once_per_group():
    b = rollup_of(LAB_B).rollups[0]
    row = next(r for r in b.rows if (r.client_label, r.stage) == ("CL-01", "repurposing_hypotheses"))
    assert row.runs == 4 and row.credits == 60  # the fixture holds a fifth run with a zero-credit settle: not counted
    twice = [UsageEvent("2026-12-03", "lab-a", "a1", "CL-01", "run_x_0001", "variant_frequency", 1, "p1", c) for c in (3, 3)]
    assert [(r.runs, r.credits) for r in rollup_of(LAB_A, events=twice).rollups[0].rows] == [(1, 6)]


def test_e07_a_period_with_no_usage_is_an_empty_report_and_no_estimate():
    report = rollup_of(LAB_A, period="2026-10")
    assert report.empty and report.rollups == () and report.message == "No usage was recorded in 2026-10." and report.refused_code is None
    assert "total" not in report.to_dict() and report.to_dict()["rollups"] == []


def test_a_late_event_recomputes_the_closed_month_with_an_as_of_stamp_and_never_reprices():
    events = load_events()
    base = rollup_of(LAB_A, events=events).rollups[0]
    late = events + [UsageEvent("2026-12-30", "lab-a", "a1", "CL-02", "run_synth_late", "variant_frequency", 1, "p0", 3)]
    again = rollup_of(LAB_A, events=late, as_of="2027-01-04").rollups[0]
    assert again.total == base.total + 3 and again.as_of == "2027-01-04" and base.as_of is None  # the price version of the late event is kept as it was
    text, _ = recharge_csv(again)
    assert "# recomputed for late events, as of 2027-01-04" in text.splitlines()
    assert again.to_dict()["as_of"] == "2027-01-04" and "as_of" not in base.to_dict()


def test_a_price_change_never_rewrites_a_past_month():
    events = load_events()
    repriced = [UsageEvent(e.event_date, e.workspace_id, e.member, e.client_label_id, e.run_id, e.stage, e.units, "p2", e.credits_settled) for e in events]
    # credits come from the settle, not a price table
    assert rollup_of(LAB_A, events=events).rollups[0].to_dict() == rollup_of(LAB_A, events=repriced).rollups[0].to_dict()


def test_e08_the_plan_preview_is_within_ten_percent_of_settled_cost_and_e09_the_hold_is_not():
    rows = read_csv_rows("f2a_plan_preview_vs_settled.synthetic.csv")
    assert len(rows) == 20
    model = PreviewModel(likely_permille=864)  # the fixture's training ratio 0.8636, to the permille
    settled = sum(float(r["settled"]) for r in rows)
    likely = sum(model.per_case(int(r["hold"]))["likely"] for r in rows)
    assert within_fraction(likely, settled) and abs(likely - sum(float(r["preview_likely"]) for r in rows)) < 1.0
    holds = sum(float(r["hold"]) for r in rows)
    assert not within_fraction(holds, settled)  # E09: the hold as a preview misses the bar
    for r in rows:
        assert abs(model.per_case(int(r["hold"]))["likely"] - float(r["preview_likely"])) <= 0.1 + 1e-9, r["run_id"]  # one tenth, plus float noise
        assert model.per_case(int(r["hold"]))["high"] == float(r["hold"])
    with pytest.raises(UsageError):
        within_fraction(1.0, 0.0)


def test_plan_preview_gives_a_low_likely_high_range_per_label_and_counts_stray_labels_as_unlabelled():
    labels = LABELS["lab-a"]
    preview = plan_preview(labels, {"CL-01": 10, "CL-02": 4, "CL-99": 2, "none": 1}, EIGHT_STAGES, SYNTHETIC_CATALOGUE)
    by = {p.client_label: p for p in preview.by_label}
    assert list(by) == ["CL-01", "CL-02", "unlabelled"] and by["unlabelled"].planned_runs == 3
    assert by["CL-01"].to_dict() == {"client_label": "CL-01", "planned_runs": 10, "low": 502.0, "likely": 590.0, "high": 590.0}
    assert all(p.low <= p.likely <= p.high for p in preview.by_label) and preview.to_dict()["workspace"] == "lab-a"
    for bad in (-1, True, 1.5):
        with pytest.raises(UsageError):
            plan_preview(labels, {"CL-01": bad}, EIGHT_STAGES, SYNTHETIC_CATALOGUE)


def test_the_closed_label_list_is_validated_at_construction():
    assert LabelList("w", {}).ids() == () and LabelList("w", {"CL-02": "B", "CL-01": "A"}).ids() == ("CL-01", "CL-02")
    assert LabelList("w", {"CL-01": "Client one"}).display_name("CL-01") == "Client one" and "CL-01" in LabelList("w", {"CL-01": "A"})
    thirty_two = {f"CL-{i:02d}": f"Client {i}" for i in range(1, 33)}
    assert len(LabelList("w", thirty_two).ids()) == 32
    with pytest.raises(UsageError, match="up to 32"):
        LabelList("w", {f"CL-{i:02d}": "x" for i in range(1, 34)})
    for bad_id in ("CL-1", "cl-01", "CL-001", "client-one", ""):
        with pytest.raises(UsageError, match="CL-nn"):
            LabelList("w", {bad_id: "ok"})
    for bad_name in ("", "x" * 41, "name\nline", "Client #1", "1234567 case", "-leading hyphen"):
        with pytest.raises(UsageError, match="name check"):
            LabelList("w", {"CL-01": bad_name})
    with pytest.raises(UsageError):
        LabelList("", {})


def test_the_name_checks_refuse_an_identifier_like_display_name():
    assert basic_name_check("Client one") is None and basic_name_check("1234567") == "name_shape" and basic_name_check("a@b") == "name_shape"
    address = "someone" + chr(64) + "example.invalid"  # built from pieces: no address is written into this file
    assert privacy_name_check("Study group") is None and privacy_name_check("Core facility") is None
    for text, cls in ((address, "CONTACT"), ("555 123 4567", "CONTACT"), ("Dr Smith clinic", "NAME"), ("Maria Garcia", "UNRESOLVED")):
        assert privacy_name_check(text) == f"identifier_like_span:{cls}", text  # strict by design: an unknown word is also refused, as F3 assess abstains on it
    assert LabelList("w", {"CL-01": "Study group"}, name_check=privacy_name_check).ids() == ("CL-01",)
    with pytest.raises(UsageError, match="name check"):
        LabelList("w", {"CL-01": address}, name_check=privacy_name_check)
    assert LabelList("w", {"CL-01": "Client one"}).ids() == ("CL-01",)  # the dependency-free default checks the shape only


LONG_NAMES = ("Core facility and study group; shared by the three sites", "Core facility study group for the shared study")  # SYNTHETIC; over 40 characters


@pytest.mark.parametrize("name", LONG_NAMES)
def test_the_privacy_name_check_adds_to_the_shape_check_and_never_replaces_it(name):  # VER15-35
    assert basic_name_check(name) == "name_shape" and privacy_name_check(name) is None  # the two checks disagree on this name
    with pytest.raises(UsageError, match="name check"):
        LabelList("w", {"CL-01": name})  # the default mode refuses it
    with pytest.raises(UsageError, match="name check"):
        LabelList("w", {"CL-01": name}, name_check=privacy_name_check)  # the hardened mode refuses it as well: shape first, then the detectors


def test_period_must_be_a_calendar_month_and_the_report_holds_no_member_or_run_identifier():
    for bad in ("2026-13", "2026-1", "202612", "december", "", None):
        with pytest.raises(UsageError):
            usage_report(LAB_A, bad, [], LABELS)
    text = repr(rollup_of(INSTITUTION).to_dict())
    for name in ("run_synth", "a1", "b1", "member", "case_"):
        assert name not in text, name  # SX2 decision SX2-D6 option a: admins only, so no per-member row exists
    assert all(not hasattr(r, "member") for r in rollup_of(INSTITUTION).rollups[0].rows)


def test_a_csv_that_would_carry_an_identifier_is_withheld():
    from genoarch_replay.usage import RollupRow, UsageRollup
    leaky = UsageRollup("2026-12", "lab-a", (RollupRow("CL-01", "run_abc123", 1, 3),), 3)
    with pytest.raises(CsvWithheld, match="identifier"):
        recharge_csv(leaky)
