"""15h (pathway map) and 15i (plausible-mechanism gap map): SB13 tests H01 to H12 and I01 to I07 in spirit, on the SYNTHETIC example."""

import datetime as dt

import genoarch_translation_ext as T
import pytest
from genoarch_translation_ext import shims as H
from genoarch_translation_ext.pathways import ELEMENT_ACTIONS
from pydantic import ValidationError

from .helpers import build, dumps, example, load


def pathway(blocks, name):
    return next(p for p in blocks["s15h"]["pathways"] if p["pathway"] == name)


def test_six_us_pathways_in_the_fixed_order_with_no_rank_or_score_key():
    h = example().blocks["s15h"]
    assert [p["pathway"] for p in h["pathways"]] == list(T.vocab.PATHWAYS)
    assert h["scope"] == "US_only" and all(p["jurisdiction"] == "US" for p in h["pathways"])
    text = dumps(h)
    assert '"rank"' not in text and '"score"' not in text and '"priority"' not in text


def test_asks_are_counted_and_gaps_are_the_asks_without_a_cited_source():
    blocks = example().blocks
    assert (pathway(blocks, "plausible_mechanism_framework")["n_asks"]["value"], pathway(blocks, "plausible_mechanism_framework")["n_gaps"]["value"]) == (6, 3)
    assert (pathway(blocks, "individualized_aso_guidance")["n_asks"]["value"], pathway(blocks, "individualized_aso_guidance")["n_gaps"]["value"]) == (4, 1)
    states = {a["ask_id"]: a["case_state"] for d in pathway(blocks, "plausible_mechanism_framework")["documents"] for a in d["asks"]}
    assert states["manufacturing_info"] == "outside_platform_scope" and states["el_natural_history"] == "gap" and states["el_abnormality"] == "cited"


def test_a_pathway_with_no_entered_asks_gets_the_exact_abstention_in_pathway_order():
    abstentions = example().blocks["s15h"]["abstentions"]
    names = ["sponsor investigator ind", "genome editing draft", "expanded access", "right to try"]
    assert [a["message"] for a in abstentions] == [T.abstention("S15H-NO_DOCUMENT_CONTENT", pathway=n)["message"] for n in names]
    assert all(a["resolves_with"] == ["reviewer_enter_document_content"] for a in abstentions)


def test_status_and_dates_come_from_the_page_row_and_the_table_row_wins_over_the_register():
    doc = pathway(example().blocks, "plausible_mechanism_framework")["documents"][0]
    row = example().table.by_id()["US-PLAUSIBLE-MECHANISM-DRAFT"]
    assert doc["url"] == row.source_urls[0] and doc["read_on"] == row.read_on.isoformat() and doc["recorded_at"] == row.recorded_at.isoformat()
    assert doc["status_on_page"]["text"].startswith("SYNTHETIC status text") and doc["signed_off"] is False


def test_a_document_without_a_table_row_or_with_an_unverified_row_adds_an_unverified_flag():
    unverified = example().blocks["s15h"]["unverified"]
    assert "UNVERIFIED:regulatory_table:no_row_for_ind_sponsor_investigator_page" in unverified
    assert "UNVERIFIED:regulatory_table:us-genome-editing-bla-draft_not_verified" in unverified
    assert "UNVERIFIED:document_register:unsigned documents present" in unverified
    assert "UNVERIFIED:fixed_text:lay_review_pending" in unverified and "UNVERIFIED:fda_documents:content not read by the author" in unverified


def test_a_reg_id_that_the_table_does_not_hold_is_an_error():
    ex = example()
    docs = [d.model_copy(update={"reg_id": "US-NOT-IN-TABLE"}) if d.doc_id == "fda_expanded_access_page" else d for d in ex.register.documents]
    with pytest.raises(T.RegisterError):
        build(register=ex.register.model_copy(update={"documents": docs}))


def test_modality_match_compares_lists_and_infers_nothing():
    blocks = example().blocks
    assert pathway(blocks, "plausible_mechanism_framework")["modality_match"] == "listed"
    assert pathway(blocks, "genome_editing_draft")["modality_match"] == "not_listed"  # lists augment_or_replace, S09 supports allele_selective_reduction
    assert pathway(blocks, "right_to_try")["modality_match"] == "not_assessable"  # the document lists no modality


