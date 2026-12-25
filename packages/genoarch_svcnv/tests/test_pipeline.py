"""The step end to end: the spec's worked example, the multi-caller example, every abstention, the licence gate, the as-of rule and the input contract."""

import copy
import json
import os
import re
from dataclasses import replace

import pytest
from genoarch_schema import StageResult, canonical_json
from genoarch_svcnv import InputError, S20Input, analyse, to_platform
from genoarch_svcnv.constants import RUBRIC_SENTENCE
from genoarch_svcnv.dosage import load_dosage_snapshot
from genoarch_svcnv.envelope import to_stage_result
from genoarch_svcnv.example import run_example
from genoarch_svcnv.genes import GeneTable
from genoarch_svcnv.licence import licence_gate

from ._helpers import EXAMPLES, bundle, row, spec_example, vcf

UPDATE = os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1"
MAILISH = "someone" + chr(64) + "invalid" + chr(46) + "test"  # built at run time: no address is written in this file


def dump(output) -> str:
    return json.dumps(output, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def by_id(output):
    return {e["id"]: e for e in output["events"]}


def variant(files=None, **changes):
    """The worked-example bundle with a changed input dictionary and (optionally) other file texts; returns the output."""
    b = bundle()
    raw = copy.deepcopy(b.raw_input)
    raw.update(changes)
    inp = S20Input.from_dict(raw)
    return analyse(inp, files if files is not None else b.files, genes=b.genes, dosage=b.dosage, frequency=b.frequency, recurrent=b.recurrent)


@pytest.mark.parametrize(
    "name, golden", [("case.synthetic.json", "golden_worked_example.json"), ("case_multicaller.synthetic.json", "golden_multicaller.json")]
)
def test_golden_outputs(name, golden):
    text = dump(run_example(bundle(name)))
    path = EXAMPLES / golden
    if UPDATE:
        path.write_text(text, encoding="utf-8")
    assert text == path.read_text(encoding="utf-8")


def test_the_worked_example_matches_the_spec_example_file():
    mine, spec = run_example(bundle()), spec_example()["output"]
    assert [e["id"] for e in mine["events"]] == [e["id"] for e in spec["events"]]
    e1, e2, inv, mt = mine["events"]
    s1, s2, sinv, smt = spec["events"]
    assert e1["cnv"]["points"] == s1["cnv"]["points"] and e1["cnv"]["tier_rubric"] == "P" and e1["cnv"]["codes"] == s1["cnv"]["codes"]
    assert (
        e1["cnv"]["flags"] == s1["cnv"]["flags"]
        and e1["cnv"]["sections"] == s1["cnv"]["sections"]
        and {k: e1["cnv"]["call"][k] for k in s1["cnv"]["call"]} == s1["cnv"]["call"]
    )
    assert e1["cnv"]["points_to"]["need"] == s1["cnv"]["points_to"]["need"] and [x["code"] for x in e1["cnv"]["suggested_evidence"]] == ["5A", "PM3"]
    assert (e1["type"], e1["size"], e1["ci"], e1["origin"]) == (s1["type"], s1["size"], s1["ci"], s1["origin"])
    assert [(g["symbol"], g["part"]) for g in e1["genes"]] == [(g["symbol"], g["part"]) for g in s1["genes"]]
    assert e1["freq"]["state"] == s1["freq"]["state"] and e1["freq"]["matches"] == s1["freq"]["matches"]
    assert {k: e1["dosage"][k] for k in ("GENE_A", "GENE_C")}["GENE_A"]["hi"] == s1["dosage"]["GENE_A"]["hi"] and e1["dosage"]["GENE_C"]["hi"] == s1["dosage"][
        "GENE_C"
    ]["hi"]
    assert e1["dosage"]["snapshot"] == s1["dosage"]["snapshot"]
    assert e2["cnv"]["points"]["auto"] == 30 and e2["cnv"]["points"]["range"] == s2["cnv"]["points"]["range"] and e2["cnv"]["tier_rubric"] is None
    assert e2["cnv"]["tier_range"] == s2["cnv"]["tier_range"] and e2["cnv"]["tier_stable"] is False and e2["cnv"]["call"] == s2["cnv"]["call"]
    assert [(g["symbol"], g["part"]) for g in e2["genes"]] == [(g["symbol"], g["part"]) for g in s2["genes"]] and e2["genes"][0][
        "last_exon_only_at_nominal"
    ] is True
    assert inv["cnv"] is None and [(g["symbol"], g["part"]) for g in inv["genes"]] == [("GENE_F", "breakpoint_intragenic")]
    assert mt["cnv"] is None and mt["route"] == smt["route"] == "step4_mtdna" and mt["genes"] == []


def test_the_worked_example_abstentions_qc_ranking_and_handoffs_match_the_spec():
    mine, spec = run_example(bundle()), spec_example()["output"]
    assert mine["verdict"] == spec["verdict"] == "partial"
    assert [(a["event"], a["code"], a["reason"], a["message"]) for a in mine["abstentions"]] == [
        (a["event"], a["code"], a["reason"], a["message"]) for a in spec["abstentions"]
    ]
    build, sbuild = mine["qc"]["build"], spec["qc"]["build"]
    assert (build["determined"], build["source"], build["verified"], build["tier_cap"]) == (
        sbuild["determined"],
        sbuild["source"],
        sbuild["verified"],
        sbuild["tier_cap"],
    )
    assert mine["qc"]["counts"] == spec["qc"]["counts"]
    assert {c["metric"]: (c["state"], c.get("value")) for c in mine["qc"]["checks"]} == {"sex_copy_state": ("ok", 0), "sv_burden": ("unreferenced", 4)}
    assert [(s["event"], s["rank"], s["score"], s["why"]) for s in mine["shortlist"]] == [
        (s["event"], s["rank"], s["score"], s["why"]) for s in spec["shortlist"]
    ]
    assert mine["gene_alleles"] == spec["gene_alleles"]
    assert mine["handoffs"]["to_step4"] == spec["handoffs"]["to_step4"] and mine["handoffs"]["to_S03"][0]["variant"] == "3-1130500-G-A"
    assert mine["handoffs"]["to_S03"][0]["relabel"] == "ar_comp_het" and mine["handoffs"]["to_S03"][0]["flag"] == "hemizygous_in_deletion"
    ledger, sledger = mine["risk_ledger"], spec["risk_ledger"]
    assert (ledger["stage"], ledger["alpha_spent"], ledger["guarantee"], ledger["n_cal"]) == (
        sledger["stage"],
        sledger["alpha_spent"],
        sledger["guarantee"],
        sledger["n_cal"],
    )
    wanted = {(e["from"], e["to"], e["type"]) for e in spec["graph_edges"]}
    assert wanted <= {(e["from"], e["to"], e["type"]) for e in mine["graph_edges"]}
    assert mine["resources"][0]["version"] == spec["resources"][0]["version"] and mine["resources"][0]["released"] == spec["resources"][0]["released"]
    assert mine["resources"][1]["version"] == spec["resources"][1]["version"]


def test_label_notice_and_limits_are_always_present():
    out = run_example(bundle())
    assert out["label"] == "research triage" and "Research use only" in out["notice"] and out["limits"]
    assert all(e["cnv"]["call"]["p_calibrated"] is None for e in out["events"] if e["cnv"])
    shown = [e["cnv"]["call"] for e in out["events"] if e["cnv"] and e["cnv"]["tier_rubric"]]
    held = [e["cnv"]["call"] for e in out["events"] if e["cnv"] and not e["cnv"]["tier_rubric"]]
    assert shown and held and all(c["statement"] == RUBRIC_SENTENCE and c["status"] == "rubric_only" for c in shown)
    assert all("statement" not in c and c["status"] == "withheld" for c in held)
    assert "diagnos" not in json.dumps({k: v for k, v in out.items() if k != "notice"}).lower().replace("not a diagnosis", "")


def test_output_is_canonical_json_and_replays_byte_identically():
    out = run_example(bundle())
    assert canonical_json(out) == canonical_json(run_example(bundle()))
    assert not re.search(r"[\w.+-]+" + chr(64) + r"[\w-]+\.[a-z]{2,}", json.dumps(out), re.I)


def test_multicaller_example_merges_flags_and_scores():
    out = run_example(bundle("case_multicaller.synthetic.json"))
    events = by_id(out)
    assert events["sv-3-1000000-1180000-DEL"]["callers"] == ["caller_one", "caller_two"] and len(events["sv-3-1000000-1180000-DEL"]["evidence"]) > 10
    chr9 = events["sv-9-300501-419600-DEL"]
    assert chr9["freq"]["state"] == "COMMON" and chr9["flags"] == ["recurrent_region"] and chr9["recurrent_regions"][0]["region_id"] == "SYN_REC2"
    assert chr9["cnv"]["codes"] == ["1B", "3A", "4O"] and chr9["cnv"]["tier_rubric"] == "B" and chr9["cnv"]["points"]["total"] == -160
    assert out["qc"]["counts"] == {"records": 7, "sv": 4, "cnv": 3, "dropped": 0}
    assert {r["name"] for r in out["resources"]} >= {"recurrent-region table", "frequency table (synthetic_gnomad_sv_replay (SYNTHETIC))"}
    assert "SV|inv|no_class" in {s["stratum"] for s in out["risk_ledger"]["strata"]}


def test_build_header_lengths_decide_the_build():
    ok = vcf(row(), extra="##contig=<ID=3,length=198295559>\n")  # GRCh38 chromosome 3
    out = variant(files={"synthetic_sv.vcf": ok})
    assert out["qc"]["build"]["determined"] == "GRCh38" and out["qc"]["build"]["verified"] is False and "agree" in out["qc"]["build"]["source"]
    wrong = vcf(row(), extra="##contig=<ID=3,length=198022430>\n")  # GRCh37 length against a GRCh38 declaration
    out = variant(files={"synthetic_sv.vcf": wrong})
    assert out["verdict"] == "abstained" and out["events"] == [] and out["abstentions"][0]["code"] == "BUILD_UNDETERMINED"
    assert "disagree" in out["abstentions"][0]["message"] and out["abstentions"][0]["reason"] == "input_out_of_domain"
    chm13 = vcf(row(), extra="##contig=<ID=3,length=201105948>\n")
    assert "CHM13" in variant(files={"synthetic_sv.vcf": chm13})["abstentions"][0]["message"]


def test_as_of_picks_the_newest_snapshot_not_later_and_refuses_before_the_first():
    b = bundle()
    text = (EXAMPLES / "synthetic_dosage_snapshot.tsv").read_text(encoding="utf-8")
    later = load_dosage_snapshot(
        text.replace("GENE_A\t9000001\t3p26.1\tchr3:1050001-1070000\t3", "GENE_A\t9000001\t3p26.1\tchr3:1050001-1070000\t0"),
        version="v-later",
        released="2026-12-20",
        synthetic=True,
    )
    inp = b.inp
    pick_old = analyse(replace(inp, as_of="2026-12-10"), b.files, genes=b.genes, dosage=[b.dosage[0], later])
    pick_new = analyse(replace(inp, as_of="2026-12-23"), b.files, genes=b.genes, dosage=[b.dosage[0], later])
    assert (
        by_id(pick_old)["sv-3-1000000-1180000-DEL"]["cnv"]["tier_rubric"] == "P" and by_id(pick_new)["sv-3-1000000-1180000-DEL"]["cnv"]["tier_rubric"] == "VUS"
    )
    refused = analyse(replace(inp, as_of="2026-11-30"), b.files, genes=b.genes, dosage=b.dosage)
    assert refused["verdict"] == "abstained" and refused["abstentions"][0]["code"] == "ASOF_UNSATISFIABLE" and refused["events"] == []
    assert "2026-11-30" in refused["abstentions"][0]["message"]


def test_licence_gate_refuses_an_uncleared_resource_and_accepts_a_recorded_decision():
    b = bundle()
    real = load_dosage_snapshot((EXAMPLES / "synthetic_dosage_snapshot.tsv").read_text(encoding="utf-8"), version="v1", released="2026-12-01", synthetic=False)
    denied = analyse(b.inp, b.files, genes=b.genes, dosage=real)
    assert (
        denied["verdict"] == "abstained"
        and denied["abstentions"][0]["code"] == "LICENCE_DENIED"
        and "clingen_dosage was not used" in denied["abstentions"][0]["message"]
    )
    assert denied["abstentions"][0]["reason"] == "licence_forbids" and denied["events"] == []
    allowed = analyse(replace(b.inp, decisions={"clingen_dosage": "D-S20-1"}), b.files, genes=b.genes, dosage=real)
    assert allowed["verdict"] == "partial" and allowed["events"] and allowed["resources"][0]["name"] == "dosage snapshot"


@pytest.mark.parametrize("label", ["refused", "no", "denied by counsel", "false", "D-S20-2"])
def test_only_the_decision_named_in_the_policy_opens_the_gate(label):
    """A label that is not the policy row's own decision (a refusal, or another resource's decision) leaves the gate shut."""
    assert licence_gate("clingen_dosage", {"clingen_dosage": label}).allowed is False
    assert licence_gate("clingen_dosage", {"clingen_dosage": "D-S20-1"}).allowed is True
    assert licence_gate("clingen_dosage", {}).allowed is False and licence_gate("clingen_dosage", None).allowed is False


def test_a_resource_whose_policy_row_names_no_decision_cannot_be_opened_by_a_label():
    assert licence_gate("mane_genes", {"mane_genes": "D-S20-1"}).allowed is False and licence_gate("dgv", {"dgv": "anything"}).allowed is False
    assert licence_gate("strchive", None).allowed is True  # usable without a decision (data CC BY 4.0)
    assert licence_gate("synthetic_dosage", None).allowed is True


def test_an_empty_gene_table_is_an_input_error_not_a_score():
    """Without a gene model every event would read as "no protein-coding gene" and drop to VUS; the run stops instead."""
    b = bundle()
    assert analyse(b.inp, b.files, genes=b.genes, dosage=b.dosage)["events"]
    with pytest.raises(InputError, match="gene table"):
        analyse(b.inp, b.files, genes=GeneTable([], resource_id="synthetic_genes"), dosage=b.dosage)


def test_a_refused_frequency_table_is_skipped_and_reported():
    b = bundle("case_multicaller.synthetic.json")
    b.frequency.resource_id = "gnomad_sv"
    out = analyse(b.inp, b.files, genes=b.genes, dosage=b.dosage, frequency=b.frequency, recurrent=b.recurrent)
    assert out["abstentions"][0]["code"] == "LICENCE_DENIED" and out["events"] and all(e["freq"]["state"] == "NOT_QUERIED" for e in out["events"])


def test_x_and_y_events_need_resolved_sex():
    x_vcf = vcf(row(chrom="X", pos=500000, info="SVTYPE=DEL;END=520100;SVLEN=-20100", gts="0/1\t0/0\t0/0"))
    unresolved = variant(files={"synthetic_sv.vcf": x_vcf}, sex={"declared": "F", "inferred": "M", "state": "conflict"})
    assert [a["code"] for a in unresolved["abstentions"]] == ["SEX_UNRESOLVED"] and unresolved["events"][0]["cnv"] is None
    assert unresolved["qc"]["checks"][0] == {"metric": "sex_copy_state", "value": 1, "state": "unresolved"}
    resolved = variant(files={"synthetic_sv.vcf": x_vcf})
    assert resolved["abstentions"] == [] and resolved["events"][0]["cnv"]["tier_rubric"] in ("VUS", "P", "LP") and resolved["verdict"] == "complete"


def test_complete_verdict_needs_no_abstention_no_drop_and_every_file_built():
    clean = variant(files={"synthetic_sv.vcf": vcf(row(), row(pos=2000000, info="SVTYPE=DEL;END=2090000", vid="b"))}, pedigree={})
    assert clean["verdict"] == "complete" and clean["abstentions"] == [] and [e["cnv"]["tier_rubric"] for e in clean["events"]] == ["P", "VUS"]
    assert clean["qc"]["counts"]["dropped"] == 0 and all(c["state"] != "not_built" for c in clean["qc"]["checks"])


def test_dropped_records_and_unbuilt_kinds_make_the_verdict_partial_and_are_reported():
    b = bundle()
    text = vcf(row(), row(pos=5, filt="q10", vid="b"))
    out = variant(files={"synthetic_sv.vcf": text})
    assert out["verdict"] == "partial" and out["qc"]["counts"]["dropped"] == 1
    assert {"metric": "dropped:FILTER_NOT_PASS", "file": "synthetic_sv.vcf", "value": 1, "state": "records_dropped"} in out["qc"]["checks"]
    raw = copy.deepcopy(b.raw_input)
    raw["files"].append({"kind": "eh_json", "name": "calls.json"})
    inp = S20Input.from_dict(raw)
    out = analyse(inp, {**b.files, "calls.json": "{}"}, genes=b.genes, dosage=b.dosage)
    assert {"metric": "file_kind:eh_json", "file": "calls.json", "value": None, "state": "not_built"} in out["qc"]["checks"] and out["repeats"] == []


def test_nothing_usable_is_partial_not_complete():
    # VER11-013: nothing usable used to return "partial" with no reason; it now abstains with a reason (still never "complete"; see test_no_calls_abstains.py)
    out = variant(files={"synthetic_sv.vcf": vcf(row(filt="q10"))})
    assert out["events"] == [] and out["verdict"] == "abstained" and out["verdict"] != "complete" and out["shortlist"] == []
    assert [a["code"] for a in out["abstentions"]] == ["NO_CALLS"]


def test_breakend_pair_becomes_one_complex_event():
    a = row(alt="N[3:3205000[", info="SVTYPE=BND;MATEID=b", vid="a", pos=3000000)
    b = row(pos=3205000, alt="]3:3000000]N", info="SVTYPE=BND;MATEID=a", vid="b")
    out = variant(files={"synthetic_sv.vcf": vcf(a, b)})
    event = out["events"][0]
    assert event["id"] == "sv-3-3000000-3205000-BND" and event["cnv"] is None and event["flags"] == ["balanced_or_complex"]
    assert out["abstentions"][0]["code"] == "COMPLEX_REARRANGEMENT" and [(g["symbol"], g["part"]) for g in event["genes"]] == [
        ("GENE_F", "breakpoint_intragenic")
    ]
    assert {"metric": "breakend_pairs", "file": "synthetic_sv.vcf", "value": 1, "state": "ok"} in out["qc"]["checks"]


def test_duplications_carry_the_tandem_flag_and_a_rubric_class():
    out = variant(files={"synthetic_sv.vcf": vcf(row(alt="<DUP>", info="SVTYPE=DUP;END=1180000;SVLEN=180000"))}, pedigree={})
    event = out["events"][0]
    assert (
        "tandem_vs_insertional_unresolved" in event["flags"]
        and event["stratum"] == "CNV|gain|rubric"
        and event["cnv"]["tier_rubric"] in ("VUS", "LB", "LP", "P", "B")
    )


def test_user_evidence_is_applied_clipped_and_unknown_events_are_reported():
    item = {"event": "sv-5-2000000-2090000-DEL", "code": "5A", "points": 100, "citation": "synthetic worked example, entered by a person"}
    ghost = {"event": "sv-9-1-100-DEL", "code": "5A", "points": 10, "citation": "no such event"}
    out = variant(user_evidence=[item, ghost])
    e2 = by_id(out)["sv-5-2000000-2090000-DEL"]
    assert e2["cnv"]["points"]["user"] == 45 and e2["cnv"]["clipped_user_codes"] == ["5A"] and e2["cnv"]["points"]["range"] == [75, 135]
    assert any(i["kind"] == "user_evidence" and i["points"] == 100 and i["status"] == "human_entered" for i in e2["evidence"])
    assert {"metric": "user_evidence_unknown_event", "value": 1, "state": "not_applied"} in out["qc"]["checks"]


def test_every_abstention_converts_to_the_platform_shape():
    from genoarch_svcnv import CODE_REASONS, make_abstention

    fields = {
        "TIER_UNSTABLE": {"tiers": ["VUS", "LP"], "lo": 30, "hi": 90},
        "LICENCE_DENIED": {"resource": "clingen_dosage", "reason": "not cleared"},
        "BUILD_UNDETERMINED": {"reason": "no contig lengths"},
        "ASOF_UNSATISFIABLE": {"as_of": "2026-01-01"},
    }
    for code, (reason, _) in CODE_REASONS.items():
        item = make_abstention(code, event="sv-3-1-100-DEL" if code == "TIER_UNSTABLE" else None, **fields.get(code, {}))
        converted = to_platform(item)
        assert item["reason"] == reason and item["message"].strip() and item["resolves_with"]
        if code == "LICENCE_DENIED":
            assert converted.denial is not None and converted.abstention is None
        else:
            assert converted.abstention.code == code and converted.abstention.reason.value == reason and converted.denial is None
    assert make_abstention("TIER_UNSTABLE", tiers=["VUS", "LP"], lo=30, hi=90)["message"].endswith("Points range from 0.30 to 0.90.")
    assert "-0.05" in make_abstention("TIER_UNSTABLE", tiers=["B", "VUS"], lo=-5, hi=60)["message"]
    with pytest.raises(ValueError):
        make_abstention("NOT_A_CODE")


def test_every_abstention_of_the_shipped_examples_converts():
    seen = set()
    for out in (run_example(bundle()), run_example(bundle("case_multicaller.synthetic.json"))):
        for item in out["abstentions"]:
            seen.add(item["code"])
            assert to_platform(item).abstention.code == item["code"]
    assert seen == {"TIER_UNSTABLE", "COMPLEX_REARRANGEMENT"}


def test_stage_envelope_payload_and_abstention():
    b = bundle()
    result = to_stage_result(run_example(b), b.raw_input)
    assert isinstance(result, StageResult) and result.payload is not None and result.abstention is None and result.verify_output_hash()
    refused = analyse(replace(b.inp, as_of="2026-11-30"), b.files, genes=b.genes, dosage=b.dosage)
    envelope = to_stage_result(refused, b.raw_input)
    assert envelope.payload is None and envelope.abstention.code == "ASOF_UNSATISFIABLE" and envelope.verify_output_hash()
    real = load_dosage_snapshot((EXAMPLES / "synthetic_dosage_snapshot.tsv").read_text(encoding="utf-8"), version="v1", released="2026-12-01", synthetic=False)
    with pytest.raises(ValueError):
        to_stage_result(analyse(b.inp, b.files, genes=b.genes, dosage=real), b.raw_input)


@pytest.mark.parametrize(
    "change",
    [
        {"extra": 1},
        {"case_id": "x"},
        {"case_id": MAILISH},
        {"case_id": None},
        {"build": "CHM13"},
        {"as_of": "2026-1-1"},
        {"files": []},
        {"files": [{"kind": "bam", "name": "a"}]},
        {"files": [{"kind": "sv_vcf", "name": "a"}, {"kind": "sv_vcf", "name": "a"}]},
        {"files": [{"kind": "sv_vcf"}]},
        {"sex": {"declared": "F", "extra": 1}},
        {"pedigree": {"sibling": "S1"}},
        {"pedigree": {"proband": ""}},
        {"phenotype": ["HP:1"]},
        {"gene_posteriors": {"GENE_A": 1.0}},
        {"gene_posteriors": {"GENE_A": 0}},
        {"gene_posteriors": {"GENE A": 0.5}},
        {"gene_posteriors": {"GENE_A": True}},
        {"small_variant_models": {"ar_hom": 3}},
        {"user_evidence": [{"event": "sv-3-1-100-DEL", "code": "5A", "points": 10}]},
        {"user_evidence": [{"event": "bad", "code": "5A", "points": 10, "citation": "c"}]},
        {"user_evidence": [{"event": "sv-3-1-100-DEL", "code": "9Z", "points": 10, "citation": "c"}]},
        {"user_evidence": [{"event": "sv-3-1-100-DEL", "code": "5A", "points": 0.5, "citation": "c"}]},
        {"user_evidence": [{"event": "sv-3-1-100-DEL", "code": "5A", "points": 10, "citation": ""}]},
        {"user_evidence": [{"event": "sv-3-1-100-DEL", "code": "5A", "points": 10, "citation": "mail me at " + MAILISH}]},
        {"params": {"overlap_min": 0}},
        {"params": {"overlap_min": True}},
        {"params": {"ruleset": "other"}},
        {"params": {"pass_only": "yes"}},
        {"params": {"bogus": 1}},
        {"caller_names": {"a": 1}},
        {"decisions": {"x": ""}},
    ],
)
def test_input_contract_refuses_bad_fields(change):
    raw = copy.deepcopy(bundle().raw_input)
    raw.update(change)
    with pytest.raises(InputError) as info:
        S20Input.from_dict(raw)
    assert MAILISH not in str(info.value)


def test_input_must_be_an_object_and_files_must_have_texts_and_labels():
    with pytest.raises(InputError):
        S20Input.from_dict([])
    b = bundle()
    with pytest.raises(InputError):
        analyse(b.inp, {}, genes=b.genes, dosage=b.dosage)
    with pytest.raises(InputError):
        analyse(replace(b.inp, caller_names={"synthetic_sv.vcf": "bad label!"}), b.files, genes=b.genes, dosage=b.dosage)
    twice = replace(b.inp, files=(("sv_vcf", "a.vcf"), ("sv_vcf", "b.vcf")), caller_names={"a.vcf": "same", "b.vcf": "same"})
    with pytest.raises(InputError):
        analyse(twice, {"a.vcf": b.files["synthetic_sv.vcf"], "b.vcf": b.files["synthetic_sv.vcf"]}, genes=b.genes, dosage=b.dosage)
    with pytest.raises(InputError):
        analyse(b.inp, b.files, genes=b.genes, dosage=[])


def test_sex_shim_resolution():
    from genoarch_svcnv import S02Sex

    assert S02Sex("F", "F", "consistent").resolved() == "F" and S02Sex(None, "M", "consistent").resolved() == "M"
    assert (
        S02Sex("F", "M", "conflict").resolved() is None
        and S02Sex("X", None, "consistent").resolved() is None
        and S02Sex(None, None, "unresolved").resolved() is None
    )
