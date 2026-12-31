"""The reference corpus and the score: the SYNTHETIC fixture, the boundary at the limit for each tau, monotonicity, public matches, file form, builder."""
import gzip
import json
import os
import re
import stat
from pathlib import Path

import pytest
from genoarch_privacy import (
    IndexOntology,
    SliceOntology,
    build_corpus_from_store,
    dump_corpus,
    load_corpus,
    load_fixture_corpus,
    make_corpus,
)
from genoarch_privacy import corpus as corpus_module
from genoarch_privacy.constants import MIN_K_FOR_TAU, TAU_CHOICES
from genoarch_privacy.corpus import CORPUS_FORMAT, CorpusRecord, corpus_from_dict, corpus_to_dict, slice_for
from genoarch_privacy.fields import FieldView
from genoarch_privacy.labels import repository_index_path
from genoarch_privacy.scoring import count_consistent, need_for, public_match, risk_score, score_view

from ._helpers import deep, small_corpus

EXAMPLE_TERMS = ("HP:0000252", "HP:0001250", "HP:0001263")


def view(terms=EXAMPLE_TERMS, genes=(), sex=None):
    return FieldView(terms=tuple(sorted(terms)), genes=tuple(sorted(genes)), sex=sex)


# --- the SYNTHETIC fixture ---


def test_the_fixture_is_the_documented_one(corpus):
    assert (corpus.corpus_id, corpus.size) == ("SYNTH-CORPUS-0001", 483)
    assert corpus.corpus_date and corpus.source
    assert re.fullmatch(r"[0-9a-f]{64}", corpus.sha256)


def test_the_fixture_file_says_it_is_synthetic():
    doc = json.loads((corpus_module.DATA_DIR / corpus_module.FIXTURE_NAME).read_text(encoding="utf-8"))
    assert doc["marker"] == "SYNTHETIC_NOT_REAL_DATA" and "SYNTHETIC" in doc["source"]


def test_the_fixture_gives_the_spec_example_numbers(corpus):
    assert count_consistent(corpus, EXAMPLE_TERMS, (), None) == 412
    assert risk_score(412) == 0.0024
    assert count_consistent(corpus, EXAMPLE_TERMS, ("SYNTHGENE1",), None) == 0
    assert count_consistent(corpus, EXAMPLE_TERMS, (), "F") == 200
    assert count_consistent(corpus, EXAMPLE_TERMS, (), "M") == 211


def test_the_fixture_has_one_public_match(corpus):
    scoring = score_view(corpus, view(genes=("SYNTHGENE2",)), 0.05)
    assert scoring.at("g0").k_hat == 1 and scoring.public_match_id == "R000001"
    assert scoring.passing_level == "g1" and scoring.at("g1").k_hat == 412


def test_a_gene_nobody_has_gives_zero_at_g0_and_clears_at_g1(corpus):
    scoring = score_view(corpus, view(genes=("SYNTHGENE1",)), 0.05)
    assert scoring.at("g0").k_hat == 0 and scoring.public_match_id is None and scoring.passing_level == "g1"


@pytest.mark.parametrize(
    ("terms", "g0", "g3", "level"),
    [(("HP:0004322", "HP:0001629"), 7, 13, None), (("HP:0001252", "HP:0000365"), 8, 38, "g3"), (("HP:0001251", "HP:0000639"), 20, 20, "g0")],
)
def test_the_fixture_scenarios_used_by_the_assessment_tests(corpus, terms, g0, g3, level):
    scoring = score_view(corpus, view(terms), 0.05)
    assert (scoring.at("g0").k_hat, scoring.at("g3").k_hat, scoring.passing_level) == (g0, g3, level)


def test_the_fixture_is_stable_between_loads():
    assert load_fixture_corpus().sha256 == load_fixture_corpus().sha256


# --- the boundary at the limit ---


def recs(n, terms=("HP:1000001",), genes=(), sex=None):
    return [(terms, genes, sex)] * n


@pytest.mark.parametrize("tau", TAU_CHOICES)
def test_one_record_below_the_limit_does_not_clear_and_the_limit_does(tau):
    need = need_for(tau)
    below = score_view(small_corpus(recs(need - 1)), view(("HP:1000001",)), tau)
    at = score_view(small_corpus(recs(need)), view(("HP:1000001",)), tau)
    assert below.at("g0").k_hat == need - 1 and below.passing_level != "g0"
    assert at.at("g0").k_hat == need and at.passing_level == "g0"