def test_the_population_band_is_echoed_and_chooses_nothing():
    ex = example()
    assert example().blocks["s15h"]["carrier_band"] == "individualized"
    assert build(up=ex.up.model_copy(update={"s21": None}))["s15h"]["carrier_band"] == "not_assessable"
    other = ex.up.model_copy(update={"s21": ex.up.s21.model_copy(update={"frame_label": "broader"})})
    changed = build(up=other)["s15h"]
    assert changed["carrier_band"] == "broader" and [p["pathway"] for p in changed["pathways"]] == list(T.vocab.PATHWAYS)


def test_a_country_other_than_the_us_abstains_with_the_exact_text():
    ex = example()
    h = build(case=ex.case.model_copy(update={"country": "UK"}))["s15h"]
    assert h["status"] == "ABSTAINED" and h["pathways"] == []
    assert h["abstentions"] == [T.abstention("S15H-JURISDICTION", country="UK")]


def test_a_run_dated_before_the_register_was_recorded_is_skipped():
    ex = example()
    h = build(case=ex.case.model_copy(update={"knowledge_asof": dt.date(2026, 12, 1)}))["s15h"]
    assert h["status"] == "SKIPPED" and h["skipped_reason"] == "asof_not_supported" and h["pathways"] == []


def test_a_partner_share_dossier_refuses_unsigned_documents_and_an_internal_one_does_not():
    h = example().blocks["s15h"]
    assert T.gate_unsigned(h, "internal") is h
    with pytest.raises(T.Refused) as caught:
        T.gate_unsigned(h, "partner_share")
    unsigned = sum(1 for p in h["pathways"] for d in p["documents"] if not d["signed_off"])
    assert str(caught.value) == T.refusal("S15-REFUSE-UNSIGNED", n=unsigned) and unsigned == 6
    assert caught.value.event["code"] == "S15-REFUSE-UNSIGNED" and "SYNTHETIC" not in dumps(caught.value.event)


def test_a_skipped_mechanism_step_gives_not_assessable_asks_and_the_no_mechanism_abstention():
    ex = example()
    up = ex.up.model_copy(update={"s09": H.S09Summary(status="SKIPPED", pin=84)})
    blocks = build(up=up)
    codes = [a["code"] for a in blocks["s15h"]["abstentions"]]
    assert codes[0] == "S15H-NO_MECHANISM" and T.abstention("S15H-NO_MECHANISM", gene="GENE_A") in blocks["s15h"]["abstentions"]
    aso = {a["ask_id"]: a["case_state"] for d in pathway(blocks, "individualized_aso_guidance")["documents"] for a in d["asks"]}
    assert aso["mechanism_basis"] == "not_assessable" and aso["variant_call"] == "cited"
    assert pathway(blocks, "plausible_mechanism_framework")["modality_match"] == "not_assessable"
    assert blocks["s15i"]["elements"][1]["status"] == "not_assessable" and blocks["s15i"]["elements"][1]["reason"] == "upstream_skipped"


def test_both_upstream_steps_skipped_gives_a_not_assessable_first_row_with_the_exact_abstention():
    ex = example()
    up = ex.up.model_copy(update={"s04": H.S04Summary(status="SKIPPED", pin=82), "s09": None})
    i = build(up=up)["s15i"]
    first = i["elements"][0]
    assert first["status"] == "not_assessable" and first["reason"] == "upstream_skipped" and first["sources"] == [] and first["resolves_with"] == []
    assert T.abstention("S15I-NOT_ASSESSABLE", element="abnormality") in i["abstentions"]
    assert i["status"] == "SUCCEEDED"  # rows 3 to 5 still list their gaps


def test_an_abstained_target_assessment_counts_as_an_answer_but_a_skipped_one_does_not():
    ex = example()
    up = ex.up.model_copy(update={"s04": H.S04Summary(status="SUCCEEDED", pin=82, call_tier="VUS", call_status="issued"),
                                   "s09": H.S09Summary(status="ABSTAINED", pin=84, decision="abstain", resolves_quantity=2)})  # fmt: skip
    i = build(up=up)["s15i"]
    first = i["elements"][0]
    assert first["status"] == "no_source_cited"  # an answer, but no cited abnormality (a VUS tier and an abstention cite nothing)
    quantity = next(a["quantity"] for a in first["resolves_with"] if a["action"] == "carriers_with_truncating_variants")
    assert quantity == {"value": 2, "unit": "carriers", "prov": ["pin:84"], "label": "derived", "ledger_ref": None}
    assert i["elements"][1]["status"] == "no_source_cited"  # no supported modality is a gap, not "cannot assess"


