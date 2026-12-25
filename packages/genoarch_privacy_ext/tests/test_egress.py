"""F3-10: the egress choke point. Order of checks, refusals with their codes, the D-SF3-1 default, the S02 ledger and the transport."""

import json
from datetime import datetime, timezone
from pathlib import Path

import genoarch_gov as gov
import pytest
from genoarch_privacy import load_fixture_corpus, make_context, synthetic_label_table
from genoarch_privacy_ext import egress as eg
from genoarch_privacy_ext.egress import EgressDeps, EgressLedger, GateDecision, GovRecordGate, RecordingSender, RefusingSender, egress_send
from genoarch_privacy_ext.terms import DEFAULT_TERMS, ProviderTerms, terms_for

from ._helpers import AT, TERMS_A, phenopacket_fields, toy_corpus

NOW = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)
GOV_EXAMPLES = Path(__file__).resolve().parents[2] / "genoarch_gov" / "examples" / "sf1_cgr"
HGVS = "NM_000001.1:c.100A>G"  # an invented transcript and change
CTX = make_context(table=synthetic_label_table())


def record(name):
    path = GOV_EXAMPLES / f"{name}.synthetic.json"
    if not path.exists():
        pytest.skip("the genoarch_gov example records are not in this checkout")
    return json.loads(path.read_text(encoding="utf-8"))


def projection(rec, **over):
    out = {
        "governance_id": rec["governance_id"],
        "record_version": rec["record_version"],
        "governance_hash": rec["audit"]["entry_hash"],
        "data_class": rec["data_class"],
        "deid_method": rec["deid_method"],
        "deployment_kind": rec["deployment_kind"],
        "egress_ceiling": rec["egress_ceiling"],
        "processors_allowed": list(rec["processors_allowed"]),
        "generative_model_use": rec["generative_model_use"],
        "contains": dict(rec["contains"]),
        "reid_tau": 0.05,
    }
    out.update(over)
    return out


def req(rec, *, step, payload, service, text=None, fields=None, **over):
    out = {
        "case_id": "case_synth00201",
        "texts": [{"id": "note_1", "lang": "en", "text": text}] if text else [],
        "dest": {"step": step, "service": service, "payload": payload},
        "gov": projection(rec, **over),
    }
    if fields is not None:
        out["fields"] = fields
    return out


def make_deps(rec, **kw):
    base = {
        "gate": GovRecordGate(rec, now=NOW, profile=gov.INSTITUTION_PROFILE),
        "corpus": load_fixture_corpus(),
        "context": CTX,
        "sender": RecordingSender(),
        "ledger": EgressLedger(),
    }
    base.update(kw)
    return EgressDeps(**base)


def allow_all(step, service, model_kind=None):
    return GateDecision(True, None, "allowed")


def test_e1_gene_lookup_is_sent_as_a_bare_symbol():
    rec = record("cgr_c1_deidentified")
    deps = make_deps(rec)
    result = egress_send(req(rec, step="E1", payload="hpo+gene", service="gnomad"), kind="gene", lookup="SCN1A", deps=deps)
    assert result.sent and result.body == {"kind": "gene", "lookup": "SCN1A"}
    assert deps.sender.requests == [{"service": "gnomad", "step": "E1", "kind": "gene", "body": {"kind": "gene", "lookup": "SCN1A"}}]
    assert result.assumed == {"label": "DEFAULT_ASSUMED", "decisions": ["D-SF3-1"]}


@pytest.mark.parametrize(
    "kind,lookup", [("gene", "SCN1A; drop"), ("gene", "scn1a gene of the child"), ("gene", None), ("region", "chr1:100"), ("region", "chr1:100-200 x")]
)
def test_an_e1_lookup_that_is_more_than_a_bare_gene_or_region_is_refused(kind, lookup):
    rec = record("cgr_c1_deidentified")
    deps = make_deps(rec)
    result = egress_send(req(rec, step="E1", payload="hpo+gene", service="gnomad"), kind=kind, lookup=lookup, deps=deps)
    assert (result.decision, result.stage, result.code) == ("refused", "shape", "PRIV_BLOCKED") and deps.sender.requests == []
    assert result.message.endswith("Nothing was sent off your device.")


