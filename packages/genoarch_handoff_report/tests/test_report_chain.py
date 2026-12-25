"""S05, S07 and S08 to the report: envelopes, the rank link, the disease link, hashes and the worked example (AD05, AD08, AD10, AD12, AD13, AD25 and
IF02-031)."""

import copy
import json
from pathlib import Path

import pytest
from genoarch_handoff_report import (
    DEFAULT_PICKS,
    HandoffRefusal,
    disease_fields,
    make_envelope,
    rank_link,
    s05_envelope,
    s06_envelope,
    s07_envelope,
    s08_envelope,
)
from genoarch_handoff_report.disease import s17_accepts_missing_disease
from genoarch_handoff_report.example import golden_text, run_example
from genoarch_omics.outputs import S07Output
from genoarch_reconcile.models_s05 import S05Output
from genoarch_report import assemble_or_refuse, sha_obj
from genoarch_report.model import Envelope
from genoarch_routing.contract import S08Output
from handoff_helpers import EXAMPLES, example_input


def parts():
    data = example_input()
    return data, S05Output.model_validate(data["s05_output"]), S07Output.model_validate(data["s07_output"]), S08Output.model_validate(data["s08_output"])


def test_the_worked_example_assembles_a_report_and_matches_the_golden_file():
    result = run_example(example_input())
    assert result["refusals"] == [] and result["report"]["verdict"]["status"] == "candidate"
    assert result["links"] == {"c1": 1, "c2": 2, "c3": 3}
    golden = (EXAMPLES / "worked_example.golden.txt").read_text(encoding="utf-8")
    assert golden_text(result) == golden and golden.startswith("SYNTHETIC, not a real person\n")
    assert run_example(example_input())["input_digest"] == result["input_digest"]  # byte-stable


def test_the_rank_link_is_one_to_one_and_never_guessed_from_order():
    data, s05, s07, _ = parts()
    from genoarch_omics.models import Candidate

    inputs = [Candidate.model_validate(c) for c in data["s07_candidates_in"]]
    assert rank_link(s07.candidates, s05.hypotheses, inputs=inputs) == {"c1": 1, "c2": 2, "c3": 3}
    assert rank_link(s07.candidates, s05.hypotheses, explicit={"c1": 1, "c2": 2, "c3": 3}) == {
        "c1": 1,
        "c2": 2,
        "c3": 3,
    }  # one gene per hypothesis: gene alone is enough
    for explicit in ({"c1": 2}, {"c1": 9}, {"c1": 1, "c2": 1}):  # wrong gene, unknown rank, two candidates on one rank
        with pytest.raises(HandoffRefusal) as caught:
            rank_link(s07.candidates, s05.hypotheses, explicit={**{"c1": 1, "c2": 2, "c3": 3}, **explicit})
        assert caught.value.code == "HR-RANK-LINK"
    twice = copy.deepcopy(data["s05_output"])
    twice["hypotheses"][1]["gene_symbol"] = "GENE_A"  # the gene is no longer unique: the join needs the variant, which is missing without inputs
    with pytest.raises(HandoffRefusal):
        rank_link(s07.candidates, S05Output.model_validate(twice).hypotheses)
    other = copy.deepcopy(data["s07_candidates_in"])
    other[0]["variant"] = "chr3:g.50000999G>A"  # a variant that no hypothesis holds
    with pytest.raises(HandoffRefusal):
        rank_link(s07.candidates, s05.hypotheses, inputs=[Candidate.model_validate(c) for c in other])


def test_a_candidate_without_a_rank_is_refused_by_the_adapter_and_by_the_report():
    data, s05, s07, _ = parts()
    with pytest.raises(HandoffRefusal):
        s07_envelope(s07, {"c1": 1, "c2": 2}, data["pin_lookup"])
    result = run_example(data)
    broken = copy.deepcopy(result["report_input"])
    s07_record = next(e for e in broken["envelopes"] if e["stage"] == "S07")
    s07_record["payload"]["candidates"][0]["rank"] = None
    s07_record.pop("output_hash")  # an edited record no longer matches its hash, which the report would name first
    _, refusals = assemble_or_refuse(broken)
    assert any("no rank link" in r.message for r in refusals)  # the rank link is what the adapter adds (IF02-049)


