"""Stage declarations, the decorator and the registry."""
import pytest
from dag_helpers import add
from genoarch_dag import (
    DEFAULT_REGISTRY,
    DeterminismClass,
    DuplicateProducerError,
    DuplicateStageError,
    RegistryError,
    StageRegistry,
    StageResult,
    StageSpec,
    UnknownStageError,
    stage,
)


def ok(ctx):
    return StageResult.ok({"x": 1})


def spec(**overrides):
    base = {"name": "s", "version": "1.0.0", "fn": ok, "produces": ("x",)}
    base.update(overrides)
    return StageSpec(**base)


def test_decorator_registers_returns_the_function_and_attaches_the_spec():
    reg = StageRegistry()

    @reg.stage("alpha", "1.2.3", requires=["a_in"], produces=["alpha_out"], determinism_class="exact")
    def alpha(ctx):
        return ctx

    assert reg.get("alpha").version == "1.2.3" and alpha.stage_spec is reg.get("alpha")
    assert alpha("passthrough") == "passthrough"


def test_module_level_decorator_takes_a_registry_and_defaults_to_the_shared_one():
    reg = StageRegistry()
    stage("beta", "1", produces=["b"], registry=reg)(ok)
    assert "beta" in reg and "beta" not in DEFAULT_REGISTRY


def test_positional_signature_matches_the_brief():
    reg = StageRegistry()
    reg.stage("g", "1", ["in_a"], ["out_g"], DeterminismClass.TOLERANCE, tolerance={"rel": 1e-9})(ok)
    got = reg.get("g")
    assert got.requires == ("in_a",) and got.produces == ("out_g",) and got.determinism_class is DeterminismClass.TOLERANCE


def test_duplicate_stage_name_is_refused_and_registry_is_unchanged():
    reg = StageRegistry()
    add(reg, "a", produces=["a1"])
    with pytest.raises(DuplicateStageError):
        add(reg, "a", produces=["a2"])
    assert reg.producer_of("a2") is None


def test_one_producer_per_artifact():
    reg = StageRegistry()
    add(reg, "a", produces=["shared"])
    with pytest.raises(DuplicateProducerError):
        add(reg, "b", produces=["shared"])
    assert "b" not in reg


@pytest.mark.parametrize("name", ["", "A", "1a", "a-b", "a b", "x" * 64])
def test_bad_stage_names_are_refused(name):
    with pytest.raises(RegistryError):
        spec(name=name)


@pytest.mark.parametrize("version", ["", " 1", "1 0", "-1", "v" * 40])
def test_bad_versions_are_refused(version):
    with pytest.raises(RegistryError):
        spec(version=version)


@pytest.mark.parametrize("field,value", [("requires", ("Bad",)), ("requires", ("a", "a")), ("produces", ()), ("produces", ("x", "x")), ("produces", ("X",))])
def test_bad_artifact_lists_are_refused(field, value):
    with pytest.raises(RegistryError):
        spec(**{field: value})


def test_fn_must_be_callable_and_class_must_be_known():
    with pytest.raises(RegistryError):
        spec(fn="not callable")
    with pytest.raises(RegistryError):
        spec(determinism_class="sometimes")
    with pytest.raises(RegistryError):
        spec(placement="t9_moon")


def test_tolerance_class_needs_a_bound_and_others_refuse_one():
    with pytest.raises(RegistryError):
        spec(determinism_class="tolerance")
    with pytest.raises(RegistryError):
        spec(determinism_class="exact", tolerance={"rel": 1e-9})
    assert spec(determinism_class="tolerance", tolerance={"rel": 1e-9, "abs": 0}).tolerance == {"rel": 1e-9, "abs": 0.0}


@pytest.mark.parametrize("bound", [{}, {"relative": 1e-9}, {"rel": -1.0}, {"rel": float("nan")}, {"rel": True}, {"rel": "1e-9"}, [1e-9]])
def test_bad_tolerances_are_refused(bound):
    with pytest.raises(RegistryError):
        spec(determinism_class="tolerance", tolerance=bound)


def test_replay_source_belongs_to_stored_output_stages_only():
    assert spec(determinism_class="replay_stored_output").replay_source == "stored_output"
    assert spec(determinism_class="replay_stored_output", replay_source="retained_response_bytes").replay_source == "retained_response_bytes"
    with pytest.raises(RegistryError):
        spec(replay_source="retained_response_bytes")
    with pytest.raises(RegistryError):
        spec(determinism_class="replay_stored_output", replay_source="Bad Source")


@pytest.mark.parametrize("field,value", [("timeout_s", 0), ("timeout_s", True), ("max_attempts", 0), ("max_attempts", 1.5), ("estimated_credits", -1),
                                         ("estimated_credits", True), ("idempotent", 1), ("uses_seed", "yes")])
def test_numeric_and_boolean_fields_are_validated(field, value):
    with pytest.raises(RegistryError):
        spec(**{field: value})


def test_container_must_be_a_digest_pin_not_a_tag():
    assert spec(container="sha256:" + "a" * 64).container
    for bad in ("image:latest", "sha256:abc", "sha256:" + "A" * 64, "docker.io/x@sha256:" + "a" * 64):
        with pytest.raises(RegistryError):
            spec(container=bad)


def test_resources_and_unit_are_validated():
    assert spec(resources=("hf:org/model@rev1", "db.v2")).resources == ("hf:org/model@rev1", "db.v2")
    with pytest.raises(RegistryError):
        spec(resources=("bad name",))
    with pytest.raises(RegistryError):
        spec(resources=("r", "r"))
    with pytest.raises(RegistryError):
        spec(unit="Bad Unit")


def test_a_stage_may_name_itself_in_requires_so_that_the_planner_can_report_the_cycle():
    reg = StageRegistry()
    add(reg, "loop", requires=["loop_out"])
    assert reg.get("loop").requires == ("loop_out",)


def test_lookup_and_listing():
    reg = StageRegistry()
    add(reg, "b")
    add(reg, "a")
    assert reg.names() == ["a", "b"] and len(reg) == 2 and [s.name for s in reg] == ["a", "b"]
    assert reg.producer_of("a_out") == "a" and reg.producer_of("nope") is None
    with pytest.raises(UnknownStageError):
        reg.get("missing")


def test_fingerprint_tracks_declarations_not_function_bodies():
    def other(ctx):
        return StageResult.ok({"x": 2})

    def build(fn=ok, version="1.0.0"):
        reg = StageRegistry()
        add(reg, "s", fn, produces=["x"], version=version)
        return reg.fingerprint()

    assert build() == build(other)
    assert build() != build(version="1.0.1")
