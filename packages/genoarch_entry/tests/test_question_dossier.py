"""F1b: the question dossier (acceptance F1B-3.04 to F1B-4.10): fourteen envelopes, skip reasons, the 4c sub-block, the sentence, the purpose flag, no
case anywhere."""

from __future__ import annotations

import copy
import json
from typing import Any, Dict, Mapping, Optional, Sequence

import pytest
from genoarch_entry import AllowList, AttestationMissing, ReplayStepClient, run_question
from genoarch_entry.dossier import CASE_BOUND, ENVELOPE_STAGES, NEVER_OFFERED
from genoarch_entry.texts import F1B_TEXTS
from genoarch_schema.stage import KNOWN_RESOLVE_ACTIONS

from ._helpers import FIXTURES, LATER_GATES, NOW_GATES, allowlist, load_json, stand_in_hits, valid_question


def _run(question=None, gates=NOW_GATES, audience="owner", client=None, allow=None, **kwargs):
    return run_question(
        question if question is not None else valid_question(),
        allow or allowlist(),
        gates,
        audience,
        client or ReplayStepClient(),
        attestation_made=True,
        **kwargs,
    )


def _envs(run) -> Dict[str, Dict[str, Any]]:
    return {e["stage"]: e for e in run.dossier["envelopes"]}


def test_the_dossier_has_exactly_fourteen_envelopes_s01_to_s14():
    run = _run()
    assert [e["stage"] for e in run.dossier["envelopes"]] == ["S%02d" % i for i in range(1, 15)] == list(ENVELOPE_STAGES)


def test_every_envelope_stage_is_classified_once():
    assert set(CASE_BOUND).isdisjoint(NEVER_OFFERED)
    assert set(CASE_BOUND) | set(NEVER_OFFERED) | {"S06", "S09", "S11", "S14"} == set(ENVELOPE_STAGES)


def test_the_case_block_is_profile_question_with_no_case_id_and_the_sentence_is_there():
    d = _run().dossier
    assert d["case"] == {"profile": "question", "case_id": None, "question_id": "q_synth00001"}
    assert d["sentence"] == "No patient case was analysed." == F1B_TEXTS["NO_CASE_SENTENCE"]
    assert d["research_use_only"] is True


def test_the_offered_public_record_steps_succeeded_and_carry_the_research_use_flag():
    envs = _envs(_run())
    for stage in ("S06", "S09", "S14"):
        assert envs[stage]["status"] == "SUCCEEDED" and envs[stage]["research_use_only"] is True
        assert len(envs[stage]["output_hash"]) == 64 and envs[stage]["pins"]


def test_case_bound_steps_are_skipped_no_case_with_the_way_out():
    envs = _envs(_run())
    for stage in CASE_BOUND:
        e = envs[stage]
        assert e["status"] == "SKIPPED" and e["skip_reason"] == "no_case" and e["resolves_with"] == {"kind": "enter_case"}
        assert e["message"] == F1B_TEXTS["SKIP_NO_CASE"].format(stage=stage)  # names the step and the way out


def test_the_resolves_with_kind_is_one_the_schema_package_lists_for_sx1():
    assert KNOWN_RESOLVE_ACTIONS["enter_case"] == "SX1"


def test_steps_10_12_13_are_skipped_not_offered():
    envs = _envs(_run())
    for stage in NEVER_OFFERED:
        assert envs[stage]["status"] == "SKIPPED" and envs[stage]["skip_reason"] == "not_offered"
        assert "resolves_with" not in envs[stage]


def test_4c_is_a_sub_block_of_s04_and_s04_itself_is_skipped_no_case():
    run = _run()
    assert run.dossier["sub_blocks"] == ["4c"]
    assert _envs(run)["S04"]["skip_reason"] == "no_case"
    assert "4c" not in [e["stage"] for e in run.dossier["envelopes"]]


def test_a_step_that_is_offered_but_was_not_requested_is_skipped_not_requested():
    q = valid_question()
    q["stages"] = ["6"]
    run = _run(q)
    envs = _envs(run)
    assert envs["S06"]["status"] == "SUCCEEDED"
    for stage in ("S09", "S11", "S14"):
        assert envs[stage]["skip_reason"] == "not_requested" and envs[stage]["message"] == F1B_TEXTS["SKIP_NOT_REQUESTED"].format(stage=stage)
    assert run.dossier["sub_blocks"] == []


def test_step_11_without_the_purpose_flag_is_denied_with_the_use_code_and_nothing_is_sent():
    run = _run()
    e = _envs(run)["S11"]
    assert e["status"] == "DENIED" and e["code"] == "GOV_USE_NOT_PERMITTED" and e["nothing_sent"] is True
    assert e["message"] == F1B_TEXTS["GOV_USE_NOT_PERMITTED"]
    assert not any(json.loads(p)["stage"] == "S11" for p in run.egress)