def test_the_limit_table_is_ceil_of_one_over_tau():
    assert MIN_K_FOR_TAU == {0.02: 50, 0.05: 20, 0.1: 10}
    assert [need_for(t) for t in TAU_CHOICES] == [50, 20, 10]
    assert all(MIN_K_FOR_TAU[t] * t >= 1 > (MIN_K_FOR_TAU[t] - 1) * t for t in TAU_CHOICES)


@pytest.mark.parametrize(("k", "score"), [(None, 1.0), (0, 1.0), (1, 1.0), (3, 0.3333), (20, 0.05), (412, 0.0024), (100000, 0.0)])
def test_the_score_is_one_over_k_rounded_and_fails_closed(k, score):
    assert risk_score(k) == score


def test_an_unknown_tau_has_no_limit():
    with pytest.raises(KeyError):
        need_for(0.03)


# --- monotonicity ---


def test_adding_a_term_never_raises_the_count():
    corpus = small_corpus([(("HP:1000001",), (), None), (("HP:1000001", "HP:1000002"), (), None), (("HP:1000003",), (), None)])
    growing = ((), ("HP:1000001",), ("HP:1000001", "HP:1000002"), ("HP:1000001", "HP:1000002", "HP:1000003"))
    counts = [count_consistent(corpus, terms, (), None) for terms in growing]
    assert counts == [3, 2, 1, 0]
    assert counts == sorted(counts, reverse=True)


def test_dropping_the_gene_never_lowers_the_count():
    corpus = small_corpus([(("HP:1000001",), ("GENEA",), None), (("HP:1000001",), ("GENEB",), None), (("HP:1000001",), (), None)])
    scoring = score_view(corpus, view(("HP:1000001",), genes=("GENEA",)), 0.1)
    assert (scoring.at("g0").k_hat, scoring.at("g1").k_hat) == (1, 3)


def test_organ_system_classes_never_lower_the_count():
    corpus = small_corpus([(("HP:1000006",), (), None), (("HP:1000007",), (), None), (("HP:1000001",), (), None)])
    scoring = score_view(corpus, view(("HP:1000006",)), 0.1)
    assert scoring.at("g0").k_hat == 1 and scoring.at("g3").k_hat >= scoring.at("g0").k_hat
    assert scoring.at("g3").terms == ("HP:1000006",)


def test_a_term_the_ontology_does_not_know_matches_nothing_at_any_level():
    corpus = small_corpus(recs(30))
    scoring = score_view(corpus, view(("HP:9999999",)), 0.05)
    assert [item.k_hat for item in scoring.levels] == [0, 0, 0] and scoring.passing_level is None


def test_a_record_with_no_recorded_sex_does_not_match_a_stated_sex():
    corpus = small_corpus([(("HP:1000001",), (), None)] * 5 + [(("HP:1000001",), (), "F")] * 3 + [(("HP:1000001",), (), "M")] * 2)
    assert count_consistent(corpus, ("HP:1000001",), (), None) == 10
    assert count_consistent(corpus, ("HP:1000001",), (), "F") == 3
    assert count_consistent(corpus, ("HP:1000001",), (), "M") == 2


def test_the_highest_level_is_the_last_one_evaluated():
    corpus = small_corpus(recs(5))
    full = score_view(corpus, view(("HP:1000001",)), 0.05)
    capped = score_view(corpus, view(("HP:1000001",)), 0.05, "g1")
    assert [i.level for i in full.levels] == ["g0", "g1", "g3"] and full.highest.level == "g3"
    assert [i.level for i in capped.levels] == ["g0", "g1"] and capped.highest.level == "g1"
    assert [i.level for i in score_view(corpus, view(("HP:1000001",)), 0.05, "g0").levels] == ["g0"]


# --- public match ---


def test_a_public_match_needs_a_released_gene_and_a_record_covered_by_the_view():
    corpus = small_corpus([(("HP:1000001",), ("GENEA",), None), (("HP:1000001", "HP:1000002"), ("GENEA",), None)])
    assert public_match(corpus, view(("HP:1000001",), genes=("GENEA",))) == "R000001"
    assert public_match(corpus, view(("HP:1000001",))) is None
    assert public_match(corpus, view(("HP:1000001",), genes=("GENEB",))) is None
    assert public_match(corpus, view((), genes=("GENEA",))) is None


