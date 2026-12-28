"""End to end: the worked example and its golden file, determinism (AT5), the S09 worked example rebuilt, the SB9 fixtures compared, the output contract
(executable rules and the JSON Schema), provenance, the platform envelope, resources and licence taint (AT6)."""

import copy
import json
import os

import pytest
from genoarch_prov import ProvenanceLog, load_verified
from genoarch_resources import LicenceClass
from genoarch_schema import StageStatus
from genoarch_target import __version__
from genoarch_target.assess import assess_bundle, assess_case, assess_target
from genoarch_target.cli import dump, main, summary_lines
from genoarch_target.contract import ContractViolation, assert_valid, check_output
from genoarch_target.models import CaseBundle, EvidenceRowIn, PhasingIn, S09Input
from genoarch_target.resources import check_egress, class_of, persistable, resource, store_manifest, taint_findings
from genoarch_target.run_record import downstream_plan, output_digest, record_provenance, to_stage_result

from ._helpers import AS_OF, EXAMPLES, RUN_UTC, bundle, bundle_dict, load, make_slice, sb9


def outputs():
    return [a.output for a in assess_bundle(bundle())]


def by_gene(items, symbol):
    return next(o for o in items if o["target"]["gene"]["symbol"] == symbol)


# ---- the golden file and determinism --------------------------------------------------------------------------------------------------------


def test_the_golden_file_matches_the_cli_output_byte_for_byte():
    golden = EXAMPLES / "golden_output.json"
    text = dump(outputs())
    if os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1":
        golden.write_text(text, encoding="utf-8")
    assert golden.read_text(encoding="utf-8") == text


def test_at5_two_runs_are_byte_identical_and_the_output_does_not_depend_on_input_order():
    first, second = dump(outputs()), dump(outputs())
    assert first == second
    raw = bundle_dict()
    raw["input"]["targets"] = list(reversed(raw["input"]["targets"]))
    reversed_run = {o["target"]["gene"]["symbol"]: o for o in (a.output for a in assess_bundle(CaseBundle.model_validate(raw)))}
    assert all(json.dumps(reversed_run[s], sort_keys=True) == json.dumps(by_gene(outputs(), s), sort_keys=True) for s in reversed_run)


def test_the_cli_prints_a_summary_and_writes_the_golden_form(tmp_path, capsys):
    target = tmp_path / "out.json"
    assert main(["run", str(EXAMPLES / "worked_example.synthetic.json"), "--out", str(target)]) == 0
    printed = capsys.readouterr().out
    assert "GENE_C" in printed and "Research use only; not a treatment recommendation." in printed
    assert target.read_text(encoding="utf-8") == (EXAMPLES / "golden_output.json").read_text(encoding="utf-8")
    assert len(summary_lines(outputs())) == 4


def test_the_example_input_carries_a_synthetic_header_and_every_output_carries_the_notice():
    raw = bundle_dict()
    assert raw["_label"].startswith("SYNTHETIC")
    assert all("Research use only" in o["notice"]["text"] if isinstance(o["notice"], dict) else "Research use only" in o["notice"] for o in outputs())
    with pytest.raises(ValueError):
        CaseBundle.model_validate({**raw, "_label": "an ordinary label"})


def test_the_example_covers_proceed_flags_hold_and_a_tier_three_conflict():
    got = {o["target"]["gene"]["symbol"]: (o["decision"], o["abstentions"][0]["code"] if o["abstentions"] else None) for o in outputs()}
    assert got == {
        "GENE_C": ("proceed_with_flags", None),
        "GENE_D": ("proceed_with_flags", None),
        "GENE_A": ("abstain", "VALIDITY_CONFLICT"),
        "GENE_B": ("abstain", "MECHANISM_CONFLICT"),
    }


# ---- the S09 worked example, rebuilt from its input -----------------------------------------------------------------------------------------


