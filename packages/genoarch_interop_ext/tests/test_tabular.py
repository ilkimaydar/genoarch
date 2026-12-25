"""SF4 task 14 (tabular): phenotype table by default, gated variant and genotype tables, formula guard, dictionary."""

from datetime import date

import pytest
from genoarch_interop_ext import TabularRefused, render_tables
from genoarch_interop_ext.tabular import COLUMNS, cell, render_table

from .helpers import check_golden, golden_json, live_attestation, trio_case

DAY = date(2026, 12, 25)
HPO = "2026-12-09"


@pytest.fixture(scope="module")
def case():
    return trio_case()


def test_the_default_holds_phenotypes_only_and_names_what_is_left_out(case):
    out = render_tables(case, hpo_version=HPO)
    assert sorted(out.files) == ["dictionary.json", "phenotypes.tsv"]
    lines = out.files["phenotypes.tsv"].splitlines()
    assert (
        lines[0].startswith("# Research use only")
        and lines[4] == "hpo_id\tstatus"
        and lines[5:] == ["HP:0001250\tpresent", "HP:0001252\texcluded", "HP:0001263\tpresent"]
    )
    assert "7-100000100" not in "".join(out.files.values())
    assert {"field": "variants", "reason": "no_column"} in out.loss_manifest and {"field": "pedigree", "reason": "no_column"} in out.loss_manifest


def test_variants_need_a_live_level_two_attestation_and_genotypes_need_variants(case):
    for kwargs in (
        {"include_variants": True},
        {"include_variants": True, "attestation": live_attestation("level1_terms"), "on": DAY},
        {"include_variants": True, "attestation": live_attestation()},
    ):
        with pytest.raises(TabularRefused) as info:
            render_tables(case, hpo_version=HPO, **kwargs)
        assert info.value.code == "E_TSV_ATTESTATION"
    with pytest.raises(TabularRefused) as info:
        render_tables(case, hpo_version=HPO, include_genotypes=True)
    assert info.value.code == "E_TSV_GENOTYPES_NEED_VARIANTS"


def test_variant_keys_come_without_genotypes_unless_both_choices_are_made(case):
    keys = render_tables(case, hpo_version=HPO, include_variants=True, attestation=live_attestation(), on=DAY)
    assert keys.files["variants.tsv"].splitlines()[-1] == "7-100000100-C-T\tGRCh38" and "genotypes.tsv" not in keys.files
    assert {"field": "genotype_calls", "reason": "default_no_genotypes"} in keys.loss_manifest
    calls = render_tables(case, hpo_version=HPO, include_variants=True, include_genotypes=True, attestation=live_attestation(), on=DAY)
    assert calls.files["genotypes.tsv"].splitlines()[-1] == "7-100000100-C-T\tP\thet" and not any(m["field"] == "genotype_calls" for m in calls.loss_manifest)
    assert calls.sidecar["includes_genotypes"] is True


def test_cells_that_look_like_formulas_are_quoted_and_breaks_become_spaces():
    assert (
        cell("=SUM(A1)") == "'=SUM(A1)"
        and cell("+1") == "'+1"
        and cell("-1") == "'-1"
        and cell("@x") == "'@x"
        and cell("a\tb\nc\rd") == "a b c d"
        and cell(5) == "5"
    )
    assert render_table("phenotypes.tsv", [("=HP:1", "x\ty")], ["h"]).splitlines() == ["# h", "hpo_id\tstatus", "'=HP:1\tx y"]


def test_the_dictionary_describes_every_table_and_the_output_is_stable(case):
    out = render_tables(case, hpo_version=HPO, include_variants=True, include_genotypes=True, attestation=live_attestation(), on=DAY)
    assert {n for n in out.files if n.endswith(".tsv")} == set(COLUMNS)
    assert render_tables(case, hpo_version=HPO).content_sha256 == render_tables(case, hpo_version=HPO).content_sha256
    assert all(f'"{name}"' in out.files["dictionary.json"] for name in COLUMNS)


def test_the_tables_match_golden(case):
    out = render_tables(case, hpo_version=HPO, include_variants=True, attestation=live_attestation(), on=DAY)
    check_golden("tabular_export.json", golden_json({"synthetic_notice": "SYNTHETIC, not a real person", **out.to_dict(), "files": out.files}))
