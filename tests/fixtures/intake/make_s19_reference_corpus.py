"""Build the differential test corpus for web/js/intake_rules.js from the S19 reference contract (SYNTHETIC cases only).

Usage: python make_s19_reference_corpus.py <folder holding s19_contract.py and the S19 examples> <output folder>

The S19 reference (s19_contract.py, pydantic v2) lives in the plan folder, not in this repository, so the corpus is built once and committed.
The output folder receives verbatim copies of the S19 example inputs, outputs and CaseIntake schema (s19/) and s19_reference_cases.synthetic.json. Each case is
one of the example inputs with a few fields set; the expected result is what the reference `triage` returns. tests/js/test_intake_rules_js.py
runs the same cases through the JavaScript port and compares. Nothing here is real patient data.
Accepted differences: the JavaScript check takes ASCII digits and plain JSON numbers only (pydantic also takes numeric strings and
non-ASCII digits), and for a list that is too long it adds no item errors beyond the cut-off.
"""
import copy
import importlib.util
import json
import shutil
import sys
from pathlib import Path

DELETE = {"$delete": True}
EXAMPLES = ("complete", "incomplete", "hold", "schema_violation")
STATUS = {"PRESENT": "P", "MISSING": "M", "NOT_APPLICABLE": "N", "ATTESTED_UNVERIFIED": "A"}
DATA_KINDS = ["REPORT_ON_FILE", "VCF", "GVCF", "CRAM_OR_BAM", "FASTQ", "TARGET_BED", "COVERAGE_TABLE"]


