"""The stage-facing projection: enums, two booleans and the record hash. Nothing else is reachable from the object a stage receives."""
from __future__ import annotations

import dataclasses
import gc
import json
import types

import genoarch_gov as gov
import pytest
from genoarch_gov import projection
from genoarch_schema.governance import GovernanceRecord

from ._helpers import NAMES, decide, load_example, mutate

EXPECTED = {
    "cgr_c0_public_case": dict(status="active", data_class="C0", deployment_kind="hosted_public", egress_ceiling="E3",
                               generative_model_use="third_party_hosted", retention_class="R2", licence_mode="academic_nc", sharing_level=1,
                               operator_profile="non_commercial_org", controlled_access=False, contains_free_text=False),
    "cgr_c1_deidentified": dict(status="active", data_class="C1", deployment_kind="hosted_public", egress_ceiling="E2", generative_model_use="none",
                                retention_class="R1", licence_mode="academic_nc", sharing_level=0, operator_profile="non_commercial_org",
                                controlled_access=False, contains_free_text=False),
    "cgr_c2_limited_dataset": dict(status="active", data_class="C2", deployment_kind="hosted_public", egress_ceiling="E1", generative_model_use="none",
                                   retention_class="R0", licence_mode="byo", sharing_level=0, operator_profile="non_commercial_org",
                                   controlled_access=False, contains_free_text=False),
    "cgr_c3_identifiable_local": dict(status="active", data_class="C3", deployment_kind="local_only", egress_ceiling="E1", generative_model_use="none",
                                      retention_class="R0", licence_mode="byo", sharing_level=0, operator_profile="non_commercial_org",
                                      controlled_access=False, contains_free_text=True),
    "cgr_controlled_access": dict(status="active", data_class="C2", deployment_kind="local_only", egress_ceiling="E0", generative_model_use="none",
                                  retention_class="R0", licence_mode="byo", sharing_level=0, operator_profile="non_commercial_org",
                                  controlled_access=True, contains_free_text=False),
    "cgr_c1_institution_hosted": dict(status="active", data_class="C1", deployment_kind="institution_hosted", egress_ceiling="E3",
                                      generative_model_use="platform_hosted", retention_class="R2", licence_mode="byo", sharing_level=0,
                                      operator_profile="non_commercial_org", controlled_access=False, contains_free_text=False),
}


def reachable(root):
    """Every object reachable from `root` through references, not following classes, modules or functions."""
    seen: set[int] = set()
    found: list = []
    stack = [root]
    while stack:
        obj = stack.pop()
        if id(obj) in seen:
            continue
        seen.add(id(obj))
        if isinstance(obj, (type, types.ModuleType, types.FunctionType, types.BuiltinFunctionType, types.MethodType)):
            continue
        found.append(obj)
        stack.extend(gc.get_referents(obj))
    return found


def strings_of(data):
    """The string values of a JSON-like value (not the key names, which every record shares)."""
    if isinstance(data, str):
        yield data
    elif isinstance(data, dict):
        for value in data.values():
            yield from strings_of(value)
    elif isinstance(data, list):
        for item in data:
            yield from strings_of(item)


@pytest.mark.parametrize("name", NAMES)
def test_the_view_holds_the_expected_enums_and_the_record_hash(name):
    rec = load_example(name)
    view = gov.project(rec)
    assert view.governance_hash == rec["audit"]["entry_hash"]
    for field, value in EXPECTED[name].items():
        assert getattr(view, field) == value, field


def test_the_view_has_exactly_twelve_declared_fields_and_no_others():
    assert [f.name for f in dataclasses.fields(gov.StageView)] == list(projection.PROJECTION_FIELDS)
    assert len(projection.PROJECTION_FIELDS) == 12
    view = gov.project(load_example("cgr_c3_identifiable_local"))
    assert set(view.as_dict()) == set(projection.PROJECTION_FIELDS)
    public = {n for n in dir(view) if not n.startswith("_")}
    assert public == set(projection.PROJECTION_FIELDS) | {"as_dict"}


def test_the_view_leaves_out_the_detail_the_spec_keeps_from_stages():
    data = gov.project(load_example("cgr_c1_deidentified")).as_dict()
    assert not {"legal_basis", "attestations", "access_register", "use_limits", "processors_allowed", "governance_id", "case_id", "audit"} & set(data)


