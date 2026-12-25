"""SX2-01 and SX2-02: the manifest, preview and admission (acceptance tests B01 to B13 of the SX2 reference model, run on the real code)."""
from __future__ import annotations

import copy

import pytest
from genoarch_dag import GateDecision
from genoarch_replay import (
    AdmissionContext,
    ManifestInvalid,
    PreviewModel,
    SubmissionStore,
    admit,
    keyed_case_ref,
    make_manifest,
    parse_manifest,
)
from genoarch_replay.catalogue import EIGHT_STAGES, SYNTHETIC_CATALOGUE
from genoarch_replay.messages import ceil2, lint_message, render
from genoarch_replay.synthetic import SYNTHETIC_ACCOUNT_KEY, SYNTHETIC_POLICY_REF, synthetic_manifest

from ._helpers import FIXTURES, LABELS, load_json

PHASE_A = tuple(s for s in EIGHT_STAGES if s != "repurposing_hypotheses")


def ctx(tier="lab", available=20000, **kw):
    kw.setdefault("sg4_passed", True)
    return AdmissionContext(tier=tier, labels=LABELS, available=available, **kw)


def test_b01_valid_manifest_and_the_sx2_fixture_hash_recomputes():
    m = synthetic_manifest(50, ceiling=3000)
    assert m.n_cases == 50 and len(set(m.case_refs)) == 50 and m.client_label == "CL-01"
    assert parse_manifest(m.to_dict(), LABELS) == m
    original = load_json("f6b_manifest_50.synthetic.json")  # written by the SX2 reference model: its hash must recompute under this package's canonical JSON
    assert parse_manifest(original, LABELS).cohort_hash == original["cohort_hash"]


@pytest.mark.parametrize("change,reason", [
    (lambda d: d.update(client_label="CL-09"), "label_not_in_list"),
    (lambda d: d.update(note="free text"), "unknown_field"),
    (lambda d: d.update(case_refs=d["case_refs"] + d["case_refs"][:1]), "duplicate_case_ref"),
    (lambda d: d.update(case_refs=["case_XYZ"]), "case_ref_form"),
    (lambda d: d.update(case_refs=[]), "case_refs_empty"),
    (lambda d: d.update(stages=["Bad Stage"]), "stage_form"),
    (lambda d: d.update(stages=[]), "stages_empty"),
    (lambda d: d.update(stages=["variant_frequency", "variant_frequency"]), "duplicate_stage"),
    (lambda d: d.update(run_policy_ref="abc"), "run_policy_ref_form"),
    (lambda d: d.update(ceiling_credits=-1), "ceiling_form"),
    (lambda d: d.update(ceiling_credits=True), "ceiling_form"),
    (lambda d: d.update(ceiling_credits=3001), "cohort_hash_mismatch"),
    (lambda d: d.update(label="not a marker"), "label_marker_form"),
    (lambda d: d.update(schema="CohortManifest/2"), "schema_form"),
    (lambda d: d.pop("stages"), "missing_field"),
])
def test_b01n_every_shape_rule_has_a_negative_case(change, reason):
    raw = synthetic_manifest(5).to_dict()
    change(raw)
    with pytest.raises(ManifestInvalid) as err:
        parse_manifest(raw, LABELS)
    assert err.value.reason == reason


def test_manifest_must_be_an_object_and_cohort_hash_must_have_the_form():
    with pytest.raises(ManifestInvalid) as err:
        parse_manifest([1, 2], LABELS)
    assert err.value.reason == "not_an_object"
    raw = synthetic_manifest(2).to_dict()
    raw["cohort_hash"] = "short"
    with pytest.raises(ManifestInvalid) as err:
        parse_manifest(raw, LABELS)
    assert err.value.reason == "cohort_hash_form"


def test_cohort_hash_ignores_the_marker_label_and_follows_the_content():
    a = synthetic_manifest(4)
    b = make_manifest(a.case_refs, a.stages, client_label="CL-01", run_policy_ref=SYNTHETIC_POLICY_REF, ceiling_credits=a.ceiling_credits, labels=LABELS)
    assert a.cohort_hash == b.cohort_hash and b.synthetic_label is None
    c = make_manifest(a.case_refs, a.stages, client_label="CL-02", run_policy_ref=SYNTHETIC_POLICY_REF, ceiling_credits=a.ceiling_credits, labels=LABELS)
    assert c.cohort_hash != a.cohort_hash


