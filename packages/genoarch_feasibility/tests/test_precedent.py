"""The precedent ladder (S18 M5): rungs counted apart, the as-of rule, the paper-and-registry link, person labels, egress ceilings, the classifier gold set."""

from __future__ import annotations

import pytest
from genoarch_feasibility import PersonLabel, PrecedentFixture, PubmedRecord, RegistryRecord, build_ladder, classify
from genoarch_feasibility.precedent import oligonucleotide_rows, precision_recall, row_precedent, technology_classes

from . import builders as B

KEYS = ("gene", "disease")


def fixture(pubmed=(), registry=(), pubmed_status="ok", registry_status="ok"):
    return PrecedentFixture.model_validate(
        {"pubmed": {"status": pubmed_status, "records": list(pubmed)}, "registry": {"status": registry_status, "records": list(registry)}}
    )


def ladder(pubmed=(), registry=(), labels=None, keys=KEYS, asof="2026-12-23", **status):
    return build_ladder(fixture(pubmed, registry, **status), asof, labels or {}, keys)


def test_the_spec_worked_example_counts_per_rung_and_row(bundle):
    result = build_ladder(PrecedentFixture.model_validate(bundle["precedent_fixtures"]["T1"]), B.ASOF, {}, KEYS)
    row = result["rows"]["redirect_splicing"]
    assert (row["literature"], row["individual_patient"], row["registered"]) == (2, 1, {"interventional": 1, "observational": 0})
    assert result["unattributed"] == {"family_only_literature": 1, "technology_unverified_registered": 1, "no_technology_term_registered": 1}
    assert result["excluded"] == {"after_asof": 1, "undated": 0} and result["linked_pairs"] == 1


def test_counts_are_kept_per_rung_and_never_summed(bundle):
    row = build_ladder(PrecedentFixture.model_validate(bundle["precedent_fixtures"]["T1"]), B.ASOF, {}, KEYS)["rows"]["redirect_splicing"]
    assert set(row) == {"literature", "individual_patient", "registered"} and isinstance(row["registered"], dict)


def test_a_record_dated_after_the_as_of_date_is_excluded_and_counted():
    record = B.pm(1, "2027-01-02", "Splice-switching antisense oligonucleotide for the disease", ["Journal Article"], ["gene"])
    result = ladder([record])
    assert result["rows"]["redirect_splicing"]["literature"] == 0 and result["excluded"]["after_asof"] == 1
    assert ladder([record], asof="2027-01-02")["rows"]["redirect_splicing"]["literature"] == 1, "a record dated on the as-of day is kept"


def test_an_undated_record_is_excluded_and_counted_apart():
    result = ladder(
        [B.pm(1, None, "Splice-switching antisense oligonucleotide", [], ["gene"])], [B.nct(1, None, "interventional", 5, "Exon skipping antisense study")]
    )
    assert result["excluded"] == {"after_asof": 0, "undated": 2} and result["rows"]["redirect_splicing"]["literature"] == 0


def test_an_oligonucleotide_record_reaches_a_row_only_through_a_sub_tag():
    plain = B.pm(1, "2020-01-01", "An antisense oligonucleotide in cells", [], ["gene"])
    tagged = B.pm(2, "2020-01-01", "An allele-specific antisense oligonucleotide in cells", [], ["gene"])
    result = ladder([plain, tagged])
    assert result["unattributed"]["family_only_literature"] == 1
    assert [row for row, data in result["rows"].items() if data["literature"]] == ["allele_selective_reduction"]
    assert result["record_ids"]["allele_selective_reduction"] == ["SYN-PM-0002"]


def test_an_individual_patient_report_is_a_case_report_or_an_n_of_1_term_with_a_technology_term():
    case = B.pm(1, "2020-01-01", "AAV gene replacement in one child", ["Case Reports"], ["gene"])
    n1 = B.pm(2, "2020-01-01", "An individualized read-through approach", ["Journal Article"], ["gene"])
    bare = B.pm(3, "2020-01-01", "A case report without any technology term", ["Case Reports"], ["gene"])
    registry_one = B.nct(1, "2020-01-01", "interventional", 1, "Exon skipping antisense for one participant")
    result = ladder([case, n1, bare], [registry_one])
    assert result["rows"]["augment_or_replace"]["individual_patient"] == 1 and result["rows"]["potentiate_correct_readthrough"]["individual_patient"] == 1
    assert result["rows"]["redirect_splicing"]["individual_patient"] == 1
    assert "SYN-PM-0003" not in {item["id"] for item in result["classified"]}


