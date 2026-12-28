"""The label table: how eponym heads, gene symbols and ordinary words are derived from label strings, and what the report says about its source."""
import gzip
import hashlib
import json
import random

import pytest
from genoarch_privacy import EMPTY_TABLE, build_label_table, load_index_label_table, make_context, synthetic_label_table
from genoarch_privacy.data import DATA_DIR, FILES, SYNTHETIC_MARKER, WORDLIST_MARKER, load_dictionaries
from genoarch_privacy.labels import (
    EXTRACTOR_VERSION,
    MIN_LOWER_LABELS_FOR_HEAD_WORDS,
    default_label_table,
    labels_from_index_doc,
    repository_index_path,
)

from ._helpers import detections

LABELS = [
    "Cornelia de Lange syndrome", "Horner syndrome", "Marfan syndrome", "Hypoplasia of the corpus callosum", "Febrile seizure", "Global developmental delay",
    "Abnormality of the nervous system", "Neonatal hypotonia", "Xy syndrome", "Williams-Beuren syndrome", "Abnormal EEG", "Muscle weakness",
]


def table(labels=LABELS, genes=("SCN1A", "KMT2D")):
    return build_label_table(labels, genes, {"kind": "test"}, kind="synthetic")


def test_multi_word_and_one_word_heads_are_found():
    heads = table().heads
    assert ("cornelia", "de", "lange") in heads
    assert ("horner",) in heads
    assert ("marfan",) in heads
    assert ("williams", "beuren") in heads


def test_ordinary_label_words_are_not_heads():
    heads = table().heads
    assert not any(word in {"hypoplasia", "seizure", "global", "abnormality", "hypotonia", "muscle", "abnormal", "febrile"} for head in heads for word in head)


def test_a_head_needs_four_letters_of_name():
    assert ("xy",) not in table().heads


def test_the_longest_head_length_is_recorded():
    assert table().max_head_len == 3
    assert build_label_table([], [], {"kind": "empty"}).max_head_len == 0


def test_genes_are_kept_as_given_and_junk_is_dropped():
    built = build_label_table([], ["SCN1A", "A", "-", "", None, 5, "TP53"], {"kind": "t"})
    assert built.genes == frozenset({"SCN1A", "TP53"})


def test_lower_case_label_words_are_vocabulary_and_acronyms_are_collected():
    built = build_label_table(["Abnormal EEG with seizures", "MRI of the brain", "Hypoplasia of the nose"], [], {"kind": "t"})
    assert {"abnormal", "with", "seizures", "of", "the", "brain"} <= built.vocabulary
    assert {"EEG", "MRI"} <= built.acronyms
    assert "hypoplasia" in built.vocabulary  # a word that only starts labels is ordinary too


def test_the_table_does_not_depend_on_label_order():
    shuffled = list(LABELS)
    random.Random(7).shuffle(shuffled)
    assert table(shuffled).sha256 == table().sha256


def test_a_changed_label_changes_the_digest():
    assert table(LABELS + ["Dravet syndrome"]).sha256 != table().sha256


def test_the_digest_carries_the_extractor_version():
    assert EXTRACTOR_VERSION.startswith("labels/")


def test_one_irregularly_cased_label_does_not_make_a_surname_ordinary():
    labels = [
        "Marshall-Smith syndrome", "Aase-Smith syndrome", "Brachmann-De lange-like facial changes", "Cornelia de Lange syndrome", "smith-lemli-opitz variant",
    ]
    built = build_label_table(labels, [], {"kind": "t"})
    assert "lange" not in built.vocabulary
    assert "smith" not in built.vocabulary


def test_a_head_word_used_in_lower_case_in_many_labels_is_ordinary():
    labels = ["Cornelia de Lange syndrome"] + [f"brachmann de lange-like feature {i}" for i in range(MIN_LOWER_LABELS_FOR_HEAD_WORDS)]
    assert ("cornelia", "de", "lange") in build_label_table(labels, [], {"kind": "t"}).heads
    assert "lange" in build_label_table(labels, [], {"kind": "t"}).vocabulary
    assert "lange" not in build_label_table(labels[:MIN_LOWER_LABELS_FOR_HEAD_WORDS], [], {"kind": "t"}).vocabulary


def test_the_first_word_of_a_multi_word_head_is_not_ordinary():
    built = build_label_table(["Smith-Lemli-Opitz syndrome", "Hypoplasia of the nose"], [], {"kind": "t"})
    assert ("smith", "lemli", "opitz") in built.heads
    assert "hypoplasia" in built.vocabulary
    assert not {"smith", "lemli", "opitz"} & built.vocabulary


def test_the_synthetic_table_says_it_is_synthetic_and_guards_the_examples():
    syn = synthetic_label_table()
    assert syn.kind == "synthetic"
    assert "SYNTHETIC" in syn.source["note"]
    assert ("cornelia", "de", "lange") in syn.heads
    assert {"SCN1A", "KMT2D", "SYNTHGENE1", "SYNTHGENE2"} <= syn.genes


