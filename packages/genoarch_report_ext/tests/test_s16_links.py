"""S16-13: the hand-offs to S03, S04 and S05 (themes TH16, TH17, TH18, TH21; owner decision D-S16-4)."""

import pytest
from genoarch_report_ext import s16_links
from genoarch_report_ext.decisions import Settings
from genoarch_report_ext.errors import WITHHELD, ExtRefused

from .helpers import s16_request


def test_phase1_builds_the_pedigree_without_reading_a_genotype_and_s03_parses_it_back():
    req = s16_request()
    out = s16_links.phase1(req)
    assert out["usable"] and out["n_persons"] == 9 and out["phase"] == 1
    assert out["s03_parse"]["ok"] is True and out["s03_parse"]["n_persons"] == 9
    assert out["pedigree_family_block"] and out["ped_text"].count("\n") >= 9
    assert out["default_assumed"][0]["decision_id"] == "D-S16-8"
    assert "genotypes" not in str(out["pedigree_family_block"]).lower()


def test_phase1_of_an_unusable_pedigree_gives_no_blocks():
    req = s16_request()
    req["family"] = {"format": "ped", "body": "SYN-F1 S1 S1 0 1 2\nSYN-F1 S2 0 0 2 1\n"}  # a person who is their own parent
    out = s16_links.phase1(req)
    assert out["usable"] is False and out["abstention_code"] == "PEDIGREE_INVALID"
    assert out["pedigree_family_block"] is None and out["ped_text"] is None


def test_phase1_rejects_a_request_that_is_not_a_mapping():
    with pytest.raises(ExtRefused) as caught:
        s16_links.phase1("not a mapping")  # type: ignore[arg-type]
    assert caught.value.code == "S16_REQUEST_TYPE"


def test_integrate_default_proposes_a_strength_and_never_an_item():
    out = s16_links.integrate(s16_request())
    s04 = out["s04"]
    assert s04["status"] == "PROPOSED" and s04["code"] == "PP1" and s04["strength"] == "moderate"
    assert s04["s16_points"] == 3.2 and s04["s04_points"] == 2  # S16's fraction stays; S04 counts whole points (VER12-009)
    assert s04["human_confirmation_required"] is True and "asserted_by_ref" in s04["needs_from_person"]
    assert s04["default_assumed"][0]["label"] == "DEFAULT_ASSUMED"


def test_a_different_prefill_mode_changes_the_output():
    req = s16_request()
    default = s16_links.integrate(req)["s04"]
    display = s16_links.integrate(req, settings=Settings(s16_prefill_mode="display_only"))["s04"]
    tiers = s16_links.integrate(req, settings=Settings(s16_prefill_mode="jarvik_tiers_only"))["s04"]
    assert display["status"] == "DISPLAY_ONLY" and default["status"] == "PROPOSED"
    assert tiers["strength_basis"] == "jarvik_single_family_tier" and tiers["strength"] == "supporting" != default["strength"]
    assert display["default_assumed"][0]["label"] == "CHOSEN"


def test_the_clingen_integer_table_is_not_built():
    with pytest.raises(ExtRefused) as caught:
        s16_links.integrate(s16_request(), settings=Settings(s16_prefill_mode="clingen_integer_table"))
    assert caught.value.code == "OPTION_NOT_BUILT"


def test_recessive_runs_pass_no_points_on():
    req = s16_request()
    req["candidate"]["inheritance"] = "AR"
    out = s16_links.integrate(req)
    assert out["s04"]["status"] == "WITHHELD" and out["s04"]["code"] in {"AR_XL_POINTS_WITHHELD", "NO_SCORED_ITEM"}
    assert out["s04"]["message"] in WITHHELD.values()


def test_user_item_needs_a_person_and_never_carries_points():
    proposal = s16_links.integrate(s16_request())["s04"]
    item = s16_links.s04_user_item(proposal, confirmed_by_person=True, citation="SYNTHETIC-CITATION", as_of="2026-12-25", asserted_by_ref="acct-synth-01")
    assert item["origin"] == "person" and item["strength"] == "moderate" and "points" not in item
    for kwargs in ({"confirmed_by_person": False}, {"citation": ""}, {"as_of": ""}, {"asserted_by_ref": ""}):
        args = {"confirmed_by_person": True, "citation": "c", "as_of": "2026-12-25", "asserted_by_ref": "a", **kwargs}
        with pytest.raises(ExtRefused) as caught:
            s16_links.s04_user_item(proposal, **args)
        assert caught.value.code == "PROPOSAL_FIELD"
    display = s16_links.integrate(s16_request(), settings=Settings(s16_prefill_mode="display_only"))["s04"]
    with pytest.raises(ExtRefused) as caught:
        s16_links.s04_user_item(display, confirmed_by_person=True, citation="c", as_of="2026-12-25", asserted_by_ref="a")
    assert caught.value.code == "PROPOSAL_DISPLAY_ONLY"


def test_s04_screen_takes_the_confirmed_item():
    proposal = s16_links.integrate(s16_request())["s04"]
    item = s16_links.s04_user_item(proposal, confirmed_by_person=True, citation="SYNTHETIC-CITATION", as_of="2026-12-25", asserted_by_ref="acct-synth-01")
    result = s16_links.screen_in_s04([item], variant_ids={proposal["variant"]}, run_as_of="2026-12-25")
    assert result["n_accepted"] + len(result["refused"]) == 1


def test_s05_rows_use_the_closed_kind_list_and_report_the_source_gap():
    out = s16_links.integrate(s16_request())["s05"]
    assert out["rows"] and {r["kind"] for r in out["rows"]} <= {"segregation", "parental_genotypes"}
    assert all(r["source"] == "S16" for r in out["rows"])
    assert out["s05_model"] in {"ADMITTED", "SOURCE_NOT_ADMITTED_BY_S05"}
    assert (out["proposed_s05_change"] is None) == (out["s05_model"] == "ADMITTED")
    assert "not a measured benefit" in out["gain_unit"]


def test_a_segregation_permit_that_is_not_true_blocks_the_run():
    for permit in (False, "yes", 1, None):
        report = {"permits": {"segregation": permit, "other": True}, "relatedness": []}
        strict = s16_links.strict_s02(report)
        assert strict is not None and strict.permits.get("segregation") is False
    assert s16_links.strict_s02(None) is None
    true_report = s16_links.strict_s02({"permits": {"segregation": True}, "relatedness": []})
    assert true_report is not None and true_report.permits.get("segregation") is True


def test_check_rows_drop_ids_that_look_like_names_or_dates_and_count_them():
    rows = s16_links.safe_checks([{"code": "X", "severity": "error", "ids": ["S1", "2001-02-03", "jane.doe" + "@" + "example" + ".invalid"]}])
    assert rows[0]["ids"] == ["S1"] and rows[0]["n_ids_withheld"] == 2