def test_keyed_case_refs_are_one_way_stable_and_key_dependent():
    ref = keyed_case_ref("SYN-CASE-0001", SYNTHETIC_ACCOUNT_KEY)
    assert ref == keyed_case_ref("SYN-CASE-0001", SYNTHETIC_ACCOUNT_KEY) and len(ref) == len("case_") + 12
    assert ref != keyed_case_ref("SYN-CASE-0001", SYNTHETIC_ACCOUNT_KEY + b"x") and ref != keyed_case_ref("SYN-CASE-0002", SYNTHETIC_ACCOUNT_KEY)
    with pytest.raises(ValueError):
        keyed_case_ref("SYN-CASE-0001", b"short")
    with pytest.raises(ValueError):
        keyed_case_ref("", SYNTHETIC_ACCOUNT_KEY)


def test_b02_fifty_cases_admitted_on_lab_and_nothing_is_created():
    result = admit(synthetic_manifest(50, ceiling=3000).to_dict(), ctx(), SYNTHETIC_CATALOGUE)
    assert result.allowed and result.preview.need == 2950 and result.preview.available == 20000
    assert (result.cohort_created, result.holds_placed, result.ledger_rows_added) == (False, 0, 0)
    assert result.preview.per_case == {"low": 50.2, "likely": 59.0, "high": 59.0}
    assert [e.to_dict() for e in result.audit_events] == [{"action": "cohort.create", "detail": {"n": "50", "tier": "lab"}, "outcome": "allowed"}]


def test_b03_and_b04_researcher_tier_limit():
    assert admit(synthetic_manifest(50).to_dict(), ctx("researcher", 4000), SYNTHETIC_CATALOGUE).allowed
    refused = admit(synthetic_manifest(51).to_dict(), ctx("researcher", 4000), SYNTHETIC_CATALOGUE).preview
    assert refused.code == "COHORT_TIER_LIMIT"
    assert refused.message == (
        "This plan allows 50 cases in one cohort and the manifest has 51. Split the manifest. Nothing was started and nothing was charged."
    )
    assert admit(synthetic_manifest(1).to_dict(), ctx("free", 300), SYNTHETIC_CATALOGUE).preview.code == "COHORT_TIER_LIMIT"


def test_b05_s12_stage_is_never_batchable_and_one_audit_event_is_written():
    manifest = synthetic_manifest(3, stages=("variant_frequency", "screen_ligand"))
    result = admit(manifest.to_dict(), ctx(), SYNTHETIC_CATALOGUE)
    assert result.preview.code == "COHORT_STAGE_NOT_BATCHABLE" and "screen_ligand" in result.preview.message
    assert [e.to_dict() for e in result.audit_events] == [
        {"action": "cohort.create", "detail": {"code": "COHORT_STAGE_NOT_BATCHABLE", "stage": "screen_ligand"}, "outcome": "denied"}]
    assert admit(manifest.to_dict(), ctx(sg4_passed=False), SYNTHETIC_CATALOGUE).preview.code == "COHORT_STAGE_NOT_BATCHABLE"


def test_b06_s11_stage_waits_for_sg4():
    manifest = synthetic_manifest(3)
    assert admit(manifest.to_dict(), ctx(sg4_passed=False), SYNTHETIC_CATALOGUE).preview.code == "COHORT_STAGE_NOT_BATCHABLE"
    assert admit(manifest.to_dict(), ctx(sg4_passed=True), SYNTHETIC_CATALOGUE).allowed


def test_b07_four_hundred_cases_are_refused_with_the_stated_text_and_nothing_is_written():
    result = admit(synthetic_manifest(400).to_dict(), ctx(), SYNTHETIC_CATALOGUE)
    assert result.preview.need == 23600 and result.preview.code == "COHORT_COST_EXCEEDS_CREDITS"
    assert result.preview.message == "This cohort will not start: about 24,000 credits needed, 20,000 available. Nothing was started and nothing was charged."
    assert (result.cohort_created, result.holds_placed, result.ledger_rows_added) == (False, 0, 0)
    fixture = load_json("f6b_preview_400_lab.synthetic.json")
    assert result.preview.message == fixture["message"] and result.preview.need == fixture["need"]


