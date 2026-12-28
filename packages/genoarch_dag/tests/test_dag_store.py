"""Content-addressed blob stores and the result cache."""
import json

import pytest
from genoarch_dag import BlobCorrupt, BlobMissing, BlobStore, DirBlobStore, KeyedHasher, MemoryBlobStore, PlainHasher, ResultCache, sha256_hex
from genoarch_dag.store import CacheEntry, cache_key


def test_memory_store_is_content_addressed():
    store = MemoryBlobStore()
    digest = store.put({"b": 1, "a": [1, 2]})
    assert digest == sha256_hex({"a": [1, 2], "b": 1}) == store.put({"a": [1, 2], "b": 1})
    assert store.has(digest) and store.get(digest) == {"a": [1, 2], "b": 1}
    assert not store.has("0" * 64)


def test_tuples_come_back_as_lists_with_the_same_digest():
    store = MemoryBlobStore()
    assert store.put((1, 2)) == store.put([1, 2]) and store.get(store.put((1, 2))) == [1, 2]


def test_missing_and_corrupt_blobs_are_reported():
    store = MemoryBlobStore()
    with pytest.raises(BlobMissing):
        store.get("0" * 64)
    digest = store.put({"x": 1})
    store.corrupt(digest, json.dumps({"x": 2}))
    with pytest.raises(BlobCorrupt):
        store.get(digest)


def test_a_keyed_store_names_blobs_by_hmac():
    key = KeyedHasher(b"k" * 16)
    store = MemoryBlobStore(key)
    digest = store.put({"x": 1})
    assert digest != sha256_hex({"x": 1}) and store.get(digest) == {"x": 1}


def test_dir_store_round_trips_and_lays_files_out_by_digest(tmp_path):
    store = DirBlobStore(tmp_path)
    digest = store.put({"x": [1, 2.5]})
    path = tmp_path / digest[:2] / f"{digest}.json"
    assert path.is_file() and path.read_text(encoding="utf-8") == '{"x":[1,2.5]}'
    assert store.has(digest) and store.get(digest) == {"x": [1, 2.5]}


def test_dir_store_detects_edited_and_broken_files(tmp_path):
    store = DirBlobStore(tmp_path, PlainHasher())
    digest = store.put({"x": 1})
    path = tmp_path / digest[:2] / f"{digest}.json"
    path.write_text('{"x":2}', encoding="utf-8")
    with pytest.raises(BlobCorrupt):
        store.get(digest)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(BlobCorrupt):
        store.get(digest)
    path.unlink()
    with pytest.raises(BlobMissing):
        store.get(digest)


@pytest.mark.parametrize("bad", ["", "abc", "../" + "a" * 61, "A" * 64, "g" * 64])
def test_dir_store_refuses_digests_that_are_not_hex(tmp_path, bad):
    store = DirBlobStore(tmp_path)
    assert not store.has(bad)
    with pytest.raises(BlobMissing):
        store.get(bad)


def test_cache_key_depends_on_all_five_parts():
    base = ("sha256", "stage_a", "1.0.0", "i" * 64, 5)
    keys = {cache_key(*base)}
    for index, other in enumerate(("hmac-sha256", "stage_b", "1.0.1", "j" * 64, 6)):
        parts = list(base)
        parts[index] = other
        keys.add(cache_key(*parts))
    assert len(keys) == 6
    assert cache_key("sha256", "s", "1", "i" * 64, None) != cache_key("sha256", "s", "1", "i" * 64, 0)


def test_cache_counts_hits_and_misses():
    cache, entry = ResultCache(), CacheEntry("o" * 64, {"a": "a" * 64})
    assert cache.get("k") is None
    cache.put("k", entry)
    assert cache.get("k") is entry and (cache.hits, cache.misses, len(cache)) == (1, 1, 1)


@pytest.mark.parametrize("kind", ["memory", "dir"])
def test_both_stores_have_the_blob_store_protocol_members(kind, tmp_path):
    store = MemoryBlobStore() if kind == "memory" else DirBlobStore(tmp_path / "blobs")
    digest = store.put({"x": [1, 2]})
    assert BlobStore.__name__ == "BlobStore" and store.get(digest) == {"x": [1, 2]} and store.has(digest) and not store.has("0" * 64)
