"""The content-addressed result cache: keyed by stage version, input hash (artifacts and parameters) and seed; governance still applies."""
from dag_helpers import add, make_runner, req
from genoarch_dag import (
    CacheEntry,
    DirBlobStore,
    GateDecision,
    KeyedHasher,
    MemoryBlobStore,
    ResultCache,
    StageRegistry,
    StageResult,
    StageStatus,
    cache_key,
)


def counting(calls, name="a", **options):
    """A registry whose one stage ``a`` counts its calls and doubles the case input."""
    reg = StageRegistry()

    def fn(ctx):
        calls.append(ctx.attempt)
        return StageResult.ok({f"{name}_out": ctx.inputs["case_in"] * 2})

    add(reg, name, fn, requires=["case_in"], estimated_credits=2, **options)
    return reg


def test_an_identical_second_run_is_served_from_the_cache_without_calling_the_stage_or_charging():
    calls = []
    runner = make_runner(counting(calls))
    first = runner.run(req(["a"]), case_inputs={"case_in": 4})
    second = runner.run(req(["a"]), case_inputs={"case_in": 4})
    a = second.stage("a")
    assert calls == [1] and a.status is StageStatus.SUCCEEDED and a.cache_hit is True and a.attempts == [] and a.output_hash == first.stage("a").output_hash
    assert second.ledger["entries"] == [] and a.credits_reserved == 0 and first.stage("a").cache_hit is False
    assert (runner.cache.hits, runner.cache.misses, len(runner.cache)) == (1, 1, 1)
    assert [h["status"] for h in a.history] == ["READY", "SUCCEEDED"]


def test_cached_values_reach_the_next_stage_exactly_as_computed():
    seen = []
    reg = counting([])
    add(reg, "b", lambda ctx: seen.append(ctx.inputs["a_out"]) or StageResult.ok({"b_out": 1}), requires=["a_out"])
    runner = make_runner(reg)
    first = runner.run(req(["b"]), case_inputs={"case_in": 5})
    second = runner.run(req(["b"], params={"b": {"k": 1}}), case_inputs={"case_in": 5})  # b's parameters differ, so only a is served from the cache
    assert seen == [10, 10] and second.stage("a").cache_hit and not second.stage("b").cache_hit
    assert second.stage("b").inputs == first.stage("b").inputs and second.stage("b").input_hash != first.stage("b").input_hash


def test_a_different_case_input_parameter_stage_version_or_seed_is_a_miss():
    calls = []
    runner = make_runner(counting(calls, uses_seed=True))
    runner.run(req(["a"], seed=1), case_inputs={"case_in": 4})
    runner.run(req(["a"], seed=1), case_inputs={"case_in": 5})
    runner.run(req(["a"], seed=1, params={"a": {"k": 1}}), case_inputs={"case_in": 4})
    runner.run(req(["a"], seed=2), case_inputs={"case_in": 4})
    assert calls == [1, 1, 1, 1]
    newer = counting(calls, uses_seed=True, version="2.0.0")
    make_runner(newer, blobs=runner.blobs, cache=runner.cache).run(req(["a"], seed=1), case_inputs={"case_in": 4})
    assert calls == [1, 1, 1, 1, 1] and len(runner.cache) == 5


def test_an_unseeded_stage_ignores_the_root_seed():
    calls = []
    runner = make_runner(counting(calls))
    runner.run(req(["a"], seed=1), case_inputs={"case_in": 4})
    again = runner.run(req(["a"], seed=2), case_inputs={"case_in": 4})
    assert calls == [1] and again.stage("a").cache_hit


def test_use_cache_false_neither_reads_nor_writes_it():
    calls = []
    runner = make_runner(counting(calls), use_cache=False)
    runner.run(req(["a"]), case_inputs={"case_in": 4})
    again = runner.run(req(["a"]), case_inputs={"case_in": 4})
    assert calls == [1, 1] and again.stage("a").cache_hit is False and len(runner.cache) == 0 and runner.cache.hits == 0


def test_the_governance_gate_still_decides_a_stage_whose_result_is_cached():
    calls, mode = [], {"deny": False}
    gate = lambda r: GateDecision.deny("GOV_REVOKED", "", "") if mode["deny"] else GateDecision.allow()  # noqa: E731
    runner = make_runner(counting(calls), gate=gate)
    runner.run(req(["a"]), case_inputs={"case_in": 4})
    mode["deny"] = True
    again = runner.run(req(["a"]), case_inputs={"case_in": 4})
    assert again.stage("a").status is StageStatus.DENIED and again.stage("a").denial.code == "GOV_REVOKED" and again.stage("a").cache_hit is False


