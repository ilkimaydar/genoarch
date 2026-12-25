"""The two-pass abstention ledger and the coverage matrix: equality with the documented locations, and fault injection (S15 sections 4.2 and 7)."""

import copy

import pytest
from genoarch_translation import DossierRefused, assemble_from_dict, build_abstention_ledger, check_ledger
from genoarch_translation.dossier import DossierInput
from genoarch_translation.ledger import adapt, build_coverage, scan, scan_pointers

EXPECTED = [
    ("S03", "/abstentions/0", "abstention", "ANCESTRY_UNDERREPRESENTED", "case"),
    ("S03", "/payload/variants/0/freq", "state_flag", "UNRESOLVED_ANCESTRY", "GENE_A"),
    ("S04", "/abstentions/0", "abstention", "CALIBRATION_GATE", "case"),
    ("S05", "/payload/gate", "gate_withheld", "below_threshold", "case"),
    ("S06", "/payload/verdicts/1/abstentions/0", "abstention", "FAMILY_COVERAGE_LOW", "GENE_B"),
    ("S07", "/abstentions/0", "abstention", "no_omics_data", "case"),
    ("S09", "/payload/outputs/0/negative_evidence/1", "state_flag", "NOT_ASSESSABLE", "GENE_A"),
    ("S09", "/payload/outputs/0/negative_evidence/2", "state_flag", "NOT_ASSESSED_LICENCE", "GENE_A"),
    ("S09", "/payload/outputs/1/abstentions/0", "abstention", "MECHANISM_CONFLICT", "GENE_B"),
    ("S10", "/payload/gate", "gate_withheld", "low_structural_confidence", "GENE_A"),
    ("S11", "/payload/outputs/0/negative_evidence/0", "state_flag", "NOT_ASSESSED_ERROR", "GENE_A"),
    ("S11", "/payload/outputs/0/run_flags/asof_exactness", "state_flag", "ASOF_APPROXIMATE", "GENE_A"),
    ("S12", "/payload/abstentions/0", "abstention", "TARGET_DATA_SPARSE", "GENE_A"),
    ("S13", "/payload/abstention", "abstention", "COVERAGE_CELLTYPE", "case"),
    ("S14", "/payload/outputs/0/coverage/2", "state_flag", "NOT_ASSESSED_ERROR", "GENE_A"),
    ("S14", "/payload/outputs/0/coverage/3", "state_flag", "NOT_ASSESSED_LICENCE", "GENE_A"),
    ("S14", "/payload/outputs/1/coverage/1", "state_flag", "NOT_ASSESSABLE", "GENE_B"),
    ("S14", "/payload/outputs/2/coverage/1", "state_flag", "NOT_ASSESSABLE", "SYNTH compound 1"),
]


@pytest.fixture(scope="module")
def inp(example_input):
    return DossierInput.model_validate(example_input)


@pytest.fixture(scope="module")
def ledger(inp):
    return adapt(inp.envelopes)


def test_the_worked_example_ledger_has_the_eighteen_documented_entries(inp, ledger):
    got = [(e.stage, e.source_pointer.split(":", 1)[1], e.kind, e.code, e.subject) for e in ledger]
    assert got == EXPECTED
    assert [e.ledger_id for e in ledger] == [f"L{i:03d}" for i in range(1, 19)]
    assert build_abstention_ledger(inp.envelopes) == ledger


def test_scan_and_adapter_agree_on_the_example(inp, ledger):
    assert check_ledger(inp.envelopes, ledger) is None
    assert sorted(f"{e.stage}:{e.source_pointer.split(':', 1)[1]}" for e in ledger) == scan_pointers(inp.envelopes)


def test_upstream_wording_is_copied_verbatim(inp, ledger):
    s03 = next(e for e in inp.envelopes if e.stage == "S03")
    assert ledger[0].message == s03.abstentions[0]["message"]