def s09_example():
    raw = load("s09/S09_worked_example.synthetic.json")
    case = S09Input.model_validate(raw["input"])
    return case, raw["outputs"]


def test_s09_gene_a_is_a_curated_gof_with_allele_selective_reduction_supported_and_total_reduction_not_applicable():
    case, expected = s09_example()
    target = case.targets[0]
    # the spec example output says the mutant allele is distinguishable but its input has no S03 field for it: the fact comes from the S03 integration shim
    target = target.model_copy(update={"upstream": target.upstream.model_copy(update={"s03_phasing": PhasingIn(mutant_allele_distinguishable=True)})})
    rows = [EvidenceRowIn(datasource="gene2phenotype", asserted=["GoF"]), EvidenceRowIn(datasource="impc", species="mouse", asserted=["LoF"])]
    ot = make_slice(lof_oe_upper=0.31, evidence_rows=rows, is_essential=False)
    out = assess_target(target, case_id=case.case_id, alpha=case.alpha, params=case.params, as_of=AS_OF, run_utc=RUN_UTC, ot=ot).output
    want = expected[0]
    assert (out["decision"], out["direction"]) == (want["decision"], want["direction"])
    assert out["mechanism"]["set"] == ["GoF"] and out["mechanism"]["tier"] == 2
    for key in ("supported", "not_applicable", "blocked", "not_offered"):
        assert out["modalities"][key] == want["modalities"][key], key
    assert out["modalities"]["conditional"] == want["modalities"]["conditional"]
    assert {k: out["modalities"]["facts"][k] for k in want["modalities"]["facts"]} == want["modalities"]["facts"]
    assert [e["used"] for e in out["mechanism"]["evidence"]] == [True, False]  # the mouse row is recorded and not used


def test_s09_gene_b_tier_three_conflict_abstains_with_the_section_five_message():
    case, expected = s09_example()
    target = case.targets[1]
    from genoarch_target.models import Tier3Input

    t3 = Tier3Input(
        p_hat={"LoF": 0.55, "GoF": 0.4, "DN": 0.05},
        n_cal={"LoF": 212, "GoF": 61, "DN": 48},
        q_hat={"LoF": 0.62, "GoF": 0.78, "DN": 0.81},
        model_id="SYNTH-LEARNED-0",
    )
    out = assess_target(
        target, case_id=case.case_id, alpha=case.alpha, params=case.params, as_of=AS_OF, run_utc=RUN_UTC, ot=make_slice(evidence_rows=[]), tier3=t3
    ).output
    want = expected[1]
    assert out["decision"] == "abstain" and out["abstentions"][0]["code"] == "MECHANISM_CONFLICT" and out["mechanism"]["tier"] == 3
    assert out["abstentions"][0]["message"] == want["abstentions"][0]["message"]
    assert out["risk_ledger"]["guarantee"] == "class_conditional" and out["risk_ledger"]["n_cal"] == want["risk_ledger"]["n_cal"]
    assert [r["action"] for r in out["abstentions"][0]["resolves_with"]] == [
        "functional_evidence_with_direction",
        "affected_truncating_carriers",
        "curated_mechanism_record",
    ]
    assert out["mechanism"]["set"] == want["mechanism"]["set"] == ["LoF", "GoF"] and out["risk_ledger"]["q_hat"] == want["risk_ledger"]["q_hat"]


# ---- the SB9 fixtures -----------------------------------------------------------------------------------------------------------------------


def outputs_without_capacity():
    raw = bundle_dict()
    raw["input"]["params"]["vector_capacity_nt"] = None
    return [a.output for a in assess_bundle(CaseBundle.model_validate(raw))]


