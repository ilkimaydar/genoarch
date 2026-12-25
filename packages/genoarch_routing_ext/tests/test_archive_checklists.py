"""SB7-06: the checklists for EGA, NIH GDS and dbGaP, and DECIPHER (facts only from the specification; fields UNVERIFIED)."""

from __future__ import annotations

import pytest
from genoarch_routing.common import RoutingError, verify_hash
from genoarch_routing_ext import TargetPolicy
from genoarch_routing_ext import archive_checklists as A
from genoarch_routing_ext.common_ext import wording_findings


def test_under_the_default_an_archive_waits_until_a_person_has_read_its_terms():
    out = A.build_checklists({})
    assert out["status"] == "SKIPPED" and out["checklists"] == [] and len(out["held"]) == 3 and verify_hash(out)
    assert {h["reason"] for h in out["held"]} == {"terms_not_read_by_person"}
    one = A.build_checklists({"ega_metadata": True})
    assert (
        one["status"] == "ANSWERED" and [c["target"] for c in one["checklists"]] == ["ega_metadata"] and one["checklists"][0]["terms"] == "recorded_by_person"
    )
    assert {h["target"] for h in one["held"]} == {"dbgap_metadata", "decipher_checklist"}


def test_the_all_archives_setting_builds_all_three_and_changes_the_output():
    default = A.build_checklists({"ega_metadata": True})
    wide = A.build_checklists({}, policy=TargetPolicy("all_archives"))
    assert [c["target"] for c in wide["checklists"]] == ["dbgap_metadata", "decipher_checklist", "ega_metadata"] and wide["held"] == []
    assert wide["output_hash"] != default["output_hash"] and wide["default_assumed"][0]["decision_ids"] == ["SB7-D1"]
    assert {c["terms"] for c in wide["checklists"]} == {"UNVERIFIED"}


def test_a_checklist_holds_no_field_list_no_data_and_no_submission():
    for item in A.build_checklists({}, policy=TargetPolicy("all_archives"))["checklists"]:
        assert item["metadata_fields"] == [] and item["fields_status"].startswith("UNVERIFIED") and item["data_files"] == 0 and item["submitted"] is False
        assert all(step["owner"] == "person" and step["state"] == "needs_person" for step in item["steps"])
        assert all(fact["source"].startswith("SB7 section 3") for fact in item["facts"])


def test_the_controlled_archives_get_the_metadata_only_steps():
    wide = {c["target"]: c for c in A.build_checklists({}, policy=TargetPolicy("all_archives"))["checklists"]}
    assert any("Attach no genotype file" in s["step"] for s in wide["ega_metadata"]["steps"])
    assert not any("Attach no genotype file" in s["step"] for s in wide["decipher_checklist"]["steps"])


def test_genotype_file_names_are_refused_for_the_controlled_archives_and_never_echoed():
    assert A.check_files("ega_metadata", ["sample1.vcf.gz"]) == {"refused": True}
    assert A.check_files("ega_metadata", ["notes.txt"]) == {"refused": False}
    with pytest.raises(RoutingError):
        A.check_files("not_a_target", [])
    with pytest.raises(RoutingError):
        A.build_checklists({"clinvar_table": True})


def test_the_wording_holds_the_scope_line():
    assert wording_findings(A.build_checklists({}, policy=TargetPolicy("all_archives"))) == []
