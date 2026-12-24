"""One synthetic case walked through the modules of the second integration branch, end to end (INT02).

The walk, in order: a case file in the format of the browser intake page (IMP06) -> the bridge of IMP17 -> the IMP01 ``CaseSpec`` and
``CaseIntake`` and the IMP01 triage (IMP17's table engine must say the same) -> the privacy check of IMP15 -> the governance gate of IMP14
(an allowed request and a refused one) -> a model call through the offline adapter of MODEL01, asked of IMP14 first and of the IMP03 resource
register -> a connector stub of IMP04 -> a result with a hash-chained IMP02 provenance log -> an IMP16 Phenopacket export that is read back ->
the IMP18 quality gate. It runs twice: once for a governance record that allows a local model and once for a record that refuses every model.

Everything is SYNTHETIC and offline: the model adapter and the connector replay recorded files, and a test below shows that no socket opens.
Where two modules do not fit, the walk uses the thinnest shim and says so: every shim is marked ``SHIM``. A step that fails stops the walk with
its name in the error, and nothing is faked: the quality gate step does not invent measurements.
"""
from __future__ import annotations

import json
import socket
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from int02_support import CONNECTOR_FIXTURES, FIXTURES, GOV_EXAMPLES, REGISTER_SEED

pytest.importorskip("pydantic")

import genoarch_gov as gov  # noqa: E402
import genoarch_schema as gs  # noqa: E402
from genoarch_connectors import (
    EuropePmcSearch,  # noqa: E402
    fetch,  # noqa: E402
)
from genoarch_connectors import ReplayTransport as ConnectorReplay  # noqa: E402
from genoarch_intake import convert  # noqa: E402
from genoarch_intake import triage as table_triage  # noqa: E402
from genoarch_interop import export_level1, import_phenopacket  # noqa: E402
from genoarch_models import SYNTHETIC_REVISION, EndUserContext, OperatorKind, OperatorProfile, can_call, get_adapter, load_fixture  # noqa: E402
from genoarch_models import ReplayTransport as ModelReplay  # noqa: E402
from genoarch_privacy import assess, load_fixture_corpus, make_context, synthetic_label_table  # noqa: E402
from genoarch_privacy.models import GovProjection  # noqa: E402
from genoarch_prov import ProvenanceLog, sha256_hex, verify_chain  # noqa: E402
from genoarch_qa import evaluate, load_registry  # noqa: E402
from genoarch_resources import IntendedUse, Register  # noqa: E402

NOW = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)
RUN_ID = "run_walk"
# SHIM: MODEL01's registry names a model by id and kind of access ("open_weights"); IMP14's gate asks for one of three hosting kinds. The platform runs
# this model itself on its own GPU, so the hosting kind is "local_only". No module holds this table.
GATE_KIND_OF_MODEL = {"cellgemma_e4b": "local_only"}
# SHIM: the register rows that the model registry cites for the model (evidence of the registry entry, checked below to exist in the register).
REGISTER_ROWS_OF_MODEL = {"cellgemma_e4b": ("L02B-031", "L02B-032")}
STEPS = ("intake_bridge", "triage", "privacy", "governance", "model", "connector", "provenance", "export", "quality_gate")


@dataclass
class Walk:
    """What one pass over the steps produced; ``steps`` keeps the order and the outcome word of each."""

    record_name: str
    steps: list[tuple[str, str]] = field(default_factory=list)
    out: dict[str, Any] = field(default_factory=dict)


def gov_projection(rec: gs.GovernanceRecord, reid_tau: float = 0.05) -> GovProjection:
    """SHIM (the ten-line adapter that IMP15's PATCH_NOTES proposes): IMP15 wants a projection of 11 keys, IMP14 projects 12 other fields."""
    return GovProjection(
        governance_id=rec.governance_id, record_version=rec.record_version, governance_hash=rec.audit.entry_hash, data_class=rec.data_class,
        deid_method=rec.deid_method, deployment_kind=rec.deployment_kind, egress_ceiling=rec.egress_ceiling, processors_allowed=list(rec.processors_allowed),
        generative_model_use=rec.generative_model_use, contains=rec.contains.model_dump(), reid_tau=reid_tau,
    )