@pytest.mark.parametrize(
    ("symbol", "fixture", "with_capacity"), [("GENE_C", "out_gene_c.synthetic.json", True), ("GENE_D", "out_gene_d_with_sb9.synthetic.json", False)]
)
def test_the_sb9_blocks_equal_the_spec_fixtures_for_the_two_gene_cases(symbol, fixture, with_capacity):
    """The spec's case D enters no vector capacity (CAPACITY_MISSING), so it is compared with the capacity left out; case C enters 4700 like the example."""
    mine, spec = by_gene(outputs() if with_capacity else outputs_without_capacity(), symbol), sb9(fixture)
    for key in ("decision", "direction", "reach_map", "oligo_criteria", "validity_gate", "handoff"):
        assert mine[key] == spec[key], key
    for key in ("supported", "conditional", "not_applicable", "blocked", "not_offered"):
        assert mine["modalities"][key] == spec["modalities"][key], key
    facts, spec_facts = dict(mine["modalities"]["facts"]), dict(spec["modalities"]["facts"])
    # SB9 case D says partial_loss_tolerated is null at LOEUF 0.31 where the S09 example says false at the same value; this package follows S09
    # section 4 (spec conflict)
    if symbol == "GENE_D":
        assert facts.pop("partial_loss_tolerated") is False and spec_facts.pop("partial_loss_tolerated") is None
    assert facts == spec_facts
    assert (
        mine["mechanism_map"]["sensitivity"] == spec["mechanism_map"]["sensitivity"] and mine["mechanism_map"]["warnings"] == spec["mechanism_map"]["warnings"]
    )


def test_the_hold_output_agrees_with_the_spec_hold_fixture():
    mine, spec = by_gene(outputs(), "GENE_A"), sb9("out_gene_a_hold.synthetic.json")
    assert mine["decision"] == spec["decision"] == "abstain" and mine["validity_gate"] == spec["validity_gate"]
    assert mine["abstentions"][0]["code"] == spec["abstentions"][0]["code"]
    # the example gives this disease a label and the spec case has none, so the spec text names the id where mine names the label
    assert mine["abstentions"][0]["message"].replace("synthetic dominant syndrome 1", "SYNTH:DIS_1") == spec["abstentions"][0]["message"]
    assert not {"reach_map", "oligo_criteria"} & set(mine)


def test_the_baseline_fixture_of_gene_d_equals_my_s09_alone_run_in_decision_and_modalities():
    base = sb9("out_gene_d_baseline_s09.synthetic.json")
    from .test_substeps import run

    mine = run("GENE_D", enabled=()).output
    assert (mine["decision"], mine["direction"]) == (base["decision"], base["direction"])
    for key in ("supported", "conditional", "not_applicable", "blocked", "not_offered"):
        assert mine["modalities"][key] == base["modalities"][key], key


def test_the_two_spec_fixtures_of_the_oligo_block_obey_this_packages_lint_and_scope_rules():
    from genoarch_target.lint import scope_findings

    for name in ("out_oligo_assessed.synthetic.json", "out_variant_mode_refused.synthetic.json"):
        assert scope_findings(sb9(name), class_mode_block=True) == [], name


# ---- the output contract --------------------------------------------------------------------------------------------------------------------


def sb9_extended(name):
    """The copied S09 schema plus what SB9 says it adds to S09 (SB9 section 3: `params.oligo_mode`, `targets[].cds_length_nt`, the two validity
    abstention codes and
    the S09D not-replayable code). The unextended schema rejects both; that is listed as a spec conflict."""
    schema = copy.deepcopy(load(f"s09/{name}"))
    if name == "s09_input.schema.json":
        schema["properties"]["params"]["properties"]["oligo_mode"] = {"enum": ["class", "variant"]}
        schema["$defs"]["target"]["properties"]["cds_length_nt"] = {"type": "integer", "minimum": 1}
    else:
        enum = schema["properties"]["abstentions"]["items"]["properties"]["code"]["enum"]
        enum.extend(["VALIDITY_CONFLICT", "VALIDITY_LIMITED_OR_BELOW", "S09D-NOT_REPLAYABLE"])
    return schema