def test_a_region_lookup_in_both_chromosome_spellings_is_sent():
    rec = record("cgr_c1_deidentified")
    for region in ("chr1:100-200", "X:5-9"):
        assert egress_send(req(rec, step="E1", payload="hpo+gene", service="gnomad"), kind="region", lookup=region, deps=make_deps(rec)).sent


def test_the_gate_comes_first_and_keeps_its_own_code():
    rec = record("cgr_c1_institution_hosted")
    # the stale projection says E3 is allowed for a processor the record does not list: F1's gate refuses with its GOV_ code
    result = egress_send(
        req(rec, step="E2", payload="variants", service="gnomad", fields={"variants": [{"hgvs": HGVS}]}),
        kind="variants",
        host="h.example",
        endpoint="/v",
        deps=make_deps(rec),
    )
    assert (result.decision, result.stage, result.code) == ("refused", "gate", "GOV_PROCESSOR_NOT_LISTED")
    assert not result.message.endswith("Nothing was sent off your device.")  # F1's refusals keep F1's wording and stay out of F3's counts
    ceiling = record("cgr_c1_deidentified")
    wrong = req(ceiling, step="E3", payload="hpo", service="platform_worker", egress_ceiling="E3", fields=phenopacket_fields())
    assert egress_send(wrong, kind="scored_view", deps=make_deps(ceiling)).code == "GOV_EGRESS_CEILING"


def test_the_gate_runs_before_the_terms_table_and_assess():
    calls = []

    def spy(step, service, model_kind=None):
        calls.append("gate")
        return GateDecision(False, "GOV_TEST", "refused by the test gate")

    rec = record("cgr_c1_institution_hosted")
    result = egress_send(req(rec, step="E3", payload="hpo", service="supabase", fields=phenopacket_fields()), kind="scored_view", deps=make_deps(rec, gate=spy))
    assert calls == ["gate"] and (result.stage, result.code, result.report) == ("gate", "GOV_TEST", None)


def test_provider_terms_refuse_an_absent_service_and_a_service_that_bars_personal_data():
    rec = record("cgr_c1_institution_hosted")
    fields = phenopacket_fields()
    absent = egress_send(req(rec, step="E3", payload="hpo", service="mystery_service", fields=fields), kind="scored_view", deps=make_deps(rec, gate=allow_all))
    assert (absent.stage, absent.code) == ("terms", "PRIV_BLOCKED") and "not in the provider terms table" in absent.message
    barred = egress_send(req(rec, step="E3", payload="hpo", service="supabase", fields=fields), kind="scored_view", deps=make_deps(rec, gate=allow_all))
    assert (barred.stage, barred.code) == ("terms", "PRIV_BLOCKED") and "provider terms bar personal data" in barred.message
    lifted = make_deps(rec, gate=allow_all, agreements=frozenset({"supabase"}))
    assert egress_send(req(rec, step="E3", payload="hpo", service="supabase", fields=fields), kind="scored_view", deps=lifted).sent


def test_the_terms_table_is_marked_unverified_and_the_public_lookup_services_bar_nothing():
    assert all(row.status == "UNVERIFIED" for row in DEFAULT_TERMS.values())
    assert (
        terms_for("gnomad").bars_personal_data is False
        and terms_for("ensembl_rest_v2") is not None
        and terms_for("gnomadx") is None
        and terms_for(None) is None
    )
    assert DEFAULT_TERMS["supabase"].needs == "a business associate agreement"
    custom = {"mystery_service": ProviderTerms("mystery_service", "storage", False, None, "test table", "UNVERIFIED")}
    rec = record("cgr_c1_institution_hosted")
    assert egress_send(
        req(rec, step="E3", payload="hpo", service="mystery_service", fields=phenopacket_fields()),
        kind="scored_view",
        deps=make_deps(rec, gate=allow_all, terms=custom),
    ).sent


def test_a_scored_view_passes_with_the_terms_only_and_the_example_a_numbers():
    rec = record("cgr_c1_institution_hosted")
    deps = make_deps(rec)
    result = egress_send(req(rec, step="E3", payload="hpo", service="platform_worker", fields=phenopacket_fields(TERMS_A)), kind="scored_view", deps=deps)
    assert result.sent and result.report.label == "reduced" and result.report.risk.k_hat == 412
    assert result.body == {"kind": "scored_view", "level": "g0", "terms": sorted(TERMS_A), "genes": [], "sex": None}