def register() -> Register:
    return Register.from_files(sorted(REGISTER_SEED.glob("*.tsv")))


def run_walk(record_name: str, workdir: Path) -> Walk:
    walk = Walk(record_name)
    out = walk.out
    record = json.loads((GOV_EXAMPLES / record_name).read_text(encoding="utf-8"))  # SYNTHETIC governance record of IMP14 (example marker inside)
    case_id = record["case_id"]

    # 1. the browser page's case file through the bridge of IMP17 (SHIM: the bridge takes the case id of the governance record, as the page has none)
    page_file = json.loads((FIXTURES / "golden_complete.synthetic.json").read_text(encoding="utf-8"))
    bridged = convert(page_file, case_id=case_id)
    assert bridged.ok, bridged.refusal
    case, intake = bridged.case, bridged.intake
    out["bridge_notes"] = [str(n) for n in bridged.notes]
    walk.steps.append(("intake_bridge", "ok"))

    # 2. the triage of IMP01 and, byte for byte, the table engine of IMP17
    shipped = gs.completeness_triage(case, intake)
    table = table_triage(case, intake)
    assert shipped.model_dump_json() == table.model_dump_json()
    out["triage"] = shipped
    walk.steps.append(("triage", str(shipped.verdict)))

    # 3. privacy check of IMP15 on the case's own phenotype profile (the shipped reference set is a small SYNTHETIC one)
    rec_model = gs.GovernanceRecord.model_validate(record)
    present = [t.hpo_id for t in case.phenotype_terms if t.status == "present"]
    request = {
        "case_id": case_id, "texts": [],
        "fields": {"phenopacket": {"id": "PP-SYNTH-0001", "subject": {"id": "SYN-SUBJ-0001"}, "phenotypicFeatures": [{"type": {"id": t}} for t in present]}},
        "dest": {"step": "E2", "service": record["processors_allowed"][0], "payload": "hpo"},
        "gov": gov_projection(rec_model).model_dump(), "as_of": "2026-12-23",
    }
    context = make_context(table=synthetic_label_table())
    report = assess(request, corpus=load_fixture_corpus(), context=context)
    out["privacy"] = report
    walk.steps.append(("privacy", str(report.verdict)))

    # 4. governance gate of IMP14: an egress that the record allows, and one above its ceiling
    allowed = gov.check(record, "egress", {"level": "E2", "processor": record["processors_allowed"][0]}, now=NOW)
    above = gov.check(record, "egress", {"level": "E3"}, now=NOW) if record["egress_ceiling"] != "E3" else None
    # SHIM: no egress.send exists (IMP15 note 7). The rule that IMP15 asks the caller to apply: assess first, then gov.check, and the verdict decides.
    out["egress_may_leave"] = allowed.verdict.value != "deny" and str(report.verdict) == "pass"
    out["gov_egress_allowed"], out["gov_egress_above_ceiling"] = allowed, above
    walk.steps.append(("governance", f"{allowed.verdict.value}/{'none' if above is None else above.verdict.value}"))

    # 5. the model call: IMP14 first, the IMP03 register for the model's rows, then the MODEL01 gate and its offline adapter
    reg = register()
    rows = REGISTER_ROWS_OF_MODEL["cellgemma_e4b"]
    for row_id in rows:
        reg.require(row_id)  # raises when the register does not hold the row
    out["register_conflicts"] = [(c.severity, c.resource_id, c.code) for c in reg.licence_conflicts(list(rows), IntendedUse.RESEARCH)]
    model_gate = gov.check(record, "model_call", {"kind": GATE_KIND_OF_MODEL["cellgemma_e4b"]}, now=NOW)
    out["gov_model_call"] = model_gate
    replay = ModelReplay.from_fixture("cellgemma.synthetic.json")
    out["model_transport"] = replay
    operator = OperatorProfile(kind=OperatorKind.NON_COMMERCIAL_ORG)
    end_user = EndUserContext(patient_derived_input=False, eea_ch_uk=False)
    models_gate = can_call("cellgemma_e4b", operator, end_user)
    out["models_gate"] = models_gate
    model_inputs = load_fixture("example_inputs.synthetic.json")["inputs"]["cellgemma"]
    if model_gate.verdict.value == "deny":
        out["model_response"] = None
        walk.steps.append(("model", "refused_by_governance"))
    else:
        assert models_gate.allowed
        out["model_response"] = get_adapter("cellgemma").call(
            model_inputs, operator=operator, context=end_user, retrieval_date="2026-12-23", transport=replay, model_revision=SYNTHETIC_REVISION, synthetic=True)
        walk.steps.append(("model", str(out["model_response"].status.value)))

    # 6. the connector stub of IMP04: a recorded Europe PMC answer, replayed
    connector = fetch(EuropePmcSearch(), ConnectorReplay.from_directory(CONNECTOR_FIXTURES), clock=lambda: NOW,
                      query='"FBN1" AND SRC:MED', page_size=3, result_type="lite", cursor_mark="*")
    out["connector"] = connector
    walk.steps.append(("connector", f"{connector.returned_count}_records"))

    # 7. the result and its provenance (IMP02): one hash-chained log; SHIM: no stage runner emits these events for these modules, so the walk does
    result = {
        "case_id": case_id, "triage": str(shipped.verdict), "privacy": str(report.verdict), "egress_may_leave": out["egress_may_leave"],
        "governance": {"egress": allowed.verdict.value, "above_ceiling": None if above is None else above.verdict.value,
                       "model_call": model_gate.verdict.value},
        "model": None if out["model_response"] is None else {"model_id": out["model_response"].model_id, "status": out["model_response"].status.value},
        "literature": {"source": connector.source, "content_hash": connector.content_hash, "returned": connector.returned_count},
    }
    out["result"] = result
    out["result_hash"] = sha256_hex(result)
    log = ProvenanceLog(workdir / f"{record_name}.prov.jsonl")
    log.append("run_started", run_id=RUN_ID, at="2026-12-23T12:00:00.000Z")
    log.append("stage_succeeded", run_id=RUN_ID, at="2026-12-23T12:00:01.000Z", stage="case_intake", output_hash=sha256_hex({"verdict": str(shipped.verdict)}))
    if str(report.verdict) == "pass":
        log.append("stage_succeeded", run_id=RUN_ID, at="2026-12-23T12:00:02.000Z", stage="privacy_check")
    else:
        log.append("stage_abstained", run_id=RUN_ID, at="2026-12-23T12:00:02.000Z", stage="privacy_check", detail={"code": report.abstain.code})
    if out["model_response"] is None:
        log.append("stage_denied", run_id=RUN_ID, at="2026-12-23T12:00:03.000Z", stage="model_step", detail={"code": model_gate.code.value})
    else:
        log.append("model_invoked", run_id=RUN_ID, at="2026-12-23T12:00:03.000Z", stage="model_step", agent={"id": "cellgemma_e4b"},
                   params_hash=sha256_hex(model_inputs))
    log.append("resource_called", run_id=RUN_ID, at="2026-12-23T12:00:04.000Z", stage="literature",
               used=[{"source": connector.source, "content_hash": connector.content_hash}])
    log.append("report_emitted", run_id=RUN_ID, at="2026-12-23T12:00:05.000Z", output_hash=out["result_hash"])
    log.append("run_finished", run_id=RUN_ID, at="2026-12-23T12:00:06.000Z", detail={"status": "COMPLETE"})
    out["log"] = log
    out["chain"] = verify_chain(log.path, anchor=log.anchor())
    walk.steps.append(("provenance", "chain_ok" if out["chain"].ok else "chain_broken"))

    # 8. Phenopacket level-1 export of IMP16, read back by its own importer
    exported = export_level1(case, hpo_version="2026-12-09", created="2026-12-23T00:00:00Z")
    back = import_phenopacket(exported.artefact, case_id=case_id, created_year=case.created_year)
    out["export"], out["export_back"] = exported, back
    walk.steps.append(("export", "round_trip"))

    # 9. the IMP18 quality gate over the walk. SHIM: no mapping from walk checks to SL10 criterion ids exists, so no measurement is supplied and
    #    none is invented; the gate must then decline to release.
    out["quality"] = evaluate(load_registry(), "R1", "R1-walk", {}, [])
    walk.steps.append(("quality_gate", str(out["quality"].verdict)))
    return walk