def test_a_record_with_more_terms_than_the_view_is_not_a_match():
    corpus = small_corpus([(("HP:1000001", "HP:1000002"), ("GENEA",), None)])
    assert public_match(corpus, view(("HP:1000001",), genes=("GENEA",))) is None
    assert public_match(corpus, view(("HP:1000001", "HP:1000002"), genes=("GENEA",))) == "R000001"


def test_the_first_matching_record_is_named():
    corpus = small_corpus([(("HP:1000002",), ("GENEA",), None), (("HP:1000001",), ("GENEA",), None), (("HP:1000001",), ("GENEA",), None)])
    assert public_match(corpus, view(("HP:1000001",), genes=("GENEA",))) == "R000002"


def test_a_stated_sex_must_match_for_a_public_match():
    corpus = small_corpus([(("HP:1000001",), ("GENEA",), "M")])
    assert public_match(corpus, view(("HP:1000001",), genes=("GENEA",), sex="F")) is None
    assert public_match(corpus, view(("HP:1000001",), genes=("GENEA",), sex="M")) == "R000001"


# --- identity and the file form ---


def test_the_digest_does_not_depend_on_record_order_but_does_on_content_id_and_date():
    records = [(("HP:1000001",), (), None), (("HP:1000002",), ("GENEA",), "F"), (("HP:1000003",), (), "M")]
    base = small_corpus(records)
    assert small_corpus(list(reversed(records))).sha256 == base.sha256
    assert small_corpus(records[:2]).sha256 != base.sha256
    assert small_corpus(records, corpus_id="OTHER").sha256 != base.sha256
    assert small_corpus(records, date="2026-02-01").sha256 != base.sha256
    changed = [(("HP:1000001",), (), None), (("HP:1000002",), ("GENEB",), "F"), (("HP:1000003",), (), "M")]
    assert small_corpus(changed).sha256 != base.sha256


def test_a_written_corpus_reads_back_the_same(tmp_path, corpus):
    path = tmp_path / "corpus.json"
    dump_corpus(corpus, path)
    again = load_corpus(path)
    assert (again.sha256, again.size, again.corpus_id, again.corpus_date) == (corpus.sha256, corpus.size, corpus.corpus_id, corpus.corpus_date)
    assert path.read_text(encoding="utf-8") == path.read_text(encoding="utf-8").strip()


def test_writing_is_byte_stable(tmp_path, corpus):
    dump_corpus(corpus, tmp_path / "a.json")
    dump_corpus(load_corpus(tmp_path / "a.json"), tmp_path / "b.json")
    assert (tmp_path / "a.json").read_bytes() == (tmp_path / "b.json").read_bytes()


@pytest.mark.parametrize(
    "record",
    [
        CorpusRecord("R000001", frozenset({"HP:1000001"}), frozenset({"HP:1000001"}), frozenset(), "FEMALE"),  # a sex that is not the letter F or M
        CorpusRecord("R000001", frozenset({"HP:1000001", "a free text"}), frozenset({"HP:1000001"}), frozenset(), None),  # a term that is not an HPO id
        CorpusRecord("R000001", frozenset({"HP:1000001"}), frozenset({"HP:1000002"}), frozenset(), None),  # own terms that are not inside the closed set
    ],
)
def test_a_record_that_loading_would_refuse_is_not_written(tmp_path, record):
    ontology = SliceOntology({"HP:1000001": [], "HP:1000002": []}, {}, {"kind": "toy"})
    built = make_corpus("T", "2026-01-01", "t", [record], ontology)
    out = tmp_path / "refused.json"
    with pytest.raises(ValueError, match="malformed"):
        dump_corpus(built, out)
    assert not out.exists()


