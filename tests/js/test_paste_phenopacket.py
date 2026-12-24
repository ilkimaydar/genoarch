"""F10: pasting a GA4GH Phenopacket (version 2, JSON) into the search box.

A phenotypic feature with `excluded: true` is a phenotype that was looked for and is not there. It must become Absent and never Present. JSON that
cannot be read gives a visible message and adds nothing; it never falls through to a plain scan for HPO ids, which would add excluded features as
present. Only the term (`type.id`) and the `excluded` flag of each feature are read.

Every Phenopacket below is SYNTHETIC: written for these tests from the field names the repository already reads (core/genoarch_core/phenopackets.py),
with HPO ids of the synthetic mini fixture (tests/fixtures/mini). No patient data. UNVERIFIED: the Phenopacket schema text itself was not read.
The pure tests run under Node; the DOM test needs jsdom (see tests/js/conftest.py).
"""
from __future__ import annotations

import json

import pytest

ARACHNODACTYLY, ECTOPIA, SEIZURE, MYOPIA, FEBRILE, AORTA = "HP:0001166", "HP:0001083", "HP:0001250", "HP:0000545", "HP:0002373", "HP:0002616"
ECTOPIA_OLD, SEIZURE_OBSOLETE = "HP:0009999", "HP:0000999"  # an alternative id and an obsolete id of the mini fixture
NOT_PHENOTYPE, UNKNOWN = "HP:0000006", "HP:0099999"


def feature(term_id, excluded=None, label="synthetic label"):
    f = {"type": {"id": term_id, "label": label}}
    if excluded is not None:
        f["excluded"] = excluded
    return f


def phenopacket(features, **extra):
    doc = {"id": "SYNTHETIC-PP-1", "subject": {"id": "SYNTHETIC-SUBJECT", "sex": "UNKNOWN_SEX"}, "phenotypicFeatures": features,
           "metaData": {"phenopacketSchemaVersion": "2.0", "resources": [{"id": "hp", "name": "human phenotype ontology", "version": "2026-09-01"}]}}
    doc.update(extra)
    return doc


def plan_of(pure, text, current=None):
    return pure("paste_plans", cases=[{"name": "c", "text": text, "current": current or []}])["c"]


def status_of(plan):
    return {a["id"]: a["status"] for a in plan["add"]}


def test_a_feature_with_excluded_true_is_absent_and_never_present(pure):
    doc = phenopacket([feature(ARACHNODACTYLY), feature(ECTOPIA, excluded=False), feature(SEIZURE, excluded=True), feature(MYOPIA, excluded=True)])
    plan = plan_of(pure, json.dumps(doc))
    assert plan["intercept"] is True and plan["kind"] == "phenopacket"
    assert status_of(plan) == {ARACHNODACTYLY: "present", ECTOPIA: "present", SEIZURE: "absent", MYOPIA: "absent"}
    assert [a["id"] for a in plan["add"] if a["status"] == "present"] == [ARACHNODACTYLY, ECTOPIA]
    assert "Added 4 phenotypes (2 present, 2 absent)" in plan["message"]
    assert plan["skipped"] == [] and plan["total"] == 4


@pytest.mark.parametrize("excluded, expected", [(True, "absent"), (False, "present"), (None, "present")])
def test_the_excluded_flag_decides_the_status(pure, excluded, expected):
    plan = plan_of(pure, json.dumps(phenopacket([feature(SEIZURE, excluded=excluded)])))
    assert status_of(plan) == {SEIZURE: expected}


@pytest.mark.parametrize("value", ["true", "false", 1, 0, None, [], {}])
def test_an_excluded_value_that_is_not_true_or_false_is_skipped_never_read_as_present(pure, value):
    doc = phenopacket([feature(ARACHNODACTYLY), {"type": {"id": SEIZURE}, "excluded": value}])
    plan = plan_of(pure, json.dumps(doc))
    assert status_of(plan) == {ARACHNODACTYLY: "present"}
    assert [(s["token"], "excluded is not true or false" in s["reason"]) for s in plan["skipped"]] == [(SEIZURE, True)]
    assert "Skipped 1 entry" in plan["message"] and "excluded is not true or false" in plan["message"]


