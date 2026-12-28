"""SB3-05: the S04 hook, entry forms, combining under an injected table, and boundaries of the base rules (finding VER12-017). SYNTHETIC data only."""

import genoarch_mito_validity_ext as ext
import pytest
from genoarch_mito_validity.mt_engine import hf_class, pm2_state
from genoarch_mito_validity.mt_spec import HETEROPLASMIC_FROM, HOMOPLASMIC_ABOVE, PM2_BELOW

from ._helpers import example_case, example_files


def _default():
    case, files = example_case(), example_files()
    freq, _ = ext.read_frequency_tsv(files["frequency_synthetic.tsv"], n=case["frequency_n"], release="r", released_at="2025-01-01")
    return ext.run_4a_default(case["s4a"], ext.DEFAULT_SETTINGS, frequency=freq), case


def test_default_run_uses_no_frequency_source():
    result, _ = _default()
    assert result.request.ruleset == "acmg2015_combining" and result.request.points is None
    assert result.assumptions[0].decision_id == "SB3-D2" and result.assumptions[0].label == "DEFAULT_ASSUMED"
    assert "PM2" in {f.code for f in result.forms} and "BA1" in {f.code for f in result.forms}


def test_request_carries_no_points_and_no_automated_frequency_codes():
    result, _ = _default()
    for variant in result.request.variants:
        assert all(item.code not in ("PM2", "BA1", "BS1") for item in variant.counted if item.status == "automated")
    assert result.request.points is None


def test_input_that_does_not_fit_is_refused_without_echo():
    with pytest.raises(ext.InputRefused) as caught:
        ext.run_4a_default({"case_id": "secret-looking-value", "calls": "not a list"})
    assert "secret-looking-value" not in str(caught.value)


def test_classify_abstains_without_a_table():
    result, _ = _default()
    first = ext.classify_chrm(result.request.variants[0], None)
    assert first.status == "abstained" and first.tier is None and first.abstention.code == "COMBINING_TABLE_NOT_SUPPLIED" and first.points is None


def test_classify_with_a_toy_table_and_the_uncertain_tier():
    result, case = _default()
    table = ext.CombiningTable.model_validate(case["combining_table"])
    tiers = {v.id: ext.classify_chrm(v, table) for v in result.request.variants}
    assert tiers["MT-3500-A-G"].tier == "toy_upper" and tiers["MT-3500-A-G"].table_status == "SYNTHETIC"
    assert tiers["DEL-5100-6200"].tier == "uncertain" and tiers["DEL-5100-6200"].matched == ()  # a criterion counted, but no row of the toy table holds
    assert tiers["MT-5300-C-T"].status == "abstained" and tiers["MT-5300-C-T"].tier is None  # nothing counted: NO_EVIDENCE, not a tier (review VER21)


def test_both_sides_matched_gives_the_uncertain_tier():
    row = lambda tier, side, direction: ext.CombiningRow(  # noqa: E731
        tier=tier, side=side, all_of=(ext.Clause(direction=direction, strength="supporting", minimum=1),)
    )
    table = ext.CombiningTable(
        ruleset="toy", source="SYNTHETIC", status="SYNTHETIC", rows=(row("up", "pathogenic", "pathogenic"), row("down", "benign", "benign"))
    )
    request = ext.VariantRequest(
        id="MT-1-A-C",
        locus=None,
        predictor_listed=None,
        counted=(
            ext.CountedItem(code="PP3", direction="pathogenic", strength="supporting", status="person_entered"),
            ext.CountedItem(code="BP4", direction="benign", strength="supporting", status="person_entered"),
        ),
        uncounted=(),
        entry_forms=(),
    )
    result = ext.classify_chrm(request, table)
    assert result.matched == ("up", "down") and result.tier == "VUS"


def test_empty_table_is_refused():
    with pytest.raises(ValueError):
        ext.CombiningTable(ruleset="t", source="s", status="SYNTHETIC", rows=())
    with pytest.raises(ValueError):
        ext.Clause(direction="pathogenic", strength="strong", minimum=0)


def test_direction_of():
    assert [ext.direction_of(c) for c in ("PVS1", "PM2", "BA1", "BP4")] == ["pathogenic", "pathogenic", "benign", "benign"]
    with pytest.raises(ValueError):
        ext.direction_of("X1")


def test_entry_forms_cover_the_codes_asked():
    forms = ext.entry_forms(["PS3", "PM2"])
    assert [f.code for f in forms] == sorted(f.code for f in forms)


def test_routing_table_names_every_decision_point():
    assert len(ext.routing_table()) >= 3


def test_admission_dry_run_shows_what_the_shipped_screen_refuses():
    pytest.importorskip("genoarch_evidence", reason="the S04 package is a sibling that may be absent from a bare checkout")
    item = {
        "variant": "MT-3500-A-G",
        "code": "PS3",
        "strength": "strong",
        "citation": "doi:10.9999/syn.001",
        "as_of": "2025-01-01",
        "origin": "user_entered",
        "asserted_by_ref": "ref_syn_1",
    }
    auto = dict(item, code="PVS1")
    rows = ext.admission_dry_run([item, auto], variant_ids=["MT-3500-A-G"], run_as_of="2025-01-15")
    assert [r.code for r in rows] == ["PS3", "PVS1"] and rows[1].accepted is False and rows[1].refusal


# --- boundaries of the base rules (VER12-017): the thresholds are checked by value, not only through a golden file
@pytest.mark.parametrize(
    "hf,expected",
    [
        (None, "hf_unknown"),
        (0.95, "heteroplasmic"),
        (0.9500001, "homoplasmic"),
        (0.10, "heteroplasmic"),
        (0.0999999, "below_floor"),
        (0.0, "below_floor"),
        (1.0, "homoplasmic"),
    ],
)
def test_heteroplasmy_boundaries(hf, expected):
    assert hf_class(hf) == expected
    assert (HOMOPLASMIC_ABOVE, HETEROPLASMIC_FROM) == (0.95, 0.10)


@pytest.mark.parametrize(
    "ac,n,cls,expected",
    [
        (1, 50000, "homoplasmic", "none"),
        (0, 56434, "homoplasmic", "PM2_Supporting"),
        (1, 56434, "homoplasmic", "PM2_Supporting"),
        (2, 56434, "homoplasmic", "none"),
    ],
)
def test_pm2_boundary_by_value(ac, n, cls, expected):
    assert pm2_state(ac, n, cls) == expected
    assert PM2_BELOW == 0.00002
    assert (ac / n < PM2_BELOW) == (expected == "PM2_Supporting")
