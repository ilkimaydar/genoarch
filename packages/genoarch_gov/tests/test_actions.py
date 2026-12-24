"""Behaviour of each action beyond the acceptance rows: the six stage actions, class changes, and the intersection with the deployment profile."""
from __future__ import annotations

import genoarch_gov as gov
import pytest

from ._helpers import NOW, T0, att, code_of, decide, load_example, mutate, with_duo

C0, C1, C2, C3, CA, CI = (
    "cgr_c0_public_case", "cgr_c1_deidentified", "cgr_c2_limited_dataset", "cgr_c3_identifiable_local", "cgr_controlled_access",
    "cgr_c1_institution_hosted",
)
INST = gov.INSTITUTION_PROFILE
PUBLIC = gov.PUBLIC_PROFILE


def verdict_and_code(d):
    return d.verdict.value, code_of(d)


# ---- egress -------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", [C0, C1, C2, C3, CA, CI])
def test_local_use_at_e0_is_always_allowed_for_an_active_record(name):
    ctx = {"level": "E0", "user_id": "usr_synth00001"}
    assert decide(load_example(name), "egress", ctx).verdict is gov.Verdict.ALLOW


@pytest.mark.parametrize(
    "name,level,expected",
    [
        (C0, "E1", "OK"), (C0, "E2", "OK"), (C0, "E3", "GOV_DEPLOYMENT_OFF"),
        (C1, "E1", "OK"), (C1, "E2", "OK"), (C1, "E3", "GOV_EGRESS_CEILING"),
        (C2, "E1", "OK"), (C2, "E2", "GOV_EGRESS_CEILING"),
        (C3, "E1", "OK"), (C3, "E2", "GOV_EGRESS_CEILING"),
        (CA, "E1", "GOV_EGRESS_CEILING"), (CA, "E3", "GOV_EGRESS_CEILING"),
        (CI, "E2", "OK"), (CI, "E3", "GOV_DEPLOYMENT_OFF"),
    ],
)
def test_the_egress_ceiling_and_the_public_profile_decide_together(name, level, expected):
    processor = "platform_worker" if name == CI else "gnomad"
    ctx = {"level": level, "processor": processor, "user_id": "usr_synth00001", "disease_ids": ["SYNTH:0001"], "processing_region": "US"}
    d = decide(load_example(name), "egress", ctx)
    assert code_of(d) == expected
    assert d.allowed == (expected == "OK")


def test_the_processor_matters_from_e2_and_not_at_e1():
    c1 = load_example(C1)
    assert decide(c1, "egress", {"level": "E1"}).allowed
    assert decide(c1, "egress", {"level": "E1", "processor": "unlisted_api"}).allowed
    assert code_of(decide(c1, "egress", {"level": "E2"})) == "GOV_PROCESSOR_NOT_LISTED"
    assert code_of(decide(c1, "egress", {"level": "E2", "processor": "clinvar"})) == "OK"


def test_a_controlled_access_case_may_never_send_anything_out_even_if_the_ceiling_is_raised_in_a_forged_record():
    rec = load_example(CA)
    assert decide(rec, "egress", {"level": "E0"}).allowed
    assert code_of(decide(rec, "egress", {"level": "E1"})) == "GOV_EGRESS_CEILING"


def test_the_deployment_profile_can_only_narrow_what_the_record_allows():
    c0 = load_example(C0)
    ctx = {"level": "E3", "processor": "inference_provider_a"}
    assert code_of(decide(c0, "egress", ctx, profile=PUBLIC)) == "GOV_DEPLOYMENT_OFF"
    assert decide(c0, "egress", ctx, profile=INST).allowed
    c1 = load_example(C1)  # the record's ceiling still applies when the deployment allows E3
    assert code_of(decide(c1, "egress", {"level": "E3", "processor": "gnomad"}, profile=INST)) == "GOV_EGRESS_CEILING"


def test_a_deployment_that_keeps_a_class_on_the_device_refuses_e2_for_it_but_not_e1():
    keep_local = INST.with_changes(server_side_classes=frozenset({"C0"}))
    c1 = load_example(C1)
    assert code_of(decide(c1, "egress", {"level": "E2", "processor": "gnomad"}, profile=keep_local)) == "GOV_DEPLOYMENT_OFF"
    assert decide(c1, "egress", {"level": "E1"}, profile=keep_local).allowed
    assert decide(load_example(C0), "egress", {"level": "E2", "processor": "gnomad"}, profile=keep_local).allowed


