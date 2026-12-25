"""Property tests: the scanner never raises, folds ignore record order, the cache digest separates its parts."""

import random

from genoarch_target_ext import labels, retrieval, scopeguard
from hypothesis import given
from hypothesis import strategies as st

NOTICE = "SYNTHETIC, not a real person"


@given(st.text(max_size=200))
def test_the_scanner_returns_a_list_for_any_text(text):
    assert isinstance(scopeguard.scan_text(text), list)


@given(st.lists(st.integers(min_value=0, max_value=5), min_size=3, max_size=20), st.integers(min_value=0, max_value=1000))
def test_folds_do_not_depend_on_record_order(families, seed):
    rows = [
        {"gene": f"GENE_{i}", "disease": "SYNTH:DIS_1", "source": "g2p", "snapshot": "2024-01-01", "family": f"FAM_{f}", "mechanism": "LoF"}
        for i, f in enumerate(families)
    ]
    records = labels.parse_records({"synthetic_notice": NOTICE, "records": rows})
    shuffled = list(records)
    random.Random(seed).shuffle(shuffled)
    assert labels.folds_digest(labels.family_disjoint_folds(records, 3)) == labels.folds_digest(labels.family_disjoint_folds(shuffled, 3))


@given(st.text(min_size=1, max_size=12), st.text(min_size=1, max_size=12), st.text(min_size=1, max_size=12))
def test_the_cache_digest_is_deterministic_and_separates_parts(accession, source, version):
    cache = retrieval.VersionedCache()
    assert cache.digest(accession, source, version) == cache.digest(accession, source, version)
    assert cache.digest(accession, source, version) != cache.digest(accession, source, version + "x")
    assert cache.digest(accession, source, version) != retrieval.VersionedCache("other").digest(accession, source, version)