def test_failures_are_not_cached():
    calls = []

    def fn(ctx):
        calls.append(1)
        raise ValueError("x")

    reg = StageRegistry()
    add(reg, "a", fn)
    runner = make_runner(reg)
    runner.run(req(["a"]))
    runner.run(req(["a"]))
    assert calls == [1, 1] and len(runner.cache) == 0


def test_a_cache_entry_whose_blobs_are_gone_is_dropped_and_the_stage_runs_again():
    calls = []
    runner = make_runner(counting(calls))
    runner.run(req(["a"]), case_inputs={"case_in": 4})
    runner.blobs = MemoryBlobStore()  # a fresh store knows none of the cached digests
    again = runner.run(req(["a"]), case_inputs={"case_in": 4})
    assert calls == [1, 1] and again.stage("a").cache_hit is False and (runner.cache.hits, runner.cache.misses) == (0, 2)


def test_a_cache_entry_whose_blob_no_longer_matches_its_digest_is_dropped_and_the_blob_is_rewritten():
    calls = []
    runner = make_runner(counting(calls))
    first = runner.run(req(["a"]), case_inputs={"case_in": 4})
    runner.blobs.corrupt(first.stage("a").output_hash, '{"a_out": 999}')
    again = runner.run(req(["a"]), case_inputs={"case_in": 4})
    assert calls == [1, 1] and again.stage("a").cache_hit is False and runner.blobs.get(again.stage("a").output_hash) == {"a_out": 8}


def test_a_shared_cache_and_blob_store_serve_a_second_runner_but_a_different_store_does_not():
    calls = []
    first = make_runner(counting(calls))
    first.run(req(["a"]), case_inputs={"case_in": 4})
    shared = make_runner(counting(calls), blobs=first.blobs, cache=first.cache).run(req(["a"]), case_inputs={"case_in": 4})
    separate = make_runner(counting(calls), cache=first.cache).run(req(["a"]), case_inputs={"case_in": 4})
    assert shared.stage("a").cache_hit and not separate.stage("a").cache_hit and calls == [1, 1]


def test_the_hash_scheme_is_part_of_the_key():
    calls = []
    plain = make_runner(counting(calls))
    plain.run(req(["a"]), case_inputs={"case_in": 4})
    hasher = KeyedHasher(b"synthetic-key-0123456789")
    keyed = make_runner(counting(calls), hasher=hasher, cache=plain.cache)
    keyed.run(req(["a"]), case_inputs={"case_in": 4})
    assert calls == [1, 1] and len(plain.cache) == 2


def test_a_directory_blob_store_works_as_the_backing_store(tmp_path):
    calls = []
    runner = make_runner(counting(calls), blobs=DirBlobStore(tmp_path))
    first = runner.run(req(["a"]), case_inputs={"case_in": 4})
    again = runner.run(req(["a"]), case_inputs={"case_in": 4})
    assert calls == [1] and again.stage("a").cache_hit and (tmp_path / first.stage("a").output_hash[:2] / f"{first.stage('a').output_hash}.json").is_file()


def test_cache_entries_are_found_by_the_documented_key():
    calls = []
    runner = make_runner(counting(calls, uses_seed=True))
    rec = runner.run(req(["a"], seed=3), case_inputs={"case_in": 4})
    a = rec.stage("a")
    key = cache_key(rec.hash_scheme, "a", a.version, a.input_hash, a.seed)
    entry = runner.cache.get(key)
    assert isinstance(entry, CacheEntry) and entry.output_hash == a.output_hash and set(entry.artifact_hashes) == {"a_out"}


def test_result_cache_drop_moves_a_hit_to_a_miss_and_ignores_unknown_keys():
    cache = ResultCache()
    cache.put("k", CacheEntry("x", {}))
    assert cache.get("k") is not None and (cache.hits, cache.misses) == (1, 0)
    cache.drop("k")
    cache.drop("unknown")
    assert (cache.hits, cache.misses, len(cache)) == (0, 1, 0)
    assert cache.get("k") is None and cache.misses == 2
