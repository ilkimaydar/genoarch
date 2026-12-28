"""The DUO resolver: the pinned table, the gate table (term -> actions it limits) and the evaluation rules."""
from __future__ import annotations

import copy
import json
import re

import genoarch_gov as gov
import pytest
from genoarch_gov import duo
from genoarch_gov.contracts import Action
from genoarch_schema.canonical import sha256_hex

from ._helpers import NAMES, T0, att, code_of, decide, duo_item, invalid_cases, load_example, mutate, with_duo

TABLE_FILE = duo.TABLE_PATH
TABLE = json.loads(TABLE_FILE.read_text(encoding="utf-8"))
PERMISSION_ABBREVS = {"NRES", "HMB", "DS", "POA", "GRU", "CC"}


# ---- the pinned table ---------------------------------------------------------------------------------------------------------------


def test_the_table_has_23_terms_6_permissions_and_17_modifiers():
    assert len(duo.TERMS) == 23
    assert {t.abbrev for t in duo.TERMS.values() if t.kind == "permission"} == PERMISSION_ABBREVS
    assert len(duo.MODIFIERS) == 17 and len(duo.PERMISSIONS) == 6
    assert duo.RESEARCH_PERMISSIONS == {duo.ID_OF[a] for a in ("NRES", "GRU", "HMB", "DS")}


def test_the_release_is_the_one_sf1_names():
    assert duo.PINNED_RELEASE == TABLE["release"] == "2021-02-23"


def test_ids_have_the_duo_shape_and_only_npoa_has_eight_digits():
    eight = [t.abbrev for t in duo.TERMS.values() if re.fullmatch(r"DUO:[0-9]{8}", t.id)]
    assert eight == ["NPOA"] and duo.ID_OF["NPOA"] == "DUO:00000044"
    assert all(re.fullmatch(r"DUO:[0-9]{7,8}", t.id) for t in duo.TERMS.values())
    assert len({t.id for t in duo.TERMS.values()}) == 23 and len({t.abbrev for t in duo.TERMS.values()}) == 23


def test_the_npoa_id_is_flagged_for_confirmation():
    entry = next(t for t in TABLE["terms"] if t["abbrev"] == "NPOA")
    assert "confirm_before_use" in entry["id_status"]


def test_every_long_label_is_unverified_and_none_is_invented():
    assert all(t.label == "UNVERIFIED" for t in duo.TERMS.values())
    assert all(item["label_status"].startswith("UNVERIFIED") for item in TABLE["terms"])


def test_every_id_status_says_the_id_was_not_checked_against_ols4():
    assert all("not_checked_against_ols4" in t.id_status or "confirm_before_use" in t.id_status for t in duo.TERMS.values())
    assert "UNVERIFIED" in TABLE["status"]


def test_the_file_is_the_canonical_pretty_form_with_sorted_keys():
    text = TABLE_FILE.read_text(encoding="utf-8")
    assert text == json.dumps(TABLE, indent=2, sort_keys=True) + "\n"


def test_the_table_is_pinned_by_its_hash():
    assert sha256_hex(TABLE) == duo.PINNED_TABLE_SHA256


