"""web/js/intake_rules.js under Node: the S19 rule port against the S19 reference, the identifier check, form validation and the case file (requires Node).

The reference side is tests/fixtures/intake/s19_reference_cases.synthetic.json: expected results that the S19 pydantic contract produced for 177
synthetic cases (tests/fixtures/intake/make_s19_reference_corpus.py builds it) plus verbatim copies of the S19 example inputs and outputs.
Every example here is synthetic. No test touches the network.
"""
import copy
import json
import random
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "fixtures" / "intake"
CHECK = ROOT / "tests" / "js" / "intake_rules_check.mjs"
HPO_VERSIONS = {"hpo_ontology_version": "2026-09-01", "hpo_annotation_version": "2026-09-02"}
AT = chr(64)  # the e-mail shaped samples below are joined at run time, so that no address-shaped text sits in the repository (they are synthetic)
TERMS = {
    "HP:0001250": ("ok", "HP:0001250", "Seizure"), "HP:0001263": ("ok", "HP:0001263", "Global developmental delay"),
    "HP:0001252": ("ok", "HP:0001252", "Hypotonia"), "HP:0000252": ("ok", "HP:0000252", "Microcephaly"),
    "HP:0001249": ("ok", "HP:0001249", "Intellectual disability"), "HP:0001627": ("ok", "HP:0001627", "Abnormal heart morphology"),
    "HP:0000365": ("ok", "HP:0000365", "Hearing impairment"), "HP:0000118": ("ok", "HP:0000118", "Phenotypic abnormality"),
    "HP:0001251": ("alt", "HP:0001252", "Hypotonia"), "HP:0003593": ("not_phenotype", None, "Infantile onset"),
}
RESOLVE = {"$resolve": {k: {"status": v[0], "id": v[1], "name": v[2]} for k, v in TERMS.items()}}
GENES = {"$genes": ["AMT", "GCSH", "C1orf112"]}
CTX = {"resolve": RESOLVE, "geneMap": GENES}


