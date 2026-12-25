"""The decision labels: every default sits in one settings object, each is registered with its theme, and another value changes the output (briefing items
8 and 9)."""

import dataclasses

import pytest
from genoarch_handoff_report import (
    DECISIONS,
    DEFAULT_ASSUMED,
    DEFAULT_PICKS,
    OPEN_ITEMS,
    OWNER_ITEM,
    REGISTRY,
    HandoffRefusal,
    Picks,
    composed_status,
    convert_abstention,
    decision,
    labels_of,
    measured,
    pending_register,
    rename_digest_fields,
    report_model_choice,
    resolve_with,
    s05_posterior,
    s06_stage_word,
    s17_to_dossier_status,
    to_skip_code,
)
from genoarch_handoff_report.pending import PendingDecision, load_decisions
from genoarch_mechanism import abstain as s06_abstain


def test_every_registered_adapter_names_a_known_theme_and_every_default_has_an_adapter():
    used = {theme for themes in REGISTRY.values() for theme in themes}
    assert used <= set(DECISIONS)
    defaults = {theme for theme, row in DECISIONS.items() if row["status"] == DEFAULT_ASSUMED}
    assert defaults <= used, sorted(defaults - used)  # a default with no adapter would be a label for nothing
    assert {theme for theme, row in DECISIONS.items() if row["status"] == OWNER_ITEM} == {"TH22"}
    assert [name for name, themes in REGISTRY.items() if "TH22" in themes] == [
        "status.s17_to_dossier_status"
    ]  # only the word table; the model choice itself is built nowhere
    assert labels_of(s17_to_dossier_status) == [{"label": "OWNER_ITEM", "decision": "TH22"}]  # and its label says the choice is still the owner's


def test_labels_name_the_theme_and_the_status():
    assert labels_of(composed_status, to_skip_code) == [{"label": "DEFAULT_ASSUMED", "decision": "TH15"}]
    assert labels_of(len) == []  # a function with no default has no label


def test_the_default_object_is_frozen_and_replace_gives_a_changed_copy():
    with pytest.raises(dataclasses.FrozenInstanceError):
        DEFAULT_PICKS.disease_none = "refuse"  # type: ignore[misc]
    changed = DEFAULT_PICKS.replace(disease_none="refuse")
    assert changed.disease_none == "refuse" and DEFAULT_PICKS.disease_none == "carry_none" and isinstance(changed, Picks)


def test_each_abstention_and_word_table_changes_the_output_when_the_pick_changes():
    record = s06_abstain.inconclusive("GENE_A", -0.2, 0.4, ["organism"]).model_dump(
        mode="json"
    )  # code, message, resolves_with: the reason comes from the table
    record["resolves_with"] = []
    other = DEFAULT_PICKS.replace(abstention_reasons={**DEFAULT_PICKS.abstention_reasons, "INCONCLUSIVE": ("evidence_conflict", "other owner decision")})
    assert convert_abstention(record, "S06").abstention.reason.value == "below_threshold"
    assert convert_abstention(record, "S06", other).abstention.reason.value == "evidence_conflict"
    assert composed_status("candidate").completeness == "partial"
    assert composed_status("candidate", DEFAULT_PICKS.replace(composed_status={"candidate": "complete"})).completeness == "complete"
    mixed = [{"verdict": "unassessable"}, {"verdict": "plausible"}]
    changed_words = DEFAULT_PICKS.replace(s06_stage_word={**DEFAULT_PICKS.s06_stage_word, "some_unassessable": "abstained"})
    assert s06_stage_word(mixed) == "partial" and s06_stage_word(mixed, changed_words) == "abstained"
    assert to_skip_code("no_case")[0].value == "input_unavailable"
    assert to_skip_code("no_case", picks=DEFAULT_PICKS.replace(skip_codes={"no_case": "cancelled"}))[0].value == "cancelled"
    assert s17_to_dossier_status("candidate")["status"] == "REPORTED"
    assert s17_to_dossier_status("candidate", DEFAULT_PICKS.replace(dossier_status={"candidate": "ABSTAINED"}))["status"] == "ABSTAINED"
    sentence = "RNA-seq from a clinically accessible tissue of the patient"
    assert resolve_with(sentence)[0].action == "rna_seq_accessible_tissue"
    assert resolve_with(sentence, picks=DEFAULT_PICKS.replace(resolve_tokens={"RNA-seq": "rna_seq_any"}))[0].action == "rna_seq_any"
    assert rename_digest_fields({"item_key": "x"}) == {"item_digest": "x"}
    assert rename_digest_fields({"item_key": "x"}, DEFAULT_PICKS.replace(digest_renames={"item_key": "item_hash"})) == {"item_hash": "x"}


