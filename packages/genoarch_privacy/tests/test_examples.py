"""The four worked examples of SF3 section 5 (A to D), run end to end and compared with the specification's own reports.

What is compared exactly: spans (text id, offsets, class, action), the redacted texts, the whole `risk` block, the effective class, the contradictions,
the verdict, the label, and the abstention (code, message, `resolves_with`).

Where this implementation differs from the specification's example, and why (each also appears in the README):

* `detector` of a NAME, ORG or PLACE span is `dict` or `rule` here, not `ner`: no statistical model is used.
* The specification writes Phenopacket field paths relative to the phenopacket (`/subject/id`); here they start with the key of `fields`
  (`/phenopacket/subject/id`), so that a path says which part of `fields` it belongs to. Our rows are a superset of the specification's, in its order.
* Example A has no `abstain` key; here it is `null`.
* `resources` is not in the specification's examples; its content is this implementation's.
"""
import json

import pytest
from genoarch_privacy import assess
from genoarch_privacy.models import PrivacyReport

from ._golden import assert_golden
from ._helpers import EXAMPLE_NAMES, FIXTURES, load_example

FIXTURE_DIR = FIXTURES / "examples"


def rooted(path):
    return path if path.startswith("/variants") else "/phenopacket" + path


def run(name, ctx, corpus):
    example = load_example(name)
    return example, assess(example["request"], corpus=corpus, context=ctx)


def dump(report):
    return json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


@pytest.fixture(params=["syn_ctx", "real_ctx"])
def ctx(request):
    return request.getfixturevalue(request.param)


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_spans_and_redacted_text_equal_the_specification(name, ctx, corpus):
    example, report = run(name, ctx, corpus)
    spec = example["spec_report"]
    got = [(s.text_id, s.start, s.end, s.cls, s.action) for s in report.spans]
    want = [(s["text_id"], s["start"], s["end"], s["cls"], s["action"]) for s in spec["spans"]]
    assert got == want
    assert [r.model_dump() for r in report.redacted] == spec["redacted"]


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_detectors_equal_the_specification_except_where_it_names_a_model(name, ctx, corpus):
    example, report = run(name, ctx, corpus)
    for ours, theirs in zip(report.spans, example["spec_report"]["spans"]):
        assert ours.detector == theirs["detector"] or (theirs["detector"] == "ner" and ours.detector in ("dict", "rule"))
    assert all(s.detector != "ner" for s in report.spans)
    assert report.resources.ner == "off"


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_risk_class_verdict_label_and_contradictions_equal_the_specification(name, ctx, corpus):
    example, report = run(name, ctx, corpus)
    spec = example["spec_report"]
    assert report.risk.model_dump() == spec["risk"]
    assert (report.effective_class, report.verdict, report.label) == (spec["effective_class"], spec["verdict"], spec["label"])
    assert report.contradictions == spec["contradictions"]


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_the_abstention_equals_the_specification_word_for_word(name, ctx, corpus):
    example, report = run(name, ctx, corpus)
    spec = example["spec_report"].get("abstain")
    if spec is None:
        assert report.abstain is None
    else:
        assert report.abstain is not None and report.abstain.model_dump() == spec
        assert report.abstain.message.endswith(" Nothing was sent off your device.")


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_every_row_of_the_specification_is_present_in_its_order(name, ctx, corpus):
    example, report = run(name, ctx, corpus)
    ours = [(r.path, r.action, r.rule) for r in report.field_actions]
    wanted = [(rooted(r["path"]), r["action"], r["rule"]) for r in example["spec_report"]["field_actions"]]
    position = -1
    for row in wanted:
        assert row in ours[position + 1:], row
        position = ours.index(row, position + 1)


def test_example_a_passes_with_the_label_reduced_and_a_stated_corpus(syn_ctx, corpus):
    _example, report = run("a_pass_reduced", syn_ctx, corpus)
    assert (report.verdict, report.label, report.effective_class) == ("pass", "reduced", "C2")
    assert report.risk.k_hat == 412 and report.risk.score == 0.0024 and report.risk.corpus_id == "SYNTH-CORPUS-0001"
    assert report.redacted[0].text.startswith("[NAME_1] ([ID_1]), seen [DATE_1: day 0] at [ORG_1], [PLACE_1]; mother [CONTACT_1], [CONTACT_2]. Age 5-9 y.")


def test_example_b_says_nothing_matches_and_names_the_step_that_would_clear_it(syn_ctx, corpus):
    _example, report = run("b_abstain_profile_uncovered", syn_ctx, corpus)
    assert report.abstain.code == "PRIV_PROFILE_UNCOVERED" and report.risk.k_hat == 0 and report.risk.score == 1.0
    assert report.abstain.resolves_with == ["generalise: drop the gene (ladder g1)", "use a larger reference set"]


def test_example_c_records_the_contradiction_and_raises_the_class(syn_ctx, corpus):
    _example, report = run("c_abstain_class_contradiction", syn_ctx, corpus)
    assert report.effective_class == "C3" and report.abstain.code == "PRIV_CLASS_CONTRADICTION"
    assert report.contradictions == ["recorded C1 with contains.free_text false; text note_1 holds 7 identifiers"]


def test_example_d_stops_on_the_one_item_it_could_not_resolve(syn_ctx, corpus):
    _example, report = run("d_abstain_identifiers_remain", syn_ctx, corpus)
    assert report.abstain.code == "PRIV_IDENTIFIERS_REMAIN" and report.risk.direct_residual == 1
    assert "[UNRESOLVED_1]" in report.redacted[0].text


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_the_example_files_are_synthetic_and_hold_no_literal_address(name):
    raw = (FIXTURE_DIR / f"sf3_{name}.json").read_text(encoding="utf-8")
    assert "case_synth" in raw and chr(64) not in raw
    assert chr(64) in json.dumps(load_example(name)["request"]) or name not in ("a_pass_reduced", "c_abstain_class_contradiction")


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_the_reports_made_with_the_synthetic_table_match_the_golden_files(name, syn_ctx, corpus):
    _example, report = run(name, syn_ctx, corpus)
    assert_golden(f"report_{name}.json", dump(report))


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_a_report_is_valid_json_that_the_model_reads_back_the_same(name, syn_ctx, corpus):
    _example, report = run(name, syn_ctx, corpus)
    assert PrivacyReport.model_validate_json(report.model_dump_json()) == report