def load_contract(folder: Path):
    spec = importlib.util.spec_from_file_location("s19_contract", folder / "s19_contract.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["s19_contract"] = module
    spec.loader.exec_module(module)
    return module


def apply_sets(base_spec, base_intake, sets):
    """Set dotted paths ("intake.family.pedigree", "spec.present_phenotypes", "intake.prior_tests.0.method") on copies of the base objects."""
    roots = {"spec": copy.deepcopy(base_spec), "intake": copy.deepcopy(base_intake)}
    for path, value in sets.items():
        parts = path.split(".")
        if len(parts) == 1:
            roots[parts[0]] = value
            continue
        node = roots[parts[0]]
        for key in parts[1:-1]:
            node = node[int(key)] if isinstance(node, list) else node[key]
        last = parts[-1]
        if value == DELETE:
            del node[last]
        elif isinstance(node, list):
            node[int(last)] = value
        else:
            node[last] = value
    return roots["spec"], roots["intake"]


def compact(out: dict, rules: dict) -> dict:
    """The comparable part of an S19 output, in a compact text form that tests/js/intake_rules_check.mjs reproduces exactly.

    Hashes and stage feeds are left out (the page does not compute them) and the three fixed messages are stored once in the corpus header.
    A checklist item is "<rule>[.<subject>]<status letter>" plus "!c=<code>" or "!s=<severity>" only where it differs from the S19 rule table,
    so the encoding loses nothing: consumers and request effects must equal the table, which is asserted here and in the JavaScript check.
    """
    ab = out["abstention"]
    items = []
    for i in out["checklist"]:
        code, severity, consumers = rules[i["rule"]][0], rules[i["rule"]][1], rules[i["rule"]][2]
        assert i["consumers"] == consumers
        tok = i["rule"] + ("." + i["subject"] if i["subject"] else "") + STATUS[i["status"]]
        if i["code"] != code:
            tok += "!c=" + i["code"]
        if i["severity"] != severity:
            tok += "!s=" + i["severity"]
        items.append(tok)
    requests = []
    for r in out["requests"]:
        assert r["kind"] == "intake_item" and r["source"] == "S19" and r["gain"] is None and r["effect"] == rules[r["rule"]][4]
        requests.append("|".join([r["item_code"], r["rule"], r["priority"]]))
    ledger = []
    for r in out["ledger"]:
        rerun = ",".join(x["reason"] + "@" + x["restart_stage"] for x in r["rerun"])
        fields = (r["test_id"], r["method"], r["analysis_scope"], r["result"], r["report_year"], r["years_elapsed"], r["elapsed_class"],
                  r["strong_negative"], r["basis"], rerun)
        ledger.append("|".join(str(x) for x in fields))
    variants = ["|".join([p["variant_id"], p["test_id"], p["gene"] or "-", p["reported_class"], p["priority"], ",".join(p["flags"])])
                for p in out["prior_variants"]]
    return {
        "verdict": out["verdict"],
        "case_ref": out["case_ref"],
        "abstention": None if ab is None else {"code": ab["code"], "fields": ab["fields"]},
        "checklist": " ".join(items),
        "ledger": ledger,
        "prior_variants": variants,
        "requests": requests,
    }


def terms(n: int) -> list:
    return ["HP:%07d" % (1000 + k) for k in range(n)]


def build_cases(ex: dict) -> list:
    """A list of (name, base example, {path: value}). `complete` is an exome and a microarray, `incomplete` a panel and an exome with one variant."""
    complete = ex["complete"]["case_intake"]
    exome, cma = complete["prior_tests"]
    panel = ex["incomplete"]["case_intake"]["prior_tests"][0]
    variant = ex["incomplete"]["case_intake"]["prior_variants"][0]
    cases = []

    def add(name, base="complete", sets=None):
        cases.append((name, base, sets or {}))

    def row(template, test_id, **kw):
        out = copy.deepcopy(template)
        out["test_id"] = test_id
        out.update(kw)
        return out

    t0 = "intake.prior_tests.0."
    v0 = "intake.prior_variants.0."
    for name in ("complete", "incomplete", "hold"):
        add("example_" + name, name)
    # R01 to R06
    add("gate_closed", sets={"intake.f1_gate": "CLOSED"})
    add("gate_unknown", sets={"intake.f1_gate": "UNKNOWN"})
    add("terms_none_variants_only", sets={"spec.present_phenotypes": [], "spec.absent_phenotypes": []})
    add("terms_none_no_variants", sets={"spec.present_phenotypes": [], "spec.variants": []})
    add("terms_none_no_variants_gate_unknown", sets={"spec.present_phenotypes": [], "spec.variants": [], "intake.f1_gate": "UNKNOWN"})
    add("terms_two", sets={"spec.present_phenotypes": ["HP:0001250", "HP:0001263"]})
    add("terms_three", sets={"spec.present_phenotypes": ["HP:0001250", "HP:0001263", "HP:0001252"]})
    add("terms_one_no_variants", sets={"spec.present_phenotypes": ["HP:0001250"], "spec.variants": []})
    add("onset_missing", sets={"spec.onset_hpo": None})
    add("review_year_missing", sets={"intake.phenotyping.last_review_year": None})
    add("review_year_one_old", sets={"intake.phenotyping.last_review_year": 2025})
    add("review_year_after_intake", sets={"intake.phenotyping.last_review_year": 2027})
    add("sex_inheritance_set", sets={"spec.sex": "M", "spec.inheritance": "XLR"})
    # R07 to R11, R20 and the ledger
    add("tests_unknown", sets={"intake.prior_tests_status": "UNKNOWN", "intake.prior_tests": []})
    add("tests_none_done", sets={"intake.prior_tests_status": "NONE_DONE", "intake.prior_tests": []})
    add("test_year_missing", sets={t0 + "report_year": None})
    for label, year in (("same", 2026), ("one_before", 2025), ("two_before", 2024), ("after_intake", 2028)):
        add("test_year_" + label, sets={t0 + "report_year": year})
    for method in ("EXOME", "CMA", "RNA_SEQ", "KARYOTYPE", "TARGETED_PANEL", "GENOME_SHORT_READ", "GENOME_LONG_READ", "SANGER_SINGLE_GENE", "MITOCHONDRIAL"):
        add("build_unknown_" + method, sets={t0 + "method": method, t0 + "genome_build": "UNKNOWN"})
    for result in ("NEGATIVE", "VUS_ONLY", "PARTIAL_FINDING", "INCONCLUSIVE_QC", "UNKNOWN"):
        for cov in ("NONE", "REGION_FILE"):
            add(f"coverage_{result}_{cov}",
                sets={t0 + "method": "TARGETED_PANEL", t0 + "analysis_scope": "GENE_PANEL", t0 + "result": result, t0 + "coverage": cov})
    add("coverage_sanger_none", sets={t0 + "method": "SANGER_SINGLE_GENE", t0 + "coverage": "NONE"})
    for kinds in ([], ["REPORT_ON_FILE"], ["VCF"], ["FASTQ"], ["TARGET_BED", "COVERAGE_TABLE"], ["REPORT_ON_FILE", "GVCF"]):
        add("data_" + ("_".join(kinds) or "none"), sets={t0 + "data_available": kinds})
    add("data_none_cma", sets={"intake.prior_tests.1.data_available": []})
    for method, scope, result in (("EXOME", "EXOME_OR_GENOME_WIDE", "NEGATIVE"), ("GENOME_SHORT_READ", "EXOME_OR_GENOME_WIDE", "NEGATIVE"),
                                  ("GENOME_LONG_READ", "EXOME_OR_GENOME_WIDE", "NEGATIVE"), ("EXOME", "GENE_PANEL", "NEGATIVE"),
                                  ("EXOME", "EXOME_OR_GENOME_WIDE", "VUS_ONLY"), ("TARGETED_PANEL", "EXOME_OR_GENOME_WIDE", "NEGATIVE"),
                                  ("CMA", "EXOME_OR_GENOME_WIDE", "NEGATIVE")):
        add(f"strong_{method}_{scope}_{result}", sets={t0 + "method": method, t0 + "analysis_scope": scope, t0 + "result": result})
    add("rerun_phenotype_updated", "incomplete", {"intake.phenotyping.last_review_year": 2026})
    add("rerun_phenotype_same_year_as_test", "incomplete", {"intake.phenotyping.last_review_year": 2014})
    methods = ["EXOME", "CMA", "TARGETED_PANEL", "RNA_SEQ", "KARYOTYPE"]
    add("eight_tests", sets={"intake.prior_tests": [row(exome, "T%02d" % n, report_year=2010 + n, method=methods[n % 5]) for n in range(1, 9)]})
    add("thirty_tests", sets={"intake.prior_tests": [row(cma, "T%02d" % n) for n in range(1, 31)]})
    # R12 and R13 and the prior-variant flags
    add("variants_status_unknown", "incomplete", {"intake.prior_variants_status": "UNKNOWN", "intake.prior_variants": []})
    add("vus_test_without_variants", "incomplete", {"intake.prior_variants_status": "NONE_REPORTED", "intake.prior_variants": []})
    two_vus = [row(panel, "T01"), row(panel, "T02"), row(panel, "T03", result="PARTIAL_FINDING")]
    add("two_vus_one_listed", "incomplete", {"intake.prior_tests": two_vus})
    for assembly in ("UNKNOWN", "GRCh37", "GRCh38"):
        add("variant_g_assembly_" + assembly, "incomplete", {v0 + "hgvs_g": "chr1:g.100000001A>G", v0 + "assembly": assembly, v0 + "origin": "DE_NOVO"})
    for origin, zyg in (("UNKNOWN", "HET"), ("DE_NOVO", "UNKNOWN"), ("DE_NOVO", "HEMI"), ("PARENTS_NOT_TESTED", "HET")):
        add(f"variant_origin_{origin}_{zyg}", "incomplete", {v0 + "origin": origin, v0 + "zygosity": zyg})
    classes = (("PATHOGENIC", 2013), ("LIKELY_PATHOGENIC", 2015), ("UNCERTAIN_SIGNIFICANCE", 2016),
               ("LIKELY_BENIGN", 2013), ("BENIGN", 2016), ("NOT_PROVIDED", 2013))
    for cls, year in classes:
        add(f"variant_class_{cls}_{year}", "incomplete", {v0 + "reported_class": cls, t0 + "report_year": year})
    for fit in ("MISFIT", "FIT", "NOT_STATED"):
        add("variant_fit_" + fit, "incomplete", {v0 + "lab_phenotype_fit": fit, v0 + "reported_gene_moi": "AD"})
    twin = copy.deepcopy(variant)
    twin.update(variant_id="V02", hgvs_c="NM_000481.4:c.77C>G")
    other_gene = copy.deepcopy(twin)
    other_gene["gene"] = "GCSH"
    no_gene = copy.deepcopy(variant)
    no_gene["gene"] = None
    add("two_het_same_gene_no_single_het_flag", "incomplete", {"intake.prior_variants": [variant, twin]})
    add("two_het_different_genes", "incomplete", {"intake.prior_variants": [variant, other_gene]})
    add("variant_without_gene", "incomplete", {"intake.prior_variants": [no_gene]})
    add("variant_gene_only", "incomplete", {v0 + "hgvs_c": None})
    add("variant_hgvs_g_only", "incomplete", {v0 + "gene": None, v0 + "hgvs_c": None, v0 + "hgvs_g": "chrX:g.5000A>T", v0 + "assembly": "GRCh38"})
    # R14 to R19
    families = (("UNKNOWN", "NONE"), ("NONE", "NONE"), ("NONE", "ONE"), ("NONE", "UNKNOWN"),
                ("MOTHER_ONLY", "NONE"), ("FATHER_ONLY", "TWO_OR_MORE"), ("BOTH", "ONE"))
    for parents, rel in families:
        add(f"family_{parents}_{rel}",
            sets={"intake.family.parents_available": parents, "intake.family.affected_relatives": rel, "intake.family.pedigree": "DRAWN_ONLY"})
    for cons in ("UNKNOWN", "YES", "NO"):
        add("consanguinity_" + cons, sets={"intake.family.parental_consanguinity": cons})
    for ped in ("NONE", "DRAWN_ONLY", "STRUCTURED_AVAILABLE", "UNKNOWN"):
        add("pedigree_" + ped, sets={"intake.family.pedigree": ped})
    add("pedigree_none_no_family",
        sets={"intake.family.parents_available": "NONE", "intake.family.affected_relatives": "NONE", "intake.family.pedigree": "NONE"})
    sample_keys = ("proband_dna", "proband_rna_or_tissue", "parent_dna", "affected_relative_dna", "resampling_possible")
    for key in sample_keys:
        add("sample_unknown_" + key, sets={"intake.samples." + key: "UNKNOWN"})
    for status in ("NOT_DECLARED", "DECLINED", "DECLARED_FROM_LAB"):
        add("ancestry_" + status, sets={"intake.ancestry_status": status})
    add("assembly_missing_with_variants", sets={"spec.assembly": None})
    add("assembly_missing_no_variants", sets={"spec.assembly": None, "spec.variants": []})
    add("assembly_grch37", sets={"spec.assembly": "GRCh37"})
    everything = {"intake.prior_tests_status": "UNKNOWN", "intake.prior_tests": [], "intake.prior_variants_status": "UNKNOWN", "intake.prior_variants": [],
                  "intake.ancestry_status": "NOT_DECLARED", "intake.family.parents_available": "UNKNOWN", "intake.family.affected_relatives": "UNKNOWN",
                  "intake.family.parental_consanguinity": "UNKNOWN", "intake.family.pedigree": "UNKNOWN", "spec.onset_hpo": None, "spec.assembly": None,
                  "intake.phenotyping.last_review_year": None}
    sample_keys = ("proband_dna", "proband_rna_or_tissue", "parent_dna", "affected_relative_dna", "resampling_possible")
    everything.update({"intake.samples." + k: "UNKNOWN" for k in sample_keys})
    add("everything_unknown", sets=everything)
    add("sixty_terms", sets={"spec.present_phenotypes": terms(60)})
    add("intake_year_float_integral", sets={"intake.intake_year": 2026.0})
    add("intake_year_2000", sets={"intake.intake_year": 2000})
    add("case_ref_minimum_length", sets={"intake.f1_case_ref": "A1B2C3D4"})
    add("case_ref_maximum_length", sets={"intake.f1_case_ref": "R" * 64})
    # schema failures: only field paths are listed
    add("bad_extra_key_intake", sets={"intake.patient_name": "SYNTH-x"})
    add("bad_extra_key_spec", sets={"spec.notes": "x"})
    add("bad_extra_key_nested", sets={"intake.family.free_text": "x"})
    add("bad_key_with_space", sets={"intake.patient name": "x"})
    add("bad_key_too_long", sets={"intake." + "k" * 61: "x"})
    add("bad_method_free_text", sets={t0 + "method": "SYNTH free text"})
    for label, ref in (("space", "SYNTH BASE 0001"), ("short", "A1B2C3D"), ("long", "R" * 65), ("empty", ""), ("number", 12345678)):
        add("bad_case_ref_" + label, sets={"intake.f1_case_ref": ref})
    for label, year in (("low", 1999), ("high", 2101), ("fraction", 2026.5), ("null", None), ("date_text", "2026-12-23"), ("bool", True)):
        add("bad_intake_year_" + label, sets={"intake.intake_year": year})
    add("bad_report_year_low", sets={t0 + "report_year": 1989})
    add("bad_review_year_high", sets={"intake.phenotyping.last_review_year": 2101})
    add("bad_missing_family", sets={"intake.family": DELETE})
    add("bad_missing_nested_key", sets={"intake.samples.parent_dna": DELETE})
    add("bad_missing_test_field", sets={"intake.prior_tests.1.report_year": DELETE})
    add("bad_status_without_list", sets={"intake.prior_tests": []})
    add("bad_list_without_status", sets={"intake.prior_tests_status": "NONE_DONE"})
    add("bad_variants_status_listed_empty", sets={"intake.prior_variants_status": "LISTED"})
    add("bad_variants_listed_status_none", "incomplete", {"intake.prior_variants_status": "NONE_REPORTED"})
    add("bad_duplicate_test_id", sets={"intake.prior_tests.1.test_id": "T01"})
    add("bad_duplicate_variant_id", "incomplete", {"intake.prior_variants": [variant, copy.deepcopy(variant)]})
    add("bad_variant_test_not_listed", "incomplete", {v0 + "test_id": "T09"})
    add("bad_variant_no_identifier", "incomplete", {v0 + "gene": None, v0 + "hgvs_c": None})
    add("bad_duplicate_data_kind", sets={t0 + "data_available": ["VCF", "VCF"]})
    add("bad_eight_data_kinds", sets={t0 + "data_available": DATA_KINDS + ["VCF"]})
    add("bad_spec_variant_format", sets={"spec.variants": ["chr1:g.100000001A>G", "chr1 100000001 A G"]})
    add("bad_variant_hgvs_c", "incomplete", {v0 + "hgvs_c": "c.1234A>T"})
    add("bad_variant_hgvs_g", "incomplete", {v0 + "hgvs_g": "g.5A>T"})
    add("bad_variant_gene", "incomplete", {v0 + "gene": "not a gene"})
    add("bad_hpo_pattern", sets={"spec.present_phenotypes": ["HP:0001250", "HP:123", "seizure"]})
    add("bad_hpo_absent_pattern", sets={"spec.absent_phenotypes": ["hp:0001627"]})
    add("bad_onset_pattern", sets={"spec.onset_hpo": "infantile"})
    add("bad_61_terms", sets={"spec.present_phenotypes": terms(61)})
    add("bad_26_variants", sets={"spec.variants": ["chr1:g.%dA>G" % (100 + n) for n in range(26)]})
    add("bad_31_tests", sets={"intake.prior_tests": [row(cma, "T%02d" % n) for n in range(1, 32)]})
    add("bad_enum_family", sets={"intake.family.pedigree": "PARTIAL"})
    add("bad_enum_gate_lowercase", sets={"intake.f1_gate": "open"})
    add("bad_enum_sex", sets={"spec.sex": "X"})
    add("bad_enum_inheritance_case", sets={"spec.inheritance": "UNKNOWN"})
    add("bad_enum_assembly", sets={"spec.assembly": "hg19"})
    add("bad_schema_version", sets={"intake.schema_version": "2.0"})
    add("bad_spec_schema_version", sets={"spec.schema_version": "0.9"})
    add("bad_family_is_list", sets={"intake.family": []})
    add("bad_tests_is_object", sets={"intake.prior_tests": {"T01": {}}})
    add("bad_tests_is_null", sets={"intake.prior_tests": None})
    add("bad_test_row_is_string", sets={"intake.prior_tests": ["T01"]})
    add("bad_phenotyping_null", sets={"intake.phenotyping": None})
    add("bad_spec_is_list", sets={"spec": []})
    add("bad_intake_is_string", sets={"intake": "text"})
    add("bad_both_invalid", sets={"spec.sex": "Q", "intake.f1_gate": "MAYBE"})
    add("bad_many_paths_capped", sets={"intake.extra_%02d" % n: n for n in range(30)})
    add("bad_bool_for_tri", sets={"intake.samples.proband_dna": True})
    add("bad_null_for_enum", sets={t0 + "method": None})
    return cases


def main() -> None:
    folder, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    contract = load_contract(folder)
    (out_dir / "s19").mkdir(parents=True, exist_ok=True)
    for name in EXAMPLES:
        for kind in ("input", "output"):
            shutil.copyfile(folder / f"example_{name}.{kind}.json", out_dir / "s19" / f"example_{name}.{kind}.json")
    shutil.copyfile(folder / "caseintake.schema.json", out_dir / "s19" / "caseintake.schema.json")
    examples = {n: json.loads((folder / f"example_{n}.input.json").read_text()) for n in EXAMPLES}
    cases = []
    for name, base, sets in build_cases(examples):
        spec, intake = apply_sets(examples[base]["case_spec"], examples[base]["case_intake"], sets)
        result = contract.triage(spec, intake)
        cases.append({"name": name, "base": base, "set": sets, "expected": compact(json.loads(result.model_dump_json()), contract.RULES)})
    names = [c["name"] for c in cases]
    assert len(names) == len(set(names)), "case names must be unique"
    corpus = {
        "_label": "SYNTHETIC - cases derived from the S19 example inputs; expected values are the output of the S19 reference triage (2026-12-23)",
        "ruleset_version": contract.RULESET_VERSION,
        "messages": contract.MESSAGES,
        "config": contract.CONFIG,
        "rules": contract.RULES,
        "cases": cases,
    }
    target = out_dir / "s19_reference_cases.synthetic.json"
    head = {k: v for k, v in corpus.items() if k != "cases"}
    lines = [json.dumps(c, sort_keys=True, ensure_ascii=True, separators=(",", ":")) for c in cases]
    body = json.dumps(head, sort_keys=True, ensure_ascii=True, separators=(",", ":"))[:-1] + ',"cases":[\n' + ",\n".join(lines) + "\n]}\n"
    target.write_text(body)
    verdicts = {}
    for case in cases:
        verdicts[case["expected"]["verdict"]] = verdicts.get(case["expected"]["verdict"], 0) + 1
    print("cases", len(cases), "verdicts", verdicts, "bytes", target.stat().st_size)


if __name__ == "__main__":
    main()
