"""The capability registry: shape, evidence, consistency rules and the entries the brief names."""
import copy
import json
import os
from pathlib import Path

import pytest
from genoarch_models import RegistryError, RuleCode, UnknownModelError, get_registry, load_registry, parse_registry
from genoarch_models.registry import MODELS_FILE

from ._helpers import entry, find_entry, raw_registry

PLAN_DIR_VARIABLE = "GENOARCH_PLAN_DIR"
REGISTRY = get_registry()


def plan_files_root() -> Path:
    """The folder that holds plan/ and vault/ (the parent of the plan folder that GENOARCH_PLAN_DIR names), as the evidence file names expect.

    The test that needs it is skipped, with one sentence that names the folder it expects, when the variable is unset or the folder has no plan/ folder.
    """
    value = os.environ.get(PLAN_DIR_VARIABLE)
    if not value:
        pytest.skip("GENOARCH_PLAN_DIR is not set; set it to the plan folder (named plan, beside the vault folder) to check the evidence file names")
    root = Path(value).parent
    if not (root / "plan").is_dir():
        pytest.skip("GENOARCH_PLAN_DIR must name a folder called plan that sits beside the vault folder; the evidence file names start with plan/ or vault/")
    return root


def mutated(model_id, change):
    raw = copy.deepcopy(raw_registry())
    change(find_entry(raw, model_id))
    return raw


def reject(raw, fragment):
    with pytest.raises(RegistryError) as info:
        parse_registry(raw)
    assert fragment in str(info.value)
    return str(info.value)


# ---- the data as shipped ------------------------------------------------------------------------------------------------------
def test_registry_has_at_least_twenty_entries_and_keeps_the_restrictive_ones():
    assert len(REGISTRY.entries) >= 20
    for restrictive in ("alphafold_server", "alphafold3_weights", "antigravity_runtime", "google_colab", "spliceai2", "alphagenome2_api"):
        assert REGISTRY.find(restrictive) is not None


def test_entry_ids_are_unique_tokens():
    ids = REGISTRY.ids()
    assert len(ids) == len(set(ids))


def test_every_entry_has_evidence_with_file_row_and_date():
    for item in REGISTRY.entries:
        assert item.evidence
        for ref in item.evidence:
            assert ref.file and ref.row and len(ref.date_read) == 10


def test_every_entry_says_when_its_source_was_read():
    assert {item.date_read for item in REGISTRY.entries} == {"2026-12-23"}


def test_every_evidence_file_exists_in_the_plan_files():
    root = plan_files_root()
    missing = set()
    for item in REGISTRY.entries:
        refs = list(item.evidence) + [ref for spec in item.rules for ref in spec.basis] + [step.source for step in item.platform_steps]
        for ref in refs:
            if not (root / ref.file).exists():
                missing.add(ref.file)
    assert not missing


@pytest.mark.parametrize("model_id", [item.id for item in REGISTRY.entries])
def test_may_call_agrees_with_the_listed_rules(model_id):
    item = entry(model_id)
    codes = {spec.rule for spec in item.rules}
    from genoarch_models.vocab import BLOCKING_RULES, GATING_RULES, MayCall

    blocking, gating = codes & set(BLOCKING_RULES), codes & set(GATING_RULES)
    value = item.may_call.value
    if value == MayCall.YES:
        assert not blocking and not gating
    elif value == MayCall.NO:
        assert blocking
    elif value == MayCall.CONDITIONAL:
        assert gating and not blocking
    else:
        assert RuleCode.TERMS_REVIEW in codes


@pytest.mark.parametrize("model_id", [item.id for item in REGISTRY.entries])
def test_every_unverified_note_says_so(model_id):
    assert all("UNVERIFIED" in text for text in entry(model_id).unverified)


def test_alphafold_server_is_a_web_ui_with_no_platform_call():
    item = entry("alphafold_server")
    assert item.kind.value == "web_ui_only" and item.may_call.value.value == "no"
    codes = {spec.rule for spec in item.rules}
    assert {RuleCode.HAND_OFF_ONLY, RuleCode.NO_CACHE_OUTPUT, RuleCode.NO_DOCKING_FEED, RuleCode.NC_ORG_ONLY} <= codes
    assert item.rule(RuleCode.NO_DOCKING_FEED).params["blocked_steps"] == ["12"]
    assert item.quota.state.value == "unverified"
    assert item.quota.text == "30 jobs/day/user; 5,000 tokens/job; resets midnight BST"