@pytest.mark.parametrize("text", [
    '{"phenotypicFeatures": [{"type": {"id": "HP:0001250"}, "excluded": tru',           # cut off in the middle of a value
    '{"phenotypicFeatures": [{"type": {"id": "HP:0001250"}, "excluded": true},]}',       # trailing comma
    "{'phenotypicFeatures': [{'type': {'id': 'HP:0001250'}, 'excluded': True}]}",        # a Python dict, not JSON
    '{"phenotypicFeatures": [{"type": {"id": "HP:0001250"}, "excluded": true}]',         # missing closing brace
    "{not json at all HP:0001250 HP:0001166}",
])
def test_malformed_json_gives_a_visible_message_and_adds_nothing(pure, text):
    plan = plan_of(pure, text)
    assert plan["intercept"] is True and plan["kind"] == "error"  # the page handles the paste: the text is not typed into the box
    assert plan["add"] == [] and plan["changed"] == []
    assert plan["message"].startswith("The pasted text starts like JSON but could not be read as JSON")
    assert plan["message"].endswith("Nothing was added.")
    assert "HP:0001250" not in plan["message"] and "HP:0001166" not in plan["message"]  # the pasted content is not echoed


@pytest.mark.parametrize("text", [
    'phenopacket = {"phenotypicFeatures": [{"type": {"id": "HP:0001250"}, "excluded": true}]}',   # JSON inside other text
    'Here is the case: "phenotypicFeatures": [ {"type": {"id": "HP:0001166"}} ]',
    '[{"phenotypicFeatures": [{"type": {"id": "HP:0001250"}, "excluded": true}]',                   # a cut-off list of packets
    '"excluded": true, "type": {"id": "HP:0001250"}',
])
def test_text_with_phenopacket_fields_that_is_not_a_json_object_is_refused_not_scanned_for_ids(pure, text):
    plan = plan_of(pure, text)
    assert plan["intercept"] is True and plan["kind"] == "error" and plan["add"] == []
    assert "Nothing was added." in plan["message"]


def test_a_list_of_objects_is_refused(pure):
    text = json.dumps([phenopacket([feature(SEIZURE, excluded=True)]), phenopacket([feature(ARACHNODACTYLY)])])
    plan = plan_of(pure, text)
    assert plan["intercept"] is True and plan["kind"] == "error" and plan["add"] == []
    assert "list of 2 items" in plan["message"] and "one Phenopacket (one case) at a time" in plan["message"]


def test_a_cohort_a_family_and_other_schema_versions_are_refused(pure):
    cohort = json.dumps({"id": "SYNTHETIC-COHORT", "members": [phenopacket([feature(SEIZURE)])], "phenotypicFeatures": [feature(SEIZURE)]})
    family = json.dumps({"id": "SYNTHETIC-FAMILY", "proband": phenopacket([feature(SEIZURE, excluded=True)])})
    v1 = json.dumps(phenopacket([feature(SEIZURE, excluded=True)], metaData={"phenopacketSchemaVersion": "1.0.0"}))
    plans = pure("paste_plans", cases=[{"name": "cohort", "text": cohort}, {"name": "family", "text": family}, {"name": "v1", "text": v1}])
    assert "Cohort" in plans["cohort"]["message"] and "one Phenopacket (one case) at a time" in plans["cohort"]["message"]
    assert "Family" in plans["family"]["message"] and "proband" in plans["family"]["message"]
    assert "schema version 1.0.0" in plans["v1"]["message"] and "only version 2 is read" in plans["v1"]["message"]
    for p in plans.values():
        assert p["intercept"] is True and p["kind"] == "error" and p["add"] == [] and p["message"].endswith("Nothing was added.")


