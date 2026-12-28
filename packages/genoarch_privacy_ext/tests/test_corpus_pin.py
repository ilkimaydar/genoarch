"""F3-07: pin, closure check, as-of selection and label expiry for the reference corpus."""

import json

import pytest
from genoarch_privacy import PrivacyRequest, assess, load_fixture_corpus, make_context, synthetic_label_table
from genoarch_privacy.corpus import CorpusRecord, make_corpus
from genoarch_privacy_ext.corpus_pin import (
    build_pinned_corpus_from_store,
    closure_problems,
    label_status,
    pin_of,
    select_as_of,
    verify_pin,
)

from ._helpers import GOV_HASH, load_fixture, toy_corpus


def test_pin_of_the_synthetic_fixture_says_unverified_licence_and_default_assumed():
    pin = pin_of(load_fixture_corpus())
    d = pin.to_dict()
    assert (d["corpus_id"], d["size"], d["licence_status"], d["source_kind"]) == ("SYNTH-CORPUS-0001", 483, "UNVERIFIED", "synthetic_fixture")
    assert d["assumed"] == {"label": "DEFAULT_ASSUMED", "decisions": ["LICENCE-F3-07"]}
    assert verify_pin(load_fixture_corpus(), pin) == []


def test_another_licence_value_changes_the_output():
    corpus = load_fixture_corpus()
    assert pin_of(corpus, licence_status="reading_recorded_by_owner").to_dict() != pin_of(corpus).to_dict()
    with pytest.raises(ValueError):
        pin_of(corpus, source_kind="published_snapshot")


def test_verify_pin_names_each_difference():
    corpus = load_fixture_corpus()
    other = toy_corpus([({"HP:1000001"}, set(), None)], corpus_id="OTHER", date="2025-01-01")
    assert sorted(verify_pin(other, pin_of(corpus))) == [
        "corpus_date differs from the pin",
        "corpus_id differs from the pin",
        "sha256 differs from the pin",
        "size differs from the pin",
    ]


def test_the_fixture_and_a_toy_corpus_are_ancestor_closed():
    assert closure_problems(load_fixture_corpus()) == []
    assert closure_problems(toy_corpus([({"HP:1000001", "HP:1000002"}, set(), "F")])) == []


def test_a_record_that_misses_an_ancestor_or_an_own_term_is_reported():
    good = toy_corpus([({"HP:1000001"}, set(), None)])
    broken = [
        CorpusRecord("R000001", frozenset({"HP:1000001"}), frozenset({"HP:1000001"}), frozenset(), None),  # ancestor HP:0000001 missing
        CorpusRecord("R000002", frozenset({"HP:0000001"}), frozenset({"HP:1000002"}), frozenset(), None),  # own term missing from the closed set
        CorpusRecord("R000003", frozenset({"HP:1000001", "HP:0000001", "HP:7777777"}), frozenset({"HP:7777777"}), frozenset(), None),  # unknown to the ontology
    ]
    corpus = make_corpus("BROKEN", "2026-01-01", "toy", broken, good.ontology)
    problems = closure_problems(corpus)
    assert "record R000001: the ancestors of HP:1000001 are not all in the closed set" in problems
    assert "record R000002: an own term is missing from the closed set" in problems
    assert "1 own term(s) are unknown to the ontology of the corpus" in problems


def test_select_as_of_takes_the_nearest_earlier_release_and_breaks_ties_by_id():
    a, b, c = (toy_corpus([({"HP:1000001"}, set(), None)], corpus_id=i, date=d) for i, d in (("A", "2026-01-01"), ("B", "2026-06-01"), ("C", "2026-06-01")))
    assert select_as_of([a, b, c], "2026-12-25").corpus_id == "B"
    assert select_as_of([a, b, c], "2026-05-31").corpus_id == "A"
    assert select_as_of([a, b, c], "2026-06-01").corpus_id == "B"
    assert select_as_of([a, b, c], "2025-12-31") is None
    assert select_as_of([], "2026-12-25") is None


def _example_a_report():
    ex = load_fixture("sf3_a_pass_reduced")
    corpus = load_fixture_corpus()
    report = assess(PrivacyRequest.model_validate(ex["request"]), corpus=corpus, context=make_context(table=synthetic_label_table()))
    assert report.label == "reduced"
    return report, corpus


def test_a_reduced_label_stands_until_something_it_depends_on_changes():
    report, corpus = _example_a_report()
    assert label_status(report, corpus, governance_hash=GOV_HASH, record_version=1).valid is True
    for event in ("export", "reanalysis", "record_change"):
        status = label_status(report, corpus, governance_hash=GOV_HASH, record_version=1, event=event)
        assert status.valid is False and event in status.reasons[0]
    other = toy_corpus([({"HP:1000001"}, set(), None)], corpus_id="SYNTH-CORPUS-0002")
    assert "corpus id differs" in label_status(report, other, governance_hash=GOV_HASH, record_version=1).reasons[0]
    assert label_status(report, corpus, governance_hash=GOV_HASH, record_version=2).reasons == ("the governance record changed",)
    with pytest.raises(ValueError):
        label_status(report, corpus, governance_hash=GOV_HASH, record_version=1, event="tuesday")


def test_an_identifiable_label_never_expires():
    ex = load_fixture("sf3_b_abstain_profile_uncovered")
    corpus = load_fixture_corpus()
    report = assess(PrivacyRequest.model_validate(ex["request"]), corpus=corpus, context=make_context(table=synthetic_label_table()))
    assert report.label == "identifiable"
    assert label_status(report, corpus, governance_hash="0" * 64, record_version=9, event="export").valid is True


def _phenopacket(terms, sex=None, genes=()):
    doc = {"id": "PP-SYNTH", "subject": {"id": "SYN-SUBJ-1"}, "phenotypicFeatures": [{"type": {"id": t}} for t in terms]}
    if sex:
        doc["subject"]["sex"] = sex
    if genes:
        doc["interpretations"] = [
            {
                "diagnosis": {
                    "genomicInterpretations": [{"variantInterpretation": {"variationDescriptor": {"geneContext": {"symbolId": g, "symbol": g}}}} for g in genes]
                }
            }
        ]
    return doc


def test_build_pinned_corpus_from_synthetic_phenopacket_files(tmp_path):
    ontology = toy_corpus([]).ontology
    for i, doc in enumerate([_phenopacket(["HP:1000001"], "FEMALE"), _phenopacket(["HP:1000002", "HP:1000003"]), {"not": "a phenopacket"}]):
        folder = tmp_path / f"group{i}"
        folder.mkdir()
        (folder / "p.json").write_text(json.dumps(doc), encoding="utf-8")
    corpus, pin, stats = build_pinned_corpus_from_store(tmp_path, ontology, corpus_id="TEST-LOCAL", corpus_date="2026-12-25")
    assert (stats.files_seen, stats.files_used, stats.files_skipped) == (3, 2, 1)
    assert pin.source_kind == "local_extraction" and pin.licence_status == "UNVERIFIED" and pin.size == 2
    assert closure_problems(corpus) == []
