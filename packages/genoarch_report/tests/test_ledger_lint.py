"""The abstention ledger (two passes that must agree), the wording lint, the nomenclature print gate and the coverage statements (S17 section 4)."""

from __future__ import annotations

import copy

import pytest
from genoarch_interop.abstention import ConversionError
from genoarch_report import SECTION_ORDER, build_report, content_hash, scan_text, verify_report
from genoarch_report.constants import FIXED, RUO_NOTICE
from genoarch_report.coverage import negative_statement
from genoarch_report.inputs import parse_views, stage_map, validate_input
from genoarch_report.ledger import abstention_fields, adapter_entries, blind_pointers, walk
from genoarch_report.lint import GUARDED, NEGATORS, UNGUARDED, WINDOW, fold, hgvs_strings
from genoarch_report.templates import get_template_set

from ._helpers import assemble, built, codes, dump, envelope, load_input


def stored_and_raw():
    raw = load_input()
    return dump(build_report(raw)), raw


def verify_codes(stored, raw, mutate, rehash=True):
    document = copy.deepcopy(stored)
    mutate(document)
    if rehash:
        document["header"]["content_sha256"] = content_hash(document)
    return sorted({r.code[len("S17-REFUSE-") :] for r in verify_report(document, raw)})


# --------------------------------------------------------------------------------------------------------------------------------------- ledger
def test_every_stage_abstention_or_limit_is_listed_and_both_passes_agree():
    raw = load_input()
    inp, _ = validate_input(raw)
    views, _ = parse_views(stage_map(inp))
    adapter = set(adapter_entries(views, get_template_set()))
    blind = blind_pointers(views.by)
    listed = {e["source_pointer"] for e in dump(built())["abstention_ledger"] if e["stage"] != "S17"}
    assert adapter == blind == listed and len(listed) == 5


def test_deleting_or_inventing_a_stage_entry_in_a_stored_report_is_caught():
    stored, raw = stored_and_raw()
    assert verify_codes(stored, raw, lambda d: d["abstention_ledger"].pop(0)) == ["LEDGER"]
    invented = lambda d: d["abstention_ledger"].append({**d["abstention_ledger"][0], "source_pointer": "S07/payload/invented/0"})  # noqa: E731
    assert verify_codes(stored, raw, invented) == ["LEDGER"]


def test_deleting_one_of_the_reports_own_limits_is_caught():
    stored, raw = stored_and_raw()
    index = next(i for i, e in enumerate(stored["abstention_ledger"]) if e["code"] == "coverage_unknown")
    assert verify_codes(stored, raw, lambda d: d["abstention_ledger"].pop(index)) == ["LEDGER"]


def test_an_adapter_that_misses_a_nested_abstention_stops_assembly(monkeypatch):
    import genoarch_report.assemble as assemble_module

    real = assemble_module.adapter_entries

    def faulty(views, templates):
        return {k: v for k, v in real(views, templates).items() if "/abstentions/" not in k or not k.startswith("S06")}

    monkeypatch.setattr(assemble_module, "adapter_entries", faulty)
    report, refusals = assemble()
    assert report is None and codes(refusals) == ["LEDGER"]


def test_a_nested_abstention_shape_the_adapter_does_not_know_stops_assembly():
    def nested(raw):
        envelope(raw, "S07")["payload"]["candidates"][0]["abstentions"] = [
            {"code": "new_shape", "message": "an abstention inside a candidate", "resolves_with": "more_reads"}
        ]

    report, refusals = assemble(nested)
    assert report is None and codes(refusals) == ["LEDGER"]


def test_a_known_s08_abstention_object_is_picked_up_by_both_passes():
    def s08_abstains(raw):
        envelope(raw, "S08")["payload"]["abstention"] = {"code": "no_route", "message": "S08 had nothing to route (synthetic).", "resolves_with": "rerun_s05"}

    report = built(s08_abstains)
    stage_entries = [e for e in report.abstention_ledger if e.stage != "S17"]
    assert len(stage_entries) == 6 and any(e.stage == "S08" and e.code == "no_route" for e in stage_entries)