@pytest.mark.parametrize("version", ["2", "2.0", "2.0.2", "2.1.0"])
def test_version_two_in_any_form_is_read(pure, version):
    doc = phenopacket([feature(SEIZURE, excluded=True)], metaData={"phenopacketSchemaVersion": version})
    assert status_of(plan_of(pure, json.dumps(doc))) == {SEIZURE: "absent"}


@pytest.mark.parametrize("text", ["{}", '{"id": "x"}', '{"phenotypicFeatures": "HP:0001250"}', '{"phenotypicFeatures": null}'])
def test_json_without_a_list_of_phenotypic_features_says_so(pure, text):
    plan = plan_of(pure, text)
    assert plan["kind"] == "error" and plan["add"] == []
    assert "no phenotypicFeatures list" in plan["message"] and "Load saved results" in plan["message"]


def test_only_the_term_and_the_excluded_flag_are_read(pure):
    """Answer-bearing and other fields are ignored, even when they hold HPO ids of the index."""
    other_fields = {"modifiers": [{"id": FEBRILE}], "onset": {"ontologyClass": {"id": AORTA}}, "severity": {"id": SEIZURE}}
    doc = phenopacket([{"type": {"id": ARACHNODACTYLY}, **other_fields}],
                      interpretations=[{"id": "i1", "diagnosis": {"disease": {"id": "OMIM:154700", "label": "SYNTHETIC disease"}}}],
                      diseases=[{"term": {"id": "OMIM:154700", "label": "SYNTHETIC disease"}}],
                      subject={"id": "SYNTHETIC-SUBJECT", "sex": "FEMALE", "timeAtLastEncounter": {"age": {"iso8601duration": "P5Y"}}})
    plan = plan_of(pure, json.dumps(doc))
    assert status_of(plan) == {ARACHNODACTYLY: "present"}
    assert "everything else in the Phenopacket, including any diagnosis, was ignored" in plan["message"]
    assert "OMIM" not in plan["message"] and "SYNTHETIC disease" not in plan["message"]


def test_an_alternative_or_obsolete_id_is_resolved_and_the_old_id_is_kept(pure):
    plan = plan_of(pure, json.dumps(phenopacket([feature(ECTOPIA_OLD), feature(SEIZURE_OBSOLETE, excluded=True)])))
    by_id = {a["id"]: a for a in plan["add"]}
    assert set(by_id) == {ECTOPIA, SEIZURE}  # the current ids
    assert by_id[ECTOPIA]["input_id"] == ECTOPIA_OLD and by_id[ECTOPIA]["status"] == "present"
    assert by_id[SEIZURE]["input_id"] == SEIZURE_OBSOLETE and by_id[SEIZURE]["status"] == "absent"


def test_entries_that_cannot_be_added_are_skipped_with_the_reason(pure):
    feats = [feature(ARACHNODACTYLY), feature(NOT_PHENOTYPE), feature(UNKNOWN), feature("HP:00012345"), feature("MONDO:0007947"),
             {"type": {"label": "no id"}}, "not an object"]
    plan = plan_of(pure, json.dumps(phenopacket(feats)))
    assert status_of(plan) == {ARACHNODACTYLY: "present"}
    reasons = {s["token"]: s["reason"] for s in plan["skipped"]}
    assert "not a phenotype term (Autosomal dominant inheritance)" in reasons[NOT_PHENOTYPE]
    assert "not in this index" in reasons[UNKNOWN]
    assert reasons["HP:00012345"] == "not a valid HPO identifier"  # eight digits
    assert reasons["MONDO:0007947"] == "not an HPO term"
    assert reasons["feature 6"] == "the feature has no type.id" and reasons["feature 7"] == "the feature has no type.id"
    assert plan["counts"]["entries"] == 7 and len(plan["skipped"]) == 6
    for token in reasons:
        assert token in plan["message"]


