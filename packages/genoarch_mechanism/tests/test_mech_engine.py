"""End-to-end tests of run_s06 on the SYNTHETIC replay fixtures: the worked example's scenarios, golden bytes, as-of, profiles, abstention paths."""

from __future__ import annotations

import copy
import json

import pytest
from genoarch_mechanism import CalibrationNotAdmissible, CalibrationTables, S06Input, S06Output, output_digest, run_s06, to_jsonable
from genoarch_mechanism.constants import RUO_NOTICE
from genoarch_mechanism.evaluate import e5_passes, e6_passes, e7_passes
from genoarch_mechanism.export import dump_json
from genoarch_mechanism.reference import load_json
from genoarch_prov import ProvenanceLog, read_events, verify_chain
from mech_helpers import EXAMPLES, audit_transport, family_of, gene_d_case, load_case, make_ctx, run, verdict_of
from mech_spec_extract import EXTRACT


def test_scenario_1_input_is_the_worked_examples_input():
    mine = load_case()
    theirs = EXTRACT["scenario_1_input"]
    for key in ("case_id", "as_of", "build", "phenotype", "operator_profile", "candidates", "params"):
        assert mine[key] == theirs[key], key


def test_scenario_1_golden_bytes():
    out = run(load_case())
    assert dump_json(to_jsonable(out)) == (EXAMPLES / "golden_scenario1.synthetic.json").read_text(encoding="utf-8")
    golden = S06Output.model_validate(json.loads((EXAMPLES / "golden_scenario1.synthetic.json").read_text(encoding="utf-8")))
    assert output_digest(out) == output_digest(golden)


def test_scenario_1_matches_the_worked_example_shape():
    out = run(load_case())
    example = EXTRACT["scenario_1_verdicts"]
    assert [v.gene for v in out.verdicts] == [v["gene"] for v in example]
    assert [v.verdict for v in out.verdicts] == [v["verdict"] for v in example]
    for mine, theirs in zip(out.verdicts, example):
        assert [a.code for a in mine.abstentions if a.code != "LICENCE_GATE"] == theirs["abstention_codes"]
        assert set(theirs["families"]) <= {f.name for f in mine.families}
    gene_a = verdict_of(out, "GENE_A")
    assert gene_a.llr == example[0]["llr"]  # 3.1, the example's own number
    for name, llr in (("expression", 1.1), ("network", 0.7), ("organism", 1.3)):
        assert family_of(gene_a, name).llr == llr == example[0]["families"][name]
    ledger = EXTRACT["scenario_1_risk_ledger"]
    assert out.risk_ledger.guarantee == ledger["guarantee"] and out.risk_ledger.alpha_spent is ledger["alpha_spent"] is None
    assert out.risk_ledger.stratum == ledger["stratum"] and out.risk_ledger.n_cal == ledger["n_cal"] and out.risk_ledger.stage == ledger["stage"]
    flags = EXTRACT["scenario_1_run_flags"]
    assert out.run_flags.licence_taint == flags["licence_taint"]
    blocked = {b.module: b.reason for b in out.run_flags.modules_blocked}
    for item in flags["modules_blocked"]:
        assert blocked[item["module"]] == item["reason"]  # the example's two blocks, wording included
    edges = EXTRACT["scenario_1_graph_edges"]
    assert {e.from_ for e in out.graph_edges} == {e["from"] for e in edges} == {"GENE_A"}
    assert {e["to"] for e in edges} <= {e.to for e in out.graph_edges}  # the example shows one edge; every concordant phenotype gets one here
    assert out.notice == RUO_NOTICE


def test_scenario_1_verdict_rules_hold_on_every_verdict():
    out = run(load_case())
    for v in out.verdicts:
        if v.verdict == "plausible":
            assert v.llr_ci80[0] > 0 and v.llr >= 1.3862943611198906  # LR at least 4
            assert len([f for f in v.families if f.llr is not None]) >= 2
            assert any(f.llr is not None and f.name != "network" for f in v.families)
        if v.verdict == "unassessable":
            assert any(a.code != "LICENCE_GATE" for a in v.abstentions)
    gene_c = verdict_of(out, "GENE_C")
    assert gene_c.verdict == "unassessable" and gene_c.abstentions[0].code == "IMPLAUSIBLE_WITHHELD" and gene_c.llr < 0
    assert out.risk_ledger.guarantee == "none" and out.risk_ledger.alpha_spent is None  # no implausible verdict, so nothing was spent


def test_neonatal_absence_is_not_counted():
    """Section 4.1: absence never counts for neonatal onset, so GENE_C's expression vote is 0, not the example's -0.9."""
    out = run(load_case())
    expr = family_of(verdict_of(out, "GENE_C"), "expression")
    assert expr.llr == 0.0 and expr.ci80 == (0.0, 0.0)
    assert any("absence" in (e.note or "") for e in expr.evidence)
    assert verdict_of(out, "GENE_C").llr == -0.9  # network -0.4 plus organism -0.5


