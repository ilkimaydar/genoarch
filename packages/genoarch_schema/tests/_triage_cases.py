"""Synthetic triage cases: one base case that triggers no rule, and one mutation per S19 rule (after S19_examples/s19_build_examples.py).

Everything here is invented to exercise one rule each. Nothing is real patient data.
"""
import copy

from ._fixtures import AT

PRESENT = ["HP:0001250", "HP:0001263", "HP:0001252", "HP:0000252", "HP:0001249"]
ABSENT = ["HP:0001627", "HP:0000365"]
T01 = {
    "test_id": "T01", "method": "EXOME", "analysis_scope": "EXOME_OR_GENOME_WIDE", "gene_count": "NOT_APPLICABLE", "setting": "CLINICAL",
    "report_year": 2024, "result": "NEGATIVE", "genome_build": "GRCh38", "design": "TRIO", "reanalysis": "NONE_SINCE_REPORT",
    "data_available": ["REPORT_ON_FILE", "VCF", "CRAM_OR_BAM", "COVERAGE_TABLE"], "coverage": "PER_GENE_TABLE",
}
T02 = {
    "test_id": "T02", "method": "CMA", "analysis_scope": "NOT_APPLICABLE", "gene_count": "NOT_APPLICABLE", "setting": "CLINICAL", "report_year": 2022,
    "result": "NEGATIVE", "genome_build": "GRCh37", "design": "PROBAND_ONLY", "reanalysis": "NONE_SINCE_REPORT", "data_available": ["REPORT_ON_FILE"],
    "coverage": "NONE",
}
BASE_CASE = {
    "schema_version": "2.0", "case_id": "case_synth00001", "created_year": 2026, "knowledge_asof": "2026-12-23", "f1_case_ref": "SYNTH-BASE-0001",
    "phenotype_terms": [{"hpo_id": t, "status": "present"} for t in PRESENT] + [{"hpo_id": t, "status": "excluded"} for t in ABSENT],
    "onset_hpo": "HP:0003593", "sex": "F", "assembly": "GRCh38", "inheritance_models": ["unknown"],
    "variants": [{"key": "1-100000001-A-G", "calls": {"P": "het"}}],
    "prior_tests_status": "LISTED", "prior_tests": [T01, T02], "requested_stages": ["phenotype_rank"],
}
V01 = {
    "variant_id": "V01", "test_id": "T01", "gene": "GENEA", "hgvs_g": "chr2:g.200000001C>T", "hgvs_c": None, "assembly": "GRCh38",
    "reported_class": "UNCERTAIN_SIGNIFICANCE", "zygosity": "HET", "origin": "DE_NOVO", "reported_gene_moi": "AD", "lab_phenotype_fit": "FIT",
}
BASE_INTAKE = {
    "schema_version": "1.0", "f1_gate": "OPEN", "intake_year": 2026, "phenotyping": {"source": "CLINICIAN_CODED", "last_review_year": 2026},
    "prior_variants_status": "NONE_REPORTED", "prior_variants": [],
    "family": {"parents_available": "BOTH", "affected_relatives": "NONE", "parental_consanguinity": "NO", "pedigree": "STRUCTURED_AVAILABLE"},
    "samples": {"proband_dna": "YES", "proband_rna_or_tissue": "NO", "parent_dna": "YES", "affected_relative_dna": "NO", "resampling_possible": "YES"},
    "ancestry_status": "DECLARED_SELF",
}


def make(mutation):
    """(case dict, intake dict) after applying `mutation(case, intake)` to deep copies of the base."""
    case, intake = copy.deepcopy(BASE_CASE), copy.deepcopy(BASE_INTAKE)
    mutation(case, intake)
    return case, intake


def row_of(case, test_id="T01"):
    return next(t for t in case["prior_tests"] if t["test_id"] == test_id)


def with_vus(case, intake, **overrides):
    row_of(case)["result"] = "VUS_ONLY"
    intake["prior_variants_status"] = "LISTED"
    intake["prior_variants"] = [{**V01, **overrides}]


def terms(present, absent=ABSENT):
    return [{"hpo_id": t, "status": "present"} for t in present] + [{"hpo_id": t, "status": "excluded"} for t in absent]