def test_a_phenopacket_sets_the_status_of_terms_already_listed_and_says_so(pure):
    current = [[SEIZURE, "present"], [MYOPIA, "absent"], [ARACHNODACTYLY, "present"]]
    doc = phenopacket([feature(SEIZURE, excluded=True), feature(MYOPIA), feature(ARACHNODACTYLY), feature(ECTOPIA)])
    plan = plan_of(pure, json.dumps(doc), current)
    assert status_of(plan) == {SEIZURE: "absent", MYOPIA: "present", ECTOPIA: "present"}  # ARACHNODACTYLY is unchanged, so it is not in the plan
    assert [(c["id"], c["from"], c["to"]) for c in plan["changed"]] == [(SEIZURE, "present", "absent"), (MYOPIA, "absent", "present")]
    assert plan["already"] == [ARACHNODACTYLY]
    assert "Added 1 phenotype (1 present, 0 absent)" in plan["message"] and "Changed 2 phenotypes already in the list" in plan["message"]
    assert "from Present to Absent" in plan["message"] and "1 phenotype was already in the list" in plan["message"]
    assert plan["total"] == 4 and "The list now has 4 phenotypes." in plan["message"]


def test_a_feature_listed_as_present_and_as_excluded_is_added_as_absent_with_a_note(pure):
    plan = plan_of(pure, json.dumps(phenopacket([feature(SEIZURE), feature(SEIZURE, excluded=True), feature(ARACHNODACTYLY), feature(ARACHNODACTYLY)])))
    assert status_of(plan) == {SEIZURE: "absent", ARACHNODACTYLY: "present"}
    assert plan["counts"]["repeated"] == 2 and "2 repeated entries counted once" in plan["message"]
    assert f"{SEIZURE} is listed both as present and as excluded; it was added as Absent." in plan["message"]


def test_every_feature_is_accounted_for(pure):
    current = [[SEIZURE, "present"], [AORTA, "present"]]
    feats = [feature(SEIZURE, excluded=True), feature(AORTA), feature(ARACHNODACTYLY), feature(ARACHNODACTYLY), feature(ECTOPIA_OLD), feature(ECTOPIA),
             feature(UNKNOWN), feature(NOT_PHENOTYPE), {"type": {"id": MYOPIA}, "excluded": "yes"}]
    plan = plan_of(pure, json.dumps(phenopacket(feats)), current)
    fresh = [a for a in plan["add"] if not a["existing"]]
    assert plan["counts"]["entries"] == len(feats)
    assert len(fresh) + len(plan["changed"]) + len(plan["already"]) + plan["counts"]["repeated"] + len(plan["skipped"]) == len(feats)


def test_a_code_fence_and_a_byte_order_mark_around_the_json_are_read(pure):
    body = json.dumps(phenopacket([feature(SEIZURE, excluded=True)]), indent=1)
    plans = pure("paste_plans", cases=[{"name": "fence", "text": "```json\n" + body + "\n```"}, {"name": "bom", "text": "\ufeff" + body},
                                       {"name": "spaces", "text": "\n\n   " + body + "  \n"}])
    for name, plan in plans.items():
        assert status_of(plan) == {SEIZURE: "absent"}, name


@pytest.mark.parametrize("text", ["", "   ", "arachnodactyly", "no seizures"])
def test_free_text_that_is_not_json_is_left_to_the_ordinary_paste(pure, text):
    assert plan_of(pure, text) == {"intercept": False}


@pytest.mark.parametrize("text", ["HP:0001166", "HP:0001166, HP:0001083", "HP:0001166\nHP:0001083", "[HP:0001166, HP:0001083]", '["HP:0001166"]'])
def test_a_list_of_identifiers_is_not_mistaken_for_a_phenopacket(pure, text):
    plan = plan_of(pure, text)
    assert plan["intercept"] is True and plan["kind"] == "list" and all(a["status"] == "present" for a in plan["add"])


# ---------------------------------------------------------------- the page


