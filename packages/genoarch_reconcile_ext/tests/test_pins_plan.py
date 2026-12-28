"""S05-T2 (pins, as-of choice, crosswalk) and S05-T8 (plan digest, ledger, resplit check, A2 decision)."""

from datetime import date

import pytest
from _ext_util import load
from genoarch_reconcile.calibration import CalibrationCase
from genoarch_reconcile_ext import defaults, gateplan, pins
from genoarch_reconcile_ext.walkthrough import synthetic_cases
from pydantic import ValidationError

FAST = defaults.DEFAULT_SETTINGS.model_copy(update={"n_resplits": 12})


def pinned(resource="hpo", release="R1", d=date(2026, 9, 1), data=b"abc"):
    return pins.pin_bytes(resource, release, d, "file-name", data)


def test_pin_bytes_records_the_hash_and_verify_accepts_the_same_bytes():
    p = pinned(data=b"payload")
    assert p.licence_status == "UNVERIFIED" and len(p.pin.sha256) == 64
    pins.verify_pin(p, b"payload")


def test_verify_pin_refuses_other_bytes_without_echoing_them():
    p = pinned(data=b"payload")
    with pytest.raises(pins.PinError) as ei:
        pins.verify_pin(p, b"payload-changed")
    assert "payload" not in str(ei.value)


def test_resolve_asof_exact_approximate_and_refused():
    rows = [pinned("hpo", "H1", date(2026, 9, 1)), pinned("hpo", "H2", date(2026, 12, 23)), pinned("gencc", "G1", date(2026, 12, 1))]
    got = pins.resolve_asof(rows, date(2026, 12, 23))
    assert got["hpo"].mode == "exact" and got["hpo"].release == "H2" and got["hpo"].snapshot_gap_days == 0
    assert got["mondo"].default_assumed == [{"label": "DEFAULT_ASSUMED", "decision_id": "S05-T2", "setting": None, "value": None}]
    assert got["gencc"].mode == "approximate" and got["gencc"].snapshot_gap_days == 22
    assert got["mondo"].mode == "refused" and got["mondo"].release is None and got["mondo"].reason
    early = pins.resolve_asof(rows, date(2026, 8, 1))
    assert early["hpo"].mode == "refused" and early["gencc"].mode == "refused"  # never a later release


def test_resource_pins_leaves_out_a_refused_resource_so_a_certificate_check_fails_closed():
    got = pins.resolve_asof([pinned("hpo", "H1"), pinned("gencc", "G1", date(2026, 10, 1))], date(2026, 12, 23))
    assert pins.resource_pins(got) == {"hpo_release": "H1", "gencc_download": "G1"}


def test_crosswalk_normalises_orphanet_and_keeps_ambiguous_ids_apart():
    terms = load("worked_case.synthetic.json")["mondo_terms"]
    xw = pins.build_crosswalk(terms)
    assert xw.mapping == {"OMIM:900001": "MONDO:9000001", "ORPHA:900002": "MONDO:9000001"}
    assert xw.ambiguous == {"OMIM:900003": ["MONDO:9000002", "MONDO:9000003"]}
    assert xw.flags == ["ambiguous_mapping:OMIM:900003"]
    assert "OMIM:900003" not in xw.mapping


def test_crosswalk_ignores_other_term_fields():
    xw = pins.build_crosswalk([{"mondo_id": "MONDO:9000009", "xrefs": ["OMIM:900009"], "definition": "free text that must not be read", "label": "x"}])
    assert xw.mapping == {"OMIM:900009": "MONDO:9000009"}


def test_s05_resources_takes_the_crosswalk_and_the_certificate_pin_keys():
    xw = pins.build_crosswalk(load("worked_case.synthetic.json")["mondo_terms"])
    got = pins.resolve_asof([pinned("hpo", "H1"), pinned("gencc", "G1"), pinned("mondo", "M1")], date(2026, 12, 23))
    res = pins.s05_resources(xw, got)
    assert res.pins == {"hpo_release": "H1", "gencc_download": "G1", "mondo_release": "M1"}
    assert res.mondo_crosswalk["OMIM:900001"] == "MONDO:9000001"


# ---------------------------------------------------------------------------------------------------------------- plan and ledger
def test_default_plan_digest_is_stable_and_moves_with_the_plan():
    plan = gateplan.default_plan()
    assert gateplan.plan_digest(plan) == gateplan.plan_digest(gateplan.default_plan())
    other = gateplan.default_plan(defaults.DEFAULT_SETTINGS.model_copy(update={"delta": 0.2}))
    assert gateplan.plan_digest(other) != gateplan.plan_digest(plan)