def test_alphagenome_quota_is_kept_as_the_source_states_it_and_no_number_is_added():
    item = entry("alphagenome2_api")
    assert item.quota.state.value == "not_published"
    assert item.quota.text.startswith('"Query rates vary with demand"')
    assert "No published numbers" in item.quota.text
    assert not any(ch.isdigit() for ch in item.quota.text)


def test_alphagenome_free_api_is_for_non_commercial_organisations_with_the_users_own_key():
    item = entry("alphagenome2_api")
    codes = {spec.rule for spec in item.rules}
    assert {RuleCode.NC_ORG_ONLY, RuleCode.BYOK_REQUIRED, RuleCode.NO_ML_TRAINING_ON_OUTPUT} <= codes
    assert item.rule(RuleCode.BYOK_REQUIRED).params["provider"] == "alphagenome"
    assert item.licence.klass.value == "NONCOMMERCIAL_ONLY"


def test_medgemma_carries_the_hai_def_flow_down_and_the_gate():
    item = entry("medgemma2")
    codes = {spec.rule for spec in item.rules}
    assert {RuleCode.HAI_DEF_FLOW_DOWN, RuleCode.GATE_OWNER_ACCEPT, RuleCode.PER_USER_TERMS, RuleCode.NO_CLINICAL} <= codes
    assert item.rule(RuleCode.HAI_DEF_FLOW_DOWN).params["decision"] == "od_039_hai_def_terms_and_indemnity"
    assert item.licence.klass.value == "RESTRICTED_DUA"


def test_antigravity_runtime_is_barred_as_a_backend_and_the_skills_pack_is_not():
    runtime, skills = entry("antigravity_runtime"), entry("antigravity_science_skills")
    assert runtime.may_call.value.value == "no" and runtime.has_rule(RuleCode.BLOCKED_AS_BACKEND)
    assert runtime.rule(RuleCode.BLOCKED_AS_BACKEND).params["owner_own_use"] == "allow_without_patient_data"
    assert skills.kind.value == "plugin" and skills.may_call.value.value == "yes"


def test_cellgemma_is_open_weights_with_no_quota_and_no_pinned_revision():
    item = entry("cellgemma_e4b")
    assert item.kind.value == "open_weights" and item.hub_repos == ("google/cellgemma-e4b",)
    assert item.quota.text == "None (own GPU)"
    assert item.revision.pinned is None and item.revision.policy.value == "hub_commit_at_download"


def test_alphamissense_is_a_precomputed_table_with_a_pinned_dataset_version():
    item = entry("alphamissense_v3")
    assert item.kind.value == "precomputed_table" and item.revision.pinned == "Zenodo record 10813168 (v3)"


def test_unreadable_terms_entries_ask_for_a_review():
    unverified = [item for item in REGISTRY.entries if item.may_call.value.value == "UNVERIFIED"]
    assert len(unverified) >= 5
    assert all(item.has_rule(RuleCode.TERMS_REVIEW) for item in unverified)


def test_no_entry_pins_a_branch_name():
    for item in REGISTRY.entries:
        if item.revision.pinned is not None:
            assert item.revision.pinned.lower() not in {"main", "master", "latest"}


def test_registry_digest_is_stable_and_changes_with_the_data():
    assert REGISTRY.digest == get_registry().digest and REGISTRY.digest.startswith("sha256:") and len(REGISTRY.digest) == 71
    raw = copy.deepcopy(raw_registry())
    raw["entries"][0]["primary_task"] = raw["entries"][0]["primary_task"] + " changed"
    assert parse_registry(raw).digest != REGISTRY.digest


def test_get_and_find():
    assert REGISTRY.get("cellgemma_e4b").id == "cellgemma_e4b"
    assert REGISTRY.find("nope") is None
    with pytest.raises(UnknownModelError):
        REGISTRY.get("nope")


def test_load_registry_reads_the_packaged_file_and_matches_the_cached_copy():
    assert load_registry().digest == REGISTRY.digest and load_registry(MODELS_FILE).digest == REGISTRY.digest