def test_the_page_pastes_a_phenopacket_reports_it_and_keeps_excluded_features_absent(dom):
    doc = phenopacket([feature(ARACHNODACTYLY), feature(ECTOPIA_OLD), feature(SEIZURE, excluded=True), feature(MYOPIA, excluded=True), feature(UNKNOWN)])
    broken = json.dumps(doc)[:-9]
    out = dom("paste_flow", export=True, steps=[
        {"name": "phenopacket", "text": json.dumps(doc), "clear": True, "analysis": True},
        {"name": "broken", "text": broken},
        {"name": "cohort", "text": json.dumps({"members": [doc]})},
        {"name": "again", "text": json.dumps(doc)},
        {"name": "plain", "text": "arachnodactyly"},
    ])
    assert out["page_errors"] == []
    line = out["status_line"]
    assert line["present"] and line["role"] == "status" and line["live"] == "polite" and line["text"] == ""
    first, broken, cohort, again, plain = out["steps"]
    # the Phenopacket: four terms, the two excluded ones are Absent, and the line says what was added and what was skipped
    assert first["prevented"] is True and first["search_value"] == ""
    assert [(t["id"], t["status"]) for t in first["terms"]] == [(ARACHNODACTYLY, "present"), (ECTOPIA, "present"), (SEIZURE, "absent"), (MYOPIA, "absent")]
    assert first["status_line"].startswith("Read a Phenopacket with 5 phenotypic features. Added 4 phenotypes (2 present, 2 absent)")
    assert f"Skipped 1 entry: {UNKNOWN} (not in this index" in first["status_line"] and "The list now has 4 phenotypes." in first["status_line"]
    assert first["renders"] >= 1
    # the export agrees: the excluded features are under absent, never under present
    ex = out["export"]["query"]
    assert sorted(x["id"] for x in ex["present"]) == sorted([ARACHNODACTYLY, ECTOPIA]) and sorted(x["id"] for x in ex["absent"]) == sorted([SEIZURE, MYOPIA])
    # broken JSON: a message, no change to the list, no new analysis, and nothing typed into the box
    assert broken["prevented"] is True and broken["search_value"] == "" and broken["terms"] == first["terms"] and broken["renders"] == 0
    assert broken["status_line"].startswith("The pasted text starts like JSON but could not be read as JSON")
    assert broken["status_line"].endswith("Nothing was added.")
    assert cohort["terms"] == first["terms"] and "Cohort" in cohort["status_line"] and cohort["renders"] == 0
    # the same Phenopacket again changes nothing and says so
    assert again["terms"] == first["terms"] and again["renders"] == 0 and "No phenotype was added." in again["status_line"]
    assert "4 phenotypes were already in the list" in again["status_line"]
    # ordinary text is not taken over by the page
    assert plain["prevented"] is False


def test_the_subject_fields_of_a_pasted_phenopacket_reach_neither_the_export_nor_the_lines_the_page_prints(dom):
    """DOC01 F15 (INT08): the privacy draft says the page reads only the term and the excluded flag of each feature. Marker strings put in the subject and
    metadata fields of a SYNTHETIC Phenopacket must not appear in the exported result or in anything the paste step reports. The rest of the page's memory
    is not searched here."""
    marks = ["SYNTH-NAME-QZX", "1999-01-02T00:00:00Z", "SYNTH-RECORD-QZX", "SYNTH-NOTE-QZX"]
    doc = phenopacket([feature(ARACHNODACTYLY), feature(SEIZURE, excluded=True)], id=marks[2],
                      subject={"id": marks[0], "dateOfBirth": marks[1], "sex": "FEMALE"},
                      metaData={"phenopacketSchemaVersion": "2.0", "createdBy": marks[3], "resources": []})
    out = dom("paste_flow", export=True, steps=[{"name": "phenopacket", "text": json.dumps(doc), "clear": True, "analysis": True}])
    assert out["page_errors"] == []
    assert [(t["id"], t["status"]) for t in out["steps"][0]["terms"]] == [(ARACHNODACTYLY, "present"), (SEIZURE, "absent")]  # the paste worked
    everything = json.dumps(out["export"]) + json.dumps(out["steps"])
    assert [m for m in marks if m in everything] == []