def test_b08_b09_phase_a_only_variant_and_rounding_up():
    assert synthetic_manifest(400, stages=PHASE_A).n_cases == 400
    ok = admit(synthetic_manifest(400, stages=PHASE_A).to_dict(), ctx(), SYNTHETIC_CATALOGUE)
    assert ok.allowed and ok.preview.need == 17600
    refused = admit(synthetic_manifest(460, stages=PHASE_A).to_dict(), ctx(), SYNTHETIC_CATALOGUE).preview
    assert refused.need == 20240 and "about 21,000 credits needed" in refused.message


def test_b10_a_cost_refusal_never_shows_a_need_at_or_below_what_is_available():
    for n in range(1, 501, 7):
        result = admit(synthetic_manifest(n, stages=PHASE_A).to_dict(), ctx("lab", 4000), SYNTHETIC_CATALOGUE)
        if result.preview.code == "COHORT_COST_EXCEEDS_CREDITS":
            shown = int(result.preview.message.split("about ")[1].split(" credits")[0].replace(",", ""))
            assert shown > 4000 and shown >= result.preview.need


def test_b11_monthly_cap_has_its_own_code_and_text():
    result = admit(synthetic_manifest(50, ceiling=3000).to_dict(), ctx(cap_remaining=2000), SYNTHETIC_CATALOGUE).preview
    assert result.code == "COHORT_COST_EXCEEDS_CAP" and result.cap_remaining == 2000
    assert result.message == (
        "This cohort will not start: about 3,000 credits needed, 2,000 left under your monthly cap. Nothing was started and nothing was charged."
    )
    assert admit(synthetic_manifest(50).to_dict(), ctx(cap_remaining=2950), SYNTHETIC_CATALOGUE).allowed


def test_b12_cases_the_deployment_forbids_refuse_the_whole_cohort():
    manifest = synthetic_manifest(10)
    forbidden = set(manifest.case_refs[:2])

    def gate(ref):
        return GateDecision.deny("GOV_EGRESS_CEILING") if ref in forbidden else GateDecision.allow()
    result = admit(manifest.to_dict(), ctx(case_gate=gate), SYNTHETIC_CATALOGUE).preview
    assert result.code == "COHORT_CASE_NOT_ALLOWED" and result.message.startswith("2 cases need data handling this deployment does not allow.")
    assert admit(manifest.to_dict(), ctx(case_gate=lambda ref: GateDecision.allow()), SYNTHETIC_CATALOGUE).allowed


def test_a_gate_that_raises_or_answers_badly_refuses_closed():
    manifest = synthetic_manifest(3)

    def boom(ref):
        raise RuntimeError("synthetic failure")
    assert admit(manifest.to_dict(), ctx(case_gate=boom), SYNTHETIC_CATALOGUE).preview.code == "COHORT_CASE_NOT_ALLOWED"
    assert admit(manifest.to_dict(), ctx(case_gate=lambda ref: True), SYNTHETIC_CATALOGUE).preview.code == "COHORT_CASE_NOT_ALLOWED"


def test_admission_order_is_shape_stage_tier_governance_credits_cap():
    everything_wrong = synthetic_manifest(60, stages=("screen_ligand",))
    deny_all = ctx("researcher", 1, cap_remaining=0, case_gate=lambda ref: GateDecision.deny("GOV_X"))
    assert admit(everything_wrong.to_dict(), deny_all, SYNTHETIC_CATALOGUE).preview.code == "COHORT_STAGE_NOT_BATCHABLE"
    assert admit(synthetic_manifest(60).to_dict(), deny_all, SYNTHETIC_CATALOGUE).preview.code == "COHORT_TIER_LIMIT"
    assert admit(synthetic_manifest(10).to_dict(), deny_all, SYNTHETIC_CATALOGUE).preview.code == "COHORT_CASE_NOT_ALLOWED"
    assert admit(synthetic_manifest(10).to_dict(), ctx("researcher", 1, cap_remaining=0), SYNTHETIC_CATALOGUE).preview.code == "COHORT_COST_EXCEEDS_CREDITS"
    assert admit(synthetic_manifest(10).to_dict(), ctx("researcher", 5000, cap_remaining=0), SYNTHETIC_CATALOGUE).preview.code == "COHORT_COST_EXCEEDS_CAP"