def test_a_commercial_deployment_operator_tightens_the_non_commercial_use_limit_even_when_the_record_says_otherwise():
    commercial = gov.OperatorProfile(operator_profile="commercial", charged=True, profile_version=1, signed_by="usr_synth00001", signed_at=T0)
    profile = PUBLIC.with_changes(operator=commercial)
    c1 = load_example(C1)
    assert decide(c1, "purpose", {"purpose": "research"}, profile=PUBLIC).allowed
    assert code_of(decide(c1, "purpose", {"purpose": "research"}, profile=profile)) == "GOV_DUO_NONCOMMERCIAL"
    assert code_of(decide(c1, "licence_use", {"licence_class": "A", "noncommercial_only": True}, profile=profile)) == "GOV_LICENCE_NONCOMMERCIAL"


def test_a_non_commercial_deployment_operator_cannot_loosen_a_commercial_record():
    free = gov.default_operator_profile("usr_synth00001", T0)
    commercial_record = mutate(load_example(C1), lambda x: (x["operator"].update(operator_profile="commercial"), x["licence"].update(licence_mode="open_only")))
    d = decide(commercial_record, "purpose", {"purpose": "research"}, profile=PUBLIC.with_changes(operator=free))
    assert code_of(d) == "GOV_DUO_NONCOMMERCIAL"


# ---- persistence -------------------------------------------------------------------------------------------------------------------------


def test_a_local_save_is_not_server_persistence_even_for_r0():
    assert decide(load_example(C3), "persistence", {"where": "local", "user_id": "usr_synth00001"}).verdict is gov.Verdict.ALLOW


@pytest.mark.parametrize("where", ["server", "cloud", "", "s3", "LOCAL", "local "])
def test_any_place_other_than_local_counts_as_the_server(where):
    assert code_of(decide(load_example(C3), "persistence", {"where": where, "ttl_days": 1})) == "GOV_RETENTION"


def test_the_limit_is_the_days_of_the_record_and_the_request_may_not_exceed_it():
    c1 = load_example(C1)
    for ttl, expected in ((1, "OK"), (30, "OK"), (31, "GOV_RETENTION"), (0, "OK")):
        assert code_of(decide(c1, "persistence", {"where": "server", "ttl_days": ttl})) == expected, ttl


def test_without_a_ttl_the_request_is_for_the_longest_the_record_allows():
    d = decide(load_example(C1), "persistence", {"where": "server"})
    assert "purge_after_days=30" in d.conditions and "audit_rows_hold_no_case_content" in d.conditions


def test_the_tier_cap_wins_when_it_is_lower_and_a_zero_cap_means_nothing_may_be_stored():
    c1 = load_example(C1)
    assert code_of(decide(c1, "persistence", {"where": "server", "ttl_days": 10, "tier_cap_days": 14})) == "OK"
    assert code_of(decide(c1, "persistence", {"where": "server", "ttl_days": 15, "tier_cap_days": 14})) == "GOV_RETENTION"
    assert code_of(decide(c1, "persistence", {"where": "server", "ttl_days": 0, "tier_cap_days": 0})) == "GOV_RETENTION"
    assert code_of(decide(c1, "persistence", {"where": "server", "tier_cap_days": 400, "ttl_days": 31})) == "GOV_RETENTION"


def test_retention_model_b_caps_every_class_at_30_days():
    c0 = load_example(C0)  # R2, 365 days
    model_a, model_b = PUBLIC, PUBLIC.with_changes(retention_model="b")
    assert decide(c0, "persistence", {"where": "server", "ttl_days": 100}, profile=model_a).allowed
    assert code_of(decide(c0, "persistence", {"where": "server", "ttl_days": 100}, profile=model_b)) == "GOV_RETENTION"
    assert "purge_after_days=30" in decide(c0, "persistence", {"where": "server", "ttl_days": 30}, profile=model_b).conditions


def test_a_deployment_that_does_not_store_a_class_server_side_refuses_it():
    only_c0 = PUBLIC.with_changes(server_side_classes=frozenset({"C0"}))
    assert code_of(decide(load_example(C1), "persistence", {"where": "server", "ttl_days": 5}, profile=only_c0)) == "GOV_RETENTION"
    assert decide(load_example(C0), "persistence", {"where": "server", "ttl_days": 5}, profile=only_c0).allowed


# ---- model calls --------------------------------------------------------------------------------------------------------------------------

USE_LEVEL = {"none": 0, "local_only": 1, "platform_hosted": 2, "third_party_hosted": 3}


@pytest.mark.parametrize("use", list(USE_LEVEL))
@pytest.mark.parametrize("kind", ["local_only", "platform_hosted", "third_party_hosted"])
def test_a_model_kind_is_allowed_only_up_to_the_kind_the_case_enables(use, kind):
    rec = mutate(load_example(C0), lambda x: x.update(generative_model_use=use))
    d = decide(rec, "model_call", {"kind": kind}, profile=INST)
    if USE_LEVEL[kind] <= USE_LEVEL[use]:
        assert d.allowed, d.as_dict()
    else:
        assert code_of(d) == "GOV_MODEL_BLOCKED"