def test_every_ledger_entry_keeps_its_kind_code_message_and_a_pointer():
    for entry in dump(built())["abstention_ledger"]:
        assert entry["kind"] in {"abstention", "verdict", "lane", "gate", "status", "limit"}
        assert entry["message"] and entry["source_pointer"]


@pytest.mark.parametrize(
    "raw, fields",
    [
        ({"reason": "r", "detail": "d", "next_action": ["a"]}, ("r", "d", "a")),
        ({"code": "c", "message": "m", "resolves_with": "w"}, ("c", "m", "w")),
        ({"code": "c", "message": "m", "resolves_with": [{"action": "w"}]}, ("c", "m", "w")),
    ],
)
def test_the_known_abstention_shapes_give_code_message_and_next_step(raw, fields):
    assert abstention_fields(raw) == fields


def test_an_abstention_that_fits_no_known_shape_is_refused_not_guessed():
    with pytest.raises(ConversionError):
        abstention_fields({"foo": 1})


def test_walk_visits_every_node_once_parents_first():
    nodes = list(walk({"a": [1, {"b": 2}]}))
    assert [p for p, _ in nodes] == ["", "/a", "/a/0", "/a/1", "/a/1/b"]


# ---------------------------------------------------------------------------------------------------------------------------------------- lint
# Seeded positives and neutral sentences of S17_examples/s17_checks.py (synthetic sentences), with the code the spec expects for each.
POSITIVES = [
    ("We recommend confirmatory testing in a clinical laboratory.", "forbidden"),
    ("The proband should receive treatment now.", "forbidden"),
    ("Standard dosing applies.", "forbidden"),
    ("This finding is clinically actionable.", "forbidden"),
    ("The diagnosis is GENE_A disease.", "forbidden"),
    ("Urgent review is needed.", "forbidden"),
    ("The patient is eligible for the trial.", "forbidden"),
    ("She will respond to therapy.", "forbidden"),
    ("The proband tested positive for the variant.", "forbidden"),
    ("The variant is reportable.", "forbidden"),
    ("Pathogenic variants were excluded.", "negative"),
    ("The disease has been ruled out.", "negative"),
    ("No pathogenic variants were found.", "negative"),
    ("No variant was detected in GENE_C.", "negative"),
    ("Negative for disease-causing variants.", "negative"),
    ("Normal exome.", "negative"),
    ("Result: Negative", "negative"),
    ("Unremarkable findings.", "negative"),
    ("Variant not detected.", "negative"),
    ("Exclusion of GENE_B variants.", "negative"),
    ("Gene panel was negative result for GENE_A.", "negative"),
    ("Rule out the candidate gene.", "negative"),
]
NEUTRAL = [
    "This is not an exclusion of any variant.",
    "No diagnosis is asserted by this document.",
    "The platform makes no recommendation about care.",
    "Absence from this report is not evidence of absence in the person.",
    "No candidate variant passed the platform filters in GENE_C.",
    "Other explanations are not excluded.",
    "The reviewer recorded candidate for this variant.",
    "Coverage had gaps in exons 2 and 5.",
    "Parental genotypes would show whether the variant is de novo.",
    "The points tier is computed by the platform.",
    "Abstained means the platform declined to answer.",
    "Variants in the gap regions could not be seen.",
    "The stage did not run, so nothing can be said about this gene.",
    "No coverage evidence was supplied.",
    "Dose-response curves were not used.",
    "Reviewers can record candidate, rejected or unknown.",
    "The report lists three hypotheses for review.",
    "Allele frequency came from the pinned release.",
    "This list is for hypothesis generation only.",
    "The candidate is plausible by expression evidence.",
]
KNOWN_FALSE_REFUSAL = "Dose-response curves were not used."


@pytest.mark.parametrize("text, kind", POSITIVES)
def test_every_seeded_positive_is_caught_with_the_expected_kind(text, kind):
    assert kind in {hit.kind for hit in scan_text(text)}, text


