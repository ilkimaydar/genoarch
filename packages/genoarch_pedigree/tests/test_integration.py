"""S16-13 (the part that composes with the platform packages): CaseSpec in, StageResult and provenance events out; the integration shims for S02 to S05."""
from __future__ import annotations

import json

import pytest
from genoarch_pedigree import S16InputError, run
from genoarch_pedigree.integration import STAGE_NAME, pins_for, record_provenance, request_from_casespec, to_stage_result
from genoarch_pedigree.shims import PREFILL_STATUS, S02Report, S03Handoff, S04Prefill, S05NextEvidence, s03_handoff, s04_prefill, s05_next_evidence
from genoarch_prov import ProvenanceLog, verify_chain
from genoarch_schema import CaseSpec, StageResult

from ._helpers import PACKAGE_DIR, load_json, syn_request

CASE_FILE = PACKAGE_DIR.parent / "genoarch_schema" / "examples" / "01_complete.synthetic.json"
EDGE_INPUT = load_json("edge_cases_input.json")


@pytest.fixture(scope="module")
def case() -> CaseSpec:
    return CaseSpec.model_validate(json.loads(CASE_FILE.read_text(encoding="utf-8"))["case_spec"])


def test_a_casespec_becomes_a_request(case) -> None:
    request = request_from_casespec(case, "1-100000001-A-G", synthetic=True)
    assert request["synthetic"] is True and request["proband_id"] == "P" and request["candidate"] == {"variant_id": "1-100000001-A-G", "inheritance": "AD"}
    assert request["genotypes"] == {"F": "ref", "M": "ref", "P": "het"} and request["as_of"] == "2026-12-01"
    assert request["family"]["format"] == "phenopacket-family"
    out = run(request)
    assert out["verdict"] == "partial" and out["origin"]["proband_origin"] == "de_novo_candidate" and out["segregation"]["status"] == "NOT_APPLICABLE"
    assert out["segregation"]["research_triage"] is True


def test_casespec_errors_are_coded(case) -> None:
    with pytest.raises(S16InputError) as error:
        request_from_casespec(case, "9-1-A-C", synthetic=True)
    assert error.value.code == "E_VARIANT_KEY"
    alone = case.model_copy(update={"pedigree": []})
    with pytest.raises(S16InputError) as error:
        request_from_casespec(alone, "1-100000001-A-G", synthetic=True)
    assert error.value.code == "E_NO_FAMILY"


@pytest.mark.parametrize(
    "models, mode", [(["AD"], "AD"), (["AR"], "AR"), (["XLD"], "XL"), (["XLR"], "XL"), (["MT"], "unknown"), (["AD", "AR"], "unknown"), ([], "unknown")]
)
def test_the_inheritance_vocabulary_is_mapped_and_a_guess_is_never_made(case, models, mode) -> None:
    request = request_from_casespec(case.model_copy(update={"inheritance_models": models}), "1-100000001-A-G", synthetic=True)
    assert request["candidate"]["inheritance"] == mode
    if mode == "unknown":
        assert run(request)["abstentions"][0]["code"] == "MODEL_UNSUPPORTED"


def test_model_overrides_pass_through(case) -> None:
    request = request_from_casespec(case, "1-100000001-A-G", synthetic=True, model={"q": 1e-3})
    assert request["model"] == {"q": 1e-3}


def test_a_complete_run_is_wrapped_as_a_payload_and_pins_are_listed() -> None:
    request = syn_request()
    out = run(request)
    envelope, notes = to_stage_result(out, request)
    assert isinstance(envelope, StageResult) and envelope.payload is not None and envelope.abstention is None and notes == ()
    assert envelope.stage == STAGE_NAME and envelope.determinism_class.value == "tolerance"
    pins = pins_for(out)
    assert [p.pin_id for p in pins] == [1, 2, 3, 4] and len(envelope.provenance) == 4
    again, _ = to_stage_result(run(request), request)
    assert again.output_hash == envelope.output_hash and again.input_hash == envelope.input_hash


def test_an_abstained_run_is_wrapped_as_an_abstention_only() -> None:
    request = EDGE_INPUT["mendelian_error"]
    out = run(request)
    envelope, notes = to_stage_result(out, request)
    assert envelope.payload is None and envelope.abstention is not None
    assert envelope.abstention.code == "PEDIGREE_INCONSISTENT" and envelope.abstention.reason.value == "input_out_of_domain"
    assert envelope.abstention.resolves_with[0].action == "run_sample_swap_check"
    assert isinstance(notes, tuple)