@pytest.mark.skipif(os.name == "nt", reason="file modes are not enforced on Windows")
def test_a_new_corpus_file_is_readable_by_its_owner_only_and_a_rewrite_replaces_it(tmp_path):
    first = small_corpus([(("HP:1000001",), ("GENEA",), "F"), (("HP:1000002",), (), "M")])
    second = small_corpus([(("HP:1000003",), (), None)])
    out = tmp_path / "private.json"
    previous = os.umask(0o022)
    try:
        dump_corpus(first, out)
    finally:
        os.umask(previous)
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    assert load_corpus(out).size == 2
    dump_corpus(second, out)  # the same path again: the content is replaced, not appended
    assert load_corpus(out).size == 1 and load_corpus(out).sha256 == second.sha256


def test_groups_expand_to_numbered_records():
    doc = {
        "format": CORPUS_FORMAT, "corpus_id": "T", "corpus_date": "2026-01-01",
        "ontology": {"closure": {"HP:0000001": [], "HP:1000001": ["HP:0000001"]}, "organ_systems": {"HP:1000001": ["HP:0000001"]}},
        "groups": [{"count": 3, "closed": ["HP:0000001", "HP:1000001"], "own": ["HP:1000001"], "sex": "F"}],
        "records": [{"closed": ["HP:0000001"], "own": ["HP:0000001"]}],
    }
    built = corpus_from_dict(doc)
    assert [r.id for r in built.records] == ["R000001", "R000002", "R000003", "R000004"]
    assert [r.sex for r in built.records] == [None, "F", "F", "F"]


def _doc(**record):
    item = {"closed": ["HP:0000001", "HP:1000001"], "own": ["HP:1000001"], **record}
    return {
        "format": CORPUS_FORMAT, "corpus_id": "T", "corpus_date": "2026-01-01",
        "ontology": {"closure": {"HP:0000001": [], "HP:1000001": ["HP:0000001"]}, "organ_systems": {}}, "records": [item],
    }


@pytest.mark.parametrize(
    "change",
    [{"closed": ["bad"]}, {"own": ["HP:2000002"]}, {"sex": "X"}, {"sex": "f"}, {"closed": ["HP:0000001", "HP:123"]}],
)
def test_a_malformed_record_is_refused(change):
    with pytest.raises(ValueError, match="malformed"):
        corpus_from_dict(_doc(**change))


def test_a_file_in_another_format_is_refused():
    doc = _doc()
    doc["format"] = "something-else"
    with pytest.raises(ValueError, match="not a genoarch-privacy corpus"):
        corpus_from_dict(doc)


def test_the_size_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(corpus_module, "MAX_RECORDS", 2)
    with pytest.raises(ValueError, match="at most 2"):
        small_corpus(recs(3))


def test_a_fixture_that_lost_its_marker_is_refused(monkeypatch, tmp_path):
    doc = json.loads((corpus_module.DATA_DIR / corpus_module.FIXTURE_NAME).read_text(encoding="utf-8"))
    doc.pop("marker")
    (tmp_path / corpus_module.FIXTURE_NAME).write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(corpus_module, "DATA_DIR", tmp_path)
    with pytest.raises(ValueError, match="SYNTHETIC marker"):
        load_fixture_corpus()


def test_a_corpus_over_an_index_ontology_cannot_be_written_without_a_slice(tmp_path):
    ontology = IndexOntology([118, 1250], [[0], [0, 1]], [[], [0]], {"kind": "t"})
    record = CorpusRecord("R000001", frozenset({"HP:0000118", "HP:0001250"}), frozenset({"HP:0001250"}), frozenset(), None)
    built = make_corpus("T", "2026-01-01", "t", [record], ontology)
    with pytest.raises(ValueError, match="slice"):
        dump_corpus(built, tmp_path / "x.json")
    assert corpus_to_dict(make_corpus("T", "2026-01-01", "t", [], slice_for(ontology, ["HP:0001250"])))["records"] == []


def test_a_slice_holds_the_terms_and_their_ancestors():
    closure = {"HP:0000001": [], "HP:1000001": ["HP:0000001"], "HP:1000002": ["HP:1000001", "HP:0000001"]}
    ontology = SliceOntology(closure, {"HP:1000002": ["HP:1000001"]}, {"kind": "t"})
    sliced = slice_for(ontology, ["HP:1000002"])
    assert sliced.closure_of("HP:1000002") == {"HP:1000002", "HP:1000001", "HP:0000001"}
    assert sliced.closure_of("HP:1000001") is not None and sliced.closure_of("HP:9") is None
    assert sliced.organ_systems_of("HP:1000002") == ("HP:1000001",) and sliced.organ_systems_of("HP:9") == ()