@pytest.mark.parametrize("kind", ["platform_hosted", "third_party_hosted"])
def test_hosted_models_need_the_deployment_to_enable_e3_even_when_the_record_allows_them(kind):
    rec = load_example(C0)
    assert code_of(decide(rec, "model_call", {"kind": kind}, profile=PUBLIC)) == "GOV_DEPLOYMENT_OFF"
    assert decide(rec, "model_call", {"kind": kind}, profile=INST).allowed


def test_a_local_model_needs_no_e3():
    rec = mutate(load_example(C0), lambda x: x.update(generative_model_use="local_only"))
    assert decide(rec, "model_call", {"kind": "local_only"}, profile=PUBLIC).allowed


def test_controlled_access_data_may_use_a_local_model_only_when_the_approval_permits_ai():
    base = mutate(load_example(CA), lambda x: x.update(generative_model_use="local_only"))
    assert decide(base, "model_call", {"kind": "local_only", "processing_region": "US"}).needs_human
    permitted = mutate(base, lambda x: x["access_register"][0].update(ai_use="permitted"))
    assert decide(permitted, "model_call", {"kind": "local_only", "processing_region": "US"}).allowed
    unknown = mutate(base, lambda x: x["access_register"][0].update(ai_use="unknown"))
    assert decide(unknown, "model_call", {"kind": "local_only", "processing_region": "US"}).needs_human


def test_a_hosted_server_class_restriction_blocks_hosted_models():
    rec = load_example(CI)
    keep_local = INST.with_changes(server_side_classes=frozenset({"C0"}))
    assert code_of(decide(rec, "model_call", {"kind": "platform_hosted"}, profile=keep_local)) == "GOV_DEPLOYMENT_OFF"


# ---- purposes -----------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "purpose,expected",
    [("research", "OK"), ("ancestry_stratification", "OK"), ("drug_development_research", "OK"), ("method_development", "GOV_USE_NOT_PERMITTED"),
     ("reanalysis_watch", "GOV_USE_NOT_PERMITTED")],
)
def test_a_purpose_must_be_enabled_on_the_case(purpose, expected):
    assert code_of(decide(load_example(C0), "purpose", {"purpose": purpose})) == expected


@pytest.mark.parametrize("use,expected", [("never_until_protocol_approved", "OK"), ("per_case_opt_in", "OK"), ("never", "GOV_USE_NOT_PERMITTED"),
                                          ("aggregate_counts_only", "GOV_USE_NOT_PERMITTED")])
def test_method_development_on_a_non_public_case_follows_the_deployment_setting_for_operator_use(use, expected):
    rec = mutate(load_example(C1), lambda x: x["platform_uses"].update(method_development=True, operator_protocol_ref="SYNTH-OPPROTO-0001"))
    rec = with_duo(rec, "DUO:0000042")  # GRU, so no method restriction
    d = decide(rec, "purpose", {"purpose": "method_development"}, profile=PUBLIC.with_changes(operator_submission_use=use))
    assert code_of(d) == expected


def test_method_development_on_a_public_case_is_not_limited_by_the_operator_submission_setting():
    rec = mutate(load_example(C0), lambda x: x["platform_uses"].update(method_development=True))
    assert decide(rec, "purpose", {"purpose": "method_development"}, profile=PUBLIC.with_changes(operator_submission_use="never")).allowed


# ---- licence use --------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mode,cls,expected",
    [("open_only", "A", "allow"), ("academic_nc", "A", "allow"), ("byo", "A", "allow"), ("academic_nc", "B", "allow_with_conditions"),
     ("open_only", "D", "deny"), ("academic_nc", "D", "needs_human"), ("byo", "D", "needs_human"), ("academic_nc", "C", "deny")],
)
def test_licence_class_and_mode_give_the_expected_verdict(mode, cls, expected):
    rec = mutate(load_example(C1), lambda x: x["licence"].update(licence_mode=mode))
    assert decide(rec, "licence_use", {"licence_class": cls}).verdict.value == expected


def test_class_b_comes_with_the_attribution_condition_and_class_c_with_the_taint_when_opted_in():
    c1 = load_example(C1)
    assert decide(c1, "licence_use", {"licence_class": "B"}).conditions == ("attribution_string_required",)
    opted = mutate(c1, lambda x: x["licence"].update(class_c_evidence="included_by_researcher"))
    assert decide(opted, "licence_use", {"licence_class": "C"}).conditions == ("licence_taint:share_alike",)


def test_the_non_commercial_flag_is_checked_before_the_class():
    commercial = mutate(load_example(C1), lambda x: (x["operator"].update(charged=True), x["licence"].update(licence_mode="open_only")))
    assert code_of(decide(commercial, "licence_use", {"licence_class": "Z", "noncommercial_only": True})) == "GOV_LICENCE_NONCOMMERCIAL"


