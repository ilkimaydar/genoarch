"""Differential test against the SF1 reference gate (gate_reference.py in the SF1 examples folder).

Skipped unless GENOARCH_SPEC_DIR names that folder. Over a grid of requests that avoid the documented stricter behaviours (README, "Deviations"), the gate
must agree with the reference on verdict, code and conditions; the amendment rule and the projection must agree on what they share.
"""

from __future__ import annotations

import copy
import importlib.util
import itertools
import os
import sys
from pathlib import Path

import genoarch_gov as gov
import pytest

from ._helpers import NAMES, NOW, code_of, load_example, next_version

SPEC_DIR = os.environ.get("GENOARCH_SPEC_DIR")
REFERENCE_FILE = "gate_reference.py"


def _skip_reason():
    """Why this module cannot run here, as one sentence that names the folder it expects (SF1_examples), or None when it can run."""
    if not SPEC_DIR:
        return f"GENOARCH_SPEC_DIR is not set: set it to the SF1_examples folder of the specification, the folder that holds {REFERENCE_FILE}"
    if not (Path(SPEC_DIR) / REFERENCE_FILE).is_file():
        return f"GENOARCH_SPEC_DIR does not name the SF1_examples folder of the specification: there is no {REFERENCE_FILE} in it"
    return None


pytestmark = pytest.mark.skipif(_skip_reason() is not None, reason=_skip_reason() or "")
RENAMED = {"persistence": "persist", "model_call": "model_invoke"}
PARTY = {
    "user_id": "usr_synth00001",
    "project_id": "prj_synth00001",
    "institution_id": "org_synth00001",
    "processing_region": "US",
    "disease_ids": ["SYNTH:0001"],
}


@pytest.fixture(scope="module")
def ref():
    path = Path(SPEC_DIR) / "gate_reference.py"
    spec = importlib.util.spec_from_file_location("sf1_gate_reference_under_test", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def profile_pair(ref, e3: bool):
    return {"e3_enabled": e3}, gov.DeploymentProfile(name="reference_equivalent", e3_enabled=e3, server_side_classes=frozenset({"C0", "C1", "C2", "C3"}))


def grid():
    for level, processor, party in itertools.product(("E0", "E1", "E2", "E3"), ("gnomad", "clinvar", "platform_worker", "unlisted_api"), ({}, PARTY)):
        yield "egress", dict(party, level=level, processor=processor)
    for where, ttl, cap, party in itertools.product(("local", "server"), (None, 7, 10, 31, 400), (None, 7), ({}, PARTY)):
        ctx = dict(party, where=where)
        ctx.update({k: v for k, v in (("ttl_days", ttl), ("tier_cap_days", cap)) if v is not None})
        yield "persistence", ctx
    for kind, party in itertools.product(("local_only", "platform_hosted", "third_party_hosted"), ({}, PARTY)):
        yield "model_call", dict(party, kind=kind)
    for purpose, party in itertools.product(gov.PURPOSES, ({}, PARTY)):
        yield "purpose", dict(party, purpose=purpose)
    for cls, noncommercial, accepted in itertools.product(("A", "B", "C", "D", "Z"), (False, True), (False, True)):
        yield "licence_use", {"licence_class": cls, "noncommercial_only": noncommercial, "human_accepted_terms": accepted}
    for level, party in itertools.product((1, 2, 3), ({}, PARTY)):
        yield "export", dict(party, sharing_level=level)
    for to_class, fresh in itertools.product(("C0", "C1", "C2", "C3"), (False, True)):
        yield "class_change", {"to_class": to_class, "fresh_attestation": fresh}


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("e3", [False, True])
def test_the_gate_agrees_with_the_reference_on_the_whole_grid(ref, name, e3):
    rec = load_example(name)
    ref_profile, my_profile = profile_pair(ref, e3)
    compared = 0
    for action, ctx in grid():
        expected = ref.check(copy.deepcopy(rec), RENAMED.get(action, action), copy.deepcopy(ctx), now=NOW, profile=ref_profile)
        actual = gov.check(rec, action, ctx, my_profile, now=NOW)
        where = (name, e3, action, sorted(ctx.items(), key=str))
        assert actual.verdict.value == expected["decision"], where
        assert code_of(actual) == expected["code"], where
        assert list(actual.conditions) == expected["conditions"], where
        compared += 1
    assert compared == 122


def test_the_reference_names_for_two_actions_are_the_ones_the_gate_refuses(ref):
    rec = load_example("cgr_c0_public_case")  # local storage and a local model are allowed for this case, under the old names and the new
    for old, new in (("persist", "persistence"), ("model_invoke", "model_call")):
        assert ref.check(rec, old, {"where": "local", "kind": "local_only"}, now=NOW)["decision"] != "deny"
        assert code_of(gov.check(rec, old, {"where": "local", "kind": "local_only"}, now=NOW)) == "GOV_UNKNOWN_ACTION"
        assert gov.check(rec, new, {"where": "local", "kind": "local_only"}, now=NOW).allowed


@pytest.mark.parametrize(
    "change",
    [
        lambda x: x.update(egress_ceiling="E1"),
        lambda x: x["platform_uses"].update(reanalysis_watch=True),
        lambda x: x["platform_uses"].update(sharing_level=1),
        lambda x: x["retention"].update(purge_after_days=31),
        lambda x: x.update(processors_allowed=x["processors_allowed"] + ["another_processor"]),
        lambda x: x["use_limits"]["params"].update(regions=["US"]),
        lambda x: x.update(data_class="C0"),
    ],
)
def test_widened_agrees_with_the_reference_on_the_dimensions_it_names(ref, change):
    old = load_example("cgr_c1_deidentified")
    new = copy.deepcopy(old)
    change(new)
    assert sorted(gov.widened(old, new)) == sorted(ref.widened(old, new))


@pytest.mark.parametrize("fresh_at", [None, "2026-12-20T09:00:00Z"])
def test_the_amendment_decision_agrees_with_the_reference(ref, fresh_at):
    old = load_example("cgr_c1_deidentified")
    new = next_version(old, lambda x: x["platform_uses"].update(reanalysis_watch=True), fresh_at=fresh_at)
    expected = ref.amendment_check(old, new, now=NOW)
    actual = gov.check_amendment(old, new, now=NOW)
    assert actual.verdict.value == expected["decision"] and code_of(actual) == expected["code"] and list(actual.conditions) == expected["conditions"]


def test_the_two_extra_widening_dimensions_are_the_only_difference_from_the_reference(ref):
    old = load_example("cgr_controlled_access")
    new = copy.deepcopy(old)
    new["controlled_access"] = False
    assert ref.widened(old, new) == [] and gov.widened(old, new) == ["controlled_access_cleared"]
    base = load_example("cgr_c1_deidentified")
    opted = copy.deepcopy(base)
    opted["licence"]["class_c_evidence"] = "included_by_researcher"
    assert ref.widened(base, opted) == [] and gov.widened(base, opted) == ["class_c_opt_in"]


@pytest.mark.parametrize("name", NAMES)
def test_the_projection_agrees_with_the_reference_on_the_fields_they_share(ref, name):
    rec = load_example(name)
    mine = gov.project(rec).as_dict()
    theirs = ref.projection(rec)
    shared = set(mine) & set(theirs)
    assert {"governance_hash", "status", "data_class", "egress_ceiling", "generative_model_use", "retention_class", "licence_mode", "sharing_level"} <= shared
    assert {key: mine[key] for key in shared} == {key: theirs[key] for key in shared}
    assert set(theirs) - set(mine) == {"governance_id"}