def test_assess_abstentions_stop_the_send_with_their_code_and_resolves_with():
    rec = record("cgr_c1_institution_hosted")
    deps = make_deps(rec)
    result = egress_send(
        req(rec, step="E3", payload="hpo+gene", service="platform_worker", fields=phenopacket_fields(TERMS_A, genes=("KMT2D",))), kind="scored_view", deps=deps
    )
    assert (
        (result.decision, result.stage, result.code) == ("refused", "assess", "PRIV_PROFILE_UNCOVERED") and result.resolves_with and deps.sender.requests == []
    )
    assert result.message.endswith("Nothing was sent off your device.")


def test_a_generalise_verdict_waits_for_acceptance_and_then_sends_the_accepted_level():
    corpus = toy_corpus([({"HP:1000001", "HP:1000002"}, {"GENEA"}, None)] * 10 + [({"HP:1000001", "HP:1000003"}, {"GENEB"}, None)] * 10)
    rec = record("cgr_c1_institution_hosted")
    request_ = req(rec, step="E3", payload="hpo+gene", service="platform_worker", fields=phenopacket_fields(("HP:1000001",), genes=("GENEA",)))
    waiting = egress_send(request_, kind="scored_view", deps=make_deps(rec, corpus=corpus))
    assert (waiting.decision, waiting.stage, waiting.code) == ("needs_acceptance", "accept", None) and not waiting.sent
    deps = make_deps(rec, corpus=corpus)
    sent = egress_send(request_, kind="scored_view", deps=deps, accept_diff=True)
    assert sent.sent and sent.body["level"] == "g1" and sent.body["genes"] == [] and sent.body["terms"] == ["HP:1000001"]
    assert "GENEA" not in json.dumps(deps.sender.requests)


def test_text_stays_on_the_device_by_default_and_the_switch_changes_the_output():
    rec = record("cgr_c1_institution_hosted")
    note = f"Pat Testcase, MRN SYN-0000, mother 555-0100, pat.testcase{AT}example.org. Global developmental delay and seizures since infancy."
    r = req(rec, step="E3", payload="text", service="platform_worker", text=note, data_class="C2", contains={**rec["contains"], "free_text": True})
    off = egress_send(r, kind="text", deps=make_deps(rec))
    assert (off.decision, off.stage) == ("refused", "policy") and "D-SF3-1" in off.message
    on_deps = make_deps(rec, allow_text_to_server=True)
    on = egress_send(r, kind="text", deps=on_deps, accept_diff=True)
    assert on.sent and "Pat Testcase" not in json.dumps(on.body) and "example.org" not in json.dumps(on.body)
    assert egress_send(r, kind="text", deps=make_deps(rec, allow_text_to_server=True)).decision == "needs_acceptance"


def test_an_e2_call_needs_a_ledger_entry_and_records_s02_fields():
    rec = record("cgr_c1_deidentified")
    fields = {"variants": [{"gene": "SCN1A", "hgvs": HGVS}, {"gene": "KMT2D", "hgvs": "NM_000002.1:c.5del"}]}
    r = req(rec, step="E2", payload="variants", service="gnomad", fields=fields)
    assert egress_send(r, kind="variants", deps=make_deps(rec, ledger=None), host="h.example", endpoint="/v").stage == "ledger"
    assert egress_send(r, kind="variants", deps=make_deps(rec)).stage == "ledger"
    deps = make_deps(rec)
    result = egress_send(r, kind="variants", deps=deps, host="h.example", endpoint="/v", rarity_breakdown={"rare": 1, "common": 1})
    assert result.sent and result.body["variants"] == [HGVS, "NM_000002.1:c.5del"]
    assert deps.ledger.entries == [{"host": "h.example", "endpoint": "/v", "variant_count": 2, "rarity_breakdown": {"common": 1, "rare": 1}}]
    assert "SCN1A" not in json.dumps(deps.sender.requests)  # variant strings only: no gene, no HPO term, no sex, no age
    s02 = deps.ledger.to_s02_egress()
    assert (s02.requests, s02.ledger[0]["variant_count"]) == (1, 2)


def test_without_a_rarity_breakdown_every_variant_counts_as_rare():
    rec = record("cgr_c1_deidentified")
    deps = make_deps(rec)
    egress_send(
        req(rec, step="E2", payload="variants", service="gnomad", fields={"variants": [{"hgvs": HGVS}]}),
        kind="variants",
        deps=deps,
        host="h.example",
        endpoint="/v",
    )
    assert deps.ledger.entries[0]["rarity_breakdown"] == {"rare": 1}