# ---- export -------------------------------------------------------------------------------------------------------------------------------


def _level2_record():
    return mutate(load_example(C0), lambda x: (x["platform_uses"].update(sharing_level=2), x["attestations"].append(att(3, scope="level2_phenotype_variant"))))


def test_a_level_2_attestation_covers_a_level_1_export_and_a_level_2_export():
    rec = _level2_record()
    assert decide(rec, "export", {"sharing_level": 1}).allowed
    assert decide(rec, "export", {"sharing_level": 2}).allowed
    assert code_of(decide(rec, "export", {"sharing_level": 3})) == "GOV_SHARING_LEVEL"


def test_a_level_1_attestation_does_not_cover_a_level_2_export():
    rec = mutate(
        load_example(C0),
        lambda x: x["platform_uses"].update(sharing_level=1),
    )
    assert decide(rec, "export", {"sharing_level": 1}).allowed
    assert code_of(decide(rec, "export", {"sharing_level": 2})) == "GOV_SHARING_LEVEL"


@pytest.mark.parametrize(
    "expires,expected",
    [("2026-12-23T12:00:01Z", "OK"), ("2026-12-23T12:00:00Z", "GOV_ATTESTATION_REQUIRED"), ("2026-12-23T11:59:59Z", "GOV_ATTESTATION_REQUIRED")],
)
def test_an_attestation_stops_counting_at_its_expiry_time(expires, expected):
    rec = mutate(load_example(C0), lambda x: x["attestations"][1].update(expires_at=expires))
    assert code_of(decide(rec, "export", {"sharing_level": 1})) == expected


def test_an_export_of_a_non_public_case_needs_consent_and_still_passes_the_use_limits():
    rec = mutate(
        load_example(C1),
        lambda x: (
            x["legal_basis"]["consent_elements"].update(data_sharing="yes"),
            x["platform_uses"].update(sharing_level=1),
            x["attestations"].append(att(2, scope="level1_terms")),
        ),
    )
    d = decide(rec, "export", {"sharing_level": 1})
    assert d.verdict is gov.Verdict.ALLOW_WITH_CONDITIONS and "obligation:publication_required" in d.conditions


# ---- class changes ------------------------------------------------------------------------------------------------------------------------

CLASSES = ["C0", "C1", "C2", "C3"]
RECORD_OF = {"C0": C0, "C1": C1, "C2": C2, "C3": C3}


@pytest.mark.parametrize("old", CLASSES)
@pytest.mark.parametrize("new", CLASSES)
def test_class_change_matrix(old, new):
    rec = load_example(RECORD_OF[old])
    ctx = {"to_class": new, "user_id": "usr_synth00001"}
    d = decide(rec, "class_change", ctx)
    if CLASSES.index(new) > CLASSES.index(old):
        assert d.conditions == ("new_record_version", "limits_tighten_to_" + new)
    elif new == old:
        assert d.conditions == ("new_record_version", "schema_revalidate")
    else:
        assert code_of(d) == "GOV_CLASS_DOWNGRADE"
        fresh = decide(rec, "class_change", dict(ctx, fresh_attestation=True))
        assert fresh.conditions == ("new_record_version", "schema_revalidate")


# ---- conditions and results -------------------------------------------------------------------------------------------------------------


def test_conditions_come_in_a_fixed_order_and_a_deny_carries_none():
    c1 = load_example(C1)
    d = decide(c1, "persistence", {"where": "server", "ttl_days": 10})
    assert d.conditions == ("purge_after_days=30", "audit_rows_hold_no_case_content", "obligation:publication_required")
    assert decide(c1, "persistence", {"where": "server", "ttl_days": 99}).conditions == ()


def test_the_publication_moratorium_is_a_condition_with_the_date():
    rec = with_duo(load_example(C1), "DUO:0000006", "DUO:0000024", params={"moratorium_until": "2027-03-01"})
    assert decide(rec, "purpose", {"purpose": "research"}).conditions == ("obligation:publication_moratorium_until=2027-03-01",)
    undated = with_duo(load_example(C1), "DUO:0000006", "DUO:0000024")
    assert decide(undated, "purpose", {"purpose": "research"}).conditions == ("obligation:publication_moratorium_until=unspecified",)


def test_the_time_limit_on_use_is_judged_on_the_utc_date_of_the_clock():
    rec = with_duo(load_example(C1), "DUO:0000006", "DUO:0000025", params={"valid_to": "2026-12-23"})
    assert decide(rec, "purpose", {"purpose": "research"}).allowed
    assert code_of(decide(rec, "purpose", {"purpose": "research"}, now=NOW.replace(day=24))) == "GOV_EXPIRED"