@pytest.fixture(scope="module")
def walks(tmp_path_factory) -> dict[str, Walk]:
    work = tmp_path_factory.mktemp("walk")
    return {"allowed": run_walk("cgr_c1_institution_hosted.synthetic.json", work), "refused": run_walk("cgr_c1_deidentified.synthetic.json", work)}


def test_both_walks_run_every_step_in_order(walks):
    for walk in walks.values():
        assert tuple(name for name, _ in walk.steps) == STEPS, walk.record_name


def test_step_1_and_2_the_bridge_closes_the_intake_gap_that_int01_pinned(walks):
    """INT01 found no adapter from the page's case file (1.0) to the schema package's case record (2.0); IMP17's bridge is that adapter."""
    for walk in walks.values():
        assert walk.steps[0] == ("intake_bridge", "ok") and walk.steps[1][0] == "triage"
        assert str(walk.out["triage"].verdict) == "READY"
        assert "PRIOR_TESTS_MOVED_TO_CASE_SPEC" in walk.out["bridge_notes"][0]


def test_step_3_privacy_abstains_on_a_profile_the_synthetic_reference_set_does_not_cover_and_passes_on_a_covered_one(walks):
    for walk in walks.values():
        report = walk.out["privacy"]
        assert str(report.verdict) == "abstain" and report.abstain.code == "PRIV_PROFILE_UNCOVERED"
        assert walk.out["egress_may_leave"] is False  # the verdict, not the redacted text, decides (IMP15 note 7)
    rec = gs.GovernanceRecord.model_validate(json.loads((GOV_EXAMPLES / "cgr_c1_institution_hosted.synthetic.json").read_text(encoding="utf-8")))
    covered = {
        "case_id": rec.case_id, "texts": [],
        "fields": {"phenopacket": {"id": "PP-SYNTH-0002", "subject": {"id": "SYN-SUBJ-0002"},
                                   "phenotypicFeatures": [{"type": {"id": t}} for t in ("HP:0001263", "HP:0001250", "HP:0000252")]}},
        "dest": {"step": "E2", "service": "platform_worker", "payload": "hpo"}, "gov": gov_projection(rec).model_dump(), "as_of": "2026-12-23",
    }
    report = assess(covered, corpus=load_fixture_corpus(), context=make_context(table=synthetic_label_table()))
    assert str(report.verdict) == "pass"