def test_a_changed_table_is_refused(monkeypatch, tmp_path):
    changed = copy.deepcopy(TABLE)
    changed["terms"][0]["label"] = "A made-up long label"
    path = tmp_path / "duo_pinned.json"
    path.write_text(json.dumps(changed, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    monkeypatch.setattr(duo, "TABLE_PATH", path)
    with pytest.raises(duo.DuoTableError, match="PINNED_TABLE_SHA256"):
        duo._load_table()


def test_a_table_with_a_duplicate_key_is_refused(monkeypatch, tmp_path):
    path = tmp_path / "duo_pinned.json"
    path.write_text('{"release": "2021-02-23", "release": "2022-01-01"}', encoding="utf-8")
    monkeypatch.setattr(duo, "TABLE_PATH", path)
    with pytest.raises(duo.DuoTableError, match="duplicate"):
        duo._load_table()


@pytest.mark.parametrize("content", ["", "not json", "[]"])
def test_a_missing_or_broken_table_is_refused(monkeypatch, tmp_path, content):
    path = tmp_path / "duo_pinned.json"
    path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(duo, "TABLE_PATH", path)
    with pytest.raises(duo.DuoTableError):
        duo._load_table()
    monkeypatch.setattr(duo, "TABLE_PATH", tmp_path / "does_not_exist.json")
    with pytest.raises(duo.DuoTableError):
        duo._load_table()


def test_resolve_and_display_label():
    assert duo.resolve("DUO:0000042").abbrev == "GRU"
    assert duo.resolve("DUO:0000099") is None
    assert duo.display_label("DUO:0000042") == "GRU" and duo.display_label("DUO:0000099") == "DUO:0000099"
    assert duo.resolve("DUO:00000044").abbrev == "NPOA" and duo.resolve("DUO:0000044") is None


def test_the_attribution_is_cc_by_4_0_with_the_wording_marked_unverified():
    notice = duo.attribution_notice()
    assert notice["licence"] == "CC BY 4.0" and notice["required_by_sf1"] is True
    assert notice["wording_required"].startswith("UNVERIFIED") and notice["proposed_notice_status"].startswith("UNVERIFIED")
    assert "not validated as a compliance tool" in notice["proposed_notice"]
    notice["licence"] = "changed"  # a copy: the table is not affected
    assert duo.attribution_notice()["licence"] == "CC BY 4.0"
    assert "compliance tool" in TABLE["not_a_compliance_tool"]


def test_every_duo_id_in_the_examples_is_in_the_pinned_table_except_the_deliberate_unknown_ones():
    seen: set[str] = set()
    for name in NAMES:
        rec = load_example(name)
        for item in rec["use_limits"]["duo"] + [d for a in rec["access_register"] for d in a["duo"]]:
            seen.add(item["id"])
            seen.update(m["id"] for m in item["modifiers"])
            assert item["version"] == duo.PINNED_RELEASE
    assert seen and all(duo.resolve(i) for i in seen)
    for case in invalid_cases():
        for item in case["record"]["use_limits"]["duo"]:
            assert item["version"] == duo.PINNED_RELEASE


# ---- the gate table -------------------------------------------------------------------------------------------------------------------


def test_the_gate_table_has_one_entry_for_each_pinned_term():
    assert set(duo.GATE_TABLE) == set(duo.TERMS)
    for term_id, entry in duo.GATE_TABLE.items():
        assert entry.abbrev == duo.TERMS[term_id].abbrev
        assert entry.role in {"research_permission", "other_permission", "restriction", "obligation"}
        assert (entry.role in ("research_permission", "other_permission")) == (duo.TERMS[term_id].kind == "permission")
        assert entry.reading and isinstance(entry.outcomes, tuple)


def test_licence_use_and_class_change_never_read_the_use_limits():
    assert duo.terms_limiting(Action.LICENCE_USE) == frozenset() and duo.terms_limiting(Action.CLASS_CHANGE) == frozenset()
    assert duo.DUO_ACTIONS == {Action.EGRESS, Action.PERSISTENCE, Action.MODEL_CALL, Action.PURPOSE, Action.EXPORT}


def test_the_two_plain_research_permissions_limit_nothing_and_two_modifiers_limit_only_purposes():
    assert not duo.GATE_TABLE[duo.ID_OF["NRES"]].actions and not duo.GATE_TABLE[duo.ID_OF["GRU"]].actions
    for abbrev, purposes in (("NPOA", {"ancestry_stratification"}), ("NMDS", {"method_development"}), ("HMB", {"ancestry_stratification"})):
        entry = duo.GATE_TABLE[duo.ID_OF[abbrev]]
        assert entry.actions == {Action.PURPOSE} and entry.purposes == purposes


def test_terms_limiting_lists_the_expected_terms_per_action():
    everywhere = {"DS", "POA", "CC", "GSO", "NPUNCU", "NCU", "NPU", "IRB", "TS", "US", "PS", "IS", "GS", "RS", "PUB", "COL", "MOR", "RTN"}
    for action in (Action.EGRESS, Action.PERSISTENCE, Action.MODEL_CALL, Action.EXPORT):
        assert duo.terms_limiting(action) == everywhere
    assert duo.terms_limiting(Action.PURPOSE) == everywhere | {"NPOA", "NMDS", "HMB"}


# One violation per term, on a public record that allows every action. `permission` replaces GRU as the case's permission when the term is a permission.
BASE = "cgr_c0_public_case"
REQUESTS = {
    "egress": {"level": "E2", "processor": "gnomad", "user_id": "usr_synth00001", "project_id": "prj_synth00001", "institution_id": "org_synth00001",
               "processing_region": "US", "disease_ids": ["SYNTH:0001"]},
    "persistence": {"where": "server", "ttl_days": 10, "user_id": "usr_synth00001", "project_id": "prj_synth00001", "institution_id": "org_synth00001",
                    "processing_region": "US", "disease_ids": ["SYNTH:0001"]},
    "model_call": {"kind": "local_only", "user_id": "usr_synth00001", "project_id": "prj_synth00001", "institution_id": "org_synth00001",
                   "processing_region": "US", "disease_ids": ["SYNTH:0001"]},
    "purpose": {"purpose": "research", "user_id": "usr_synth00001", "project_id": "prj_synth00001", "institution_id": "org_synth00001",
                "processing_region": "US", "disease_ids": ["SYNTH:0001"]},
    "export": {"sharing_level": 1, "user_id": "usr_synth00001", "project_id": "prj_synth00001", "institution_id": "org_synth00001",
               "processing_region": "US", "disease_ids": ["SYNTH:0001"]},
    "licence_use": {"licence_class": "A"},
    "class_change": {"to_class": "C3"},
}
PARTY_REQUEST = {"user_id": "usr_other0002", "project_id": "prj_other0002", "institution_id": "org_other0002"}


def _base_record():
    return mutate(load_example(BASE), lambda x: (x["platform_uses"].update(method_development=True), x.update(generative_model_use="local_only")))


def _scenario(abbrev):
    """(record, request overrides per action, purpose used for the purpose action) in which the term's restriction is violated."""
    base = _base_record()
    gru, term = "DUO:0000042", duo.ID_OF[abbrev]
    over: dict[str, dict] = {}
    purpose = "research"
    if abbrev in PERMISSION_ABBREVS:
        rec = with_duo(base, term)
        if abbrev == "HMB":
            purpose = "ancestry_stratification"
        if abbrev == "DS":
            over = {k: {"disease_ids": ["SYNTH:9999"]} for k in REQUESTS}
        return rec, over, purpose
    plain = {"DUO:0000042": None}  # GRU alone is the baseline permission for every modifier scenario
    assert plain
    if abbrev == "NPOA":
        return with_duo(base, gru, term), over, "ancestry_stratification"
    if abbrev == "NMDS":
        return with_duo(base, gru, term), over, "method_development"
    if abbrev == "GSO":
        return with_duo(base, gru, term, contains=dict(base["contains"], genotype_data=False)), over, purpose
    if abbrev in ("NPUNCU", "NCU"):
        rec = mutate(with_duo(base, gru, term), lambda x: (x["operator"].update(charged=True), x["licence"].update(licence_mode="open_only")))
        return rec, over, purpose
    if abbrev == "NPU":
        return mutate(with_duo(base, gru, term), lambda x: x["licence"].update(use_sector="commercial_org")), over, purpose
    if abbrev == "IRB":
        return with_duo(base, gru, term), over, purpose
    if abbrev == "TS":
        return with_duo(base, gru, term, params={"valid_to": "2026-12-01"}), over, purpose
    if abbrev in ("US", "PS", "IS"):
        field = {"US": "users", "PS": "projects", "IS": "institutions"}[abbrev]
        approved = {"US": "usr_synth00001", "PS": "prj_synth00001", "IS": "org_synth00001"}[abbrev]
        rec = with_duo(base, gru, term, params={field: [approved]})
        key = {"US": "user_id", "PS": "project_id", "IS": "institution_id"}[abbrev]
        return rec, {k: {key: PARTY_REQUEST[key]} for k in REQUESTS}, purpose
    if abbrev == "GS":
        return with_duo(base, gru, term, params={"regions": ["US"]}), {k: {"processing_region": "DE"} for k in REQUESTS}, purpose
    if abbrev == "RS":
        return with_duo(base, gru, term), over, purpose
    if abbrev == "MOR":
        return with_duo(base, gru, term, params={"moratorium_until": "2027-03-01"}), over, purpose
    return with_duo(base, gru, term), over, purpose  # PUB, COL, RTN


def _request(action, over, purpose):
    ctx = dict(REQUESTS[action])
    ctx.update(over.get(action, {}))
    if action == "purpose":
        ctx["purpose"] = purpose
    return ctx


def _same(a, b):
    return (a.verdict, a.code, a.conditions) == (b.verdict, b.code, b.conditions)


@pytest.mark.parametrize("abbrev", sorted(a for a in duo.ID_OF))
def test_each_term_changes_the_decision_for_exactly_the_actions_the_gate_table_lists(abbrev):
    record, over, purpose = _scenario(abbrev)
    baseline = with_duo(_base_record(), "DUO:0000042")
    listed = duo.GATE_TABLE[duo.ID_OF[abbrev]].actions
    for action in REQUESTS:
        request = _request(action, over, purpose)
        base_request = _request(action, {}, purpose)
        with_term = decide(record, action, request, profile=gov.INSTITUTION_PROFILE)
        without = decide(baseline, action, base_request, profile=gov.INSTITUTION_PROFILE)
        changed = not _same(with_term, without)
        assert changed == (Action(action) in listed), (abbrev, action)


@pytest.mark.parametrize("abbrev", ["NPOA", "NMDS", "HMB"])
def test_a_purpose_specific_term_leaves_the_other_purposes_alone(abbrev):
    record, _, own = _scenario(abbrev)
    others = [p for p in ("research", "ancestry_stratification", "drug_development_research", "method_development") if p != own]
    baseline = with_duo(_base_record(), "DUO:0000042")
    for purpose in others:
        assert _same(decide(record, "purpose", {"purpose": purpose}), decide(baseline, "purpose", {"purpose": purpose})), purpose


# ---- evaluation order and the unknown -------------------------------------------------------------------------------------------------


def test_a_deny_beats_a_human_reading_beats_an_allow():
    rec = with_duo(_base_record(), "DUO:0000042", "DUO:0000012", "DUO:0000016", contains=dict(_base_record()["contains"], genotype_data=False))  # RS and GSO
    assert code_of(decide(rec, "purpose", {"purpose": "research"})) == "GOV_DUO_GENETIC_ONLY"
    human_only = with_duo(_base_record(), "DUO:0000042", "DUO:0000012")
    assert decide(human_only, "purpose", {"purpose": "research"}).needs_human


def test_an_unknown_term_cannot_hide_a_deny():
    rec = with_duo(_base_record(), "DUO:0000042", "DUO:00000044", "DUO:0000099")
    assert code_of(decide(rec, "purpose", {"purpose": "ancestry_stratification"})) == "GOV_DUO_NO_ANCESTRY"
    assert code_of(decide(rec, "purpose", {"purpose": "research"})) == "GOV_DUO_UNMAPPED"


def test_an_unknown_term_with_no_research_permission_goes_to_a_human_and_is_never_a_silent_denial_or_allow():
    rec = with_duo(_base_record(), "DUO:0000099")
    d = decide(rec, "purpose", {"purpose": "research"})
    assert d.needs_human and code_of(d) == "GOV_DUO_UNMAPPED"


def test_an_item_that_names_another_duo_release_goes_to_a_human():
    def other_release(x):
        x["use_limits"]["duo"] = [dict(duo_item("DUO:0000042"), version="2022-01-01")]

    d = decide(mutate(_base_record(), other_release), "purpose", {"purpose": "research"})
    assert d.needs_human and code_of(d) == "GOV_DUO_UNMAPPED" and "release" in d.reason


def test_without_any_use_limit_the_case_is_not_limited_by_duo():
    assert decide(_base_record(), "purpose", {"purpose": "research"}).verdict is gov.Verdict.ALLOW


def test_two_items_are_read_together():
    def two(x):
        x["use_limits"]["duo"] = [duo_item("DUO:0000006", "DUO:0000019"), duo_item("DUO:0000042", "DUO:0000020")]

    d = decide(mutate(_base_record(), two), "purpose", {"purpose": "ancestry_stratification"})
    assert d.allowed and d.conditions == ("obligation:publication_required", "obligation:collaboration_required")


def test_the_disease_specific_permission_is_satisfied_by_a_matching_disease_id_or_by_a_broader_permission():
    ds = with_duo(_base_record(), "DUO:0000007", params={"disease_ids": ["SYNTH:0001"]})
    assert code_of(decide(ds, "purpose", {"purpose": "research", "disease_ids": ["SYNTH:0001", "SYNTH:0002"]})) == "OK"
    assert code_of(decide(ds, "purpose", {"purpose": "research", "disease_ids": ["SYNTH:0002"]})) == "GOV_DUO_DISEASE"
    broader = mutate(ds, lambda x: x["use_limits"]["duo"].append(duo_item("DUO:0000042")))
    assert code_of(decide(broader, "purpose", {"purpose": "research"})) == "OK"


def test_the_access_register_duo_lists_are_recorded_and_not_evaluated():
    rec = mutate(
        load_example("cgr_controlled_access"),
        lambda x: x["access_register"][0].update(duo=[duo_item("DUO:0000011")]),  # POA alone would deny if it were evaluated
    )
    assert code_of(decide(rec, "egress", {"level": "E0"})) == "OK"
    assert att(1)["scope"] == "intake" and T0.endswith("Z")