def test_a_question_has_no_case_so_s04_is_never_read():
    ex = example()
    data = ex.case.model_dump(by_alias=True)
    data.update({"profile": "question", "case_id": None, "question_id": "SYNTH-Q-1"})
    q = T.CaseView.model_validate(data)
    i = build(case=q)["s15i"]
    assert [s["kind"] for s in i["elements"][0]["sources"]] == ["s09"]
    skipped = build(case=q, up=ex.up.model_copy(update={"s04": None, "s09": None}))["s15i"]
    assert skipped["elements"][0]["reason"] == "no_case"


def test_rows_three_to_five_cite_only_what_a_person_enters_with_a_pin_and_plan_rows_are_never_evidence():
    ex = example()
    i = example().blocks["s15i"]
    assert [r["status"] for r in i["elements"][2:]] == ["no_source_cited"] * 3
    assert [len(r["plan_refs"]) for r in i["elements"][2:]] == [1, 1, 2]  # related rows from 15c, 15g and 15b
    assert all(r["sources"] == [] for r in i["elements"][2:])
    changed = build(case=ex.case.model_copy(update={"person_entered_sources": {"natural_history": ["pin:200"]}}))
    row = changed["s15i"]["elements"][2]
    assert row["status"] == "source_cited" and row["prefilled"] is False and row["sources"] == [{"kind": "person_entered", "ref": "pin:200"}]
    assert 200 in changed["s15i"]["pins"]
    nh = next(a for d in pathway(changed, "plausible_mechanism_framework")["documents"] for a in d["asks"] if a["ask_id"] == "el_natural_history")
    assert nh["case_state"] == "cited" and nh["sources"] == ["pin:200"]


def test_every_gap_row_names_the_evidence_that_would_close_it_from_the_closed_list():
    for row in example().blocks["s15i"]["elements"]:
        if row["status"] == "no_source_cited":
            assert [a["action"] for a in row["resolves_with"]] == ELEMENT_ACTIONS[row["element"]]
    assert sum(len(v) for v in ELEMENT_ACTIONS.values()) == len(T.vocab.EVIDENCE_ACTIONS)


def test_no_value_says_supported_or_adequate():
    text = dumps(example().blocks["s15i"]).lower()
    for word in ("adequate", "sufficient", "supported", "satisfied", "approv", "accepted"):
        assert word not in text, word


def test_reviewer_ask_text_must_be_one_short_neutral_sentence():
    base = load("document_register.draft.json")["documents"][1]["asks"][0]
    H.AskEntry.model_validate(base)
    for text in (
        "We recommend filing now.",
        "Give 5 mg every day.",
        "First sentence. Second sentence.",
        "x " * 101,
        "The person is eligible for the programme.",
    ):
        with pytest.raises(ValidationError):
            H.AskEntry.model_validate({**base, "text": text})


def test_a_document_without_a_reg_id_needs_its_own_url_and_dates():
    doc = load("document_register.draft.json")["documents"][0]
    H.DocEntry.model_validate(doc)
    with pytest.raises(ValidationError):
        H.DocEntry.model_validate({**doc, "url": None})
    with pytest.raises(ValidationError):
        H.DocEntry.model_validate({**doc, "asks": [{**load("document_register.draft.json")["documents"][1]["asks"][0]}] * 2})  # repeated ask key
    with pytest.raises(ValidationError):
        H.DocRegister.model_validate({"version": "v", "pin_id": 1, "documents": [doc, doc]})  # repeated document id


def test_the_person_router_sends_a_question_about_a_person_to_the_fixed_note():
    assert T.route_person_question("Which pathway would my daughter's antisense drug need?") == "person_note"
    assert T.route_person_question("Which documents describe the antisense pathway?") is None
    assert T.route_person_question("Could Maria qualify for the programme?") == "person_note"
    assert T.FIXED["person_note"].startswith("This tool compares published criteria at disease level only.")


def test_the_block_notes_are_the_fixed_ids_and_the_dates_are_the_as_of_date():
    blocks = example().blocks
    assert blocks["s15h"]["fixed"] == ["pathway_note"] and blocks["s15i"]["fixed"] == ["mechanism_gap_note"]
    assert blocks["s15h"]["knowledge_asof"] == "2026-12-23" and blocks["s15h"]["outbound_queries"] == []
    assert blocks["s15h"]["risk_ledger"] == {"guarantee": "none"}