def test_every_example_output_obeys_the_executable_contract_and_the_json_schema():
    jsonschema = pytest.importorskip("jsonschema", reason="the dev dependency jsonschema is not installed; the schema checks need it")
    validator = jsonschema.Draft202012Validator(sb9_extended("s09_output.schema.json"))
    for out in outputs():
        assert check_output(out) == [], out["target"]
        assert [e.message for e in validator.iter_errors(out)] == [], out["target"]
    plain = jsonschema.Draft202012Validator(load("s09/s09_output.schema.json"))
    assert any("VALIDITY_CONFLICT" in e.message for e in plain.iter_errors(by_gene(outputs(), "GENE_A")))  # the unextended schema has no SB9 codes


def test_every_example_input_validates_against_the_json_schema_of_the_spec_with_the_sb9_additions():
    jsonschema = pytest.importorskip("jsonschema", reason="the dev dependency jsonschema is not installed; the schema checks need it")
    jsonschema.Draft202012Validator(sb9_extended("s09_input.schema.json")).validate(bundle_dict()["input"])
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.Draft202012Validator(load("s09/s09_input.schema.json")).validate(bundle_dict()["input"])


def good():
    return copy.deepcopy(by_gene(outputs(), "GENE_C"))


@pytest.mark.parametrize(
    ("label", "mutate", "rule"),
    [
        ("missing key", lambda o: o.pop("handoff"), "C-01"),
        ("decision", lambda o: o.update(decision="recommend"), "C-02"),
        ("abstain with a row", lambda o: o.update(decision="abstain"), "C-03"),
        ("proceed without direction", lambda o: o.update(direction="undetermined"), "C-04"),
        ("LoF with GoF", lambda o: o["mechanism"].update(set=["LoF", "GoF"]), "C-05"),
        ("LoF set offers reduction", lambda o: o["modalities"]["supported"].append("total_reduction"), "C-06"),
        (
            "GoF set offers augmentation",
            lambda o: (o["mechanism"].update(set=["GoF"]), o.update(direction="decrease"), o["modalities"]["supported"].append("augment_or_replace")),
            "C-07",
        ),
        ("no fit offers", lambda o: o.update(decision="no_modality_fit"), "C-08"),
        ("proceed with nothing offered", lambda o: o["modalities"].update(supported=[], conditional=[]), "C-09"),
        (
            "used drug precedent",
            lambda o: o["mechanism"]["evidence"].append(
                {"source": "x", "level": "drug_precedent", "asserted": [], "strength": "assumed", "used": True, "pin": None}
            ),
            "C-10",
        ),
        (
            "absent without pin",
            lambda o: o["negative_evidence"].append(
                {
                    "claim": "no_experimental_structure",
                    "status": "CONFIRMED_ABSENT",
                    "consequence": "info",
                    "affects": [],
                    "scope": {"resources": [{"name": "r", "pin": "UNPINNED"}]},
                }
            ),
            "C-11",
        ),
        ("share-alike panel in verdict", lambda o: o.update(share_alike_panel={"licence_class": "B", "excluded_from_verdict": False, "claims": []}), "C-12"),
        ("ledger", lambda o: o["risk_ledger"].update(guarantee="class_conditional", n_cal=None), "C-13"),
        ("resource fields", lambda o: o["resources"][0].pop("endpoint"), "C-14"),
        (
            "hold with block",
            lambda o: (o.update(decision="abstain", direction="undetermined"), o["modalities"].update(supported=[], conditional=[], blocked=[])),
            "C-15",
        ),
        ("block not an object", lambda o: o.update(reach_map=[]), "C-16"),
        ("abstention code", lambda o: o["abstentions"].append({"code": "MADE_UP", "reason": "x", "message": "m", "resolves_with": []}), "C-17"),
        ("delivery false", lambda o: o["modalities"]["facts"].update(delivery_feasible=False), "C-18"),
        (
            "negative claim",
            lambda o: o["negative_evidence"].append(
                {"claim": "made_up", "status": "PRESENT", "consequence": "info", "affects": [], "scope": {"resources": []}}
            ),
            "C-19",
        ),
        ("forbidden key", lambda o: o["panels"].update(dose="x"), "C-20"),
        ("row outside the table", lambda o: o["modalities"]["blocked"].append("gene_therapy"), "C-21"),
    ],
)
def test_each_contract_rule_catches_its_planted_defect(label, mutate, rule):
    out = good()
    assert check_output(out) == []
    mutate(out)
    bad = check_output(out)
    assert any(item.startswith(rule) for item in bad), (label, bad)
    with pytest.raises(ContractViolation):
        assert_valid(out)


