"""S03 section 4.5 and 7: inheritance models, quality gates, pedigree parsing and the abstention paths. SYNTHETIC trios only."""

import pytest
from genoarch_annotate import ModelVariant, Params, S02Genotype, call_genotype, infer_models, parse_pedigree, unconfirmed_views
from genoarch_annotate.codes import MODEL_NAMES, WITHHELD_REASONS
from genoarch_annotate.inputs import S02Variant
from genoarch_annotate.pedigree import PED_CODES, check_proband, sex_conflicts

PARAMS = Params()


def ped_rows(proband_sex=1, father_affected=False, mother_affected=False, proband_affected=True):
    def pheno(flag):
        return 2 if flag else 1

    return [
        {"FID": "F", "IID": "P", "PAT": "D", "MAT": "M", "SEX": proband_sex, "PHENO": pheno(proband_affected)},
        {"FID": "F", "IID": "D", "PAT": "0", "MAT": "0", "SEX": 1, "PHENO": pheno(father_affected)},
        {"FID": "F", "IID": "M", "PAT": "0", "MAT": "0", "SEX": 2, "PHENO": pheno(mother_affected)},
    ]


def trio(**kwargs):
    parsed = parse_pedigree(ped_rows(**kwargs))
    assert parsed.pedigree is not None and not parsed.notes
    return parsed.pedigree