def test_ledger_seals_once_and_refuses_test_files_before_the_plan():
    plan, ledger = gateplan.default_plan(), gateplan.PlanLedger()
    with pytest.raises(gateplan.PlanError):
        ledger.register_test_file("ranks-1", "a" * 64)
    sealed = ledger.seal(plan)
    with pytest.raises(gateplan.PlanError):
        sealed.seal(plan)
    both = sealed.register_test_file("ranks-1", "a" * 64)
    assert [r.kind for r in both.records] == ["plan_sealed", "test_file_registered"] and both.problems() == []
    assert both.plan_digest() == gateplan.plan_digest(plan) and ledger.records == ()  # append-only: the old value is unchanged


def test_ledger_detects_a_edited_record_and_a_broken_order():
    plan = gateplan.default_plan()
    ledger = gateplan.PlanLedger().seal(plan).register_test_file("ranks-1", "b" * 64)
    forged = ledger.records[1].model_copy(update={"subject": "ranks-2"})
    bad = gateplan.PlanLedger(records=(ledger.records[0], forged))
    assert any("record digest" in p for p in bad.problems())
    swapped = gateplan.PlanLedger(records=(ledger.records[1], ledger.records[0]))
    assert swapped.problems()
    assert gateplan.plan_status(plan, bad) == "LEDGER_PROBLEM"


def test_plan_status_walks_unsealed_sealed_signed_and_mismatch():
    plan = gateplan.default_plan()
    empty = gateplan.PlanLedger()
    sealed = empty.seal(plan)
    assert gateplan.plan_status(plan, empty) == "UNSEALED"
    assert gateplan.plan_status(plan, sealed) == "SEALED_UNSIGNED"
    # a sign-off is a person's act; the test builds one from outside, as a form would, and records it in the ledger (VER21-017: the status reads the ledger)
    so = gateplan.Signoff(plan_digest=gateplan.plan_digest(plan), role="owner", person_attested=True)
    assert gateplan.plan_status(plan, sealed.record_signoff(so, "2026-12-25")) == "SIGNED"
    other = so.model_copy(update={"plan_digest": "0" * 64})
    assert gateplan.plan_status(plan, sealed.record_signoff(other, "2026-12-25")) == "SIGNOFF_DIGEST_MISMATCH"
    with pytest.raises(ValidationError):
        gateplan.Signoff(plan_digest="x", role="owner", person_attested=False)


def test_no_function_of_the_package_builds_a_signoff_or_a_true_attestation():
    import re

    from _ext_util import PACKAGE

    names = "human_confirmed|mechanism_match|assay_class_applicable|controls_independent"
    for path in sorted((PACKAGE / "genoarch_reconcile_ext").glob("*.py")):
        src = path.read_text(encoding="utf-8")
        calls = re.findall(r"\bSignoff\(", src)
        assert len(calls) == (1 if path.name == "gateplan.py" else 0), path.name  # gateplan holds the class statement only
        assert not re.search(r"person_attested\s*=\s*True", src), path.name
        assert not re.search(rf"({names})\s*=\s*True", src), path.name


# ---------------------------------------------------------------------------------------------------------------- resplit and A2
def test_resplit_is_deterministic_and_counts_add_up():
    cases = synthetic_cases(200, 2)
    a = gateplan.resplit_check(cases, 0.1, [0.7, 0.8, 0.9], settings=FAST)
    b = gateplan.resplit_check(cases, 0.1, [0.7, 0.8, 0.9], settings=FAST)
    assert a == b and a.seed == 20261225
    assert a.n_answering + a.n_without_threshold == FAST.n_resplits
    assert a.n_exceeding <= a.n_answering
    assert a.default_assumed[0]["label"] == "CALLER_SET"


def test_resplit_refuses_one_article_and_never_splits_an_article():
    with pytest.raises(ValueError):
        gateplan.resplit_check([CalibrationCase(article="A", confidence=0.9, wrong=False)], 0.1, [0.8], settings=FAST)


def test_a2_fails_closed_unless_the_plan_is_signed_and_the_numbers_pass():
    plan = gateplan.default_plan()
    res = gateplan.ResplitResult(
        alpha=0.1,
        n_resplits=10,
        method="binomial",
        n_without_threshold=0,
        n_answering=10,
        n_exceeding=0,
        exceed_share=0.0,
        pooled_answered=100,
        pooled_wrong=5,
        pooled_risk=0.05,
        coverage=0.5,
        seed=1,
        default_assumed=[],
    )
    assert gateplan.a2_decision(res, plan, "SEALED_UNSIGNED").ship == "fail_closed"
    ok = gateplan.a2_decision(res, plan, "SIGNED")
    assert ok.ship == "gate" and ok.reasons == []
    high = res.model_copy(update={"pooled_risk": 0.3})
    assert "pooled realised risk is above the plan's bound" in gateplan.a2_decision(high, plan, "SIGNED").reasons
    wide = res.model_copy(update={"exceed_share": 0.5})
    assert gateplan.a2_decision(wide, plan, "SIGNED").ship == "fail_closed"
    none = res.model_copy(update={"pooled_risk": None, "exceed_share": None, "n_answering": 0})
    assert gateplan.a2_decision(none, plan, "SIGNED").ship == "fail_closed"