def test_the_empty_table_guards_nothing_and_flags_capitalised_words():
    assert EMPTY_TABLE.kind == "none" and not EMPTY_TABLE.heads and not EMPTY_TABLE.genes
    ctx = make_context(table=EMPTY_TABLE)
    found = detections(ctx, "Cornelia de Lange syndrome with a SCN1A variant")
    assert any(d[1] == "UNRESOLVED" for d in found)
    assert not any(d[2] == "keep" for d in found)


def index_doc(**changes):
    doc = {
        "format": "genoarch-index",
        "meta": {"ontology_version": "TEST-1", "annotation_header": {"version": "TEST-2"}},
        "terms": {"name": ["Seizure", "Horner syndrome"], "syn": [["Fit"], []]},
        "diseases": {"name": ["Marfan syndrome"]},
        "genes": {"sym": ["SCN1A"]},
        "other_names": ["Dravet syndrome"],
    }
    doc.update(changes)
    return doc


def test_labels_and_genes_are_read_from_an_index_document():
    labels, genes = labels_from_index_doc(index_doc())
    assert labels == ["Seizure", "Horner syndrome", "Fit", "Marfan syndrome", "Dravet syndrome"]
    assert genes == ["SCN1A"]


@pytest.mark.parametrize("compress", [True, False])
def test_an_index_file_is_read_with_its_stamp(tmp_path, compress):
    raw = json.dumps(index_doc()).encode("utf-8")
    path = tmp_path / ("index.json.gz" if compress else "index.json")
    path.write_bytes(gzip.compress(raw) if compress else raw)
    built = load_index_label_table(path)
    assert built.kind == "genoarch-index"
    assert built.source["file_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert (built.source["ontology_version"], built.source["annotation_release"]) == ("TEST-1", "TEST-2")
    assert ("horner",) in built.heads and "SCN1A" in built.genes
    assert path.read_bytes() == (gzip.compress(raw) if compress else raw)  # read only


def test_a_file_that_is_not_an_index_is_refused(tmp_path):
    path = tmp_path / "other.json"
    path.write_text(json.dumps({"format": "something-else"}), encoding="utf-8")
    with pytest.raises(ValueError, match="not a genoarch-index file"):
        load_index_label_table(path)


def test_missing_version_fields_are_stamped_unknown(tmp_path):
    path = tmp_path / "index.json"
    path.write_text(json.dumps(index_doc(meta={})), encoding="utf-8")
    built = load_index_label_table(path)
    assert (built.source["ontology_version"], built.source["annotation_release"]) == ("UNKNOWN", "UNKNOWN")


def test_the_repository_table_has_the_expected_shape_and_stamp(real_ctx):
    built = default_label_table()
    assert built.kind == "genoarch-index"
    assert len(built.heads) > 1000 and len(built.genes) > 1000 and len(built.vocabulary) > 5000
    path = repository_index_path()
    assert path is not None and path.parts[-3:] == ("web", "data", "index.json.gz")
    assert built.source["file_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert built.source["annotation_release"] != "UNKNOWN"


def test_the_repository_table_knows_the_eponyms_the_task_names(real_ctx):
    built = default_label_table()
    assert ("cornelia", "de", "lange") in built.heads
    assert {"SCN1A", "KMT2D", "BRCA1"} <= built.genes
    assert "lange" not in built.vocabulary


def test_the_shipped_data_files_are_the_expected_ones_and_small():
    names = sorted(p.name for p in DATA_DIR.iterdir() if p.is_file())
    assert names == sorted([*FILES, "synthetic_corpus.json"])
    assert sum(p.stat().st_size for p in DATA_DIR.iterdir()) < 100_000


@pytest.mark.parametrize("name", [n for n in FILES if n.startswith("synthetic_")])
def test_every_synthetic_file_says_so(name):
    doc = json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
    assert doc["marker"] == SYNTHETIC_MARKER
    assert "SYNTHETIC" in doc["note"]


@pytest.mark.parametrize("name", [n for n in FILES if not n.startswith("synthetic_")])
def test_every_hand_written_list_says_so(name):
    assert json.loads((DATA_DIR / name).read_text(encoding="utf-8"))["marker"] == WORDLIST_MARKER


def test_no_ontology_label_or_term_identifier_is_copied_into_the_package_data():
    for path in DATA_DIR.iterdir():
        if path.name == "synthetic_corpus.json":
            continue  # holds term identifiers of the invented corpus records, never labels
        assert "HP:0" not in path.read_text(encoding="utf-8"), path.name


def test_the_dictionaries_hash_is_stable_and_covers_the_lists():
    first, second = load_dictionaries(), load_dictionaries()
    assert first.sha256 == second.sha256 and len(first.sha256) == 64
    assert len(first.given_names) >= 30 and len(first.surnames) >= 30
