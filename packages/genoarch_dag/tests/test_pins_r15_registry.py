"""R15 pins for the stage registry (IMP102): declaration rules that a mutation flip showed the existing suite does not hold.

Each test says what the value decides and where a source states it. "Source: registry.py" means the pattern or the check is written in the module and
printed by its refusal message, with no README sentence behind it: a change of such a value is a spec or owner decision, not a bug. Every stage here is
SYNTHETIC (invented names, no real data, no network).
"""
import pytest
from genoarch_dag import RegistryError, StageResult, StageSpec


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
