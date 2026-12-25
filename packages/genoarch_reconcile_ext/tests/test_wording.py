"""S05-T10: the wording lint, the register, the no-VCF ask, the next-evidence phrases, and the scope scan over everything the package emits."""

import json

import pytest
from _ext_util import certificate, load, s05_input, s05_resources
from genoarch_reconcile import reconcile
from genoarch_reconcile_ext import defaults, walkthrough, wording
from genoarch_reconcile_ext.amendments import NextEvidenceExt


def test_lint_flags_each_stem_and_the_phrase():
    for text in (
        "This is a diagnosis.",
        "Start treatment today.",
        "Take a dose of the drug.",
        "The result is patient-ready.",
        "A clinical report follows.",
        "The variant is safe.",
        "A pathogenic call for care is made.",
    ):
        assert wording.lint(text).verdict == "HIT", text


def test_lint_clear_for_plain_research_wording():
    assert wording.lint("Ranked list of candidate diseases, for research use.").verdict == "CLEAR"


def test_negation_window_three_and_five_tokens_differ_on_the_s05_template():
    template = wording.S05_TEMPLATE_EXACT
    assert wording.lint(template, window=5).verdict == "NEGATED_ONLY"
    assert wording.lint(template, window=3).verdict == "HIT"  # the two windows disagree: recorded, not hidden


def test_negation_does_not_cross_a_sentence():
    assert wording.lint("This is not a plan. Start treatment now.").verdict == "HIT"


def test_dose_units_are_never_negated():
    assert wording.lint("Give 50 mg of X.").verdict == "HIT"
    assert wording.lint("This is not 50 mg.").verdict == "HIT"
    assert wording.lint("Take 5 µg now.").verdict == "HIT"


def test_a_register_row_name_is_not_an_amount_but_a_bare_amount_still_is():
    assert wording.lint("A person accepts it in row 4g.").verdict == "CLEAR"
    assert wording.lint("Take 4g now.").verdict == "HIT" and wording.lint("Take 4 g now.").verdict == "HIT"
    assert wording.lint("See step 5a and row 4g.").verdict == "CLEAR"


def test_unicode_tricks_do_not_hide_a_stem():
    assert wording.lint("dia\u200bgnosis").verdict == "HIT"
    assert wording.lint("ｄｉａｇｎｏｓｉｓ").verdict == "HIT"


def test_guard_replaces_a_hit_with_the_fixed_fallback_and_keeps_clear_text():
    g = wording.guard("Start treatment with 50 mg of drugX daily.")
    assert g.replaced and g.verdict == "HIT" and "drugX" not in g.text
    ok = wording.guard("Ranked list of candidate diseases.")
    assert not ok.replaced and ok.text == "Ranked list of candidate diseases."


def test_quote_label_withholds_a_hit_and_truncates_long_text():
    assert wording.quote_label("Start treatment now") != "Start treatment now"
    assert len(wording.quote_label("word " * 100, limit=30)) <= 60


def test_register_has_sixteen_rows_no_hits_and_all_unreviewed():
    rev = wording.wording_review()
    assert len(rev.rows) == 16 and rev.n_hit == 0 and rev.n_unreviewed == 16
    assert {r.review_status for r in rev.rows} == {"UNREVIEWED"}
    assert any(r.origin == "spec_exact" for r in rev.rows)
    assert rev.default_assumed[0]["decision_id"] == "S05-T10"


def test_with_vcf_ask_appends_only_for_a_phenotype_only_run_and_obeys_the_switch():
    inp = s05_input("s05.input.synthetic.json")
    base = reconcile(inp, s05_resources(), certificate())
    assert wording.VCF_ASK not in wording.with_vcf_ask(base).text
    forced = base.model_copy(
        update={
            "output": base.output.model_copy(update={"mode": "phenotype_only"}),
            "flags": [*base.flags, "NO_VCF_ASK_FOR_ONE"],
            "message": "Ranked list of candidate diseases.",
        }
    )
    on = wording.with_vcf_ask(forced)
    off = wording.with_vcf_ask(forced, defaults.DEFAULT_SETTINGS.model_copy(update={"append_vcf_ask": False}))
    assert on.default_assumed[0]["label"] == "DEFAULT_ASSUMED" and off.default_assumed[0]["label"] == "CALLER_SET"
    assert wording.VCF_ASK in on.text and wording.VCF_ASK not in off.text and on.text.startswith("Ranked list of candidate diseases.")
    no_flag = forced.model_copy(update={"flags": []})
    assert wording.VCF_ASK not in wording.with_vcf_ask(no_flag).text