def test_the_slice_ontology_is_read_only_data():
    ontology = SliceOntology({"HP:0000001": []}, {}, {"kind": "t"})
    assert ontology.closure_of("HP:0000001") == {"HP:0000001"}
    assert deep(ontology.to_dict()) == {"closure": {"HP:0000001": ["HP:0000001"]}, "organ_systems": {}}


# --- the index ontology (the repository's own HPO-derived index) ---


@pytest.fixture(scope="module")
def index_ontology():
    path = repository_index_path()
    if path is None:
        pytest.skip("the repository index web/data/index.json.gz is not available")
    return IndexOntology.from_file(path)


def test_the_index_ontology_gives_ancestors_and_organ_systems(index_ontology):
    assert index_ontology.closure_of("HP:0001263") == {"HP:0000118", "HP:0000707", "HP:0001263", "HP:0012638", "HP:0012758", "HP:0012759"}
    assert "HP:0000707" in index_ontology.organ_systems_of("HP:0001263")
    assert index_ontology.closure_of("HP:9999999") is None and index_ontology.organ_systems_of("HP:9999999") == ()
    assert index_ontology.source["kind"] == "genoarch-index" and re.fullmatch(r"[0-9a-f]{64}", index_ontology.source["file_sha256"])


def test_a_file_that_is_not_an_index_is_refused_by_the_ontology_reader(tmp_path):
    path = tmp_path / "other.json.gz"
    path.write_bytes(gzip.compress(json.dumps({"format": "other"}).encode("utf-8")))
    with pytest.raises(ValueError, match="not a genoarch-index"):
        IndexOntology.from_file(path)


# --- the builder ---

SECRET_ID = "SECRET-SUBJECT-ID-777"
SECRET_DIAGNOSIS = "Secret Syndrome"


def phenopacket(terms, *, genes=("GENEA",), sex="FEMALE", excluded=()):
    return {
        "id": "PP-" + SECRET_ID,
        "subject": {"id": SECRET_ID, "sex": sex, "dateOfBirth": "2019-03-01T00:00:00Z"},
        "phenotypicFeatures": [{"type": {"id": t}} for t in terms] + [{"type": {"id": t}, "excluded": True} for t in excluded],
        "interpretations": [{"diagnosis": {"disease": {"id": "OMIM:000000", "label": SECRET_DIAGNOSIS}, "genomicInterpretations": [
            {"variantInterpretation": {"variationDescriptor": {"geneContext": {"symbol": g}}}} for g in genes]}}],
        "metaData": {"externalReferences": [{"id": "PMID:00000000"}]},
    }


@pytest.fixture
def store(tmp_path):
    root = tmp_path / "store"
    (root / "cohort_a").mkdir(parents=True)
    (root / "cohort_b").mkdir()
    files = {
        "cohort_a/p1.json": phenopacket(["HP:1000001", "HP:1000002"]),
        "cohort_a/p2.json": phenopacket(["HP:1000001"], genes=("GENEB",), sex="MALE"),
        "cohort_a/p3.json": phenopacket(["HP:1000003"], excluded=["HP:1000001"]),
        "cohort_b/p4.json": phenopacket(["HP:9999999"]),  # a term the ontology does not know: no usable term
        "cohort_b/p5.json": {"not": "a phenopacket"},
        "cohort_b/p6.json": phenopacket(["HP:1000004"], sex="OTHER_SEX", genes=()),
    }
    for name, doc in files.items():
        (root / name).write_text(json.dumps(doc), encoding="utf-8")
    (root / "cohort_b" / "broken.json").write_text("{not json", encoding="utf-8")
    return root


def toy_ontology():
    return small_corpus([]).ontology


def test_the_builder_keeps_terms_sex_and_genes_under_opaque_ids(store):
    built, stats = build_corpus_from_store(store, toy_ontology(), corpus_id="LOCAL-TEST", corpus_date="2026-12-23")
    assert (stats.files_seen, stats.files_used, stats.files_skipped) == (7, 4, 3)
    assert [r.id for r in built.records] == ["R000001", "R000002", "R000003", "R000004"]
    first = built.records[0]
    assert first.own == {"HP:1000001", "HP:1000002"} and first.closed >= first.own and first.genes == {"GENEA"} and first.sex == "F"
    assert built.records[1].sex == "M" and built.records[1].genes == {"GENEB"}
    assert built.records[2].own == {"HP:1000003"}  # the excluded term is not counted
    assert built.records[3].sex is None and built.records[3].genes == frozenset()