# ---- resources, licence classes and the taint check (AT6) -----------------------------------------------------------------------------------


def test_licence_classes_map_from_the_register_and_class_d_is_never_persisted():
    assert [class_of(c) for c in (LicenceClass.OPEN_CC0, LicenceClass.OPEN_CC_BY, LicenceClass.OPEN_ATTRIBUTION_OTHER, LicenceClass.OPEN_SHAREALIKE)] == [
        "A",
        "B",
        "B",
        "C",
    ]
    assert class_of(LicenceClass.UNKNOWN) == "D" and LicenceClass.UNKNOWN.platform_class == "U"  # unresolved is folded into D (S09 section 3)
    assert {class_of(c) for c in (LicenceClass.NONCOMMERCIAL_ONLY, LicenceClass.ACADEMIC_ONLY, LicenceClass.RESTRICTED_DUA, LicenceClass.PAID)} == {"D"}
    assert all(class_of(c) == ("D" if c.platform_class == "U" else c.platform_class) for c in LicenceClass)
    assert persistable(resource("a", "1", None, "e", RUN_UTC, "A")) and persistable(resource("b", "1", None, "e", RUN_UTC, "B"))
    assert not persistable(resource("c", "1", None, "e", RUN_UTC, "C")) and not persistable(resource("d", "1", None, "e", RUN_UTC, "D"))
    with pytest.raises(ValueError):
        resource("x", "1", None, "e", RUN_UTC, "E")


def test_the_store_manifest_equals_the_spec_fixture_and_derived_values_inherit_their_source_class():
    fixture = sb9("store_manifest.synthetic.json")
    out = by_gene(outputs(), "GENE_C")
    manifest = store_manifest(out["resources"], [("mechanism_map_sensitivity_values", "ClinGen dosage snapshot (via 4c)")])
    derived = [m for m in manifest if m.get("derived")]
    assert derived == [
        {"name": "mechanism_map_sensitivity_values", "source": "ClinGen dosage snapshot (via 4c)", "licence_class": "D", "persisted": False, "derived": True}
    ]
    spec_derived = [o for o in fixture["objects"] if o.get("derived")]
    assert spec_derived[0]["persisted"] is False and spec_derived[0]["licence_class"] == "D"
    assert all(o["persisted"] is (o["licence_class"] in ("A", "B")) for o in fixture["objects"])


def test_at6_no_class_c_source_reaches_the_verdict_with_the_panel_on_or_off():
    for panel_on in (False, True):
        b = bundle()
        params = b.input.params.model_copy(update={"share_alike_panel": panel_on})
        target = b.input.targets[0]
        slice_ = b.open_targets[target.gene.ensembl].model_copy(update={"chemical_probes": ["synthetic probe"], "clinical_precedent": True})
        out = assess_target(target, case_id="SYNTH-TEST-001", alpha=0.1, params=params, as_of=AS_OF, run_utc=RUN_UTC, ot=slice_, sub=b.substeps).output
        assert taint_findings(out) == [] and check_output(out) == []
        assert ("share_alike_panel" in out) is panel_on
        assert not [e for e in out["mechanism"]["evidence"] if e["level"] == "drug_precedent" and e["used"]]
    verdict = {
        "decision": "proceed",
        "direction": "increase",
        "mechanism": {"evidence": [{"level": "drug_precedent", "used": True}]},
        "modalities": {},
        "risk_ledger": {},
        "resources": [],
        "negative_evidence": [],
    }
    assert taint_findings(verdict)


