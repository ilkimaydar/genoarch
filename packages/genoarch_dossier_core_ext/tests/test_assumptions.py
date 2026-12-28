"""One settings object: every choice has a decision id, a default, a label, a validation rule and a visible effect (R13 item 9)."""

from __future__ import annotations

from dataclasses import fields, replace
from datetime import date

import pytest
from genoarch_dossier_core_ext import assumptions as A
from genoarch_dossier_core_ext.adapters import LAYOUTS, derive_status, settle_plan, stub_envelope
from genoarch_dossier_core_ext.assumptions import DEFAULTS, LABEL, OWNER_LABEL, Assumptions
from genoarch_dossier_core_ext.ctgov import PageReplay, fetch_snapshot
from genoarch_dossier_core_ext.flags import collect, conforms
from genoarch_dossier_core_ext.options import read_expert_centres
from genoarch_dossier_core_ext.orphan import read_orphan_fixture
from genoarch_dossier_core_ext.redaction import redact_input
from genoarch_dossier_core_ext.review import ReviewRefused, label_questions

from ._support import ASOF, base_input, case

NAMES = [f.name for f in fields(Assumptions)]
ALTERNATIVE = {
    "s12_skip_rule": "spec_s12_skips_s13_to_s15",
    "stub_status": "ABSTAINED",
    "no_modality_fit_status": "ABSTAINED",
    "flag_grammar": "prose_only",
    "question_review": "refuse_partner_share_unreviewed",
    "class_c": "gate_out",
    "class_d": "drop_rows",
    "ctgov_licence_class": "C",
    "ctgov_min_interval_s": 0.0,
    "ctgov_max_requests": 1,
    "ctgov_page_size": 25,
    "orphan_licence_class": "A",
    "orphadata_licence_class": "C",
}


def test_every_field_has_a_choice_row_and_an_alternative():
    assert sorted(NAMES) == sorted(row["choice"] for row in A.table()) == sorted(ALTERNATIVE)
    assert len(NAMES) == 13


@pytest.mark.parametrize("name", NAMES)
def test_default_is_the_first_allowed_value_and_carries_the_label(name):
    row = next(r for r in A.table() if r["choice"] == name)
    assert getattr(DEFAULTS, name) == row["default"] and row["default"] in row["allowed"]
    assert DEFAULTS.label_for(name) == LABEL
    stamp = DEFAULTS.stamp(name)
    assert stamp["label"] == LABEL and stamp["choices"][0]["decision_id"] == row["decision_id"]


@pytest.mark.parametrize("name", NAMES)
def test_an_alternative_is_allowed_and_relabels_the_output(name):
    changed = replace(DEFAULTS, **{name: ALTERNATIVE[name]})
    assert changed.label_for(name) == OWNER_LABEL
    assert changed.stamp(name)["label"] == OWNER_LABEL
    assert changed.stamp(name)["choices"][0]["value"] == ALTERNATIVE[name]


@pytest.mark.parametrize("name", NAMES)
def test_a_value_outside_the_allowed_list_is_refused(name):
    with pytest.raises((ValueError, TypeError)):
        replace(DEFAULTS, **{name: "not-an-allowed-value-xyz" if not isinstance(getattr(DEFAULTS, name), (int, float)) else 12345})


def test_decision_ids_are_the_ones_the_plan_files_name():
    ids = set(A.decision_ids(NAMES))
    assert {"D-S15-1", "D-S15-3", "A10-D1", "A10-D4"} <= ids
    assert all(i.startswith(("D-S15", "A10-D", "S15-T")) for i in ids)
    assert "no decision id in the specification" in A.D_CTGOV and "no decision id in the specification" in A.D_ORPHAN


def test_unknown_stamp_key_is_refused():
    with pytest.raises(KeyError):
        DEFAULTS.stamp("not_a_key")


# One probe per field: the same call under the default and under the alternative must give different output.
def _s12(a):
    return settle_plan("ABSTAINED", a)


def _stub(a):
    return stub_envelope("S12", ASOF, "no_package", a).status


def _no_fit(a):
    return derive_status("S09", {"outputs": [{"decision": "no_modality_fit"}]}, LAYOUTS["S09"], a)


def _grammar(a):
    return conforms(collect({"x": "UNVERIFIED in prose"}, "S04"), a)


def _questions(a):
    rows = [type("Q", (), {"qid": "q1", "template_id": "Q-X-1", "partner_type": "regulatory_affairs", "text": "t", "derived_from": ["x"]})()]
    try:
        return label_questions(rows, profile="partner_share", assumptions=a)["by_state"]
    except ReviewRefused as exc:
        return exc.code


def _redact(a):
    doc = base_input()
    doc["evidence"][1]["licence_class"] = "C"
    doc["evidence"][1]["taint"] = None
    return [(x.pointer, x.rule) for x in redact_input(doc, assumptions=a).actions], len(redact_input(doc, assumptions=a).document["evidence"])


def _ctgov(a, **kw):
    spec = case()["ctgov"]
    ticks = {"t": 0.0}
    slept = []

    def sleep(s):
        slept.append(s)
        ticks["t"] += s

    replay = PageReplay(spec["pages"])
    from datetime import datetime, timezone

    result = fetch_snapshot(
        replay,
        clock=lambda: datetime(2026, 12, 23, tzinfo=timezone.utc),
        pin_id=90,
        gene_symbols=["GENE_A"],
        seed_ids=["SYNTH-NCT00000002"],
        assumptions=a,
        sleep=sleep,
        monotonic=lambda: ticks["t"],
    )
    return result.requests, tuple(slept), replay.requests[0].params if replay.requests else None


def _orphan(a):
    fx = case()["orphan"][0]
    out = read_orphan_fixture(fx, asof=ASOF, run_date=ASOF, assumptions=a)
    return out.licence_class, [bool(r.title) for r in out.rows]


def _centres(a):
    return read_expert_centres(case()["expert_centres"], pin_id=91, assumptions=a)["licence_class"]


PROBES = {
    "s12_skip_rule": _s12,
    "stub_status": _stub,
    "no_modality_fit_status": _no_fit,
    "flag_grammar": _grammar,
    "question_review": _questions,
    "class_c": _redact,
    "class_d": _redact,
    "ctgov_licence_class": lambda a: a.stamp("ctgov_licence_class"),
    "ctgov_min_interval_s": _ctgov,
    "ctgov_max_requests": _ctgov,
    "ctgov_page_size": _ctgov,
    "orphan_licence_class": _orphan,
    "orphadata_licence_class": _centres,
}


@pytest.mark.parametrize("name", NAMES)
def test_another_value_changes_the_output_of_its_probe(name):
    probe = PROBES[name]
    assert probe(DEFAULTS) != probe(replace(DEFAULTS, **{name: ALTERNATIVE[name]}))


def test_the_default_object_is_frozen():
    with pytest.raises(Exception):
        DEFAULTS.class_c = "gate_out"  # type: ignore[misc]


def test_the_table_text_never_calls_an_unread_source_verified():
    for row in A.table():
        assert "verified" not in row["basis"].lower().replace("unverified", "")
    _ = date
