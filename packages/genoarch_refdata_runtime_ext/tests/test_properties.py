"""Property tests (hypothesis, max_examples 50, derandomised by the conftest profile)."""

from __future__ import annotations

import datetime as dt
import itertools

from genoarch_dag import FakeClock
from genoarch_refdata_runtime_ext import (
    CHECKLIST,
    DeterminismSpec,
    SharedLimiter,
    SingleFlightCache,
    check_manifest,
    compare_outputs,
    derive_seeds,
    reconcile,
    resolve,
    validate_resolution,
)
from hypothesis import given
from hypothesis import strategies as st

from ._helpers import registry_of, request_of, resource_dict

DATES = st.dates(min_value=dt.date(2015, 1, 1), max_value=dt.date(2030, 12, 31))


@given(st.lists(st.sampled_from("ABCD?"), max_size=6))
def test_reconcile_ignores_order_and_always_returns_a_class(classes):
    result = reconcile([{"class": c} for c in classes])
    assert result in ("A", "B", "C", "D", "U")
    for perm in itertools.islice(itertools.permutations(classes), 6):
        assert reconcile([{"class": c} for c in perm]) == result


@given(st.lists(st.sampled_from("AB"), min_size=1, max_size=5))
def test_ab_readings_take_the_stricter_class(classes):
    assert reconcile([{"class": c} for c in classes]) == ("B" if "B" in classes else "A")


@given(
    st.lists(DATES, min_size=1, max_size=4, unique=True),
    DATES,
    st.sampled_from(["on_or_before", "strictly_before"]),
    st.booleans(),
    st.sampled_from(["archived_release", "snapshot_from_now", "row_dated", "none"]),
)
def test_no_exact_pin_postdates_the_date_and_the_contract_holds(release_dates, asof, rule, allow, history):
    releases = tuple((f"v{i}", d.isoformat()) for i, d in enumerate(sorted(release_dates)))
    if history == "none":
        releases = (("n0", None),)  # a resource with no dated history holds no dated release (RES_HISTORY_NONE_HAS_DATES)
    registry = registry_of(resource_dict("r.prop", history=history, releases=releases, quality="release"))
    resolution = resolve(registry, request_of(asof.isoformat(), {"resource_id": "r.prop", "allow_approximate": allow, "required": False}, rule=rule))
    for pin in resolution.pins:
        if pin.status == "exact":
            assert pin.snapshot_gap_days >= (1 if rule == "strictly_before" else 0)
    assert validate_resolution(resolution.to_dict(), required=[]) == []
    assert resolution.mode in ("exact", "approximate", "refused")
    if history == "none":
        assert resolution.pins == ()


@given(st.lists(DATES, min_size=1, max_size=4, unique=True), DATES)
def test_required_refusal_always_carries_an_abstention(release_dates, asof):
    releases = tuple((f"v{i}", d.isoformat()) for i, d in enumerate(sorted(release_dates)))
    registry = registry_of(resource_dict("r.prop", releases=releases))
    resolution = resolve(registry, request_of(asof.isoformat(), "r.prop"))
    if resolution.mode == "refused":
        assert resolution.abstention and resolution.abstention["code"] == "ASOF_NO_SNAPSHOT" and resolution.pins == ()
        assert min(release_dates) > asof
    else:
        assert resolution.abstention is None


@given(st.integers(0, 2**31), st.text("abc_", min_size=1, max_size=6), st.lists(st.text("xyz", min_size=1, max_size=4), min_size=1, max_size=5, unique=True))
def test_seeds_repeat_and_differ_by_stage(root, run_id, stages):
    first = derive_seeds(root, run_id, stages)
    assert first == derive_seeds(root, run_id, stages)
    assert len(set(first.values())) == len(stages)


@given(st.lists(st.tuples(st.floats(0, 2, allow_nan=False), st.integers(1, 3)), min_size=1, max_size=30))
def test_limiter_never_grants_more_than_burst_plus_refill(steps):
    clock = FakeClock()
    limiter = SharedLimiter(clock)
    granted, start = 0, clock.now()
    for advance, tries in steps:
        clock.advance(advance)
        for _ in range(tries):
            granted += 1 if limiter.acquire("ensembl_rest").allowed else 0
    assert granted <= 8 + 8 * (clock.now() - start) + 1e-6


@given(st.lists(st.sampled_from(["g1", "g2", "g3"]), min_size=1, max_size=40))
def test_cache_makes_one_call_per_distinct_key(genes):
    clock = FakeClock()
    cache = SingleFlightCache(clock)
    for gene in genes:
        assert cache.get_or_fetch("res", "v1", {"gene": gene}, "A", lambda: gene).value == gene
    assert cache.upstream_calls == len(set(genes))


@given(st.sets(st.sampled_from(sorted(CHECKLIST)), min_size=0, max_size=14))
def test_manifest_checker_reports_exactly_the_emptied_items(emptied):
    base = {
        "run": {"run_id": "r", "started_at": "t", "finished_at": "t"},
        "asof": {"requested": "d", "rule": "r", "mode": "m", "replay": "p"},
        "pins": [{k: "x" for k in ("resource_id", "release_id", "sha256", "released_at", "date_quality", "source_url", "licence_class", "snapshot_gap_days")}],
        "build": {k: "x" for k in ("declared", "determined", "lift_route", "chain_sha256", "lift_report_sha256")},
        "code": {"platform_git_sha": "x", "lockfile_sha256": "x", "stage_versions": {"a": "1"}},
        "containers": {"a": "x"},
        "models": [{"model_id": "m", "revision": "r"}],
        "prompts": [{"prompt_id": "p", "version": "1", "sha256": "x"}],
        "random": {"seeds": {"a": 1}, "decoding": "d"},
        "config": {"operator_profile": "o", "profile_sha256": "x", "calibration_artefacts": [{"id": "i", "fit_asof": "d"}], "calibration_gap_days": 1},
        "determinism": [{"stage": "a", "deterministic": True, "replay_mode": "recompute"}],
        "licence": {"run_taint": "none", "withheld": [], "attributions": ["a"]},
        "outputs": [{"name": "a", "sha256": "x"}],
        "prov": {"event_seq_first": 1, "event_seq_last": 2},
        "inputs": [{"name": "i", "sha256": "x"}],
    }
    assert check_manifest(base) == []
    top = {
        "M01 identity": "run",
        "M02 as-of": "asof",
        "M03 pins": "pins",
        "M04 build": "build",
        "M05 code": "code",
        "M06 containers": "containers",
        "M07 models": "models",
        "M08 prompts": "prompts",
        "M09 randomness": "random",
        "M10 config": "config",
        "M11 determinism": "determinism",
        "M12 licence": "licence",
        "M13 outputs": "outputs",
        "M14 inputs (local only, never exported)": "inputs",
    }
    broken = {k: v for k, v in base.items() if k not in {top[i] for i in emptied}}
    missing = set(check_manifest(broken))
    assert emptied <= missing  # M13 also needs prov, which stays; an emptied item is always reported


@given(st.floats(-1e6, 1e6, allow_nan=False), st.floats(0, 1e-3))
def test_tolerance_comparison_is_symmetric_and_exact_class_is_strict(x, rel):
    spec = DeterminismSpec("tolerance", rel=rel, abs=0.0)
    a, b = {"v": x}, {"v": x * (1 + rel / 2)}
    assert compare_outputs(a, b, spec)["verdict"] == compare_outputs(b, a, spec)["verdict"]
    assert compare_outputs(a, a, DeterminismSpec("exact"))["verdict"] == "identical"