def test_a_long_message_is_cut_to_the_schema_limit_and_the_cut_is_reported() -> None:
    request = EDGE_INPUT["too_small"]
    out = run(request)
    envelope, notes = to_stage_result(out, request)
    assert envelope.abstention.code == "TOO_FEW_INFORMATIVE_MEIOSES" and len(envelope.abstention.detail) <= 300
    assert len(out["abstentions"][0]["message"]) > 300 and any("DETAIL_TRUNCATED" in n for n in notes)


def test_provenance_events_chain_and_carry_no_ids_or_genotypes(tmp_path) -> None:
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    ok, bad = run(syn_request()), run(EDGE_INPUT["mendelian_error"])
    events = record_provenance(log, ok, run_id="run-1", at="2026-12-25T07:00:00Z") + record_provenance(log, bad, run_id="run-2", at="2026-12-25T07:00:01Z")
    assert len(events) == 4 and log.count == 4
    assert verify_chain(tmp_path / "prov.jsonl").ok
    text = (tmp_path / "prov.jsonl").read_text(encoding="utf-8")
    assert "stage_succeeded" in text and "stage_abstained" in text and "PEDIGREE_INCONSISTENT" in text
    assert "S6" not in text and "het" not in text and "C1" not in text


def test_s02_report_shim() -> None:
    report = S02Report.from_dict({"permits": {"segregation": False, "mito": "n/a"}, "relatedness": [{"a": "S1", "b": "S2", "kinship": 0.0}, "skipped"]})
    assert report.permits == {"segregation": False, "mito": "n/a"} and report.relatedness == ({"a": "S1", "b": "S2", "kinship": 0.0},)
    for bad in ("x", {"permits": {"segregation": "maybe"}}, {"permits": "x"}, {"relatedness": 4}):
        with pytest.raises(S16InputError) as error:
            S02Report.from_dict(bad)
        assert error.value.code == "E_S02_TYPE"


def test_s03_handoff_shim() -> None:
    good = s03_handoff(run(syn_request()))
    assert isinstance(good, S03Handoff) and good.withhold_denovo_and_segregation is False and good.abstention_code is None
    assert good.origin["proband_origin"] == "inherited_maternal" and good.pedigree["n_persons"] == 9
    inconsistent = s03_handoff(run(EDGE_INPUT["mendelian_error"]))
    assert inconsistent.withhold_denovo_and_segregation is True and inconsistent.abstention_code == "PEDIGREE_INCONSISTENT"
    assert s03_handoff(run(EDGE_INPUT["invalid_pedigree"])).withhold_denovo_and_segregation is True
    assert s03_handoff(run(EDGE_INPUT["too_small"])).withhold_denovo_and_segregation is False


def test_s04_prefill_shim() -> None:
    item = s04_prefill(run(syn_request()), "1-100000-A-T")
    assert isinstance(item, S04Prefill) and (item.code, item.strength, item.points, item.ruleset) == ("PP1", "moderate", 3.2, "clingen-2024")
    assert item.pp4_coupled and item.human_confirmation_required and item.status == PREFILL_STATUS and item.citation is None and item.source == "S16"
    against = s04_prefill(run(EDGE_INPUT["nonsegregating_affected"]))
    assert against is not None and against.code == "BS4" and against.variant is None
    for name in ("too_small", "de_novo_trio", "mito_unsupported", "mendelian_error"):
        assert s04_prefill(run(EDGE_INPUT[name])) is None


def test_s05_next_evidence_shim() -> None:
    rows = s05_next_evidence(run(syn_request()), {"S5", "S3"})
    assert [r.kind for r in rows] == ["segregation", "segregation"] and rows[0].detail == "genotype relative S9"
    assert rows[0].gain == pytest.approx(0.1679, abs=1e-3)
    assert all(isinstance(r, S05NextEvidence) and r.source == "S16" and r.target_ranks == () for r in rows)
    parent_rows = s05_next_evidence(run(syn_request()), {"S9"})
    assert parent_rows[0].kind == "parental_genotypes"
    from_abstention = s05_next_evidence(run(EDGE_INPUT["too_small"]))
    assert from_abstention and all(r.gain is not None for r in from_abstention)