def test_a_neonatal_case_would_count_absence_at_childhood_onset():
    out = run(gene_d_case())
    assert family_of(verdict_of(out, "GENE_D"), "expression").llr == -0.9


def test_implausible_needs_a_big_stratum_and_spends_alpha():
    out = run(gene_d_case())
    v = verdict_of(out, "GENE_D")
    assert v.verdict == "implausible" and v.llr < 0 and v.llr_ci80[1] < 0.5
    assert out.risk_ledger.model_dump(exclude_none=True) == {
        "stage": "S06",
        "alpha_spent": 0.05,
        "guarantee": "stratum",
        "stratum": "musculoskeletal",
        "n_cal": 140,
    }
    assert all(a.code == "LICENCE_GATE" for a in v.abstentions)


def test_implausible_is_withheld_in_a_small_stratum_with_the_table_wording():
    case = gene_d_case()
    case["phenotype"] = {"present": ["HP:0001250"], "absent": [], "onset": ["HP:0011463"]}  # nervous system, n 62
    v = verdict_of(run(case), "GENE_D")
    assert v.verdict == "unassessable" and [a.code for a in v.abstentions] == ["IMPLAUSIBLE_WITHHELD"]
    assert "this stratum has 62 calibration cases and an implausible verdict needs 100" in v.abstentions[0].message
    assert v.abstentions[0].resolves_with[0].quantity == 38


def test_tissue_not_covered_matches_scenario_2():
    case = load_case()
    case["tissue_override"] = {"uberon": ["SYNTH:TISSUE_X"]}
    out = run(case)
    example = EXTRACT["scenario_2_gene_a"]
    mine = verdict_of(out, "GENE_A")
    assert mine.verdict == example["verdict"] and mine.llr is None
    assert mine.abstentions[0].message == example["abstention"]["message"]
    assert [s.model_dump(exclude_none=True) for s in mine.abstentions[0].resolves_with] == example["abstention"]["resolves_with"]
    assert {v.gene: [a.code for a in v.abstentions] for v in out.verdicts} == {g: ["TISSUE_NOT_COVERED"] for g in ("GENE_A", "GENE_B", "GENE_C")}
    assert all(v.families == () for v in out.verdicts)
    assert out.affected.coverage_weight == {"GTEx": 0.0, "HPA": 0.0}
    assert out.risk_ledger.guarantee == "none"


def test_e6_tissue_not_covered_in_every_case():
    def run_case(i: int) -> list[str]:
        case = load_case()
        case["case_id"] = f"SYNTH-E6-{i:03d}"
        case["tissue_override"] = {"uberon": [f"SYNTH:TISSUE_{i}"]}
        return [a.code for v in run(case).verdicts for a in v.abstentions]

    check = e6_passes(run_case, cases=100)
    assert check.passed, check.detail


def test_e5_replay_is_identical():
    def once():
        out = run(load_case())
        return output_digest(out), [f"{r.name}:{r.version}:{r.release_date}:{r.pin_kind}" for r in out.resources]

    assert e5_passes(once).passed
    assert once()[0] == "d06a729c6c822c50f3de3fa3e51dab3de2b7ba8839d20cd8961cc3e83d272eaa"


def test_gene_order_does_not_change_a_gene_result():
    case = load_case()
    reordered = copy.deepcopy(case)
    reordered["candidates"].reverse()
    a, b = run(case), run(reordered)
    assert {v.gene: v.model_dump_json() for v in a.verdicts} == {v.gene: v.model_dump_json() for v in b.verdicts}


def test_prior_never_changes_the_evidence():
    case = load_case()
    base = output_digest(run(case))
    for prior in (0.99, 0.0001, None):
        other = copy.deepcopy(case)
        for cand in other["candidates"]:
            if prior is None:
                cand.pop("prior", None)
            else:
                cand["prior"] = prior
        assert output_digest(run(other)) == base


def test_profile_switch_enables_the_splice_predictor():
    case = load_case()
    case["operator_profile"] = "non_commercial_org"
    out = run(case)
    gene_b = verdict_of(out, "GENE_B")
    assert gene_b.verdict == "plausible" and family_of(gene_b, "variant_effect").llr == 1.5
    assert [a.code for a in gene_b.abstentions] == ["LICENCE_GATE", "LICENCE_GATE"]  # pangolin and splicevault fail closed
    assert {b.module for b in out.run_flags.modules_blocked} == {"gtex", "pangolin", "splicevault"}
    assert any(r.name == "SpliceAI" for r in out.resources)


