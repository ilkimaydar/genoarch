"""R15 pins for the run-crate validator (IMP102): rules that a mutation flip showed the existing suite does not hold.

The old validator suite breaks one rule at a time and expects that code, so it never saw a valid crate that sits next to a rule (a false alarm) or a
dangling reference under an action. Each test says what the rule is and which README row states it. The crate is built from the SYNTHETIC worked-example
record (invented ids and dates, no real data, no network) and edited in memory.
"""
import copy

import pytest
from genoarch_prov import build_run_crate, validate_run_crate
from prov_helpers import example_chain, example_record

PIN = "https://example.invalid/udp-synthetic/synthetic_release_db"
ACT = "#act-toy_float_reduce_naive"
OUT = "#output-toy_float_reduce_naive"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    _, chained = example_chain(tmp_path_factory.mktemp("pins_validate") / "p.jsonl")
    return build_run_crate(example_record(), events=chained)


def entity(crate, eid):
    return next(e for e in crate["@graph"] if e["@id"] == eid)


def set_prop(ent, name, value):
    for item in ent["additionalProperty"]:
        if item["name"] == name:
            item["value"] = value
            return
    raise AssertionError(f"the entity has no property {name}")


def codes(crate, sidecar):
    return [i.code for i in validate_run_crate(crate, sidecar)]


@pytest.mark.parametrize("where", ["./", ACT])
def test_an_event_range_of_one_event_is_valid(built, where):
    """The rule is 1 <= first <= last, so first equal to last (a range of one event) is valid, on the root and on an action. Source: the README row of
    PROV_RANGE_INVALID. The old suite broke the range only with a first after the last, a missing last, a boolean and a zero (a first that must be
    smaller than the last stayed green)."""
    crate, sidecar = copy.deepcopy(built[0]), copy.deepcopy(built[1])
    for name in ("prov_event_seq_first", "prov_event_seq_last"):
        set_prop(entity(crate, where), name, 7)
    assert codes(crate, sidecar) == []


@pytest.mark.parametrize("letter", ["C", "D", "U"])
def test_a_closed_class_pin_without_a_content_url_is_valid(built, letter):
    """Only a class C, D or U resource that carries contentUrl is a finding (PIN_CONTENT_EXPORTED); the same pin without contentUrl, which is what the
    exporter writes, is valid. Source: the README row of PIN_CONTENT_EXPORTED. The old suite gave a closed class only together with a contentUrl (making
    the class or the contentUrl alone enough for the finding stayed green)."""
    crate, sidecar = copy.deepcopy(built[0]), copy.deepcopy(built[1])
    set_prop(entity(crate, PIN), "licence_class", letter)
    assert "contentUrl" not in entity(crate, PIN) and codes(crate, sidecar) == []


def test_the_result_of_an_action_must_carry_a_hash_whatever_its_type(built):
    """Every output, meaning the result of an action, needs a SHA-256; a result entity that is not typed Dataset and has no identifier is still
    OUTPUT_HASH_MISSING, found through the action. Source: the README row of OUTPUT_HASH_MISSING (an output has no SHA-256). The old suite broke only
    Dataset outputs, which the dataset check finds without the action (skipping the check at the action stayed green)."""
    crate, sidecar = copy.deepcopy(built[0]), copy.deepcopy(built[1])
    output = entity(crate, OUT)
    output["@type"] = "File"
    del output["identifier"]
    assert codes(crate, sidecar) == ["OUTPUT_HASH_MISSING"]


def test_an_action_whose_result_is_missing_from_the_graph_is_a_dangling_reference_and_nothing_else(built):
    """A result id that names no entity is reported as DANGLING_REF at the action, and the validator neither raises nor adds a hash finding. Source: the
    README says the validators never raise on malformed input; the one code and its path pin the current behaviour. The old suite had no dangling
    result (inverting the test for a missing result stayed green)."""
    crate, sidecar = copy.deepcopy(built[0]), copy.deepcopy(built[1])
    crate["@graph"] = [e for e in crate["@graph"] if e["@id"] != OUT]
    found = validate_run_crate(crate, sidecar)
    assert [(i.code, i.path) for i in found] == [("DANGLING_REF", f"{ACT}.result")]