def test_a_registry_record_that_cites_a_literature_record_in_the_set_counts_once():
    paper = B.pm(1, "2020-01-01", "Individualized exon skipping antisense report", ["Case Reports"], ["gene"])
    study = B.nct(1, "2020-06-01", "interventional", 1, "Exon skipping antisense for one participant", references=("SYN-PM-0001",))
    other = B.nct(2, "2020-06-01", "interventional", 1, "Exon skipping antisense for another participant", references=("SYN-PM-9999",))
    result = ladder([paper], [study])
    assert result["rows"]["redirect_splicing"]["individual_patient"] == 1 and result["linked_pairs"] == 1
    assert ladder([paper], [study, other])["rows"]["redirect_splicing"]["individual_patient"] == 2, "a citation to a record outside the set does not link"


def test_interventional_and_observational_registrations_are_counted_apart():
    result = ladder(
        [],
        [
            B.nct(1, "2020-01-01", "interventional", 20, "Antisense exon skipping trial"),
            B.nct(2, "2020-01-01", "observational", 20, "Antisense exon skipping follow-up"),
        ],
    )
    assert result["rows"]["redirect_splicing"]["registered"] == {"interventional": 1, "observational": 1}


def test_a_registry_record_without_a_technology_term_is_unattributed_and_the_intervention_label_is_not_read():
    record = B.nct(1, "2020-01-01", "interventional", 10, "Study of ABC-123 in the disease", summary="A new compound")
    result = ladder([], [record])
    assert result["unattributed"]["technology_unverified_registered"] == 1 and all(not data["registered"]["interventional"] for data in result["rows"].values())


def test_a_person_label_overrides_the_rule_and_is_marked_by_person():
    record = B.pm(1, "2020-01-01", "A study of splice-switching antisense oligonucleotides", [], ["gene"])
    assert classify(PubmedRecord.model_validate(record), {})["by"] == "rule"
    labels = {"SYN-PM-0001": PersonLabel(technology="none", by="reviewer_role")}
    result = ladder([record], labels=labels)
    assert result["rows"]["redirect_splicing"]["literature"] == 0 and not result["classified"]
    moved = {"SYN-PM-0001": PersonLabel(technology="oligonucleotide", rows=["total_reduction"], individual=True, by="reviewer_role")}
    result = ladder([record], labels=moved)
    assert result["rows"]["total_reduction"]["literature"] == 1 and result["rows"]["redirect_splicing"]["literature"] == 0
    assert result["classified"][0]["by"] == "person" and result["classified"][0]["rung"] == "PR2"


def test_the_egress_ceiling_keys_decide_which_records_are_read():
    both = B.pm(1, "2020-01-01", "Exon skipping antisense, found by both keys", [], ["gene", "disease"])
    disease_only = B.pm(2, "2020-01-01", "Exon skipping antisense, found by the disease key", [], ["disease"])
    assert ladder([both, disease_only], keys=("gene",))["rows"]["redirect_splicing"]["literature"] == 1
    off = ladder([both, disease_only], keys=())
    assert off["sources"]["pubmed"] == "off" and off["rows"]["redirect_splicing"]["literature"] == 0


def test_a_failed_source_gives_null_counts_and_a_typed_gap_never_a_zero():
    entry = ladder([], [], pubmed_status="error")["rows"]["redirect_splicing"]
    sources = {"pubmed": "error", "registry": "ok"}
    precedent = row_precedent(entry, sources)
    assert precedent["literature"] is None and precedent["individual_patient"] is None and precedent["registered"] == {"interventional": 0, "observational": 0}
    assert precedent["status"] == "partial" and precedent["gaps"] == ["pubmed_error"]
    both = row_precedent(entry, {"pubmed": "error", "registry": "not_run"})
    assert both["status"] == "NOT_ASSESSED_ERROR" and both["registered"] is None and both["gaps"] == ["pubmed_error", "registry_not_run"]
    off = row_precedent(entry, {"pubmed": "off", "registry": "off"})
    assert off["text_id"] == "off_by_ceiling"