def test_commercial_profile_never_calls_a_gated_module_e7():
    transport = audit_transport()
    out = run(load_case(), transport=transport)
    calls = [a for a in {"spliceai", "alphagenome", "pangolin", "splicevault"} if any(a in host for host in transport.hosts)]
    check = e7_passes(transport.hosts, [], [b.module for b in out.run_flags.modules_blocked])
    assert check.passed and calls == []
    assert set(transport.hosts) <= {"www.proteinatlas.org", "string-db.org", "www.alliancegenome.org", "api.genome.ucsc.edu"}


def test_as_of_selects_the_hpa_release_and_blocks_what_has_no_pin():
    case = load_case()
    case["as_of"] = "2025-12-31"
    transport = audit_transport()
    out = run(case, transport=transport)
    assert [r.version for r in out.resources if r.name == "HPA"] == ["25.0"]
    assert any(host == "v25.proteinatlas.org" for host in transport.hosts)  # `hosts` holds each request's parsed netloc: compare whole values
    blocked = {b.module: b.reason for b in out.run_flags.modules_blocked}
    assert blocked["alliance"].startswith("stage_denied") and blocked["gtex"].startswith("input_out_of_domain")
    assert family_of(verdict_of(out, "GENE_A"), "organism").llr is None


def test_without_as_of_gtex_runs():
    case = load_case()
    del case["as_of"]
    out = run(case)
    assert any(r.name == "GTEx" for r in out.resources) and "gtex" not in {b.module for b in out.run_flags.modules_blocked}


def test_params_change_the_decision():
    case = load_case()
    case["params"]["lr_plausible"] = 100
    gene_a = verdict_of(run(case), "GENE_A")
    assert gene_a.verdict == "unassessable" and gene_a.abstentions[0].code == "INCONCLUSIVE" and gene_a.llr == 3.1
    case = load_case()
    case["params"]["min_families"] = 4
    gene_a = verdict_of(run(case), "GENE_A")
    assert gene_a.verdict == "unassessable" and gene_a.abstentions[0].message.startswith("Fewer than four")


def test_a_gene_without_a_variant_still_runs():
    case = load_case()
    case["candidates"][0]["variants"] = []
    assert verdict_of(run(case), "GENE_A").verdict == "plausible"


def test_a_stack_is_required_above_the_correlation_limit():
    tables = CalibrationTables.model_validate(load_json(EXAMPLES / "reference" / "calibration.synthetic.json") | {"family_residual_correlation": 0.45})
    with pytest.raises(CalibrationNotAdmissible):
        run_s06(S06Input.model_validate(load_case()), make_ctx(tables=tables))


def test_grch37_blocks_the_conservation_tracks():
    case = load_case()
    case["build"] = "GRCh37"
    out = run(case)
    assert "ucsc" in {b.module for b in out.run_flags.modules_blocked}
    assert not any(e.source == "UCSC" for v in out.verdicts for f in v.families for e in f.evidence)


def test_provenance_events_back_every_evidence_item(tmp_path):
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    out = run(load_case(), prov=log)
    events = read_events(tmp_path / "prov.jsonl")
    assert verify_chain(tmp_path / "prov.jsonl").ok
    kinds = [e["kind"] for e in events]
    assert kinds[0] == "stage_started" and kinds[-1] == "stage_succeeded" and "resource_called" in kinds
    called = {e["seq"] for e in events if e["kind"] == "resource_called"}
    seqs = [e.prov for v in out.verdicts for f in v.families for e in f.evidence if e.prov is not None]
    assert seqs and set(seqs) <= called
    assert not any("spliceai" in str(e.get("activity")) for e in events)
    assert output_digest(out) != ""


def test_provenance_does_not_change_the_output(tmp_path):
    with_log = run(load_case(), prov=ProvenanceLog(tmp_path / "p.jsonl"))
    without = run(load_case())
    stripped = json.loads(json.dumps(to_jsonable(with_log)))
    for v in stripped["verdicts"]:
        for f in v["families"]:
            for e in f["evidence"]:
                e.pop("_prov", None)
    assert stripped == to_jsonable(without)


def test_class_d_values_are_never_persisted_when_the_switch_is_off():
    case = load_case()
    del case["as_of"]  # GTEx runs
    out = run(case, persist_class_d_derived=False)
    items = [e for v in out.verdicts for f in v.families for e in f.evidence if e.source == "GTEx"]
    assert items
    for item in items:
        assert item.persisted is False and item.value is None and item.payload_sha256


def test_the_output_validates_and_carries_the_notice():
    out = run(load_case())
    assert S06Output.model_validate(to_jsonable(out)) == out
    assert out.notice.startswith("Research use only")


def test_every_resource_has_a_class_and_the_taint_is_flagged():
    out = run(load_case())
    classes = {r.name: r.licence_class for r in out.resources}
    assert classes == {"Alliance": "B", "HPA": "C", "STRING": "B", "UCSC": "B"}
    assert out.run_flags.licence_taint == "CC-BY-SA-3.0"
    assert all(r.attribution_req for r in out.resources if r.licence_class in ("B", "C"))
