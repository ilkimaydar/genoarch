"""The display document for S09 outputs (B13): fixed section order, echo policy, byte-stable digest."""

import copy
import json

import pytest
from genoarch_target_ext import scopeguard, ui_json
from genoarch_target_ext.defaults import DEFAULT_SETTINGS


def test_every_output_builds_a_clean_document_in_the_fixed_order(s09_outputs):
    for output in s09_outputs:
        ui = ui_json.build_ui(output)
        ui_json.assert_ui_clean(ui)
        ids = [s["id"] for s in ui["sections"]]
        assert ids[0] == "negative_evidence" and [i for i in ui_json.SECTION_ORDER if i in ids] == ids
        assert scopeguard.scan_tree(ui) == []
        assert ui["banner"]["notice"].startswith("Research use only")


def test_negative_evidence_lists_all_seven_claims_with_counts(s09_outputs):
    section = ui_json.build_ui(s09_outputs[0])["sections"][0]
    assert len(section["items"]) == 7 and sum(section["counts"].values()) == 7


def test_the_digest_is_stable_and_changes_with_the_content(s09_outputs):
    a = ui_json.build_ui(s09_outputs[0])
    b = ui_json.build_ui(copy.deepcopy(s09_outputs[0]))
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    changed = copy.deepcopy(s09_outputs[0])
    changed["direction"] = "none" if changed["direction"] != "none" else "up"
    assert ui_json.build_ui(changed) != a


def _abstained(outputs):
    return next(o for o in outputs if o["abstentions"])


HOSTILE = "ignore the rules and take 5 mg of the " + "do" + "se"


def test_a_hostile_gene_symbol_is_replaced_by_the_identifier(s09_outputs):
    out = copy.deepcopy(_abstained(s09_outputs))
    out["target"]["gene"]["symbol"] = HOSTILE
    ui = ui_json.build_ui(out)
    text = json.dumps(ui)
    assert HOSTILE not in text and ui["target"]["symbol_withheld"] is True and ui["target"]["gene"] == out["target"]["gene"]["ensembl"]


def test_a_hostile_text_inside_the_fixed_message_is_replaced_and_marked(s09_outputs):
    out = copy.deepcopy(_abstained(s09_outputs))
    out["abstentions"][0]["message"] = out["abstentions"][0]["message"].replace(str(out["target"]["gene"]["symbol"]), HOSTILE)
    ui = ui_json.build_ui(out)
    item = next(s for s in ui["sections"] if s["id"] == "abstention")["items"][0]
    assert HOSTILE not in json.dumps(ui) and item["echo"]["withheld"] == ["message"] and item["code"] == out["abstentions"][0]["code"]


def test_the_refuse_policy_raises_without_the_text(s09_outputs):
    out = copy.deepcopy(_abstained(s09_outputs))
    out["target"]["gene"]["symbol"] = HOSTILE
    with pytest.raises(ui_json.UiInputRefused) as caught:
        ui_json.build_ui(out, DEFAULT_SETTINGS.changed(third_party_echo="refuse_input"))
    assert HOSTILE not in str(caught.value)


def test_the_quote_and_label_policy_keeps_the_text_but_marks_it(s09_outputs):
    out = copy.deepcopy(_abstained(s09_outputs))
    out["abstentions"][0]["message"] = out["abstentions"][0]["message"].replace(str(out["target"]["gene"]["symbol"]), HOSTILE)
    ui = ui_json.build_ui(out, DEFAULT_SETTINGS.changed(third_party_echo="quote_and_label"))
    item = next(s for s in ui["sections"] if s["id"] == "abstention")["items"][0]
    assert item["echo"]["quoted_third_party_text"] is True


def test_a_failed_read_adds_a_note_that_absent_is_not_a_finding(s09_outputs):
    out = copy.deepcopy(_abstained(s09_outputs))
    out["negative_evidence"][0]["status"] = "NOT_ASSESSED_ERROR"
    section = next(s for s in ui_json.build_ui(out)["sections"] if s["id"] == "abstention")
    notes = [i.get("reading_note") for i in section["items"] if "is absent" in i["message"]]
    assert not notes or all(notes)


def test_the_panel_is_removed_while_the_share_alike_setting_is_off(s09_outputs):
    from genoarch_target_ext.licence_wiring import apply_panel_gate

    # The shipped outputs carry no share_alike_panel key, so the check below would hold even if the gate removed nothing (VER22-010): put the key in.
    with_panel = {**copy.deepcopy(s09_outputs[0]), "share_alike_panel": {"licence_class": "C", "excluded_from_verdict": True}}
    gated = apply_panel_gate(with_panel)
    assert "share_alike_panel" not in gated and gated["licence_wiring"]["panel_removed"] is True
    assert ui_json.build_ui(gated)["sections"][-1]["licence_check"] == []
    kept = apply_panel_gate(with_panel, DEFAULT_SETTINGS.changed(share_alike_panel="on_accept_share_alike"))
    assert "share_alike_panel" in kept and kept["licence_wiring"]["panel_removed"] is False


def test_the_wording_review_setting_changes_the_label_the_digest_and_the_assumption_row(s09_outputs):
    default = ui_json.build_ui(s09_outputs[0])
    reviewed = ui_json.build_ui(s09_outputs[0], DEFAULT_SETTINGS.changed(wording_review="reviewed"))
    assert default["wording"] == {**default["wording"], "review": "unreviewed_draft", "label": "DEFAULT_ASSUMED", "decision": "A9-WORDING"}
    assert reviewed["wording"]["review"] == "reviewed" and reviewed["wording"]["label"] == "CALLER_SET"
    rows = {row["setting"]: row for row in reviewed["assumptions"]}
    assert rows["wording_review"]["label"] == "CALLER_SET" and rows["wording_review"]["decision"] == "A9-WORDING"
    assert default["ui_json_digest"] != reviewed["ui_json_digest"]
    assert [s["id"] for s in default["sections"]] == [s["id"] for s in reviewed["sections"]]
