"""SB7-03: the ClinVar-table writer on a template that is a fixture (the real template was not read)."""

from __future__ import annotations

import copy

import pytest
from genoarch_routing.common import RoutingError, verify_hash
from genoarch_routing_ext import AttestationStore, ClassSourcePolicy
from genoarch_routing_ext import clinvar_table as T
from genoarch_routing_ext.deposit_gates import from_s17_signoff

from ._helpers import AT, FIXTURES, NOW, ON, deposit_input, gov_projection, level2_record, load, public_record, signoffs_for


def template():
    return load(FIXTURES, "template.synthetic.json")


def write(**changes):
    store = AttestationStore()
    aid = write_attestation_for(store)
    inp = deposit_input()
    given = [i for i in inp["items"] if i.get("signoff_id")]
    signoffs = [from_s17_signoff(s, i["gene_symbol"]) for s, i in zip(signoffs_for(inp["items"]), given)]
    kw = dict(on=ON, at=AT, attestation=store.get(aid), signoffs=signoffs, gov_record=level2_record(), now=NOW, gov_projection=gov_projection())
    template_spec = changes.pop("template_spec", template())
    kw.update(changes)
    return T.write_clinvar_table(inp, template_spec, **kw)


def write_attestation_for(store):
    from ._helpers import write_attestation

    return write_attestation(store)


def test_the_table_is_written_from_the_template_columns_and_the_signed_class():
    result = write()
    out = result["output"]
    assert out["status"] == "ANSWERED" and verify_hash(out)
    (name,) = result["files"]
    text = result["files"][name].decode("utf-8")
    lines = text.splitlines()
    assert lines[0].startswith("# SYNTHETIC") and lines[1].split("\t")[-1] == "classification_as_signed"
    assert lines[2].split("\t")[-1] == "likely_pathogenic" and len(lines) == 4
    assert out["template"]["hash_verified"] is True and out["template"]["pin_id"] == 91 and out["template"]["terms"] == "UNVERIFIED"
    assert [n["decision_ids"][0] for n in out["default_assumed"]] == ["SB7-D1", "SB7-D2", "SB7-D3"]
    assert any(step["owner"] == "person" for step in out["package"]["checklist"])


def test_dropping_the_class_column_changes_the_file_and_leaves_a_loss_entry():
    kept = write()
    dropped = write(class_source=ClassSourcePolicy("variant_list_without_class"))
    text = next(iter(dropped["files"].values())).decode("utf-8")
    assert "classification_as_signed" not in text and next(iter(kept["files"].values())) != next(iter(dropped["files"].values()))
    assert dropped["output"]["output_hash"] != kept["output"]["output_hash"] and "loss" in str(dropped["output"]).lower()


def test_a_template_whose_hash_does_not_match_is_refused():
    spec = template()
    spec["columns"][1] = {**spec["columns"][1], "name": "renamed_column"}
    with pytest.raises(RoutingError):
        write(template_spec=spec)


def test_a_column_with_an_unknown_source_is_refused():
    spec = copy.deepcopy(template())
    spec["columns"][1]["source"] = "item.free_text_notes"
    spec["hash"] = T.template_hash(spec)
    with pytest.raises(RoutingError):
        write(template_spec=spec)


def test_a_refusal_gives_a_refusal_event_for_the_final_hash():
    result = write(gov_record=public_record())
    out = result["output"]
    assert out["status"] == "DENIED" and verify_hash(out) and result["files"] == {}
    assert "sha256:" + result["refusal_event"]["output_hash"] == out["output_hash"]  # the event of genoarch_prov holds bare hex (carried TH11 conflict)


def test_the_person_checklist_names_the_steps_that_stay_with_a_person():
    steps = T.person_checklist(template())
    assert steps and all(step["owner"] == "person" for step in steps)
    assert any("terms" in step["step"].lower() for step in steps)


def test_a_person_can_record_that_the_template_terms_were_read():
    spec = template()
    assert write(template_spec=spec)["output"]["template"]["terms"] == "UNVERIFIED"
    spec["terms_recorded_by_person"] = True
    out = write(template_spec=spec)["output"]
    assert out["template"]["terms"] == "recorded_by_person" and out["template"]["hash_verified"] is True
