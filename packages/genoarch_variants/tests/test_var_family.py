"""Sample and trio consistency (S02 section 4.8): Mendelian errors, kinship, the sex check with an injected allele-frequency source, and the permits."""

from genoarch_variants import Declared, PedMember, QcThresholds, mendel_error_rate
from genoarch_variants.family import check_relationships, kinship_king, permits_for, resolve_pedigree, sex_report
from genoarch_variants.models import S02Variant, SampleCall
from var_helpers import TRIO, example_text, run_example

TH = QcThresholds()


def variant(pos, calls, contig="1"):
    return S02Variant(
        id=f"{contig}-{pos}-A-C",
        contig=contig,
        pos=pos,
        ref="A",
        alt="C",
        variant_class="snv",
        disposition="kept",
        reasons=("KEPT_ALL_GATES",),
        calls={name: SampleCall(gt=gt) for name, gt in calls.items()},
    )


def test_mendel_errors_count_only_sites_where_all_three_are_called():
    sites = [
        variant(1, {"c": (0, 1), "f": (1, 1), "m": (0, 0)}),  # consistent
        variant(2, {"c": (1, 1), "f": (0, 0), "m": (0, 0)}),  # error
        variant(3, {"c": (1, 1), "f": (0, 1), "m": (0, 1)}),  # consistent
        variant(4, {"c": (1, 1), "f": None, "m": (0, 0)}),  # father not called: not counted
        variant(5, {"c": (1, 1), "f": (0, 0), "m": (0, 0)}, contig="X"),  # not autosomal: not counted
    ]
    assert mendel_error_rate(sites, "c", "f", "m") == (1, 3)


def test_kinship_is_higher_for_a_parent_than_for_an_unrelated_sample():
    parent_child = [variant(i, {"a": (0, 1), "b": (0, 1) if i % 2 else (0, 0)}) for i in range(1, 41)]
    unrelated = [variant(i, {"a": (0, 1), "b": (1, 1) if i % 2 else (0, 0)}) for i in range(1, 41)]
    assert kinship_king(parent_child, "a", "b") > kinship_king(unrelated, "a", "b")
    assert kinship_king([], "a", "b") is None


def test_the_trio_example_is_consistent_and_permits_family_analyses():
    run = run_example("synthetic_trio_grch38.vcf", declared=Declared(assay="WES", pedigree=TRIO))
    report = run.report
    assert report.verdict == "pass" and not report.abstentions
    assert [r.state for r in report.relatedness] == ["consistent", "consistent"]
    assert report.permits["denovo"] is True and report.permits["segregation"] is True
    assert all(r.mendel_error_rate == 0.0 for r in report.relatedness)
    names = ("SYN_PROBAND", "SYN_FATHER", "SYN_MOTHER")
    assert not any(n in run.report_json for n in names), "the report must use S1, S2, S3 only"
    assert {r.a for r in report.relatedness} == {"S2", "S3"} and {r.b for r in report.relatedness} == {"S1"}


def test_an_unrelated_father_stops_denovo_and_segregation_only():
    lines = example_text("synthetic_trio_grch38.vcf").splitlines()
    head = [line for line in lines if line.startswith("#")]
    rows = [line.split("\t") for line in lines if not line.startswith("#")]
    fathers = [r[10] for r in reversed(rows)]
    for r, f in zip(rows, fathers):
        r[10] = f
    text = "\n".join(head + ["\t".join(r) for r in rows]) + "\n"
    from genoarch_variants import run_s02
    from var_helpers import AT, bundle

    run = run_s02(text, at=AT, run_id="run_f1", declared=Declared(assay="WES", pedigree=TRIO), bundle=bundle())
    assert run.report.verdict == "pass"  # single-sample analysis continues (S02 section 4.8)
    assert [a.code for a in run.report.abstentions] == ["IDENTITY_FAILURE"]
    assert run.report.permits["denovo"] is False and run.report.permits["segregation"] is False and run.report.permits["singleton"] is True
    assert any(r.state == "inconsistent" for r in run.report.relatedness)
    assert run.report.abstentions[0].message.endswith("Nothing was sent off your device.")


def test_a_pedigree_row_with_a_name_that_is_not_in_the_file_is_left_out():
    declared = Declared(pedigree=[PedMember(id="NOT_IN_FILE", father="X", mother="Y")])
    assert resolve_pedigree(declared, {"S1": "A", "S2": "B"}) == []
    declared = Declared(pedigree=[PedMember(id="A", father="B", mother="C")])
    assert resolve_pedigree(declared, {"S1": "A", "S2": "B", "S3": "C"}) == [("S1", "S2", "S3")]


def test_too_few_informative_sites_are_unassessable_not_inconsistent():
    sites = [variant(i, {"c": (0, 1), "f": (0, 1), "m": (0, 0)}) for i in range(1, 6)]
    rows, problem = check_relationships(sites, [("c", "f", "m")], TH)
    assert {r.state for r in rows} == {"unassessable"} and problem is None


def test_permits_when_the_run_abstains_are_all_false():
    permits = permits_for(verdict_pass=False, trio_states=[], denovo_limited=False, has_trio=False)
    assert permits.singleton is False and permits.denovo is False and permits.mito == "n/a"
    ok = permits_for(verdict_pass=True, trio_states=["consistent"], denovo_limited=False, has_trio=True)
    assert ok.denovo is True and ok.segregation is True and ok.singleton is True


def test_sex_check_needs_an_injected_frequency_source():
    x_sites = [variant(3_000_000 + i, {"s": (0, 1) if i % 2 else (0, 0)}, contig="X") for i in range(30)]
    without, findings = sex_report(x_sites, "s", declared="F", build="GRCh38", th=TH)
    assert without.state == "unassessable" and without.inferred is None and findings == []
    female, _ = sex_report(x_sites, "s", declared="F", build="GRCh38", th=TH, allele_freq=lambda _id: 0.5)
    assert female.inferred == "F" and female.state == "ok" and female.f_x_nonpar is not None
    mismatch, found = sex_report(x_sites, "s", declared="M", build="GRCh38", th=TH, allele_freq=lambda _id: 0.5)
    assert mismatch.state == "mismatch" and found[0].code == "SEX_DECLARED_MISMATCH" and "not used to stop" in found[0].text
    male_sites = [variant(3_000_000 + i, {"s": (1, 1)}, contig="X") for i in range(30)]
    male, _ = sex_report(male_sites, "s", declared="M", build="GRCh38", th=TH, allele_freq=lambda _id: 0.5)
    assert male.inferred == "M" and male.state == "ok"


def test_pseudoautosomal_sites_are_not_used_for_the_x_check():
    par_sites = [variant(100_000 + i, {"s": (1, 1)}, contig="X") for i in range(30)]
    report, _ = sex_report(par_sites, "s", declared=None, build="GRCh38", th=TH, allele_freq=lambda _id: 0.5)
    assert report.state == "unassessable"