def test_the_view_has_no_instance_dictionary_and_takes_no_new_attribute():
    view = gov.project(load_example("cgr_c1_deidentified"))
    assert not hasattr(view, "__dict__")
    assert hasattr(type(view), "__slots__")
    with pytest.raises((AttributeError, TypeError)):
        view.extra = "x"  # type: ignore[attr-defined]
    with pytest.raises(dataclasses.FrozenInstanceError):
        view.status = "revoked"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        del view.status  # type: ignore[misc]


def test_nothing_but_short_values_is_reachable_from_the_view():
    for name in NAMES:
        view = gov.project(load_example(name))
        kinds = {type(o) for o in reachable(view)}
        assert kinds <= {gov.StageView, str, int, bool, type(None)}, kinds


@pytest.mark.parametrize("name", NAMES)
def test_no_string_of_the_record_outside_the_projection_is_reachable_from_the_view(name):
    rec = load_example(name)
    view = gov.project(rec)
    allowed = {str(v) for v in view.as_dict().values()}
    hidden = {s for s in strings_of(rec) if len(s) >= 6 and s not in allowed}
    assert len(hidden) > 20  # the record has plenty of detail to hide: ids, references, hashes, timestamps
    reached = {o for o in reachable(view) if isinstance(o, str)}
    leaked = {s for s in hidden if any(s in r for r in reached)}
    assert not leaked, sorted(leaked)[:5]
    text = repr(view) + json.dumps(view.as_dict())
    assert not any(s in text for s in hidden)


def test_the_view_holds_no_reference_to_the_record_object():
    record, _ = gov.load_record(load_example("cgr_c1_deidentified"))
    view = gov.project(record)
    assert not any(isinstance(o, GovernanceRecord) for o in reachable(view))
    assert view not in gc.get_referents(record)
    assert not any(r is view for r in gc.get_referrers(record))


def test_a_decision_is_also_free_of_the_record():
    rec = load_example("cgr_c3_identifiable_local")
    d = decide(rec, "egress", {"level": "E1", "user_id": "usr_synth00001"})
    kinds = {type(o).__name__ for o in reachable(d)}
    assert not any("GovernanceRecord" in k or "Context" in k or "Profile" in k for k in kinds)
    assert not any(isinstance(o, GovernanceRecord) for o in reachable(d))
    hidden = {s for s in strings_of(rec) if len(s) >= 8 and s != rec["audit"]["entry_hash"]}
    reached = {o for o in reachable(d) if isinstance(o, str)}
    assert not {s for s in hidden if any(s in r for r in reached)}


def test_the_projection_of_an_instance_equals_the_projection_of_its_data():
    rec = load_example("cgr_c1_institution_hosted")
    record, _ = gov.load_record(rec)
    assert gov.project(record) == gov.project(rec)
    assert hash(gov.project(record)) == hash(gov.project(rec))


def test_the_projection_is_deterministic():
    rec = load_example("cgr_c0_public_case")
    assert json.dumps(gov.project(rec).as_dict(), sort_keys=True) == json.dumps(gov.project(rec).as_dict(), sort_keys=True)


@pytest.mark.parametrize(
    "bad,code",
    [
        (None, "GOV_NO_RECORD"), ({}, "GOV_NO_RECORD"), ("x", "GOV_NO_RECORD"), (42, "GOV_NO_RECORD"),
        (mutate(load_example("cgr_c1_deidentified"), lambda x: x.update(data_class="C9")), "GOV_NO_RECORD"),
        (dict(load_example("cgr_c1_deidentified"), egress_ceiling="E0"), "GOV_HASH_MISMATCH"),
    ],
)
def test_a_record_that_does_not_load_gives_no_view(bad, code):
    with pytest.raises(gov.RecordRejected) as info:
        gov.project(bad)
    assert info.value.code.value == code


def test_a_record_that_is_not_active_still_has_a_view_that_says_so():
    rec = mutate(load_example("cgr_c1_deidentified"), lambda x: x.update(status="suspended"))
    assert gov.project(rec).status == "suspended"  # the gate, not the view, denies the run
    assert not decide(rec, "egress", {"level": "E0"}).allowed