def test_invalid_manifests_are_refused_with_a_token_reason_not_free_text():
    raw = synthetic_manifest(3).to_dict()
    raw["case_refs"] = ["case_zzzzzzzzzzzz"]
    result = admit(raw, ctx(), SYNTHETIC_CATALOGUE)
    assert result.preview.code == "COHORT_MANIFEST_INVALID" and "(case_ref_form)" in result.preview.message and result.manifest is None
    unknown_stage = admit(synthetic_manifest(3, stages=("not_a_stage",), ceiling=10).to_dict(), ctx(), SYNTHETIC_CATALOGUE).preview
    assert unknown_stage.code == "COHORT_MANIFEST_INVALID" and "(unknown_stage)" in unknown_stage.message
    assert "(unknown_tier)" in admit(synthetic_manifest(3).to_dict(), ctx("platinum"), SYNTHETIC_CATALOGUE).preview.message


def test_admission_is_pure_the_same_call_gives_the_same_bytes_and_leaves_the_input_alone():
    raw = synthetic_manifest(50, ceiling=3000).to_dict()
    before = copy.deepcopy(raw)
    first = admit(raw, ctx(), SYNTHETIC_CATALOGUE).preview.to_dict()
    assert first == admit(raw, ctx(), SYNTHETIC_CATALOGUE).preview.to_dict() and raw == before


def test_b13_idempotent_submission():
    store = SubmissionStore()
    m = synthetic_manifest(5)
    first = store.submit(m, "key-1")
    assert first == {"http": 201, "cohort_id": "coh_" + m.cohort_hash[:8], "new": True}
    assert store.submit(m, "key-1") == {"http": 200, "cohort_id": first["cohort_id"], "new": False}
    assert store.submit(m, "key-2")["cohort_id"] == first["cohort_id"]
    other = synthetic_manifest(6)
    assert store.submit(other, "key-1") == {"http": 422, "code": "IDEMPOTENCY_CONFLICT"}
    with pytest.raises(ValueError):
        store.submit(m, "")


def test_preview_model_fits_a_ratio_and_rounds_half_up_in_tenths():
    assert PreviewModel().per_case(59) == {"low": 50.2, "likely": 59.0, "high": 59.0}
    model = PreviewModel.fit([(49, 49), (85, 79), (39, 27)])  # settled 155 of held 173: 0.896
    assert model.likely_permille == 896 and PreviewModel(896).per_case(100)["likely"] == 89.6
    with pytest.raises(ValueError):
        PreviewModel.fit([(0, 0)])


def test_every_cohort_refusal_says_nothing_was_started_and_passes_the_stand_in_lint():
    from genoarch_replay.messages import COHORT_REFUSALS, TEMPLATES
    assert len(COHORT_REFUSALS) == 6 and all("Nothing was started and nothing was charged" in TEMPLATES[c] for c in COHORT_REFUSALS)
    for code in COHORT_REFUSALS + ("REPLAY_CASE_UNAVAILABLE", "REPLAY_QUOTA", "USAGE_NOT_ADMIN", "USAGE_EMPTY"):
        assert lint_message(TEMPLATES[code]) == [], code
    assert lint_message("We recommend this dose to treat the patient") == ["banned_word"]
    assert lint_message("word " * 41) == ["too_long"]


def test_templates_equal_the_sx2_fixture_text_for_every_shared_code():
    fixture = load_json("messages.synthetic.json")["templates"]
    from genoarch_replay.messages import TEMPLATES
    shared = set(fixture) & set(TEMPLATES)
    assert len(shared) == 11 and all(fixture[c] == TEMPLATES[c] for c in shared)
    assert {"LOCAL_NETWORK_REACHABLE", "LOCAL_BUNDLE_MISMATCH", "LOCAL_EXPORT_BLOCKED"} == set(fixture) - set(TEMPLATES)  # F6d codes: another build's


def test_ceil2_rounds_up_to_two_significant_figures():
    assert [ceil2(v) for v in (0, 7, 99, 100, 101, 2950, 23600, 20240, 20001, 99999)] == [0, 7, 99, 100, 110, 3000, 24000, 21000, 21000, 100000]
    assert render("COHORT_TIER_LIMIT", limit="50", n="51").startswith("This plan allows 50 cases")


def test_the_sx2_fixture_directory_is_labelled_synthetic():
    for path in sorted(FIXTURES.iterdir()):
        assert ".synthetic." in path.name, path.name
        if path.suffix != ".jsonl":  # a JSON Lines file has no room for a header line; its name carries the marker
            assert "SYNTHETIC" in path.read_text(encoding="utf-8"), path.name