def test_a_variants_payload_without_a_variant_string_is_refused():
    rec = record("cgr_c1_deidentified")
    result = egress_send(
        req(rec, step="E2", payload="variants", service="gnomad", fields={"variants": [{"gene": "SCN1A"}]}),
        kind="variants",
        host="h.example",
        endpoint="/v",
        deps=make_deps(rec),
    )
    assert (result.stage, result.code) == ("shape", "PRIV_BLOCKED")


def test_kind_step_and_payload_must_agree_and_the_request_must_be_valid():
    rec = record("cgr_c1_institution_hosted")
    deps = make_deps(rec)
    assert egress_send(req(rec, step="E3", payload="hpo", service="platform_worker"), kind="variants", deps=deps).stage == "kind"
    assert egress_send(req(rec, step="E3", payload="text", service="platform_worker"), kind="scored_view", deps=deps).stage == "kind"
    assert egress_send(req(rec, step="E3", payload="hpo", service="platform_worker"), kind="unknown_kind", deps=deps).stage == "kind"
    assert egress_send({"case_id": "not valid"}, kind="scored_view", deps=deps).stage == "request"
    assert deps.sender.requests == []


def test_the_default_transport_refuses_and_a_set_switch_alone_does_not_send(monkeypatch):
    monkeypatch.delenv("GENOARCH_ALLOW_NETWORK", raising=False)  # the first call needs the switch unset whatever the caller's shell holds (VER19-011)
    rec = record("cgr_c1_deidentified")
    r = req(rec, step="E1", payload="hpo+gene", service="gnomad")
    refused = egress_send(r, kind="gene", lookup="SCN1A", deps=EgressDeps(gate=allow_all))
    assert (refused.decision, refused.stage) == ("refused", "transport") and "EgressRefused" in refused.message
    monkeypatch.setenv("GENOARCH_ALLOW_NETWORK", "1")
    still = egress_send(r, kind="gene", lookup="SCN1A", deps=EgressDeps(gate=allow_all))
    assert still.stage == "transport" and "NotImplementedError" in still.message
    with pytest.raises(NotImplementedError):
        RefusingSender().send({})


def test_the_trace_receives_codes_and_counts_only():
    events = []
    rec = record("cgr_c1_institution_hosted")
    note_fields = phenopacket_fields(TERMS_A)
    egress_send(req(rec, step="E3", payload="hpo", service="platform_worker", fields=note_fields), kind="scored_view", deps=make_deps(rec, trace=events.append))
    egress_send(
        req(rec, step="E3", payload="hpo", service="mystery_service", fields=note_fields),
        kind="scored_view",
        deps=make_deps(rec, gate=allow_all, trace=events.append),
    )
    assert [set(e) for e in events] == [{"decision", "stage", "code", "kind", "step", "service"}] * 2
    assert [e["decision"] for e in events] == ["sent", "refused"]
    assert "HP:" not in json.dumps(events)


def test_the_gate_adapter_checks_the_model_call_for_a_model_service():
    rec = record("cgr_c1_institution_hosted")
    gate = GovRecordGate(rec, now=NOW, profile=gov.INSTITUTION_PROFILE)
    assert gate("E3", "platform_worker").allowed is True
    refused = gate("E3", "platform_worker", "third_party_hosted")
    assert refused.allowed is False and refused.code == "GOV_MODEL_BLOCKED"
    # a model service in the terms table reaches that second check
    deps = make_deps(rec, terms={**DEFAULT_TERMS, "platform_worker": ProviderTerms("platform_worker", "model", False, None, "test table", "UNVERIFIED")})
    result = egress_send(req(rec, step="E3", payload="hpo", service="platform_worker", fields=phenopacket_fields()), kind="scored_view", deps=deps)
    assert (result.stage, result.code) == ("gate", "GOV_MODEL_BLOCKED")


def test_the_module_lists_every_kind_with_a_step():
    assert (
        set(eg.KINDS) == set(eg.STEP_OF_KIND)
        and eg.STEP_OF_KIND["variants"] == "E2"
        and eg.STEP_OF_KIND["gene"] == "E1"
        and eg.STEP_OF_KIND["scored_view"] == "E3"
    )
