"""R15 pins for the stage registry (IMP102): declaration rules that a mutation flip showed the existing suite does not hold.

Each test says what the value decides and where a source states it. "Source: registry.py" means the pattern or the check is written in the module and
printed by its refusal message, with no README sentence behind it: a change of such a value is a spec or owner decision, not a bug. Every stage here is
SYNTHETIC (invented names, no real data, no network).
"""
import dataclasses

import pytest
from dag_helpers import add, make_runner, req
from genoarch_dag import Placement, RegistryError, RunStatus, StageRegistry, StageResult, StageSpec, StageStatus


def ok(ctx):
    return StageResult.ok({"x": 1})


def spec(**overrides):
    base = {"name": "s", "version": "1.0.0", "fn": ok, "produces": ("x",)}
    base.update(overrides)
    return StageSpec(**base)


LONGEST_NAME = "a" + "b" * 62  # 63 characters: the first letter plus the 62 that the pattern allows after it


def named(field, name):
    """Overrides that put ``name`` into one of the four fields that share the NAME pattern."""
    if field == "replay_source":
        return {"determinism_class": "replay_stored_output", "replay_source": name}
    if field in ("requires", "produces"):
        return {field: (name,)}
    return {field: name}


# ---- NAME, VERSION and RESOURCE patterns ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("field", ["name", "requires", "produces", "unit", "replay_source"])
def test_a_name_may_have_63_characters_and_not_64(field):
    """NAME is [a-z][a-z0-9_]{0,62}, so 63 characters is the longest stage, artifact, unit or replay-source name. Source: registry.py prints the pattern in
    its refusal; the genoarch_prov README states the same shape for the event stage field. The old suite refused 64 characters for a stage name only and
    accepted no name of 63 (a longest name of 62 characters stayed green)."""
    assert len(LONGEST_NAME) == 63
    accepted = spec(**named(field, LONGEST_NAME))
    assert LONGEST_NAME in {accepted.name, accepted.unit, accepted.replay_source, *accepted.requires, *accepted.produces}
    with pytest.raises(RegistryError):
        spec(**named(field, LONGEST_NAME + "b"))


def test_a_version_may_have_32_characters_and_not_33():
    """VERSION is [A-Za-z0-9][A-Za-z0-9._+-]{0,31}, so 32 characters is the longest version string. Source: registry.py prints the pattern in its refusal;
    no README sentence states the length. The old suite refused 40 characters but accepted no version near the limit (longest versions of 31 and of
    33 characters stayed green)."""
    longest = "1" * 32
    assert spec(version=longest).version == longest
    with pytest.raises(RegistryError):
        spec(version=longest + "1")


@pytest.mark.parametrize("version", ["1.0.0+build.5", "1.0.0-rc.1", "2_0", "v1.2"])
def test_a_version_may_carry_dots_plus_dash_and_underscore_after_its_first_character(version):
    """VERSION allows . _ + - after the first character, the shape of a semantic version with a pre-release or build part. Source: registry.py (the
    character class). The old suite never accepted a plus or a dash inside a version (dropping either stayed green)."""
    assert spec(version=version).version == version


def test_a_resource_name_may_have_128_characters_and_not_129():
    """RESOURCE is [A-Za-z0-9][A-Za-z0-9_.:/@-]{0,127}, so 128 characters is the longest resource name. Source: registry.py prints the pattern in its
    refusal; no README sentence states the length. The old suite tested no resource length (longest names of 127 and of 129 characters stayed green)."""
    longest = "r" * 128
    assert spec(resources=(longest,)).resources == (longest,)
    with pytest.raises(RegistryError):
        spec(resources=(longest + "r",))


def test_a_resource_name_may_contain_a_dash():
    """The RESOURCE character class ends with a literal dash, so a model or release name such as my-model@v1-rc is a valid resource. Source: registry.py
    (the character class). The old suite accepted resources with colon, slash, at sign, dot and underscore but none with a dash."""
    name = "hf:org/my-model@v1-rc"
    assert spec(resources=(name,)).resources == (name,)


# ---- numeric bounds and defaults ---------------------------------------------------------------------------------------------------------------
def test_a_stage_may_declare_a_one_second_timeout_and_not_zero():
    """timeout_s is an integer >= 1, and the refusal says so. Source: registry.py. The old suite refused 0 but never accepted 1, so a minimum of 2
    stayed green."""
    assert spec(timeout_s=1).timeout_s == 1
    with pytest.raises(RegistryError, match=r"timeout_s must be an integer >= 1"):
        spec(timeout_s=0)


@pytest.mark.parametrize("key", ["rel", "abs"])
def test_an_infinite_tolerance_is_refused(key):
    """A tolerance bound must be a finite number >= 0 (the refusal says so; the README names only the keys rel and abs). An infinite bound would let
    any difference pass as within tolerance. Source: registry.py. The old suite refused nan, a negative number, a boolean and a string, but not
    infinity (a check that only looked for nan stayed green)."""
    with pytest.raises(RegistryError, match="finite"):
        spec(determinism_class="tolerance", tolerance={key: float("inf")})


def test_a_stage_that_names_no_placement_is_placed_on_the_api_tier():
    """Placement defaults to T1_API. Source: the StageSpec field default only; the README does not state it, so this pins the current value and a
    change is a spec decision. The old suite never asserted the default (a default of T3_JOB stayed green)."""
    assert spec().placement is Placement.T1_API


# ---- declarations that are not text ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("overrides", [
    {"name": 5}, {"name": None}, {"version": 1}, {"version": None}, {"container": 5}, {"requires": (5,)}, {"produces": (5,)}, {"resources": (5,)},
], ids=["name-int", "name-none", "version-int", "version-none", "container-int", "requires-int", "produces-int", "resources-int"])
def test_a_declaration_value_that_is_not_text_is_a_registry_error_and_not_a_type_error(overrides):
    """A stage name, version, container, artifact entry or resource entry that is not text is refused with RegistryError, like any other bad
    declaration, and never with the TypeError that a pattern match on a non-string raises. Source: the isinstance checks of registry.py. The old suite
    refused bad text only (removing any one of those four checks stayed green)."""
    with pytest.raises(RegistryError):
        spec(**overrides)


# ---- the declaration object ---------------------------------------------------------------------------------------------------------------------
def test_a_validated_declaration_cannot_be_assigned_to_afterwards():
    """StageSpec is a frozen dataclass: its fields are checked once, in __post_init__, so a later assignment would skip every check. Source: registry.py
    (frozen=True); the README does not say so, so this pins the current behaviour. The old suite never assigned to a spec (frozen=False stayed green)."""
    declared = spec()
    with pytest.raises(dataclasses.FrozenInstanceError):
        declared.timeout_s = 0
    assert declared.timeout_s == 60


def test_a_stage_that_declares_no_credit_estimate_reserves_nothing():
    """estimated_credits defaults to 0, so a stage with no estimate runs under a ceiling of 0 credits and spends nothing. Source: the StageSpec field
    default only; the README says that each try reserves the stage's estimated_credits, so this pins the current value. No old test asserted the default
    (a default of 1 stayed green)."""
    assert spec().estimated_credits == 0
    reg = StageRegistry()
    add(reg, "free")
    record = make_runner(reg).run(req(["free"], ceiling=0))
    assert record.stage("free").status is StageStatus.SUCCEEDED and record.status is RunStatus.COMPLETE and record.ledger["spent"] == 0