def _inp(example_input, mutate):
    doc = copy.deepcopy(example_input)
    mutate({e["stage"]: e for e in doc["envelopes"]})
    return DossierInput.model_validate(doc), doc


def test_fault_deleted_upstream_abstention_leaves_a_ledger_entry_with_no_source(example_input, ledger):
    changed, _ = _inp(example_input, lambda e: e["S03"]["abstentions"].clear())
    missing, invented, first = check_ledger(changed.envelopes, ledger)
    assert (missing, invented, first) == (0, 1, "S03:/abstentions/0")


def test_fault_added_upstream_abstention_at_a_documented_place_enters_the_ledger(example_input):
    extra = {"code": "NEW_LIMIT", "message": "A new limit.", "resolves_with": [{"action": "supply more data"}]}
    changed, doc = _inp(example_input, lambda e: e["S04"]["abstentions"].append(extra))
    assert len(adapt(changed.envelopes)) == 19
    dossier = assemble_from_dict(doc)
    assert len(dossier.abstention_ledger) == 19 and any(x.code == "NEW_LIMIT" for x in dossier.abstention_ledger)


def test_fault_abstention_at_an_undocumented_place_stops_assembly_with_the_ledger_refusal(example_input):
    extra = {"code": "HIDDEN_LIMIT", "message": "Hidden.", "resolves_with": []}
    changed, doc = _inp(example_input, lambda e: e["S06"]["payload"].update({"extra": {"abstentions": [extra]}}))
    assert "S06:/payload/extra/abstentions/0" in scan_pointers(changed.envelopes)
    with pytest.raises(DossierRefused) as err:
        assemble_from_dict(doc)
    assert err.value.code == "S15-REFUSE-LEDGER" and err.value.pointer == "S06:/payload/extra/abstentions/0"
    assert err.value.message.startswith("Dossier not assembled: 1 upstream abstentions or limits are not listed")


def test_fault_invented_ledger_entry_is_found(inp, ledger):
    fake = ledger[0].model_copy(update={"ledger_id": "L099", "source_pointer": "S01:/abstentions/0"})
    missing, invented, first = check_ledger(inp.envelopes, [*ledger, fake])
    assert (missing, invented, first) == (0, 1, "S01:/abstentions/0")


def test_a_stage_that_did_not_run_leaves_an_entry_even_without_an_abstention_list(example_input):
    changed, _ = _inp(example_input, lambda e: e["S07"].update({"abstentions": []}))
    assert "S07:/status" in scan_pointers(changed.envelopes)


def test_scan_finds_a_gate_that_withheld_and_a_verdict_that_abstained():
    hits = scan({"status": "SUCCEEDED", "payload": {"gate": {"answered": False, "reason": "x"}, "verdicts": [{"verdict": "unassessable"}]}})
    assert set(hits) == {"/payload/gate", "/payload/verdicts/0"}


def test_coverage_matrix_of_the_example(inp, ledger):
    cov = build_coverage(inp.envelopes, ledger, ["GENE_A", "GENE_B", "GENE_C"])
    rows = {r.subject: r.cells for r in cov.rows}
    assert cov.stages[0] == "S01" and cov.stages[-1] == "S14" and len(cov.stages) == 14
    assert rows["case"]["S03"].state == "answered_with_flags" and rows["case"]["S05"].state == "abstained" and rows["case"]["S07"].state == "skipped"
    assert rows["GENE_A"]["S10"].state == "abstained" and rows["GENE_B"]["S10"].state == "not_run"
    assert rows["GENE_C"]["S06"].state == "not_run" and rows["GENE_B"]["S06"].state == "abstained"
    assert rows["case"]["S09"].state == "not_applicable" and rows["GENE_A"]["S01"].state == "not_applicable"
    assert rows["GENE_A"]["S12"].state == "abstained" and rows["GENE_B"]["S12"].state == "not_run"
    assert rows["GENE_A"]["S14"].ledger_ids == ["L015", "L016"]