def test_the_calibration_label_follows_the_pick_and_the_gate():
    hypothesis, open_gate, void_gate = {"posterior": 0.45}, {"withheld_because": None}, {"withheld_because": "calibration_void"}
    assert s05_posterior(hypothesis, open_gate, [3001]).label == "calibrated_marginal" and s05_posterior(hypothesis, void_gate, [3001]).label == "uncalibrated"
    assert s05_posterior(hypothesis, open_gate, [3001], DEFAULT_PICKS.replace(measured_label_default="derived")).label == "derived"
    assert s05_posterior(hypothesis, void_gate, [3001], DEFAULT_PICKS.replace(measured_label_void="reported_by_source")).label == "reported_by_source"
    assert measured(1, "points", ["prov_event:1"], "derived").prov == ["prov_event:1"]
    for args in ((1, "points", [], "derived"), (1, "points", [1], "made_up_label"), (True, "points", [1], "derived")):
        with pytest.raises(HandoffRefusal):
            measured(*args)


def test_every_picks_field_is_named_in_a_test_of_this_package():
    exercised = {
        "abstention_reasons",
        "composed_status",
        "s06_stage_word",
        "skip_codes",
        "dossier_status",
        "second_read",
        "destination_level",
        "s04_mechanism",
        "resolve_tokens",
        "measured_label_default",
        "measured_label_void",
        "release_pin_quality",
        "digest_renames",
        "review_decision",
        "signoff_reason",
        "disease_none",
        "no_disease_text",
    }
    assert {f.name for f in dataclasses.fields(Picks)} == exercised  # a new pick needs a test that shows it changes an output


def test_the_report_model_choice_is_an_owner_item_with_no_default():
    for chosen in (None, {}, {"TH22": None}, {"TH22": "markdown"}):
        with pytest.raises(PendingDecision) as caught:
            report_model_choice(chosen)
        assert caught.value.row_id == "IF02-067" and caught.value.code == "HR-PENDING"
    assert [report_model_choice({"TH22": value}) for value in ("dossier", "s17_report", "openapi_report")] == ["dossier", "s17_report", "openapi_report"]
    assert report_model_choice({"IF02-067": "dossier"}) == "dossier"


def test_open_rows_are_named_and_never_passed():
    assert len(OPEN_ITEMS) == 20 and len({item.row_id for item in OPEN_ITEMS}) == 20
    assert {"IF02-031", "IF02-090", "IF02-099"} <= {item.row_id for item in OPEN_ITEMS}
    with pytest.raises(PendingDecision):
        decision("IF02-031")
    with pytest.raises(PendingDecision):
        decision("IF02-999", {"IF02-999": "x"})  # an id that is not an open row is not passed by accident
    assert decision("IF02-031", {"IF02-031": "carry_none"}) == "carry_none"
    register = pending_register({"IF02-031": "carry_none"})
    assert [line["state"] for line in register].count("CHOSEN") == 1 and [line["state"] for line in register].count("PENDING") == 19
    assert load_decisions('{"IF02-031": "carry_none", "IF02-016": null}') == {"IF02-031": "carry_none"}
    with pytest.raises(HandoffRefusal):
        load_decisions("not json")
    with pytest.raises(HandoffRefusal):
        load_decisions("[1]")