def test_the_builder_stores_no_identifier_diagnosis_publication_or_path(store, tmp_path):
    built, _stats = build_corpus_from_store(store, toy_ontology(), corpus_id="LOCAL-TEST", corpus_date="2026-12-23")
    used = [t for r in built.records for t in r.own]
    sliced = make_corpus(built.corpus_id, built.corpus_date, built.source, list(built.records), slice_for(built.ontology, used))
    out = tmp_path / "built.json"
    dump_corpus(sliced, out)
    text = out.read_text(encoding="utf-8") + built.source
    for secret in (SECRET_ID, SECRET_DIAGNOSIS, "OMIM", "PMID", "2019", "cohort_a", "p1.json", str(store), "dateOfBirth"):
        assert secret not in text, secret


def test_the_builder_reads_every_nth_file_up_to_a_limit(store):
    every_other, stats = build_corpus_from_store(store, toy_ontology(), corpus_id="T", corpus_date="2026-12-23", step=2)
    assert stats.files_seen == 4 and every_other.size == 3
    limited, stats = build_corpus_from_store(store, toy_ontology(), corpus_id="T", corpus_date="2026-12-23", limit=2)
    assert stats.files_seen == 2 and limited.size == 2


def test_the_builder_refuses_a_step_below_one(store):
    with pytest.raises(ValueError, match="step"):
        build_corpus_from_store(store, toy_ontology(), corpus_id="T", corpus_date="2026-12-23", step=0)


def test_the_builder_leaves_the_store_untouched(store):
    before = {p: p.read_bytes() for p in sorted(store.rglob("*")) if p.is_file()}
    listing = sorted(str(p) for p in store.rglob("*"))
    build_corpus_from_store(store, toy_ontology(), corpus_id="T", corpus_date="2026-12-23")
    assert {p: p.read_bytes() for p in sorted(store.rglob("*")) if p.is_file()} == before
    assert sorted(str(p) for p in store.rglob("*")) == listing


def test_the_builder_is_deterministic(store):
    first, _ = build_corpus_from_store(store, toy_ontology(), corpus_id="T", corpus_date="2026-12-23")
    second, _ = build_corpus_from_store(store, toy_ontology(), corpus_id="T", corpus_date="2026-12-23")
    assert first.sha256 == second.sha256


def test_an_empty_store_gives_an_empty_corpus(tmp_path):
    (tmp_path / "empty").mkdir()
    built, stats = build_corpus_from_store(tmp_path / "empty", toy_ontology(), corpus_id="T", corpus_date="2026-12-23")
    assert built.size == 0 and stats.files_seen == 0


STORE_ENV = "GENOARCH_PHENOPACKET_STORE_DIR"


@pytest.mark.skipif(not os.environ.get(STORE_ENV), reason=f"{STORE_ENV} is not set; this test samples a local Phenopacket Store extraction")
def test_the_builder_samples_a_local_phenopacket_store_read_only(tmp_path):
    path = repository_index_path()
    if path is None:
        pytest.skip("the repository index is not available")
    store_dir = Path(os.environ[STORE_ENV])
    ontology = IndexOntology.from_file(path)
    built, stats = build_corpus_from_store(store_dir, ontology, corpus_id="LOCAL-SAMPLE", corpus_date="2026-12-23", step=150, limit=40)
    assert 0 < built.size <= 40 and stats.files_seen == 40
    assert all(re.fullmatch(r"R[0-9]{6}", r.id) for r in built.records)
    terms = {t for r in built.records for t in r.own}
    sliced = make_corpus(built.corpus_id, built.corpus_date, built.source, list(built.records), slice_for(ontology, terms))
    out = tmp_path / "sample.json"
    dump_corpus(sliced, out)
    text = out.read_text(encoding="utf-8")
    for needle in (str(store_dir), ".json\"", "PMID", "OMIM", "subject"):
        assert needle not in text
    assert set(json.loads(text)) == {"format", "corpus_id", "corpus_date", "source", "ontology", "records"}