def test_the_envelopes_carry_the_report_hash_and_pass_the_report_model():
    data, s05, s07, s08 = parts()
    envelopes = [
        s05_envelope(s05, pins=[41]),
        s07_envelope(s07, {"c1": 1, "c2": 2, "c3": 3}, data["pin_lookup"], prov_events=[5001]),
        s08_envelope(s08, s05.gate),
    ]
    for envelope in envelopes:
        Envelope.model_validate(envelope)
        body = {k: v for k, v in envelope.items() if k != "output_hash"}
        assert envelope["output_hash"] == sha_obj(body) and envelope["output_hash"].startswith("sha256:")
        assert envelope["research_use_only"] is True
    assert envelopes[1]["pins"] == [63] and envelopes[1]["status"] == "SUCCEEDED" and envelopes[1]["abstentions"][0]["code"] == "S07-ABSTAIN-POWER"
    assert envelopes[2]["payload"]["stage_output_hash"] == data["s08_output"]["output_hash"]  # S08's own digest stays in the payload


def test_s08_cascade_must_agree_with_the_s05_gate():
    _, s05, _, s08 = parts()
    withheld = copy.deepcopy(s05.model_dump(mode="json"))
    withheld["gate"].update({"answered": False, "withheld_because": "below_threshold", "confidence": 0.3})
    with pytest.raises(HandoffRefusal) as caught:
        s08_envelope(s08, S05Output.model_validate(withheld).gate)
    assert caught.value.code == "HR-CASCADE-DISAGREE"


def test_a_denied_s08_output_becomes_an_envelope_with_a_denial_and_no_hash():
    _, s05, _, _ = parts()
    from genoarch_routing import common as rc

    denied = S08Output.model_validate(
        rc.seal(
            rc.envelope(
                "DENIED",
                cascade_status="ANSWERED",
                abstention={"reason": "consent_missing", "detail": "Consent is not on record.", "next_action": "record_consent"},
                knowledge_asof="2026-12-23",
            )
        )
    )
    envelope = s08_envelope(denied, s05.gate)
    assert envelope["status"] == "DENIED" and "output_hash" not in envelope and envelope["payload"]["denial"]["code"] == "GOV_ATTESTATION_REQUIRED"
    assert envelope["abstentions"] == []


def test_a_contradictory_or_incomplete_s05_gate_is_refused_before_the_report():
    _, s05, _, _ = parts()
    raw = s05.model_dump(mode="json")
    raw["gate"].update({"answered": True, "confidence": 0.2, "threshold": 0.78})
    with pytest.raises(HandoffRefusal) as caught:
        s05_envelope(S05Output.model_validate(raw))
    assert caught.value.code == "HR-GATE-CONTRADICTS"  # VER14 F09: the report package does not refuse this gate yet
    raw["gate"].update({"answered": False, "confidence": 0.2, "threshold": None, "withheld_because": "below_threshold"})
    with pytest.raises(HandoffRefusal) as caught:
        s05_envelope(S05Output.model_validate(raw))
    assert caught.value.code == "HR-GATE-FORM"


def test_an_abstained_s05_gate_gives_an_abstained_envelope():
    _, s05, _, _ = parts()
    raw = s05.model_dump(mode="json")
    raw["gate"].update({"answered": False, "confidence": 0.3, "withheld_because": "below_threshold"})
    assert s05_envelope(S05Output.model_validate(raw))["status"] == "ABSTAINED"


def test_s06_stage_status_comes_from_the_verdicts():
    verdicts = example_input()["s06_verdicts"]
    assert s06_envelope(verdicts)["status"] == "SUCCEEDED"
    assert s06_envelope([v for v in verdicts if v["verdict"] == "unassessable"])["status"] == "ABSTAINED"