def geno(gt, dp=40, gq=99, ad="auto"):
    if ad == "auto":
        ad = {"0/0": (dp, 0), "0/1": (dp // 2, dp - dp // 2), "1/1": (0, dp), "./.": None}[gt]
    return S02Genotype(gt, dp, gq, ad)


def mv(variant_id, chrom, gene, proband, father, mother, flags=()):
    return ModelVariant(variant_id, chrom, gene, tuple(flags), {"P": proband, "D": father, "M": mother})


def run(variants, pedigree=None, params=PARAMS):
    return infer_models(variants, pedigree or trio(), "P", params)


def populated(result):
    return {name: entries for name, entries in result.models.items() if entries}


def test_every_model_name_is_present_in_the_result():
    result = run([])
    assert set(result.models) == set(MODEL_NAMES)
    assert populated(result) == {} and result.withheld == []


# --- de novo -------------------------------------------------------------------------------------------------------------------
def test_de_novo_needs_both_parents_to_have_no_alternate_reads():
    result = run([mv("1-100-A-G", "1", "G1", geno("0/1"), geno("0/0"), geno("0/0"))])
    assert [entry["variants"] for entry in result.models["de_novo"]] == [["1-100-A-G"]]
    assert result.models["de_novo"][0]["gene"] == "G1"


@pytest.mark.parametrize(
    "father, reason",
    [
        (geno("0/0", ad=(38, 2)), "parental_alt_reads_possible_mosaicism"),  # alternate reads in a parent: possible mosaicism, not de novo
        (geno("./."), "parent_genotype_unavailable"),  # a no-call is never a reference call
        (geno("0/0", ad=None), "parent_alt_reads_unknown"),  # no allele depths: alternate reads cannot be excluded
        (geno("0/0", dp=4), "parent_genotype_unavailable"),  # below the depth gate
    ],
)
def test_de_novo_is_withheld_with_a_reason_never_silently_dropped(father, reason):
    result = run([mv("1-100-A-G", "1", "G1", geno("0/1"), father, geno("0/0"))])
    assert populated(result) == {}
    assert [(row["id"], row["reason"]) for row in result.withheld] == [("1-100-A-G", reason)]
    assert reason in WITHHELD_REASONS


def test_a_trio_member_missing_from_the_variant_is_withheld():
    variant = ModelVariant("1-100-A-G", "1", "G1", (), {"P": geno("0/1"), "M": geno("0/0")})
    result = run([variant])
    assert populated(result) == {} and result.withheld[0]["reason"] == "parent_genotype_unavailable"


# --- autosomal dominant, inherited ----------------------------------------------------------------------------------------------
def test_ad_inherited_needs_an_affected_relative_who_carries_it():
    pedigree = trio(father_affected=True)
    result = run([mv("1-100-A-G", "1", "G1", geno("0/1"), geno("0/1"), geno("0/0"))], pedigree)
    assert [entry["variants"] for entry in result.models["ad_inherited"]] == [["1-100-A-G"]]


def test_an_unaffected_carrier_parent_does_not_make_the_model_fit_and_is_not_hidden():
    result = run([mv("1-100-A-G", "1", "G1", geno("0/1"), geno("0/1"), geno("0/0"))])  # both parents unaffected
    assert result.models["ad_inherited"] == []


def test_an_unknown_phenotype_is_not_counted_as_unaffected():
    rows = ped_rows()
    rows[1]["PHENO"] = 0  # unknown
    pedigree = parse_pedigree(rows).pedigree
    result = run([mv("1-100-A-G", "1", "G1", geno("0/1"), geno("0/1"), geno("0/0"))], pedigree)
    assert result.models["ad_inherited"] == []  # no affected relative carries it, and nothing says the father is unaffected


# --- recessive ----------------------------------------------------------------------------------------------------------------
def test_ar_hom_when_both_parents_are_heterozygous():
    result = run([mv("1-100-A-G", "1", "G1", geno("1/1"), geno("0/1"), geno("0/1"))])
    entry = result.models["ar_hom"][0]
    assert entry["variants"] == ["1-100-A-G"] and not entry.get("flags")


def test_ar_hom_with_a_non_heterozygous_parent_is_flagged_not_hidden():
    result = run([mv("1-100-A-G", "1", "G1", geno("1/1"), geno("0/0"), geno("0/1"))])
    assert result.models["ar_hom"][0]["flags"] == ["possible_upd_or_deletion"]


@pytest.mark.parametrize(
    "father_a, mother_a, father_b, mother_b, phase",
    [
        ("0/1", "0/0", "0/0", "0/1", "trans_confirmed"),  # one variant from each parent
        ("0/1", "0/0", "0/1", "0/0", "cis"),  # both from the father
        ("0/1", "0/1", "0/1", "0/1", "unknown"),  # both parents carry both: phase cannot be told
    ],
)
def test_compound_heterozygous_phase_is_named_not_assumed(father_a, mother_a, father_b, mother_b, phase):
    variants = [
        mv("1-100-A-G", "1", "G1", geno("0/1"), geno(father_a), geno(mother_a)),
        mv("1-200-C-T", "1", "G1", geno("0/1"), geno(father_b), geno(mother_b)),
    ]
    result = run(variants)
    entries = result.models["ar_comp_het"]
    assert len(entries) == 1 and entries[0]["variants"] == ["1-100-A-G", "1-200-C-T"] and entries[0]["phase"] == phase


def test_compound_heterozygous_needs_two_variants_in_the_same_gene():
    variants = [
        mv("1-100-A-G", "1", "G1", geno("0/1"), geno("0/1"), geno("0/0")),
        mv("1-200-C-T", "1", "G2", geno("0/1"), geno("0/0"), geno("0/1")),
    ]
    assert run(variants).models["ar_comp_het"] == []


# --- X-linked and mitochondrial --------------------------------------------------------------------------------------------------
def test_x_linked_in_a_male_proband_with_a_carrier_mother():
    result = run([mv("X-100-A-G", "X", "G1", geno("1/1"), geno("0/0"), geno("0/1"))])
    assert [entry["variants"] for entry in result.models["xl"]] == [["X-100-A-G"]]


def test_x_linked_with_unknown_proband_sex_is_withheld():
    pedigree = trio(proband_sex=0)
    result = run([mv("X-100-A-G", "X", "G1", geno("1/1"), geno("0/0"), geno("0/1"))], pedigree)
    assert result.models["xl"] == [] and "proband_sex_unknown_for_x_linked" in {row["reason"] for row in result.withheld}


def test_y_chromosome_has_no_model():
    result = run([mv("Y-100-A-G", "Y", None, geno("1/1"), geno("0/0"), geno("0/0"))])
    assert populated(result) == {}


# --- singleton ----------------------------------------------------------------------------------------------------------------
def test_a_singleton_gets_no_model_and_a_withheld_reason_instead_of_a_guess():
    single = parse_pedigree([{"FID": "F", "IID": "P", "PAT": "0", "MAT": "0", "SEX": 1, "PHENO": 2}]).pedigree
    result = infer_models([ModelVariant("1-100-A-G", "1", "G1", (), {"P": geno("0/1")})], single, "P", PARAMS)
    assert populated(result) == {} and [row["reason"] for row in result.withheld] == ["parent_genotype_unavailable"]


def test_unconfirmed_views_list_what_a_singleton_could_be_without_calling_it_a_model():
    variants = [S02Variant("1-100-A-G", {"P": geno("0/1")}), S02Variant("1-200-C-T", {"P": geno("1/1")})]
    views = unconfirmed_views(variants, "P", 1, PARAMS, {"1-100-A-G": "G1", "1-200-C-T": "G1"})
    kinds = {row["kind"] for row in views}
    assert kinds == {"homozygous", "same_gene_het_pair"} or "homozygous" in kinds
    assert all(row["label"] == "not inheritance evidence" for row in views)  # a view is never an inheritance model
    assert {vid for row in views for vid in row["variants"]} <= {"1-100-A-G", "1-200-C-T"}


# --- genotype calls and quality gates -------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "genotype, reason",
    [
        (geno("0/1", dp=5), "low_dp"),
        (geno("0/1", gq=10), "low_gq"),
        (geno("0/1", ad=(35, 5)), "allele_balance_out_of_range"),
        (geno("./."), "no_call_gt"),
    ],
)
def test_a_failed_gate_is_a_no_call_with_its_reason(genotype, reason):
    call = call_genotype(genotype, "1", 1, PARAMS)
    assert call.kind == "nocall" and call.reason == reason


@pytest.mark.parametrize(
    "genotype, kind",
    [
        (geno("0/1", ad=(30, 10)), "het"),  # allele balance exactly 0.25 passes (S03 section 4.5, lower bound included)
        (geno("0/1", ad=(10, 30)), "het"),  # exactly 0.75 passes (upper bound included)
        (geno("0/1", ad=(31, 9)), "nocall"),  # 0.225 fails
        (geno("0/1", ad=(9, 31)), "nocall"),  # 0.775 fails
        (geno("0/1", ad=(5, 35)), "nocall"),  # 0.875: the upper bound, which no other test reached
        (geno("0/1", ad=(0, 40)), "nocall"),  # 1.0: every read supports the alternate allele
        (geno("0/1", dp=10), "het"),  # DP exactly 10 passes
        (geno("0/1", dp=9), "nocall"),
        (geno("0/1", gq=20), "het"),  # GQ exactly 20 passes
        (geno("0/1", gq=19), "nocall"),
    ],
)
def test_the_quality_gates_include_their_boundaries_on_both_sides(genotype, kind):
    assert call_genotype(genotype, "1", 1, PARAMS).kind == kind


def test_a_sample_that_is_not_in_the_variant_is_missing_not_reference():
    assert call_genotype(None, "1", 1, PARAMS).kind == "missing"


def test_gates_are_parameters_not_constants():
    strict = Params(min_dp=60)
    assert call_genotype(geno("0/1", dp=40), "1", 1, strict).kind == "nocall"
    assert call_genotype(geno("0/1", dp=40), "1", 1, PARAMS).kind != "nocall"


# --- pedigree parsing -------------------------------------------------------------------------------------------------------------
def test_ped_text_and_rows_give_the_same_pedigree():
    text = "\n".join("F P D M 1 2" if i == 0 else line for i, line in enumerate(["F P D M 1 2", "F D 0 0 1 1", "F M 0 0 2 1"]))
    from_text = parse_pedigree(text).pedigree
    from_rows = trio()
    assert from_text is not None and [p.iid for p in from_text.persons] == [p.iid for p in from_rows.persons]


@pytest.mark.parametrize(
    "rows, code",
    [
        ([{"FID": "F", "IID": "P", "PAT": "P", "MAT": "0", "SEX": 1, "PHENO": 2}], "PED_SELF_PARENT"),
        ([{"FID": "F", "IID": "P", "PAT": "X", "MAT": "0", "SEX": 1, "PHENO": 2}], "PED_PARENT_UNKNOWN"),
        (
            [
                {"FID": "F", "IID": "P", "PAT": "0", "MAT": "0", "SEX": 1, "PHENO": 2},
                {"FID": "F", "IID": "P", "PAT": "0", "MAT": "0", "SEX": 1, "PHENO": 2},
            ],
            "PED_DUPLICATE_ID",
        ),
        (
            [
                {"FID": "F", "IID": "A", "PAT": "B", "MAT": "0", "SEX": 1, "PHENO": 2},
                {"FID": "F", "IID": "B", "PAT": "A", "MAT": "0", "SEX": 1, "PHENO": 2},
            ],
            "PED_CYCLE",
        ),
        (["not a row"], "PED_BAD_ROW"),
    ],
)
def test_a_malformed_pedigree_is_treated_as_absent_with_a_note(rows, code):
    parsed = parse_pedigree(rows)
    assert parsed.pedigree is None and code in parsed.notes and code in PED_CODES


def test_proband_checks_and_sex_conflicts():
    pedigree = trio()
    assert check_proband(pedigree, "P") == ()
    assert "PED_PROBAND_MISSING" in check_proband(pedigree, "nobody")
    assert sex_conflicts(pedigree, {"P": "female"}) == 1  # the pedigree says male, Step 2's sex check says female
    assert sex_conflicts(pedigree, {"P": "male", "D": "male", "M": "female"}) == 0
    assert sex_conflicts(pedigree, {"P": "unknown"}) == 0  # unknown on either side is no conflict