def test_the_known_false_refusal_is_the_only_neutral_sentence_refused_and_stays_within_the_reported_limit():
    refused = [text for text in NEUTRAL if scan_text(text)]
    assert refused == [KNOWN_FALSE_REFUSAL] and len(refused) <= 2  # reported, not hidden: the "dose" word is refused even when negated after it


def test_a_negator_within_sixty_characters_before_a_phrase_lets_it_pass_and_one_beyond_does_not():
    assert WINDOW == 60 and NEGATORS.search("not")
    assert not scan_text("The platform does not recommend a course of action.")
    far = "not " + "x" * 70 + " recommend a course of action"
    assert scan_text(far)


def test_invisible_characters_and_compatibility_forms_do_not_hide_a_phrase():
    assert scan_text("We recom\u200bmend a course.")
    assert scan_text("We ｒｅｃｏｍｍｅｎｄ a course.")
    assert "recommend" in fold("recom\u200bmend")


def test_the_rule_sets_are_named_and_non_empty():
    assert len(GUARDED) >= 8 and len(UNGUARDED) == 2


def test_the_report_text_itself_passes_the_lint_everywhere():
    d = dump(built())
    texts = [str(node) for _, node in walk({k: v for k, v in d.items() if k not in ("header",)}) if isinstance(node, str)]
    offenders = [t for t in texts if scan_text(t)]
    assert offenders == []


def test_altered_notice_fixed_statement_titles_and_forbidden_keys_in_a_stored_report():
    stored, raw = stored_and_raw()
    assert "RUO" in verify_codes(stored, raw, lambda d: d["header"].__setitem__("ruo_notice", RUO_NOTICE.replace("NOT FOR CLINICAL USE", "FOR CLINICAL USE")))
    assert "RUO" in verify_codes(stored, raw, lambda d: d["header"]["fixed"][0].__setitem__("text", "This is a clinical report."))
    assert "RUO" in verify_codes(stored, raw, lambda d: d["header"].__setitem__("fixed", [f for f in d["header"]["fixed"] if f["id"] != "reading_negative"]))
    assert "FORBIDDEN" in verify_codes(stored, raw, lambda d: d["header"].__setitem__("layout", ["Result"] + list(SECTION_ORDER[1:])))
    assert "FORBIDDEN" in verify_codes(stored, raw, lambda d: d["methods"].__setitem__("recommendation", "x"))
    assert "FORBIDDEN" in verify_codes(stored, raw, lambda d: d["investigator_review_summary"].__setitem__("signature_image", "x"))
    assert "FORBIDDEN" in verify_codes(stored, raw, lambda d: d["methods"].__setitem__("note", "We recommend confirmatory testing."))
    assert "NEGATIVE" in verify_codes(stored, raw, lambda d: d["methods"].__setitem__("note", "No pathogenic variants were found."))


# ---------------------------------------------------------------------------------------------------------------------------------------- HGVS
def test_a_variant_without_a_validation_record_prints_coordinates_only():
    d = dump(built())
    unvalidated = d["variants"][2]
    assert unvalidated["nomenclature"] == {"printed": [], "status": "not_printed_unvalidated"} and unvalidated["coordinates"] == "1-1000900-T-C"
    assert any(e["code"] == "hgvs_unvalidated" and e["subject"] == "1-1000900-T-C" for e in d["abstention_ledger"])


def test_an_invalid_or_errored_check_keeps_the_string_out_of_the_report():
    for status in ("invalid", "error"):
        report = built(lambda raw, status=status: raw["hgvs_checks"][0].__setitem__("status", status))
        assert report.variants[0].nomenclature.printed == [] and report.variants[0].nomenclature.status == "not_printed_unvalidated"


def test_two_records_for_one_string_that_disagree_keep_it_out_of_the_report():
    """S17 section 7: a string prints only when none of its records says invalid or error. A valid record beside an invalid one must not print (VER14-F04)."""

    def disagree(raw):
        extra = dict(raw["hgvs_checks"][0], check_id="hv-disagree", status="invalid")  # same variant, same input string, other verdict
        raw["hgvs_checks"].append(extra)

    variant = built(disagree).variants[0]
    assert variant.nomenclature.printed == [] and variant.nomenclature.status == "not_printed_unvalidated"