def run_node(node, tmp_path, task):
    spec = tmp_path / "task.json"
    spec.write_text(json.dumps(task))
    proc = subprocess.run([node, str(CHECK), str(spec)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def call(node, tmp_path, *calls):
    """Run several calls in one Node start: each call is (function name, argument, ...). Returns the values; a thrown error fails the test."""
    out = run_node(node, tmp_path, {"kind": "call", "calls": [{"fn": c[0], "args": list(c[1:])} for c in calls]})
    for item in out:
        assert "error" not in item, item
    return [item.get("value") for item in out]


@pytest.fixture(scope="module")
def corpus():
    return json.loads((FIX / "s19_reference_cases.synthetic.json").read_text())


@pytest.fixture(scope="module")
def corpus_run(node, tmp_path_factory):
    task = {"kind": "corpus", "corpus": str(FIX / "s19_reference_cases.synthetic.json"), "s19": str(FIX / "s19")}
    return run_node(node, tmp_path_factory.mktemp("corpus"), task)


@pytest.fixture(scope="module")
def examples_run(node, tmp_path_factory):
    return run_node(node, tmp_path_factory.mktemp("examples"), {"kind": "examples", "s19": str(FIX / "s19"), "opts": HPO_VERSIONS})


@pytest.fixture(scope="module")
def files_run(node, tmp_path_factory):
    task = {"kind": "files", "corpus": str(FIX / "s19_reference_cases.synthetic.json"), "s19": str(FIX / "s19"), "opts": HPO_VERSIONS}
    return run_node(node, tmp_path_factory.mktemp("files"), task)


def s19_file(kind, name):
    return json.loads((FIX / "s19" / f"example_{name}.{kind}.json").read_text())


# ---- the S19 rule port against the S19 reference ---------------------------------------------------------------------------
def test_rule_tables_messages_and_config_match_the_s19_contract(corpus, corpus_run):
    tables = corpus_run["tables"]
    assert tables["rules"] == corpus["rules"]
    assert tables["messages"] == corpus["messages"]
    assert tables["config"] == corpus["config"]
    assert tables["ruleset_version"] == corpus["ruleset_version"] == "S19-rules-0.1"
    assert list(tables["rules"]) == ["R%02d" % n for n in range(1, 21)]


def test_triage_matches_the_s19_reference_on_every_case(corpus, corpus_run):
    assert [c["name"] for c in corpus["cases"]] == [c["name"] for c in corpus_run["cases"]]
    wrong = [c["name"] for c, got in zip(corpus["cases"], corpus_run["cases"]) if c["expected"] != got["got"]]
    assert wrong == []
    assert len(corpus["cases"]) >= 150


def test_the_corpus_exercises_every_rule_and_every_outcome(corpus):
    tokens = [t for c in corpus["cases"] for t in c["expected"]["checklist"].split()]
    for n in range(1, 21):
        rule = "R%02d" % n
        found = {m.group(1) for t in tokens for m in [re.match(rf"{rule}(?:\.[TV]\d\d)?([PMNA])", t)] if m}
        assert found & {"M", "A"}, rule  # every rule is seen failing at least once
        assert "P" in found, rule  # and passing
    assert {c["expected"]["verdict"] for c in corpus["cases"]} == {"READY", "READY_WITH_LIMITS", "HOLD"}
    codes = {c["expected"]["abstention"]["code"] for c in corpus["cases"] if c["expected"]["abstention"]}
    assert codes == {"HOLD_F1_GATE", "HOLD_NOTHING_TO_ANALYSE", "HOLD_SCHEMA"}
    assert any("!c=PHENOTYPE_REVIEW_OLD" in t or "!c=PHENOTYPE_REVIEW_YEAR_UNKNOWN" in t for t in tokens)
    assert any("!s=LIMITING" in t for t in tokens)  # the R13 assembly override
    flags = {f for c in corpus["cases"] for row in c["expected"]["prior_variants"] for f in row.split("|")[5].split(",") if f}
    assert flags == {"REPORTED_AT_OR_BEFORE_ACMG_2015", "SINGLE_HET_IN_RECESSIVE_GENE", "LAB_PHENOTYPE_MISFIT"}
    classes = {row.split("|")[6] for c in corpus["cases"] for row in c["expected"]["ledger"]}
    assert classes == {"SAME_YEAR", "POSSIBLY_GT_1Y", "GT_1Y", "UNKNOWN"}


@pytest.mark.parametrize("name", ["complete", "incomplete", "hold", "schema_violation"])
def test_s19_example_outputs_are_reproduced_exactly(examples_run, name):
    ref = s19_file("output", name)
    got = examples_run[name]["triage"]
    for key in ("schema_version", "ruleset_version", "case_ref", "verdict", "abstention", "calibration", "checklist", "ledger", "prior_variants", "requests"):
        assert got[key] == ref[key], key


def test_verdicts_of_the_three_examples(examples_run):
    assert [examples_run[n]["triage"]["verdict"] for n in ("complete", "incomplete", "hold")] == ["READY", "READY_WITH_LIMITS", "HOLD"]
    assert examples_run["hold"]["triage"]["abstention"]["code"] == "HOLD_F1_GATE"
    assert examples_run["schema_violation"]["triage"]["abstention"]["fields"] == ["patient_name", "prior_tests.0.method"]


def test_schema_failures_list_paths_and_never_values(corpus_run, corpus):
    secret = "SYNTH-x"
    got = {c["name"]: c["got"] for c in corpus_run["cases"]}
    assert got["bad_extra_key_intake"]["abstention"]["fields"] == ["patient_name"]
    assert secret not in json.dumps(corpus_run)  # the odd value is never carried into a result
    assert got["bad_key_with_space"]["abstention"]["fields"] == ["<invalid_key>"]
    assert got["bad_status_without_list"]["abstention"]["fields"] == ["<model>"]
    assert len(got["bad_many_paths_capped"]["abstention"]["fields"]) == 20
    assert {c["name"] for c in corpus["cases"] if c["expected"]["abstention"] and c["expected"]["abstention"]["code"] == "HOLD_SCHEMA"} >= {
        "bad_duplicate_test_id", "bad_variant_test_not_listed", "bad_duplicate_data_kind"}


# ---- the files the page writes -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["complete", "incomplete", "hold"])
def test_golden_case_files_are_byte_stable(examples_run, name):
    golden = (FIX / f"golden_{name}.synthetic.json").read_text()
    assert examples_run[name]["text"] == golden
    data = json.loads(golden)
    source = s19_file("input", name)
    assert data["case_spec"] == source["case_spec"] and data["case_intake"] == source["case_intake"]
    assert data["_label"].startswith("SYNTHETIC - ") and data["case_intake"]["f1_case_ref"].startswith("SYNTH-")
    assert list(data) == ["_label", "file_type", "file_version", "research_use_only", "provenance", "case_spec", "case_intake"]
    assert data["provenance"] == {"tool": "genoarch-intake-page 0.1.0", **HPO_VERSIONS}
    assert golden.endswith("}\n")


def test_the_page_triage_of_an_example_equals_the_s19_triage(examples_run):
    for name in ("complete", "incomplete", "hold"):
        assert examples_run[name]["page_triage"] == examples_run[name]["triage"]


def test_research_use_only_sentence_and_id_rule_match_the_step_one_engine(node, tmp_path):
    inputs = ["HP:0001250", "hp:1250", "HP_0001250", " HP:0001250 ", "HP:00012501", "HP:", "0001250", "HPO:1250", "seizure", "", "HP:12345678"]
    out = run_node(node, tmp_path, {"kind": "engine", "inputs": inputs})
    assert out["ruo"][0] == out["ruo"][1]
    for text, (mine, theirs) in zip(inputs, out["normalized"]):
        assert mine == theirs, text


def test_every_valid_case_survives_load_and_save_and_the_loader_agrees_with_s19(files_run, corpus):
    expected = {c["name"]: c["expected"] for c in corpus["cases"]}
    for row in files_run:
        s19_accepts = expected[row["name"]]["abstention"] is None or expected[row["name"]]["abstention"]["code"] != "HOLD_SCHEMA"
        assert (row["problems"] == []) == s19_accepts, row["name"]
        assert row["loader_ok"] == s19_accepts, row["name"]
        if s19_accepts:
            assert row["same_spec"] and row["same_intake"], row["name"]  # load then write changes nothing
            assert list(row["rebuilt"])[-2:] == ["case_spec", "case_intake"]
        else:
            assert row["loader_code"] == "SCHEMA" and 1 <= len(row["problems"]) <= 20, row["name"]


# ---- the identifier check ------------------------------------------------------------------------------------------------------
ACCEPTED_REFS = ["SYNTH-BASE-0001", "SYNTH-INCOMPLETE-0002", "SYNTH-HOLD-0003", "CASE-7K2M-9Q4X", "CASE-2026-0001", "case_2026_0042", "R0001234", "A1B2C3D4",
                 "x9y8z7w6v5", "UDP-0007-ABCD", "F1-REF-000042", "7f3c9a1e-5b2d-4c8e-9a10-3d6f2b8e4c71", "PAT-2026-0042", "SAMPLE-0001-A", "Case-Sample-0001"]
REJECTED_REFS = [
    ("", "REQUIRED"), ("john.smith" + AT + "example.org", "EMAIL_OR_WEB"), ("a" + AT + "b.co", "EMAIL_OR_WEB"), ("www.example.com", "EMAIL_OR_WEB"),
    ("555-123-4567", "PHONE"), ("(555) 123 4567", "PHONE"), ("+44 20 7946 0958", "PHONE"), ("5551234567", "PHONE"), ("123456789", "PHONE"),
    ("123-45-6789", "PHONE"), ("MRN-0012345", "RECORD_ID"), ("NHS-9434765919", "RECORD_ID"), ("SSN-123456", "RECORD_ID"), ("DOB-19840312", "RECORD_ID"),
    ("PASSPORT-X1234567", "RECORD_ID"), ("AB123456C", "RECORD_ID"), ("123 456 789", "PHONE"), ("X12345678", "RECORD_ID"), ("12345678Z", "RECORD_ID"),
    ("19840312-AB", "DATE"), ("1984-03-12-AB", "DATE"), ("12/03/1984", "DATE"), ("12-03-1984-XY", "DATE"), ("CASE-20261223", "DATE"),
    ("John-Smith-01", "NAME"), ("JohnSmith01", "NAME"), ("john_smith_1985", "NAME"), ("johnsmith1985", "NAME"), ("Maria-Garcia-02", "NAME"),
    ("SMITH-0001", "NAME"), ("Wang-Wei-77", "NAME"), ("Ahmed-Hassan-12", "NAME"), ("Jane Doe 1980", "NAME"), ("short1", "LENGTH"),
    ("has space 12 34", "CHARS"), ("bad!chars-12", "CHARS"),
    ("only-letters-here", "DIGITS"), ("ONLYLETTERSHERE", "DIGITS"), ("a" * 65 + "12", "LENGTH"),
]


def test_case_reference_check_accepts_codes_and_rejects_identifiers(node, tmp_path):
    out = call(node, tmp_path, *[("checkCaseRef", r) for r in ACCEPTED_REFS + [r for r, _ in REJECTED_REFS]])
    ok = out[: len(ACCEPTED_REFS)]
    bad = out[len(ACCEPTED_REFS):]
    assert all(r["ok"] and r["code"] is None for r in ok), [r for r, x in zip(ACCEPTED_REFS, ok) if not x["ok"]]
    assert [(ref, r["code"]) for (ref, _), r in zip(REJECTED_REFS, bad)] == REJECTED_REFS
    for (ref, _), r in zip(REJECTED_REFS, bad):
        assert r["ok"] is False and r["message"] and len(ref) < 4 or ref not in r["message"]  # a message never echoes what was typed
        assert set(r) == {"ok", "code", "message"}


def test_a_non_string_reference_is_refused(node, tmp_path):
    out = call(node, tmp_path, ("checkCaseRef", None), ("checkCaseRef", 12345678), ("checkCaseRef", ["A1B2C3D4"]))
    assert [r["code"] for r in out] == ["REQUIRED", "REQUIRED", "REQUIRED"]


def test_made_references_pass_the_check_and_are_repeatable(node, tmp_path):
    seq_a = {"$rand": [0.01, 0.2, 0.4, 0.6, 0.8, 0.99, 0.5, 0.3]}
    seq_b = {"$rand": [0.9, 0.1, 0.95, 0.33, 0.05, 0.66, 0.45, 0.12]}
    out_of_range = {"$rand": [1.5, -3, 0.2]}  # values outside [0, 1) are clamped, not trusted
    a1, a2, b, bad_rand = call(node, tmp_path, ("makeCaseRef", seq_a), ("makeCaseRef", seq_a), ("makeCaseRef", seq_b), ("makeCaseRef", out_of_range))
    assert a1 == a2 and a1 != b
    for ref in (a1, b, bad_rand):
        assert re.fullmatch(r"CASE-[BCDFGHJKLMNPQRSTVWXZ2-9]{4}-[BCDFGHJKLMNPQRSTVWXZ2-9]{4}", ref), ref
    assert all(r["ok"] for r in call(node, tmp_path, *[("checkCaseRef", x) for x in (a1, b, bad_rand)]))


def test_made_references_can_never_spell_a_name(node, tmp_path):
    runs = []
    for seed in range(25):
        gen = random.Random(seed)
        runs.append({"$rand": [gen.random() for _ in range(400)]})
    refs = call(node, tmp_path, *[("makeCaseRef", r) for r in runs])
    assert len(set(refs)) == len(refs)
    assert not any(re.search(r"[AEIOU]", r[5:]) for r in refs)
    assert all(r["ok"] for r in call(node, tmp_path, *[("checkCaseRef", r) for r in refs]))


def test_gene_symbol_check(node, tmp_path):
    cases = [("AMT", GENES), ("amt", GENES), ("C1orf112", GENES), ("ZZZ9", GENES), ("C9orf999", GENES), ("John", GENES), ("not a gene", GENES),
             ("1ABC", GENES), ("AMT", None), ("ABCDEFGHIJKLMNOP", GENES)]
    out = call(node, tmp_path, *[("checkGene", sym, geneMap) for sym, geneMap in cases])
    assert [(o["severity"], o["code"]) if o else None for o in out] == [
        None, None, None, ("warning", "NOT_IN_INDEX"), ("warning", "NOT_IN_INDEX"), ("error", "NOT_SYMBOL"), ("error", "FORMAT"), ("error", "FORMAT"),
        ("warning", "UNCHECKED"), ("error", "FORMAT")]
    assert len({o["message"] for o in out if o}) == 4  # one fixed message per code


# ---- HPO terms ---------------------------------------------------------------------------------------------------------------------
def paste(node, tmp_path, text, existing=(), other=(), cap=60):
    return call(node, tmp_path, ("parseHpoPaste", text, RESOLVE, list(existing), list(other), cap))[0]


def test_pasted_terms_are_resolved_and_free_text_is_counted_but_never_echoed(node, tmp_path):
    text = "HP:0001250, hp_1263; HP:0001251 HP:0003593 HP:9999999 John Smith HP:12345678 (HP:0001250) notes"
    res = paste(node, tmp_path, text, existing=["HP:0001252"])
    assert res["added"] == ["HP:0001250", "HP:0001263"]
    # the alternative id HP:0001251 is the listed HP:0001252, and the second HP:0001250 repeats an addition
    assert res["alreadyListed"] == ["HP:0001252", "HP:0001250"]
    assert res["notPhenotype"] == ["HP:0003593"] and res["unknown"] == ["HP:9999999"] and res["malformed"] == ["HP:12345678"] and res["ignored"] == 3
    flat = json.dumps(res)
    assert "John" not in flat and "Smith" not in flat and "notes" not in flat


def test_an_alternative_id_is_replaced_and_reported(node, tmp_path):
    res = paste(node, tmp_path, "HP:0001251")
    assert res["added"] == ["HP:0001252"] and res["replaced"] == [["HP:0001251", "HP:0001252"]]


def test_pasted_json_empty_text_and_a_full_list_are_handled(node, tmp_path):
    assert paste(node, tmp_path, '{"present": ["HP:0001250"]}')["refused"] == "JSON"
    assert paste(node, tmp_path, "[HP:0001250]")["refused"] == "JSON"
    assert paste(node, tmp_path, "   \n ")["refused"] == "EMPTY"
    assert paste(node, tmp_path, "HP:0001250 " * 4000)["refused"] == "TOO_LONG"
    both = paste(node, tmp_path, "HP:0001250 HP:0001263", existing=["HP:0001250"], other=["HP:0001263"])
    assert both["added"] == [] and both["alreadyListed"] == ["HP:0001250"] and both["inOtherList"] == ["HP:0001263"]
    capped = paste(node, tmp_path, "HP:0001250 HP:0001263", existing=["HP:0001252"], cap=2)
    assert capped["added"] == ["HP:0001250"] and capped["overCap"] == 1


def test_reconcile_terms_replaces_alternative_ids_and_flags_the_rest(node, tmp_path):
    out = call(node, tmp_path, ("reconcileTerms", ["HP:0001251", "HP:0001252", "HP:0003593", "HP:9999999", "bad", "HP:0001250"], RESOLVE))[0]
    assert out["list"] == ["HP:0001252", "HP:0003593", "HP:9999999", "bad", "HP:0001250"]  # the replacement joins the existing id and is listed once
    assert out["replaced"] == [["HP:0001251", "HP:0001252"]] and out["notPhenotype"] == ["HP:0003593"] and out["unknown"] == ["HP:9999999"]


# ---- live form validation ---------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def states(node, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("states")
    files = {n: json.loads((FIX / f"golden_{n}.synthetic.json").read_text()) for n in ("complete", "incomplete")}
    out = call(node, tmp, ("stateFromFile", files["complete"]), ("stateFromFile", files["incomplete"]), ("newState", {"intake_year": 2026}))
    return {"complete": out[0], "incomplete": out[1], "empty": out[2]}


def issues(node, tmp_path, state, ctx=CTX):
    result = call(node, tmp_path, ("validateForm", state, ctx))[0]
    assert len(result["issues"]) == len(result["errors"]) + len(result["warnings"])
    return {(i["severity"], i["key"], i["code"]) for i in result["issues"]}


def test_a_complete_synthetic_case_has_no_issues(node, tmp_path, states):
    assert issues(node, tmp_path, states["complete"]) == set()
    assert issues(node, tmp_path, states["incomplete"]) == set()


def test_an_empty_form_is_asking_for_one_thing(node, tmp_path, states):
    assert issues(node, tmp_path, states["empty"]) == {("error", "case_ref", "REQUIRED")}


def edit(state, **changes):
    out = copy.deepcopy(state)
    for key, value in changes.items():
        node = out
        parts = key.split("__")
        for part in parts[:-1]:
            node = node[int(part)] if isinstance(node, list) else node[part]
        if isinstance(node, list):
            node[int(parts[-1])] = value
        else:
            node[parts[-1]] = value
    return out


SCENARIOS = [
    ("ref_email", dict(case_ref="a.b" + AT + "example.org"), {("error", "case_ref", "EMAIL_OR_WEB")}),
    ("ref_name", dict(case_ref="John-Smith-01"), {("error", "case_ref", "NAME")}),
    ("year_missing", dict(intake_year=None), {("error", "intake_year", "YEAR")}),
    ("year_text", dict(intake_year="2026"), {("error", "intake_year", "YEAR")}),
    ("year_low", dict(intake_year=1999), {("error", "intake_year", "YEAR")}),
    ("terms_twice_and_unknown", dict(present_phenotypes=["HP:0001250", "HP:0001250", "HP:9999999"]),
     {("error", "present", "DUPLICATE"), ("error", "present", "UNKNOWN_TERM")}),
    ("term_in_both_lists", dict(absent_phenotypes=["HP:0001250"]), {("error", "absent", "BOTH_LISTS")}),
    ("term_not_a_phenotype", dict(present_phenotypes=["HP:0001250", "HP:0003593"]), {("error", "present", "NOT_PHENOTYPE")}),
    ("alternative_id", dict(present_phenotypes=["HP:0001250", "HP:0001251"]), {("warning", "present", "ALT_ID")}),
    ("root_term", dict(present_phenotypes=["HP:0001250", "HP:0000118"]), {("warning", "present", "ROOT_TERM")}),
    ("malformed_term", dict(absent_phenotypes=["seizure"]), {("error", "absent", "FORMAT")}),
    ("onset_other_class", dict(onset_hpo="HP:0000118"), {("warning", "onset_hpo", "ONSET_NOT_LISTED")}),
    ("onset_malformed", dict(onset_hpo="infantile"), {("error", "onset_hpo", "FORMAT")}),
    ("variant_malformed", dict(variants=["chr1 100000001 A G"]), {("error", "variants", "FORMAT")}),
    ("variant_twice", dict(variants=["chr1:g.5A>G", "chr1:g.5A>G"]), {("error", "variants", "DUPLICATE")}),
    ("review_year_future", dict(phenotyping__last_review_year=2030), {("warning", "review_year", "FUTURE")}),
    ("review_year_low", dict(phenotyping__last_review_year=1989), {("error", "review_year", "YEAR")}),
    ("test_year_low", dict(prior_tests__0__report_year=1989), {("error", "t:T01:report_year", "YEAR")}),
    ("test_year_future", dict(prior_tests__0__report_year=2030), {("warning", "t:T01:report_year", "FUTURE")}),
    ("data_kind_twice", dict(prior_tests__1__data_available=["VCF", "VCF"]), {("error", "t:T02:data_available", "DUPLICATE")}),
]


@pytest.mark.parametrize("label,changes,expected", SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_validation_scenarios_on_the_complete_case(node, tmp_path, states, label, changes, expected):
    assert issues(node, tmp_path, edit(states["complete"], **changes)) == expected


PV_SCENARIOS = [
    ("gene_not_in_list_and_not_a_symbol", dict(prior_variants__0__gene="Zzz"), {("error", "pv:V01:gene", "GENE_NOT_SYMBOL")}),
    ("gene_unknown_to_the_index", dict(prior_variants__0__gene="ZZZ9"), {("warning", "pv:V01:gene", "GENE_NOT_IN_INDEX")}),
    ("gene_malformed", dict(prior_variants__0__gene="not a gene"), {("error", "pv:V01:gene", "GENE_FORMAT")}),
    ("coding_change_malformed", dict(prior_variants__0__hgvs_c="c.1A>T"), {("error", "pv:V01:hgvs_c", "FORMAT")}),
    ("genomic_change_malformed", dict(prior_variants__0__hgvs_g="x"), {("error", "pv:V01:hgvs_g", "FORMAT")}),
    ("test_not_listed", dict(prior_variants__0__test_id="T09"), {("error", "pv:V01:test_id", "TEST_MISSING")}),
    ("nothing_identifies_the_variant", dict(prior_variants__0__gene=None, prior_variants__0__hgvs_c=None), {("error", "pv:V01:gene", "NEEDS_ONE")}),
]


@pytest.mark.parametrize("label,changes,expected", PV_SCENARIOS, ids=[s[0] for s in PV_SCENARIOS])
def test_validation_scenarios_on_the_earlier_variant(node, tmp_path, states, label, changes, expected):
    assert issues(node, tmp_path, edit(states["incomplete"], **changes)) == expected


def test_without_an_index_terms_and_genes_are_checked_for_format_only(node, tmp_path, states):
    plain = issues(node, tmp_path, states["incomplete"], ctx={})
    assert plain == {("warning", "present", "UNCHECKED_TERMS"), ("warning", "pv:V01:gene", "GENE_UNCHECKED")}
    many = edit(states["complete"], present_phenotypes=["HP:%07d" % (1000 + n) for n in range(61)])
    assert issues(node, tmp_path, many, ctx={}) == {("error", "present", "TOO_MANY"), ("warning", "present", "UNCHECKED_TERMS")}


def test_list_caps_are_reported(node, tmp_path, states):
    many_tests = [dict(states["complete"]["prior_tests"][1], test_id="T%02d" % n) for n in range(1, 32)]
    assert ("error", "tests", "TOO_MANY") in issues(node, tmp_path, edit(states["complete"], prior_tests=many_tests))
    many_variants = ["chr1:g.%dA>G" % (100 + n) for n in range(26)]
    assert ("error", "variants", "TOO_MANY") in issues(node, tmp_path, edit(states["complete"], variants=many_variants))


def test_messages_never_contain_what_was_typed(node, tmp_path, states):
    typed = "q" + "zx" * 9 + "@mail.example"
    result = call(node, tmp_path, ("validateForm", edit(states["complete"], case_ref=typed), CTX))[0]
    assert typed not in json.dumps(result) and "mail.example" not in json.dumps(result)


def test_field_ids_are_stable_and_html_safe(node, tmp_path):
    keys = ["case_ref", "t:T01:report_year", "pv:V01:hgvs_c", "present", "onset_hpo"]
    ids = call(node, tmp_path, *[("fieldId", k) for k in keys])
    assert ids == ["f-case-ref", "f-t-T01-report-year", "f-pv-V01-hgvs-c", "f-present", "f-onset-hpo"]
    assert all(re.fullmatch(r"f-[A-Za-z0-9-]+", i) for i in ids)


# ---- state helpers --------------------------------------------------------------------------------------------------------------------
def test_state_helpers(node, tmp_path, states):
    empty = states["empty"]
    assert empty["f1_gate"] == "UNKNOWN" and empty["case_ref"] == "" and empty["present_phenotypes"] == [] and empty["label"] is None
    assert all(v == "UNKNOWN" for v in empty["samples"].values()) and all(v == "UNKNOWN" for v in empty["family"].values())
    assert empty["ancestry_status"] == "NOT_DECLARED" and empty["prior_tests_status"] == "UNKNOWN"
    assert not any("attest" in k or "consent" in k for k in empty)  # an attestation is never part of the case data
    ids = call(node, tmp_path, ("nextId", "T", []), ("nextId", "T", ["T01", "T03"]), ("nextId", "V", ["V01", "V02", "V03"]),
               ("nextId", "T", ["T%02d" % n for n in range(1, 100)]))
    assert ids == ["T01", "T02", "V04", None]
    users = call(node, tmp_path, ("variantsUsingTest", states["incomplete"], "T01"), ("variantsUsingTest", states["incomplete"], "T02"))
    assert users == [["V01"], []]


def test_statuses_follow_the_lists(node, tmp_path, states):
    done = edit(states["complete"], prior_tests=[], prior_tests_status="LISTED", prior_variants_status="LISTED")
    one_test = edit(states["empty"], prior_tests=[states["complete"]["prior_tests"][0]])
    stale, listed = call(node, tmp_path, ("normalizeState", done), ("normalizeState", one_test))
    assert stale["prior_tests_status"] == "UNKNOWN" and stale["prior_variants_status"] == "UNKNOWN"
    assert listed["prior_tests_status"] == "LISTED"
    kept = call(node, tmp_path, ("normalizeState", edit(states["complete"], prior_tests=[], prior_tests_status="NONE_DONE")))[0]
    assert kept["prior_tests_status"] == "NONE_DONE"


def test_new_rows_start_with_the_least_informative_answers(node, tmp_path):
    test, variant = call(node, tmp_path, ("newTest", "T05"), ("newPriorVariant", "V02", "T05"))
    assert test["test_id"] == "T05" and test["report_year"] is None and test["data_available"] == []
    assert all(v == "UNKNOWN" for k, v in test.items() if k not in ("test_id", "report_year", "data_available"))
    assert variant["gene"] is None and variant["hgvs_g"] is None and variant["hgvs_c"] is None and variant["reported_class"] == "NOT_PROVIDED"
    assert variant["lab_phenotype_fit"] == "NOT_STATED" and variant["test_id"] == "T05"


def test_the_panel_never_hides_a_form_that_has_a_bad_reference(node, tmp_path, states):
    good = call(node, tmp_path, ("triageState", states["complete"]))[0]
    named = call(node, tmp_path, ("triageState", edit(states["complete"], case_ref="John-Smith-01")))[0]
    assert good["case_ref"] == "SYNTH-BASE-0001" and named["case_ref"] is None
    assert {k: v for k, v in named.items() if k != "case_ref"} == {k: v for k, v in good.items() if k != "case_ref"}
    assert "John" not in json.dumps(named)
    empty = call(node, tmp_path, ("triageState", states["empty"]))[0]
    assert empty["verdict"] == "HOLD" and empty["abstention"]["code"] == "HOLD_F1_GATE"
    no_year = call(node, tmp_path, ("triageState", edit(states["complete"], intake_year=None)))[0]
    assert no_year["abstention"]["code"] == "HOLD_SCHEMA" and no_year["abstention"]["fields"] == ["intake_year"]


# ---- reading a case file ----------------------------------------------------------------------------------------------------------------
def test_a_page_file_and_a_bare_s19_pair_both_load(node, tmp_path):
    golden = (FIX / "golden_incomplete.synthetic.json").read_text()
    bare = (FIX / "s19" / "example_incomplete.input.json").read_text()
    page, plain = call(node, tmp_path, ("parseFile", golden), ("parseFile", bare))
    assert page["ok"] and plain["ok"]
    assert page["state"]["prior_tests"] == plain["state"]["prior_tests"] and page["state"]["case_ref"] == "SYNTH-INCOMPLETE-0002"
    assert page["state"]["label"] == plain["state"]["label"] == "SYNTHETIC - not real patient data"


def test_files_that_cannot_be_read_are_refused_without_echoing_them(node, tmp_path):
    golden = json.loads((FIX / "golden_complete.synthetic.json").read_text())
    named = copy.deepcopy(golden)
    named["case_intake"]["prior_tests"][0]["method"] = "Jane Roe panel"
    named["case_intake"]["patient_name"] = "Jane Roe"
    odd_label = dict(golden, _label="Jane Roe")
    other_type = dict(golden, file_type="genoarch.step1_export")
    extra_provenance = copy.deepcopy(golden)
    extra_provenance["provenance"]["operator"] = "Jane Roe"
    proto = '{"__proto__": {"polluted": true}, "case_spec": {}, "case_intake": {}}'
    texts = ["not json at all", "[]", "{}", '{"research_use_only": "x", "results": []}', json.dumps(named), json.dumps(odd_label), json.dumps(other_type),
             json.dumps(extra_provenance), "x" * 262145, proto, None]
    out = call(node, tmp_path, *[("parseFile", t) for t in texts])
    codes = ["NOT_JSON", "NOT_AN_OBJECT", "NOT_A_CASE_FILE", "NOT_A_CASE_FILE", "SCHEMA", "SCHEMA", "SCHEMA", "SCHEMA", "TOO_LARGE", "SCHEMA", "NOT_TEXT"]
    assert [(o["ok"], o["code"]) for o in out] == [(False, c) for c in codes]
    assert out[4]["paths"] == ["patient_name", "prior_tests.0.method"]
    assert out[5]["paths"] == ["_label"] and out[6]["paths"] == ["file_type"] and out[7]["paths"] == ["provenance.operator"]
    assert "__proto__" in out[9]["paths"]
    assert "Jane" not in json.dumps(out) and "Roe" not in json.dumps(out)
    assert all(set(o) == {"ok", "code", "paths"} for o in out)


def test_describing_a_path_never_repeats_a_value(node, tmp_path, states):
    paths = ["prior_tests.1.method", "prior_variants.0.hgvs_c", "family.pedigree", "present_phenotypes.3", "phenotyping.last_review_year", "<model>",
             "<invalid_key>", "intake_year", "something_unknown", "prior_tests.9.report_year", "file_type", "file_version", "provenance.tool", "case_spec"]
    intake = {"prior_tests": states["incomplete"]["prior_tests"], "prior_variants": states["incomplete"]["prior_variants"]}
    out = call(node, tmp_path, *[("describePath", p, intake) for p in paths])
    assert out == ["Test T02: Method", "Earlier variant V01: Coding change", "Family: Pedigree", "Present phenotypes, item 4", "Year of last phenotype review",
                   "The lists and their statuses do not agree", "An unexpected field", "Intake year", "An unexpected field", "Test number 10: Report year",
                   "File type", "File version", "File details: Tool name", "Case specification"]
    secret = {"prior_tests": [{"test_id": "Jane Roe", "variant_id": None}]}
    assert call(node, tmp_path, ("describePath", "prior_tests.0.method", secret))[0] == "Test number 1: Method"


# ---- the panel text -----------------------------------------------------------------------------------------------------------------------
def test_summaries_group_what_is_missing_by_severity(node, tmp_path, examples_run):
    complete, incomplete, hold = call(node, tmp_path, ("summarize", examples_run["complete"]["triage"]), ("summarize", examples_run["incomplete"]["triage"]),
                                      ("summarize", examples_run["hold"]["triage"]))
    assert complete["counts"] == {"BLOCKING": 0, "LIMITING": 0, "ADVISORY": 0, "present": 20, "checked": 25} or complete["counts"]["BLOCKING"] == 0
    assert sum(complete["counts"][k] for k in ("BLOCKING", "LIMITING", "ADVISORY")) == 0
    assert [r["request"] for r in incomplete["missing"]["LIMITING"]] == ["ASK_TEST_BUILD:T02", "ASK_COVERAGE:T02", "ASK_PARENTS", "ASK_FAMILY_HISTORY"]
    assert [r["rule"] for r in incomplete["missing"]["ADVISORY"]] == ["R06", "R11", "R20", "R13", "R17", "R18"]
    assert [r["rule"] for r in hold["missing"]["BLOCKING"]] == ["R01"] and hold["abstention"]["code"] == "HOLD_F1_GATE"
    for row in incomplete["missing"]["LIMITING"] + incomplete["missing"]["ADVISORY"]:
        assert row["label"] and row["why"] and row["target"], row


def test_every_checklist_item_has_plain_text_a_reason_and_a_form_target(node, tmp_path, corpus):
    items = [{"rule": "R01", "code": "F1_GATE_NOT_OPEN", "subject": None}, {"rule": "R12", "code": "PRIOR_VARIANTS_NOT_LISTED", "subject": "T01"},
             {"rule": "R12", "code": "PRIOR_VARIANTS_NOT_LISTED", "subject": None}, {"rule": "R13", "code": "PRIOR_VARIANT_ASSEMBLY_UNKNOWN", "subject": "V02"},
             {"rule": "R13", "code": "PRIOR_VARIANT_DETAIL_GAP", "subject": "V02"}, {"rule": "R08", "code": "TEST_YEAR_UNKNOWN", "subject": "T03"},
             {"rule": "R20", "code": "PRIOR_RESULT_SELF_REPORTED", "subject": "T02"}, {"rule": "R06", "code": "PHENOTYPE_REVIEW_OLD", "subject": None}]
    out = call(node, tmp_path, *[("itemText", i) for i in items])
    assert [(o["label"], o["target"]) for o in out] == [
        ("Data-use record (F1) is open", "f1_gate"), ("Variants reported by test T01", "add_prior_variant"),
        ("Variants reported by earlier tests", "prior_variants_status"), ("Genome build for earlier variant V02", "pv:V02:assembly"),
        ("Origin and zygosity for earlier variant V02", "pv:V02:origin"), ("Report year for test T03", "t:T03:report_year"),
        ("Report or raw data on file for test T02", "t:T02:data_available"), ("Phenotype list is a year or more old at intake", "review_year")]
    assert out[6]["why"] == "The result is as reported by you and is not verified."
    rules = list(corpus["rules"])
    every = call(node, tmp_path, *[("itemText", {"rule": r, "code": corpus["rules"][r][0], "subject": None}) for r in rules])
    assert all(o["label"] and o["why"] and o["target"] for o in every)
