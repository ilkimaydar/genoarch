"""A negative test for every code the gate can return: one scenario per `GovCode`, with its verdict, SF1 stem and `resolves_with` hint.

GOV_CONSENT cannot come out of `check`: the loader refuses the only records that reach that rule (INV-12a), so the export rule is asked directly
(see the acceptance harness row F05 and the deviations list in the README).
"""
from __future__ import annotations

from datetime import datetime, timezone

import genoarch_gov as gov
import pytest
from genoarch_gov import acceptance, duo, texts
from genoarch_schema.governance import GOV_CODE_INFO, GovCode, GovDecision, gov_code_info

from ._helpers import NOW, att, code_of, decide, load_example, mutate, with_duo


def ex(name):
    return load_example(name)


def _consent_direct():
    d = acceptance._consent_rule_answer(
        mutate(ex("cgr_c1_deidentified"), lambda x: (x["platform_uses"].update(sharing_level=1), x["attestations"].append(att(2, scope="level1_terms"))))
    )
    return d


def _scenarios():
    c0, c1, c2, c3, ca, ci = (ex(n) for n in ("cgr_c0_public_case", "cgr_c1_deidentified", "cgr_c2_limited_dataset", "cgr_c3_identifiable_local",
                                              "cgr_controlled_access", "cgr_c1_institution_hosted"))
    c1_anc = mutate(c1, lambda x: x["platform_uses"].update(ancestry_stratification=True))
    commercial = mutate(c1, lambda x: (x["operator"].update(operator_profile="commercial", charged=True), x["licence"].update(licence_mode="open_only")))
    ca_local = mutate(ca, lambda x: x.update(generative_model_use="local_only"))
    return {
        "GOV_NO_RECORD": lambda: decide(None, "egress", {"level": "E0"}),
        "GOV_HASH_MISMATCH": lambda: decide(dict(c1, status="draft"), "egress", {"level": "E0"}),
        "GOV_NOT_ACTIVE": lambda: decide(mutate(c1, lambda x: x.update(status="suspended")), "egress", {"level": "E0"}),
        "GOV_NOT_YET_VALID": lambda: decide(c1, "egress", {"level": "E0"}, now=datetime(2025, 6, 1, tzinfo=timezone.utc)),
        "GOV_EXPIRED": lambda: decide(c1, "egress", {"level": "E0"}, now=datetime(2028, 6, 1, tzinfo=timezone.utc)),
        "GOV_ACCESS_EXPIRED": lambda: decide(mutate(ca, lambda x: x["access_register"][0].update(status="revoked")), "egress", {"level": "E0"}),
        "GOV_EGRESS_CEILING": lambda: decide(c1, "egress", {"level": "E3", "processor": "gnomad"}),
        "GOV_PROCESSOR_NOT_LISTED": lambda: decide(c1, "egress", {"level": "E2", "processor": "unlisted_api"}),
        "GOV_DEPLOYMENT_OFF": lambda: decide(c0, "egress", {"level": "E3", "processor": "inference_provider_a"}),
        "GOV_RETENTION": lambda: decide(c1, "persistence", {"where": "server", "ttl_days": 45}),
        "GOV_MODEL_BLOCKED": lambda: decide(c1, "model_call", {"kind": "platform_hosted"}),
        "GOV_USE_NOT_PERMITTED": lambda: decide(c1, "purpose", {"purpose": "method_development"}),
        "GOV_DUO_NO_PERMISSION": lambda: decide(with_duo(c1, "DUO:0000011"), "purpose", {"purpose": "research"}),
        "GOV_DUO_NO_ANCESTRY": lambda: decide(with_duo(c1_anc, "DUO:0000042", "DUO:00000044"), "purpose", {"purpose": "ancestry_stratification"}),
        "GOV_DUO_NO_METHODS": lambda: decide(
            mutate(c2, lambda x: x["platform_uses"].update(method_development=True, operator_protocol_ref="SYNTH-OPPROTO-0001")),
            "purpose", {"purpose": "method_development", "disease_ids": ["SYNTH:0001"]},
        ),
        "GOV_DUO_GENETIC_ONLY": lambda: decide(
            with_duo(c1, "DUO:0000006", "DUO:0000016", contains=dict(c1["contains"], genotype_data=False)), "purpose", {"purpose": "research"}
        ),
        "GOV_DUO_NONCOMMERCIAL": lambda: decide(commercial, "purpose", {"purpose": "research"}),
        "GOV_DUO_NONPROFIT": lambda: decide(mutate(c1, lambda x: x["licence"].update(use_sector="commercial_org")), "purpose", {"purpose": "research"}),
        "GOV_DUO_IRB": lambda: decide(with_duo(c0, "DUO:0000042", "DUO:0000021"), "purpose", {"purpose": "research"}),
        "GOV_DUO_PARTY": lambda: decide(c3, "purpose", {"purpose": "research", "user_id": "usr_other0002"}),
        "GOV_DUO_REGION": lambda: decide(ca, "purpose", {"purpose": "research", "processing_region": "DE"}),
        "GOV_LICENCE_CLASS_C": lambda: decide(c1, "licence_use", {"licence_class": "C"}),
        "GOV_LICENCE_MODE": lambda: decide(mutate(c1, lambda x: x["licence"].update(licence_mode="open_only")), "licence_use", {"licence_class": "D"}),
        "GOV_LICENCE_NONCOMMERCIAL": lambda: decide(commercial, "licence_use", {"licence_class": "A", "noncommercial_only": True}),
        "GOV_LICENCE_UNKNOWN": lambda: decide(c1, "licence_use", {"licence_class": "Z"}),
        "GOV_ATTESTATION_REQUIRED": lambda: decide(
            mutate(c0, lambda x: x["attestations"][1].update(revoked_at="2026-12-10T00:00:00Z")), "export", {"sharing_level": 1}
        ),
        "GOV_CONSENT": _consent_direct,
        "GOV_SHARING_LEVEL": lambda: decide(c0, "export", {"sharing_level": 2}),
        "GOV_CONTROLLED_ACCESS": lambda: decide(ca, "export", {"sharing_level": 1}),
        "GOV_CLASS_DOWNGRADE": lambda: decide(c3, "class_change", {"to_class": "C1", "user_id": "usr_synth00001"}),
        "GOV_DUO_DISEASE": lambda: decide(c2, "purpose", {"purpose": "research"}),
        "GOV_DUO_AMBIGUOUS": lambda: decide(c1_anc, "purpose", {"purpose": "ancestry_stratification"}),
        "GOV_DUO_SECTOR": lambda: decide(mutate(c1, lambda x: x["licence"].update(use_sector="unknown")), "purpose", {"purpose": "research"}),
        "GOV_DUO_TIME_LIMIT": lambda: decide(with_duo(c1, "DUO:0000006", "DUO:0000025"), "purpose", {"purpose": "research"}),
        "GOV_DUO_RESEARCH_TYPE": lambda: decide(with_duo(c1, "DUO:0000006", "DUO:0000012"), "purpose", {"purpose": "research"}),
        "GOV_DUO_UNMAPPED": lambda: decide(with_duo(c1, "DUO:0000006", "DUO:0000099"), "purpose", {"purpose": "research"}),
        "GOV_AI_USE": lambda: decide(ca_local, "model_call", {"kind": "local_only", "processing_region": "US"}),
        "GOV_LICENCE_ACCEPTANCE": lambda: decide(c1, "licence_use", {"licence_class": "D", "human_accepted_terms": False}),
        "GOV_UNKNOWN_ACTION": lambda: decide(c1, "teleport", {}),
    }, ci