def test_the_egress_log_fixture_is_clean_and_planted_leaks_are_found():
    lines = [
        json.loads(line)
        for line in (EXAMPLES.parent / "tests" / "fixtures" / "sb9" / "egress_log.synthetic.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) == 4 and check_egress(lines) == []
    assert check_egress([{**lines[0], "host": "example.invalid"}])
    assert check_egress([{**lines[0], "vars": {"ensemblId": "SYNTH:GENE_C", "hgvs": "c.1A>G"}}])
    assert check_egress([lines[0], {**lines[1], "t": lines[0]["t"] + 0.1}])
    assert check_egress([{**lines[0], "op": "dbGaP lookup"}])


# ---- provenance and the platform envelope ---------------------------------------------------------------------------------------------------


def test_provenance_events_chain_and_verify_and_the_output_digest_is_the_event_output_hash(tmp_path):
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    items = list(assess_bundle(bundle()))
    for i, item in enumerate(items):
        events = record_provenance(log, item, run_id="SYNTH-RUN-0100", started_at=f"2026-12-25T00:00:0{i}Z", finished_at=f"2026-12-25T00:00:1{i}Z")
        assert [e["kind"] for e in events] == ["stage_started", "stage_abstained" if item.abstained else "stage_succeeded"]
        assert events[1]["output_hash"] == output_digest(item.output)
    assert log.count == 8 and len(load_verified(tmp_path / "prov.jsonl")) == 8


def test_the_stage_result_carries_the_payload_or_one_abstention_never_both_and_hashes_are_stable():
    items = list(assess_bundle(bundle()))
    proceed, held, conflict = items[0], items[2], items[3]
    one = to_stage_result(proceed, {"case": "x"})
    two = to_stage_result(proceed, {"case": "x"})
    assert one.payload is not None and one.abstention is None and one.output_hash == two.output_hash and one.input_hash == two.input_hash
    for item in (held, conflict):
        result = to_stage_result(item, {"case": "x"})
        assert result.payload is None and result.abstention is not None and result.abstention.code == item.output["abstentions"][0]["code"]
        assert {r.action for r in result.abstention.resolves_with} <= {r["action"] for r in item.output["abstentions"][0]["resolves_with"]}
    assert one.version == __version__ and one.stage == "target_assessment"


def test_downstream_stages_use_the_platform_status_names():
    ok, held = downstream_plan(outputs()[0]), downstream_plan(by_gene(outputs(), "GENE_A"))
    assert [s["status"] for s in ok["stages"]] == ["SUCCEEDED", "READY", "READY", "READY"]
    assert [s["status"] for s in held["stages"]] == ["ABSTAINED", "READY", "SKIPPED", "SKIPPED"]
    assert {"SUCCEEDED", "ABSTAINED", "SKIPPED", "READY"} <= {s.name for s in StageStatus}


def test_assess_case_defaults_the_as_of_date_to_the_run_date_and_matches_assess_bundle():
    b = bundle()
    again = assess_case(b.input, run_utc=b.run_utc, open_targets=b.open_targets, tier3=b.tier3, sub=b.substeps)
    assert [a.output for a in again] == outputs()


def test_the_egress_constants_agree_with_the_connectors_package_host_table():
    """The live path is meant to go through genoarch_connectors; its pacing table must allow every host this package names, at a gap no shorter
    than the SB9 floor. (A test-only import: the library itself imports no transport.)"""
    from genoarch_connectors.hosts import HOST_INTERVALS_S
    from genoarch_target.vocab import EGRESS_HOSTS, EGRESS_MIN_SPACING_S

    for host in EGRESS_HOSTS:
        assert host in HOST_INTERVALS_S and HOST_INTERVALS_S[host] >= EGRESS_MIN_SPACING_S