# name -> (mutation, expected verdict, expected set of (rule, subject) whose status is MISSING or ATTESTED_UNVERIFIED)
CASES = {
    "BASE_complete": (lambda c, i: None, "READY", set()),
    "R01_gate_closed": (lambda c, i: i.update(f1_gate="CLOSED"), "HOLD", {("R01", None)}),
    "R01_gate_unknown": (lambda c, i: i.update(f1_gate="UNKNOWN"), "HOLD", {("R01", None)}),
    "R01_no_f1_case_ref": (lambda c, i: c.update(f1_case_ref=None), "HOLD", {("R01", None)}),
    "R02_nothing_to_analyse": (lambda c, i: c.update(phenotype_terms=terms([]), variants=[]), "HOLD", {("R02", None)}),
    "R03_variants_only": (lambda c, i: c.update(phenotype_terms=terms([])), "READY_WITH_LIMITS", {("R03", None)}),
    "R04_two_terms": (lambda c, i: c.update(phenotype_terms=terms(PRESENT[:2])), "READY_WITH_LIMITS", {("R04", None)}),
    "R05_no_onset": (lambda c, i: c.update(onset_hpo=None), "READY_WITH_LIMITS", {("R05", None)}),
    "R06_review_unknown": (lambda c, i: i["phenotyping"].update(last_review_year=None), "READY", {("R06", None)}),
    "R06_review_old": (lambda c, i: i["phenotyping"].update(last_review_year=2024), "READY", {("R06", None)}),
    "R07_tests_unknown": (lambda c, i: c.update(prior_tests_status="UNKNOWN", prior_tests=[]), "READY_WITH_LIMITS", {("R07", None)}),
    "R07_none_done_is_an_answer": (lambda c, i: c.update(prior_tests_status="NONE_DONE", prior_tests=[]), "READY", set()),
    "R08_year_unknown": (lambda c, i: row_of(c).update(report_year=None), "READY_WITH_LIMITS", {("R08", "T01")}),
    "R09_build_unknown": (lambda c, i: row_of(c, "T02").update(genome_build="UNKNOWN"), "READY_WITH_LIMITS", {("R09", "T02")}),
    "R10_coverage_unknown": (lambda c, i: row_of(c).update(coverage="UNKNOWN"), "READY_WITH_LIMITS", {("R10", "T01")}),
    "R11_no_raw_data": (lambda c, i: row_of(c).update(data_available=["REPORT_ON_FILE", "COVERAGE_TABLE"]), "READY", {("R11", "T01")}),
    "R12_variants_status_unknown": (lambda c, i: i.update(prior_variants_status="UNKNOWN"), "READY_WITH_LIMITS", {("R12", None)}),
    "R12_vus_not_listed": (lambda c, i: row_of(c).update(result="VUS_ONLY"), "READY_WITH_LIMITS", {("R12", "T01")}),
    "R13_assembly_unknown": (lambda c, i: with_vus(c, i, assembly="UNKNOWN"), "READY_WITH_LIMITS", {("R13", "V01")}),
    "R13_origin_unknown": (lambda c, i: with_vus(c, i, origin="UNKNOWN"), "READY", {("R13", "V01")}),
    "R14_parents_unknown": (lambda c, i: i["family"].update(parents_available="UNKNOWN"), "READY_WITH_LIMITS", {("R14", None)}),
    "R15_history_unknown": (lambda c, i: i["family"].update(affected_relatives="UNKNOWN"), "READY_WITH_LIMITS", {("R15", None)}),
    "R16_pedigree_missing": (lambda c, i: i["family"].update(pedigree="NONE"), "READY", {("R16", None)}),
    "R17_samples_unknown": (lambda c, i: i["samples"].update(parent_dna="UNKNOWN"), "READY", {("R17", None)}),
    "R18_ancestry_undeclared": (lambda c, i: i.update(ancestry_status="NOT_DECLARED"), "READY", {("R18", None)}),
    "R19_assembly_missing": (lambda c, i: c.update(assembly=None), "READY_WITH_LIMITS", {("R19", None)}),
    "R20_self_reported": (lambda c, i: row_of(c).update(data_available=[]), "READY", {("R11", "T01"), ("R20", "T01")}),
}

SECRET = "SYNTHETIC-NOT-A-NAME"
# name -> (mutation, expected field path in the HOLD_SCHEMA result, text that must never appear in the output)
BAD = {
    "extra_key_in_intake": (lambda c, i: i.update(patient_name=SECRET), "intake.patient_name", SECRET),
    "free_text_in_coded_field": (
        lambda c, i: row_of(c).update(method="SYNTH-FREE-TEXT panel at the local hospital"), "case_spec.prior_tests.0.method", "local hospital"
    ),
    "reference_with_spaces": (lambda c, i: c.update(f1_case_ref="SYNTH Person 01 01 1980"), "case_spec.f1_case_ref", "Person"),
    "full_date_in_year_field": (lambda c, i: i.update(intake_year=20260101), "intake.intake_year", "20260101"),
    "status_contradicts_list": (lambda c, i: c.update(prior_tests_status="NONE_DONE"), "case_spec.<model>", "NONE_DONE"),
    "hgvs_with_free_text": (
        lambda c, i: with_vus(c, i, hgvs_g="chr2:g.200000001C>T synthetic note"), "intake.prior_variants.0.hgvs_g", "synthetic note"
    ),
    "name_field_in_case": (lambda c, i: c.update(patient_name=SECRET), "case_spec.<model>", SECRET),
    "email_as_case_id": (lambda c, i: c.update(case_id="case_jane.doe" + AT + "example.org"), "case_spec.case_id", "jane.doe"),
}