def test_step_11_with_the_purpose_flag_on_succeeds_for_an_owner_and_for_an_outside_user_once_the_gates_pass():
    envs = _envs(_run(drug_development_research=True))
    assert envs["S11"]["status"] == "SUCCEEDED"
    envs = _envs(_run(gates=LATER_GATES, audience="outside", drug_development_research=True))
    assert envs["S11"]["status"] == "SUCCEEDED"
    outside_refused = _run(gates=NOW_GATES, audience="outside", drug_development_research=True)
    assert outside_refused.refused == "QS_STAGE_OFF" and outside_refused.dossier is None and outside_refused.egress == ()


def test_the_dossier_states_which_record_kind_it_came_from():
    assert _run().dossier["governance"] == {"kind": "question", "data_class": "C0", "egress_ceiling": "E1"}


def test_a_step_that_is_not_question_capable_is_skipped_not_offered_even_when_requested():
    raw = load_json(FIXTURES / "question_allowlist.synthetic.json")
    raw["stages"]["9"]["question_capable"] = False
    run = _run(allow=AllowList.from_mapping(raw))
    assert _envs(run)["S09"]["skip_reason"] == "not_offered"
    assert not any(json.loads(p)["stage"] == "S09" for p in run.egress)


def test_4c_with_no_gene_in_the_question_is_not_run_and_says_why():
    q = valid_question()
    q["genes"] = []
    run = _run(q)
    assert run.dossier["sub_blocks"] == [] and run.dossier["sub_blocks_not_run"] == [{"sub_block": "4c", "reason": "no_gene_in_question"}]
    assert not any(json.loads(p)["stage"] == "4c" for p in run.egress)


def test_the_allow_list_version_and_digest_are_pinned_on_the_run():
    run = _run()
    assert run.dossier["run"]["allowlist_version"] == "al-1" and run.dossier["run"]["allowlist_digest"] == allowlist().digest
    assert set(run.dossier["run"]["step_pins"]) == {"S06", "S09", "S14"}


def test_the_dossier_is_deterministic_and_its_digest_follows_the_content():
    a, b = _run(), _run()
    assert json.dumps(a.dossier, sort_keys=True) == json.dumps(b.dossier, sort_keys=True)
    q = valid_question()
    q["stages"] = ["6"]
    assert _run(q).dossier["dossier_digest"] != a.dossier["dossier_digest"]


class _Recorder:
    def __init__(self) -> None:
        self.calls: list = []

    def call(self, stage: str, ids: Sequence[str], *, knowledge_asof: Optional[str], mechanism_set: Sequence[str]) -> Mapping[str, Any]:
        self.calls.append((stage, tuple(ids), knowledge_asof, tuple(mechanism_set)))
        return {"synthetic": True, "pins": []}


def test_the_as_of_date_and_the_mechanism_go_to_every_step_including_4c():
    recorder = _Recorder()
    _run(client=recorder)
    assert [c[0] for c in recorder.calls] == ["S06", "S09", "S14", "4c"]
    assert all(c[2] == "2025-06-01" and c[3] == ("GoF",) for c in recorder.calls)
    assert recorder.calls[3][1] == ("HGNC:900001",)  # 4c is gene-level: no disease identifier


def test_a_refused_question_sends_nothing_and_builds_no_dossier_for_all_fifteen_invalid_cases():
    from ._helpers import cases, invalid_question

    client = ReplayStepClient()
    for item in cases()["invalid"]:
        run = run_question(invalid_question(item), allowlist(), NOW_GATES, "owner", client, attestation_made=True)
        assert run.refused == item["expect"] and run.dossier is None and run.record is None and run.egress == ()
    assert client.calls == []


@pytest.mark.parametrize("flag", [False, None, 1, "yes"])
def test_without_the_per_run_attestation_nothing_runs(flag):
    client = ReplayStepClient()
    with pytest.raises(AttestationMissing):
        run_question(valid_question(), allowlist(), NOW_GATES, "owner", client, attestation_made=flag)  # type: ignore[arg-type]
    assert client.calls == []


def test_the_fixed_texts_in_the_dossier_pass_the_stand_in_lint():
    d = _run().dossier
    texts = [e.get("message", "") for e in d["envelopes"]] + [d["sentence"]]
    assert not [t for t in texts if stand_in_hits(t)]


def test_no_case_field_exists_anywhere_in_the_dossier():
    text = json.dumps(_run().dossier)
    assert '"case_id": null' in text and "case_synth" not in text
    assert not copy.deepcopy(_run().dossier)["case"].get("case_id")
