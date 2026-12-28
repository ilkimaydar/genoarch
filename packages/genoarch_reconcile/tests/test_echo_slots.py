"""VER13-007: input values that the package puts inside its own sentences (the evidence code of a next-evidence line, a gene in a second-allele line, the source
of a rejected outcome table, a candidate id in the noise message, the gene of an assay message, the disease id of the sparse-annotation message) show as
labelled, quoted data when they are not one identifier-shaped token, exactly as the gate message does since VER21-011 (decision ids V21-T01 and V21-T02: the
quoting lives here, in the base package).

The probe value is the reviewer's own, a sentence of advice that no package template holds. Values that are one token with no space stay bare, so every
shipped example and every spec text is unchanged. Not covered here: the `basis` of an assay mapping, which the spec's own 6a example prints inside a fixed
sentence (register row OWN05-102 asks how such text is marked), and fields that carry a producer's text as data (a candidate `detail`, a draft `citation`)."""
import copy
from types import SimpleNamespace

import pytest
from _util import certificate, example, ontology, resources
from genoarch_reconcile import S05Input, S5aInput, S5bInput, S6aInput, build_checklist, rank_candidates, reconcile, run_6a, second_allele_candidates

ADVICE = "Start treatment with 50 mg of drugX daily"


def quoted(label: str, value: str) -> str:
    return f'{label}: "{value}"'


def s04_lines(code: str) -> list[str]:
    """The S04 next-evidence details of the abstained example when the first variant's resolving test carries `code`."""
    doc = copy.deepcopy(example("s05_abstained.input.json"))
    doc["variants"][0]["vus_resolution"][0]["evidence_code"] = code
    res = reconcile(S05Input(**doc), resources(), certificate())
    return [n.detail for n in res.output.next_evidence if n.source == "S04"]


def test_an_evidence_code_with_a_sentence_in_it_is_quoted_and_labelled():
    lines = s04_lines(ADVICE)
    assert any(f"({quoted('evidence code from the input', ADVICE)})" in line for line in lines)
    assert all(line.replace(f'"{ADVICE}"', "").count(ADVICE) == 0 for line in lines)


@pytest.mark.parametrize(("code", "shown"), [("PM2", "(PM2)"), ("PS1/PM5", "(PS1/PM5)"), ("PP3+PM1", "(PP3+PM1)"), ("", "(no code)")])
def test_a_code_shaped_value_and_a_missing_code_stay_bare(code, shown):
    assert any(shown in line for line in s04_lines(code)) and not any('"' in line for line in s04_lines(code))


def test_a_code_with_a_quote_cannot_break_out_of_its_span():
    line = next(x for x in s04_lines('XX3" then stop the medication\n(') if "evidence code" in x)  # no stem of the code-to-kind map in it
    assert line.count('"') == 2 and "\n" not in line


def test_a_gene_with_a_sentence_in_it_is_quoted_in_the_second_allele_candidate():
    row = SimpleNamespace(flags=["SECOND_ALLELE_NOT_SEEN"], gene_symbol=ADVICE)
    detail = second_allele_candidates([row])[0].detail
    assert quoted("gene from the input", ADVICE) in detail and detail.replace(f'"{ADVICE}"', "").count(ADVICE) == 0
    bare = second_allele_candidates([SimpleNamespace(flags=["SECOND_ALLELE_NOT_SEEN"], gene_symbol="FBN1")])[0].detail
    assert bare == "One qualifying allele in recessive gene FBN1: look for a second allele in data already held."


def five_b(**candidate_changes):
    doc = copy.deepcopy(example("5b.input.json"))
    doc["candidates"] = [{**doc["candidates"][0], **candidate_changes}]
    return S5bInput(**doc)


def test_the_source_of_a_rejected_outcome_table_is_quoted_when_it_is_a_sentence():
    bad_table = {"outcomes": ["present", "absent"], "p": [[0.5, 0.5, 0.5], [0.4, 0.4, 0.4]], "n_eff": 20}  # columns do not sum to 1
    out = rank_candidates(five_b(source=ADVICE, likelihood=bad_table))
    detail = out.rule_items[0].detail
    assert "TABLE_REJECTED" in out.rule_items[0].flags
    assert f"(outcome table from {quoted('source from the input', ADVICE)} rejected:" in detail
    assert detail.replace(f'"{ADVICE}"', "").count(ADVICE) == 0
    assert "(outcome table from 5a rejected:" in rank_candidates(five_b(source="5a", likelihood=bad_table)).rule_items[0].detail


def test_the_id_of_the_best_candidate_is_quoted_in_the_noise_message_when_it_is_a_sentence():
    flat = {"outcomes": ["present", "absent"], "p": [[0.5, 0.5, 0.5], [0.5, 0.5, 0.5]], "n_eff": None}  # no gain: below the noise level
    out = rank_candidates(five_b(id=ADVICE, likelihood=flat))
    assert out.abstained and out.code == "NO_ITEM_ABOVE_NOISE"
    assert f"The best candidate, {quoted('candidate id from the input', ADVICE)}, has an expected gain" in out.message
    assert out.message.replace(f'"{ADVICE}"', "").count(ADVICE) == 0
    assert "The best candidate, C-A, has an expected gain" in rank_candidates(five_b(id="C-A", likelihood=flat)).message


def test_the_gene_of_an_assay_message_is_quoted_when_it_is_a_sentence():
    doc = copy.deepcopy(example("6a.input.json"))
    doc["assays"][0]["gene"] = ADVICE
    doc["assays"][0]["attest"]["mechanism_match"] = False
    message = run_6a(S6aInput(**doc)).assessments[0].message
    assert f"recorded for {quoted('gene from the input', ADVICE)}, so no strength" in message
    assert message.replace(f'"{ADVICE}"', "").count(ADVICE) == 0
    doc["assays"][0]["gene"] = "SYNTHG2"
    assert "recorded for SYNTHG2, so no strength is given." in run_6a(S6aInput(**doc)).assessments[0].message


def sparse_message(disease_id: str) -> str:
    rows = [
        {"source_db": "OMIM", "hpo_id": term, "qualifier": "", "evidence": "PCS", "frequency": "", "onset": None, "reference": "PMID:SYNTH"}
        for term in ("HP:0001166", "HP:0000098")
    ]
    out = build_checklist(S5aInput(**{**example("5a.input.json"), "disease_id": disease_id, "annotations": rows}), ontology())
    assert out.abstained and out.code == "ANNOTATION_SPARSE"
    return out.message


def test_the_disease_id_of_the_sparse_annotation_message_is_quoted_when_it_is_a_sentence():
    message = sparse_message(ADVICE)
    assert f"The annotation for {quoted('disease id from the input', ADVICE)} lists only 2 distinct features" in message
    assert message.replace(f'"{ADVICE}"', "").count(ADVICE) == 0
    assert sparse_message("SYNTH:0002").startswith("The annotation for SYNTH:0002 lists only 2 distinct features")
