"""SF4 task 2: the v1 to v2 upgrade rule (D-SF4-1 option A), its refusals and the hash properties."""

import copy
import re

import pytest
from genoarch_interop import A10_HGVS_G_PATTERN
from genoarch_interop_ext import UPGRADE_CODES, Settings, upgrade_v1
from genoarch_interop_ext.casespec_upgrade import V1_VARIANT

from .helpers import check_golden, golden_json, load_example


def v1_spec():
    return load_example("v1_casespec.input.synthetic.json")["v1_spec"]


def up(spec, **kw):
    return upgrade_v1(spec, case_id="case_synth00001", created_year=2026, **kw)


def test_the_example_upgrades_to_keys_and_a_hash_that_ignores_order():
    first = up(v1_spec())
    assert first.abstention is None and first.case is not None
    assert [v.key for v in first.case.variants] == ["7-100000100-C-T", "MT-100-A-G"]
    assert first.case.present_phenotypes == ["HP:0001250", "HP:0001263"] and first.case.absent_phenotypes == ["HP:0001252"]
    assert first.case.inheritance_models == ["AD"] and first.case.assembly == "GRCh38"
    reordered = copy.deepcopy(v1_spec())
    reordered["present_phenotypes"].reverse()
    reordered["variants"].reverse()
    second = up(reordered)
    assert second.case.spec_hash() == first.case.spec_hash()
    assert second.v1_digest != first.v1_digest  # the v1 digest still tells the two v1 documents apart
    assert first.default_assumed == ({"decision": "D-SF4-1", "value": "A", "basis": "DEFAULT_ASSUMED"},)


def test_upgrade_matches_golden():
    result = up(v1_spec())
    check_golden("casespec_upgrade.json", golden_json({"synthetic_notice": "SYNTHETIC, not a real person", **result.to_dict()}))


def test_a_multi_base_substitution_is_kept_with_a_note():
    spec = v1_spec()
    spec["variants"] = ["7:g.100000100CA>TG"]
    result = up(spec)
    assert result.case is not None and result.notes == ("multi_base_substitution_kept_as_key",)


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda s: s.update(assembly=None), "E_V1_ASSEMBLY_MISSING"),
        (lambda s: s.update(schema_version="2.0"), "E_V1_VERSION"),
        (lambda s: s.update(free_text="x"), "E_V1_UNKNOWN_FIELD"),
        (lambda s: s.update(variants=["NM_000492.4:c.1521_1523del"]), "E_V1_VARIANT_PATTERN"),
        (lambda s: s.update(variants=[7]), "E_V1_VARIANT_PATTERN"),
        (lambda s: s.update(variants=["7:g.100000100C>C"]), "E_V1_VARIANT_KEY"),
        (lambda s: s.update(absent_phenotypes=["HP:0001250"]), "E_V1_VALUE"),
        (lambda s: s.update(inheritance="recessive"), "E_V1_VALUE"),
    ],
)
def test_every_refusal_has_a_code_and_never_echoes_input(mutate, code):
    spec = copy.deepcopy(v1_spec())
    mutate(spec)
    result = up(spec)
    assert result.case is None and result.abstention["code"] == code and result.abstention["detail"] == UPGRADE_CODES[code]
    assert "HP:" not in str(result.abstention) and "NM_" not in str(result.abstention)


def test_a_non_mapping_is_refused():
    assert up(["x"]).abstention["code"] == "E_V1_NOT_MAPPING"


def test_a_v1_spec_without_variants_needs_no_assembly():
    spec = v1_spec()
    spec.update(variants=[], assembly=None)
    assert up(spec).case is not None


@pytest.mark.parametrize("option", ["B", "C"])
def test_another_owner_option_changes_the_output_to_a_refusal(option):
    default, other = up(v1_spec()), up(v1_spec(), settings=Settings(casespec_shape=option))
    assert default.case is not None and other.case is None and other.abstention["code"] == "E_OPTION_NOT_BUILT"
    assert other.default_assumed[0]["basis"] == "CALLER_SET"


def test_the_pattern_with_groups_accepts_what_the_interop_pattern_accepts():
    samples = ["chr7:g.100000100C>T", "7:g.5A>G", "M:g.1A>G", "X:g.10C>T", "chr7:g.100000100c>t", "NM_1:c.1A>G", "7:g.10CA>TG", "7:g.10del", ""]
    for text in samples:
        assert bool(V1_VARIANT.match(text)) == bool(re.match(A10_HGVS_G_PATTERN, text))