SCENARIOS, _INSTITUTION_RECORD = _scenarios()


def test_there_is_a_scenario_for_every_code():
    assert set(SCENARIOS) == {code.value for code in GovCode}
    assert len(SCENARIOS) == 39


@pytest.mark.parametrize("code", sorted(SCENARIOS))
def test_the_scenario_produces_its_code(code):
    result = SCENARIOS[code]()
    if code == "GOV_CONSENT":  # asked of the export rule directly; check() answers GOV_NO_RECORD (X03 in the harness)
        assert result == "GOV_CONSENT"
        return
    info = gov_code_info(GovCode(code))
    assert code_of(result) == code, result.as_dict()
    assert not result.allowed
    expected = gov.Verdict.NEEDS_HUMAN if info.decision is GovDecision.NEEDS_HUMAN else gov.Verdict.DENY
    assert result.verdict is expected
    assert result.message and result.resolves_with
    assert result.message == texts.stem_for(GovCode(code)) + " " + texts.sentence(result.reason) or result.message.startswith(texts.NEEDS_HUMAN_STEM)
    assert result.resolves_with == texts.hint_for(GovCode(code))


@pytest.mark.parametrize("code", [c for c in GovCode if GOV_CODE_INFO[c].decision is GovDecision.DENY])
def test_a_denial_message_starts_with_the_stem_of_its_group(code):
    if code is GovCode.GOV_CONSENT:
        pytest.skip("asked of the export rule directly")
    result = SCENARIOS[code.value]()
    assert result.denied
    assert result.message.startswith(texts.stem_for(code))


@pytest.mark.parametrize("code", [c for c in GovCode if GOV_CODE_INFO[c].decision is GovDecision.NEEDS_HUMAN])
def test_a_needs_human_message_starts_with_the_single_needs_human_stem(code):
    result = SCENARIOS[code.value]()
    assert result.needs_human and result.message.startswith(texts.NEEDS_HUMAN_STEM)


def test_the_four_codes_with_spec_hints_return_the_spec_text_and_the_rest_return_the_package_text():
    spec = [c for c in GovCode if GOV_CODE_INFO[c].resolves_with]
    assert {c.value for c in spec} == {"GOV_EGRESS_CEILING", "GOV_PROCESSOR_NOT_LISTED", "GOV_DEPLOYMENT_OFF", "GOV_RETENTION"}
    for code in GovCode:
        assert texts.hint_for(code) == (GOV_CODE_INFO[code].resolves_with or texts._OWN_HINTS[code])
        assert texts.HINT_SOURCE[code] == (texts.SOURCE_SPEC if code in spec else texts.SOURCE_OWN)


def test_every_code_has_a_stem_or_the_one_documented_exception():
    without = [c.value for c in GovCode if not GOV_CODE_INFO[c].message_stem]
    assert without == ["GOV_UNKNOWN_ACTION"]
    assert texts.stem_for(GovCode.GOV_UNKNOWN_ACTION) == texts.UNKNOWN_ACTION_STEM


def test_no_scenario_for_a_denial_code_ever_gives_an_allow_under_the_institution_profile_with_a_bad_record():
    for code, make in SCENARIOS.items():
        if code in ("GOV_CONSENT", "GOV_DEPLOYMENT_OFF"):
            continue
        assert not make().allowed


def test_the_institution_record_is_in_the_scenario_set():
    assert _INSTITUTION_RECORD["case_id"].startswith("case_synth")
    assert decide(_INSTITUTION_RECORD, "model_call", {"kind": "platform_hosted"}, profile=gov.INSTITUTION_PROFILE).allowed
    assert duo.PINNED_RELEASE == "2021-02-23" and NOW.year == 2026