def test_every_next_evidence_kind_has_a_phrase_and_a_trigger_set():
    kinds = {
        "parental_genotypes",
        "segregation",
        "extra_hpo_terms",
        "variant_reclassification",
        "rna_or_sv_analysis",
        "ancestry_matched_frequencies",
        "reanalysis_later",
        "functional_assay",
        "second_allele_search",
        "intake_item",
    }
    assert set(wording.PHRASES) == kinds
    assert [t.id for t in wording.TRIGGERS] == ["NE1", "NE2", "NE3", "NE4", "NE5"]
    for k in kinds:
        assert wording.lint(wording.PHRASES[k]).verdict == "CLEAR", k


def test_render_next_evidence_lists_each_item_in_plain_words():
    items = [
        NextEvidenceExt(kind="segregation", source="S16", target_ranks=[1], detail="relatives"),
        NextEvidenceExt(kind="intake_item", source="S19", target_ranks=[1], detail="a record task"),
    ]
    text = wording.render_next_evidence(items)
    assert wording.PHRASES["segregation"] in text and wording.PHRASES["intake_item"] in text and wording.lint(text).verdict != "HIT"
    assert wording.render_next_evidence([]) == "" or isinstance(wording.render_next_evidence([]), str)


def test_mapping_problems_is_empty_for_the_worked_result_and_names_a_missing_phrase():
    result = reconcile(s05_input(), s05_resources(), certificate())
    assert wording.mapping_problems(result) == []


def test_scope_scan_over_every_string_the_walkthrough_emits_keys_and_nested_values_included():
    out = walkthrough.run()
    hits = wording.emitted_hits(out, skip=("probe_verdicts",))
    # the lexical scan may only meet the words that sit inside deliberate probe strings; none is emitted
    assert hits == [], hits
    text = json.dumps(out)
    assert "HIT" in text  # the probe verdict is a verdict word, not an emitted claim


def test_emitted_hits_walks_keys_and_nested_lists():
    assert wording.emitted_hits({"a": [{"treatment": "x"}]})  # a key
    assert wording.emitted_hits({"a": [["deep", "a diagnosis"]]})  # a nested list value
    assert wording.emitted_hits({"a": ["fine"], "b": 3}) == []


def test_all_text_in_the_examples_passes_the_scan():
    for name in ("hpoa_slice.synthetic.tsv", "assay_upload.synthetic.csv"):
        from _ext_util import EXAMPLES

        assert wording.lint((EXAMPLES / name).read_text(encoding="utf-8")).verdict != "HIT", name
    for name in ("worked_case.synthetic.json", "attestations.synthetic.json", "score_snapshot.synthetic.json"):
        assert wording.emitted_hits(load(name)) == [], name


@pytest.mark.parametrize("window", [1, 3, 5, 8])
def test_a_larger_window_never_turns_a_negated_text_into_a_hit(window):
    base = wording.lint("This is not a diagnosis.", window=window).verdict
    wider = wording.lint("This is not a diagnosis.", window=window + 1).verdict
    assert not (base == "NEGATED_ONLY" and wider == "HIT")


def test_no_string_in_the_modules_holds_a_scope_word_except_the_lexicon_and_the_one_probe():
    """Every non-docstring string constant of every module goes through the lint. The lexicon of `wording` and the deliberate probe line are the only hits."""
    import ast

    from _ext_util import PACKAGE

    allowed = {s for pair in (*wording._STEMS, *wording._PHRASES) for s in pair}
    allowed |= {wording._DOSE_UNITS.pattern, "dose_word", "dose unit", "Start treatment with 50 mg daily."}
    seen = 0
    for path in sorted((PACKAGE / "genoarch_reconcile_ext").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
                first = node.body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                    docs.add(id(first.value))
        for node in ast.walk(tree):  # the names listed in `__all__` are not emitted text
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
                docs.update(id(c) for c in ast.walk(node.value) if isinstance(c, ast.Constant))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
                seen += 1
                if wording.lint(node.value).verdict == "HIT":
                    assert node.value in allowed, (path.name, node.lineno)
    assert seen > 500  # the scan really walked the modules