def test_a_printed_string_without_a_passing_check_is_refused_on_verification():
    stored, raw = stored_and_raw()
    assert "HGVS" in verify_codes(stored, raw, lambda d: d["variants"][2]["nomenclature"].__setitem__("printed", ["NM_SYNTH0009.1:c.9A>G"]))


def test_an_unvalidated_nomenclature_string_in_free_text_is_refused():
    stored, raw = stored_and_raw()
    assert "HGVS" in verify_codes(stored, raw, lambda d: d["methods"].__setitem__("note", "see NM_SYNTH0009.1:c.9A>G for the change"))
    assert hgvs_strings("see NM_SYNTH0009.1:c.9A>G here") == ["NM_SYNTH0009.1:c.9A>G"]


def test_only_strings_with_a_valid_record_for_that_exact_string_print():
    printed = [s for v in dump(built())["variants"] for s in v["nomenclature"]["printed"]]
    valid = {c["input"] for c in load_input()["hgvs_checks"] if c["status"] == "valid"}
    assert printed and set(printed) <= valid


# ------------------------------------------------------------------------------------------------------------------------------- coverage
def test_without_a_coverage_source_the_state_is_coverage_unknown_and_the_statement_says_so():
    genes = {g["gene"]: g for g in dump(built())["coverage"]["genes"]}
    assert genes["GENE_A"]["state"] == genes["GENE_B"]["state"] == "coverage_unknown"
    assert genes["GENE_A"]["statement"] is None  # a gene with candidate variants gets no negative statement
    assert genes["GENE_C"]["state"] == "assessed_with_gaps" and genes["GENE_C"]["ref"] == "S02c:synthetic-0009"
    assert "gaps" in genes["GENE_C"]["statement"]

    def no_source(raw):
        raw["coverage"]["rows"] = []

    unknown = next(g for g in dump(built(no_source))["coverage"]["genes"] if g["gene"] == "GENE_C")
    assert unknown["state"] == "coverage_unknown" and "cannot say whether the gene was adequately covered" in unknown["statement"]


def test_an_adequately_assessed_gene_says_so_and_adds_no_coverage_limit():
    def adequate(raw):
        raw["coverage"]["rows"][0].update(state="assessed_adequately", detail=None)

    d = dump(built(adequate))
    gene_c = next(g for g in d["coverage"]["genes"] if g["gene"] == "GENE_C")
    assert gene_c["state"] == "assessed_adequately" and "adequate" in gene_c["statement"]
    assert not any(e["source_pointer"] == "S17/coverage/GENE_C" for e in d["abstention_ledger"])


def test_a_negative_statement_without_its_coverage_clause_is_refused():
    stored, raw = stored_and_raw()
    assert "NEGATIVE" in verify_codes(
        stored, raw, lambda d: d["coverage"]["genes"][2].__setitem__("statement", "No candidate variant passed the platform filters in GENE_C.")
    )


def test_the_negative_statements_come_from_the_template_set_with_exact_slots():
    templates = get_template_set()
    text = negative_statement(templates, "assessed_with_gaps", "GENE_C", "S02c:x", "exon 2")
    assert "GENE_C" in text and "exon 2" in text and "S02c:x" in text and "not an exclusion" in text
    with pytest.raises(Exception):
        templates.render("coverage.assessed_with_gaps", gene="GENE_C")


def test_modalities_other_than_snv_and_indel_are_not_assessed_when_no_owning_stage_ran():
    modalities = {m["modality"]: m for m in dump(built())["coverage"]["modalities"]}
    assert modalities["snv_indel"]["state"] == "assessed_see_gene_coverage"
    assert all(modalities[m]["state"] == "not_assessed" for m in ("structural_and_copy_number", "repeat_expansion", "mitochondrial_genome", "mosaic_variants"))


def test_the_fixed_statements_are_the_ones_of_the_shared_constant():
    ids = {f["id"]: f["text"] for f in dump(built())["header"]["fixed"]}
    assert all(ids[k] == FIXED[k] for k in ids)
    assert "no_dx" in ids and "reading_negative" in ids