def test_the_disease_link_is_never_invented():
    assert disease_fields("SYNTH:0001") == {"disease_id": "SYNTH:0001"}
    assert s17_accepts_missing_disease() is False  # the shipped report requires a string today (IF02-031, VER17 V17-IMP36-002)
    with pytest.raises(HandoffRefusal) as caught:
        disease_fields(None)
    assert caught.value.code == "HR-DISEASE-NONE"
    assert disease_fields(None, consumer_accepts_none=True) == {"disease_id": None, "disease_display": "no disease linked"}
    assert disease_fields(None, DEFAULT_PICKS.replace(no_disease_text="none on file"), consumer_accepts_none=True)["disease_display"] == "none on file"
    with pytest.raises(HandoffRefusal):  # the other pick: refuse even where the consumer could hold it
        disease_fields(None, DEFAULT_PICKS.replace(disease_none="refuse"), consumer_accepts_none=True)
    for bad in ("", "  ", 5):
        with pytest.raises(HandoffRefusal):
            disease_fields(bad)
    raw = example_input()["s05_output"]
    raw["hypotheses"][0]["disease_id"] = None
    with pytest.raises(HandoffRefusal):  # the S05 envelope does not fill the gap either
        s05_envelope(S05Output.model_validate(raw))
    assert s05_envelope(S05Output.model_validate(raw), consumer_accepts_none=True)["payload"]["hypotheses"][0]["disease_display"] == "no disease linked"


def test_an_observed_pin_is_refused_by_the_report_on_purpose():
    data = example_input()
    data["pin_rows"][1]["date_quality"] = "observed"
    result = run_example(data)
    assert result["report"] is None and {r["code"] for r in result["refusals"]} == {"S17-REFUSE-ASOF"}


def test_the_envelope_builder_refuses_what_the_report_model_refuses():
    with pytest.raises(HandoffRefusal):
        make_envelope("S05", "NOT_A_STATUS", {})
    assert "output_hash" not in make_envelope("S08", "DENIED", {"status": "DENIED"})
    assert "output_hash" in make_envelope("S08", "ABSTAINED", {"status": "ABSTAINED"})


def test_the_example_input_file_is_synthetic_and_unchanged_by_a_run():
    path = Path(EXAMPLES / "worked_example.input.synthetic.json")
    before = path.read_bytes()
    run_example(json.loads(before))
    assert path.read_bytes() == before and json.loads(before)["synthetic_notice"] == "SYNTHETIC, not a real person"


def test_a_gene_shared_by_two_hypotheses_is_refused_for_the_gene_join_alone_and_resolved_by_the_variant():
    """Review VER18: the refusal must come from the ambiguous gene join itself and not from a second candidate that has no hypothesis."""
    from genoarch_omics.models import Candidate

    data, s05, s07, _ = parts()
    twice = copy.deepcopy(data["s05_output"])
    twice["hypotheses"][1]["gene_symbol"] = twice["hypotheses"][0]["gene_symbol"]
    hypotheses = S05Output.model_validate(twice).hypotheses
    one = [s07.candidates[0]]
    assert one[0].id == "c1" and one[0].gene_symbol == hypotheses[0].gene_symbol == hypotheses[1].gene_symbol
    with pytest.raises(HandoffRefusal) as caught:
        rank_link(one, hypotheses)
    assert caught.value.code == "HR-RANK-LINK"
    inputs = [Candidate.model_validate(c) for c in data["s07_candidates_in"]]
    assert rank_link(one, hypotheses, inputs=inputs) == {"c1": 1}


def test_two_candidates_on_one_rank_and_a_repeated_candidate_id_are_refused_by_their_own_checks():
    """Review VER18: two checks of rank_link (one rank per candidate, one candidate id once) were never reached by a test, because the earlier case
    `{"c1": 1, "c2": 1}` is stopped by the gene check of the explicit map."""
    _, s05, s07, _ = parts()
    gene = s05.hypotheses[0].gene_symbol
    same_gene = [{"id": "c1", "gene_symbol": gene}, {"id": "c1b", "gene_symbol": gene}]
    with pytest.raises(HandoffRefusal) as caught:
        rank_link(same_gene, s05.hypotheses, explicit={"c1": 1, "c1b": 1})  # both genes fit rank 1: only the uniqueness check can refuse
    assert caught.value.code == "HR-RANK-LINK"
    repeated = [{"id": "c1", "gene_symbol": gene}, {"id": "c1", "gene_symbol": gene}]
    with pytest.raises(HandoffRefusal) as caught:
        rank_link(repeated, s05.hypotheses, explicit={"c1": 1})
    assert caught.value.code == "HR-RANK-LINK"
    assert rank_link(same_gene[:1], s05.hypotheses, explicit={"c1": 1}) == {"c1": 1}  # the same call with one candidate is accepted