def test_step_4_governance_allows_within_the_ceiling_and_refuses_above_it_with_a_code(walks):
    refused = walks["refused"].out
    assert refused["gov_egress_allowed"].verdict.value == "allow_with_conditions"  # E2 to a processor the record lists, with its use-limit conditions
    assert refused["gov_egress_above_ceiling"].verdict.value == "deny" and refused["gov_egress_above_ceiling"].code.value == "GOV_EGRESS_CEILING"
    assert refused["gov_egress_above_ceiling"].resolves_with  # a refusal says what would resolve it
    allowed = walks["allowed"].out
    assert allowed["gov_egress_allowed"].verdict.value != "deny" and allowed["gov_egress_above_ceiling"] is None  # E3 ceiling: nothing above to ask
    # the record's own ceiling is E3, yet the default deployment profile of IMP14 has E3 switched off, so the gate refuses E3 for another reason
    rec = json.loads((GOV_EXAMPLES / "cgr_c1_institution_hosted.synthetic.json").read_text(encoding="utf-8"))
    e3 = gov.check(rec, "egress", {"level": "E3", "processor": "platform_worker"}, now=NOW)
    assert e3.verdict.value == "deny" and e3.code.value == "GOV_DEPLOYMENT_OFF"


def test_step_5_a_model_call_runs_only_when_governance_allows_it_and_the_register_holds_the_model_rows(walks):
    allowed, refused = walks["allowed"].out, walks["refused"].out
    assert allowed["gov_model_call"].verdict.value == "allow" and allowed["models_gate"].allowed
    assert allowed["model_response"].status.value == "OK" and len(allowed["model_transport"].calls) == 1
    assert allowed["model_response"].result["up"]  # the replayed SYNTHETIC answer
    assert refused["gov_model_call"].verdict.value == "deny" and refused["gov_model_call"].code.value == "GOV_MODEL_BLOCKED"
    assert refused["model_response"] is None and len(refused["model_transport"].calls) == 0  # nothing was sent to the adapter
    assert allowed["register_conflicts"] == [] or all(sev != "error" for sev, _, _ in allowed["register_conflicts"])