def test_load_registry_errors_name_no_value(tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(RegistryError) as info:
        load_registry(broken)
    assert "not valid JSON" in str(info.value)
    with pytest.raises(RegistryError):
        load_registry(tmp_path / "missing.json")


# ---- the validator refuses inconsistent data ----------------------------------------------------------------------------------
def test_refuses_a_yes_entry_that_carries_a_bar():
    raw = mutated("cellgemma_e4b", lambda e: e["rules"].append({"rule": "hand_off_only", "basis": e["evidence"], "text": "invented bar"}))
    reject(raw, "may be called")


def test_refuses_a_no_entry_without_a_blocking_rule():
    raw = mutated("alphafold_server", lambda e: e.update(rules=[r for r in e["rules"] if r["rule"] not in ("hand_off_only",)]))
    reject(raw, "needs a blocking rule")


def test_refuses_a_conditional_entry_with_a_blocking_rule():
    raw = mutated("medgemma2", lambda e: e["rules"].append({"rule": "hand_off_only", "basis": e["evidence"], "text": "invented"}))
    reject(raw, "conditional")


def test_refuses_an_unverified_entry_without_the_terms_review_rule():
    raw = mutated("esmc_300m", lambda e: e.update(rules=[]))
    reject(raw, "UNVERIFIED")


def test_refuses_a_non_commercial_licence_without_the_nc_rule():
    raw = mutated("alphagenome2_api", lambda e: e.update(rules=[r for r in e["rules"] if r["rule"] != "nc_org_only"]))
    reject(raw, "non-commercial")


def test_refuses_a_pinned_branch_name():
    raw = mutated("alphamissense_v3", lambda e: e["revision"].update(pinned="main"))
    reject(raw, "branch name")


def test_refuses_a_hub_commit_pin_that_is_not_forty_hex_characters():
    raw = mutated("cellgemma_e4b", lambda e: e["revision"].update(pinned="abc123"))
    reject(raw, "40 hexadecimal")
    ok = mutated("cellgemma_e4b", lambda e: e["revision"].update(pinned="0" * 40))
    assert parse_registry(ok).get("cellgemma_e4b").revision.pinned == "0" * 40


def test_refuses_hub_repositories_on_a_keyed_api():
    raw = mutated("alphagenome2_api", lambda e: e.update(hub_repos=["google/alphagenome"]))
    reject(raw, "open-weights")


def test_refuses_a_metered_service_whose_quota_is_not_applicable():
    raw = mutated("alphagenome2_api", lambda e: e["quota"].update(state="not_applicable"))
    reject(raw, "metered")


def test_refuses_a_stated_quota_without_text_and_a_text_without_source():
    reject(mutated("cellgemma_e4b", lambda e: e["quota"].update(state="stated", text=None)), "stated quota")
    raw = mutated("cellgemma_e4b", lambda e: e["quota"].pop("source"))
    reject(raw, "needs its source")


def test_refuses_an_unverified_note_that_does_not_say_so():
    raw = mutated("alphagenome2_api", lambda e: e["unverified"].append("the assembly is not known"))
    reject(raw, "UNVERIFIED")


def test_refuses_a_duplicate_id_and_an_unknown_schema_version_and_an_unknown_rule():
    raw = copy.deepcopy(raw_registry())
    raw["entries"].append(copy.deepcopy(raw["entries"][0]))
    reject(raw, "unique")
    raw = copy.deepcopy(raw_registry())
    raw["schema_version"] = 2
    reject(raw, "schema version")
    reject(mutated("cellgemma_e4b", lambda e: e["rules"].append({"rule": "invented_rule", "basis": e["evidence"], "text": "x"})), "rule")


def test_refuses_extra_fields_and_bad_dates_and_missing_evidence():
    reject(mutated("cellgemma_e4b", lambda e: e.update(surprise=1)), "surprise")
    reject(mutated("cellgemma_e4b", lambda e: e["evidence"][0].update(date_read="2026-02-30")), "date_read")
    reject(mutated("cellgemma_e4b", lambda e: e.update(evidence=[])), "evidence")


def test_refuses_a_secret_an_email_and_an_endpoint_url_in_any_text_without_echoing_it():
    secret = "hf_" + "A" * 30
    message = reject(mutated("cellgemma_e4b", lambda e: e.update(primary_task=f"uses {secret}")), "hygiene")
    assert secret not in message
    mail = "someone" + "@" + "example.org"
    message = reject(mutated("cellgemma_e4b", lambda e: e.update(primary_task=f"ask {mail}")), "email_address")
    assert mail not in message
    reject(mutated("cellgemma_e4b", lambda e: e.update(primary_task="see " + "https" + "://host.example/path")), "endpoint_url")


def test_a_step_id_must_have_the_hf01_shape():
    raw = mutated("cellgemma_e4b", lambda e: e["platform_steps"][0].update(step="step seven"))
    reject(raw, "step")


def test_the_registry_file_is_valid_json_with_the_expected_top_level_keys():
    data = json.loads(MODELS_FILE.read_text(encoding="utf-8"))
    assert set(data) == {"schema_version", "as_of", "description", "entries"}