def test_all_zero_counts_from_working_sources_are_none_retrieved_and_any_count_is_ok():
    empty = {"literature": 0, "individual_patient": 0, "registered": {"interventional": 0, "observational": 0}}
    assert row_precedent(empty, {"pubmed": "ok", "registry": "ok"})["status"] == "none_retrieved"
    some = dict(empty, literature=1)
    assert row_precedent(some, {"pubmed": "ok", "registry": "ok"})["status"] == "ok"


def test_vocabulary_matching_is_by_whole_term():
    assert technology_classes("aav gene replacement") == {"replacement"} and technology_classes("a saav group") == set()
    assert oligonucleotide_rows("splice-switching") == {"redirect_splicing"} and technology_classes("antisense transcript") == {"oligonucleotide"}


# --- the synthetic gold set of the rule classifier (S18 section 7 item 3: two false positives and two misses are known) -------------------------------
GOLD_TRUE_DETECTED = [
    "AAV gene replacement in a mouse model", "Gene transfer using an adeno-associated vector", "Lentiviral gene addition for the deficiency",
    "Read-through of nonsense variants in cells", "Nonsense suppression compound screen", "Splice-switching antisense oligonucleotide in cells",
    "Exon skipping in patient cells", "Allele-specific antisense oligonucleotide for the dominant allele", "Gapmer knockdown in a mouse",
    "siRNA knockdown of the transcript",
]  # fmt: skip
GOLD_TRUE_MISSED = ["Delivery of the coding sequence with an adenoviral vector", "Gene therapy using a viral vector in the liver"]
GOLD_FALSE_FLAGGED = ["Antisense transcript expression across tissues", "Transcriptional readthrough of neighbouring genes in cells"]
GOLD_TRUE_NEGATIVE = [
    "Natural history of the disease", "A cohort of patients with variants", "Biochemical assay of the enzyme", "Mouse phenotype description",
    "An imaging study",
    "A dietary trial", "A physical therapy trial", "A case report of diagnosis", "Genome sequencing yield", "A registry of outcomes",
]  # fmt: skip


def gold_pairs():
    pairs = []
    for titles, truth in ((GOLD_TRUE_DETECTED, True), (GOLD_TRUE_MISSED, True), (GOLD_FALSE_FLAGGED, False), (GOLD_TRUE_NEGATIVE, False)):
        for title in titles:
            record = PubmedRecord.model_validate(B.pm(1, "2020-01-01", title, [], ["gene"]))
            pairs.append((truth, bool(classify(record, {})["rows"] or classify(record, {})["family_only"])))
    return pairs


def test_the_gold_set_has_24_records_and_the_rule_reproduces_two_false_positives_and_two_misses():
    pairs = gold_pairs()
    tp, fp, fn, precision, recall = precision_recall(pairs)
    assert len(pairs) == 24 and (tp, fp, fn) == (10, 2, 2)
    assert round(precision, 3) == round(recall, 3) == 0.833


def test_a_gate_on_this_set_fails_on_precision_and_the_gold_set_is_too_small_to_sign_off():
    _, _, _, precision, recall = precision_recall(gold_pairs())
    assert not (precision >= 0.90 and recall >= 0.80), "the stand-in gate (precision 0.90, recall 0.80) must fail on this set"
    assert precision_recall([]) == (0, 0, 0, None, None)


@pytest.mark.parametrize(
    "model,payload", [(PubmedRecord, B.pm(1, "2020-01-01", "t", [], ["gene"])), (RegistryRecord, B.nct(1, "2020-01-01", "interventional", 1, "t"))]
)
def test_record_models_refuse_unknown_fields(model, payload):
    with pytest.raises(Exception):
        model.model_validate(dict(payload, surprise=1))