def test_step_6_the_connector_stub_replays_a_recorded_answer_with_its_licence_class(walks):
    for walk in walks.values():
        connector = walk.out["connector"]
        assert connector.returned_count == 3 and connector.licence_class == "B" and connector.origin.startswith("replay:RECORDED")


def test_step_7_the_result_carries_a_provenance_chain_that_breaks_when_a_line_is_changed(walks, tmp_path):
    for walk in walks.values():
        assert walk.out["chain"].ok and walk.out["log"].count == 7
        events = walk.out["log"].events()
        assert [e["kind"] for e in events][0] == "run_started" and events[-1]["kind"] == "run_finished"
        report_event = [e for e in events if e["kind"] == "report_emitted"][0]
        assert report_event["output_hash"] == walk.out["result_hash"] == sha256_hex(walk.out["result"])
    kinds = {name: [e["kind"] for e in walk.out["log"].events()] for name, walk in walks.items()}
    assert "model_invoked" in kinds["allowed"] and "stage_denied" in kinds["refused"] and "model_invoked" not in kinds["refused"]
    assert "stage_abstained" in kinds["allowed"] and "stage_abstained" in kinds["refused"]  # privacy abstained on both
    copy = tmp_path / "tampered.jsonl"
    lines = walks["allowed"].out["log"].path.read_text(encoding="utf-8").splitlines()
    lines[2] = lines[2].replace("privacy_check", "privacy_checx")
    copy.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert not verify_chain(copy).ok


def test_step_8_the_phenopacket_export_reads_back_to_the_same_present_and_excluded_terms(walks):
    for walk in walks.values():
        exported, back = walk.out["export"], walk.out["export_back"]
        assert exported.sidecar["level"] == 1
        assert exported.loss_manifest  # what level 1 cannot carry is listed, not dropped silently
        assert {(t.hpo_id, t.status) for t in back.case.phenotype_terms} == {(f["type"]["id"], "excluded" if f.get("excluded") else "present")
                                                                         for f in exported.artefact["phenotypicFeatures"]}


def test_step_9_the_quality_gate_declines_to_release_when_no_criterion_was_measured(walks):
    for walk in walks.values():
        verdict = walk.out["quality"]
        assert str(verdict.verdict) == "ABSTAINED_NO_DECISION" and len(verdict.rows) == 108
        assert "No release was declared" in verdict.message


def test_the_walk_opens_no_socket(tmp_path, monkeypatch):
    """The whole walk again with the socket constructor replaced: any attempt to connect raises."""
    def refuse(*args, **kwargs):
        raise AssertionError("the walk tried to open a socket")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    walk = run_walk("cgr_c1_institution_hosted.synthetic.json", tmp_path)
    assert tuple(name for name, _ in walk.steps) == STEPS
