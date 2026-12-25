"""AT-5 canary check against the real response cache (SF3 task F3-12): a canary placed in a cache parameter reaches neither the table rows nor the export list.

`genoarch_privacy_ext.canary` fills its `caches` sink from a model of A10's `api_cache`, because no A10 writer existed. This cache is a real writer of a table
(`table_rows`) and of an export list (`export_persistent`), so the same check can read it directly. The scanner here is written apart from that module (it
looks for a canary in any letter case and for its hexadecimal encoding), and a stand-in table that keeps the parameters shows that it can fail.
"""

from __future__ import annotations

import json
import random
import re

import pytest
from genoarch_dag import FakeClock
from genoarch_refdata_runtime_ext import KeyRuleViolation, SingleFlightCache

COUNT = 1000
_RAW = re.compile(r"zqc[0-9a-z]{10}", re.IGNORECASE)
_HEX = re.compile(r"7a7163(?:[0-9a-f]{2}){10}", re.IGNORECASE)
_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"


def canaries(n: int) -> list[str]:
    rng = random.Random(20261225)
    seen: list[str] = []
    while len(seen) < n:
        token = "zqc" + "".join(rng.choice(_ALPHABET) for _ in range(10))
        if token not in seen:
            seen.append(token)
    return seen


def found(text: str, planted: list[str]) -> set[str]:
    index = {c.lower() for c in planted}
    hits = {m.group(0).lower() for m in _RAW.finditer(text)} & index
    for match in _HEX.finditer(text):
        hits |= {bytes.fromhex(match.group(0)).decode("ascii").lower()} & index
    return hits


def fill(licence_class: str, planted: list[str]) -> SingleFlightCache:
    cache = SingleFlightCache(FakeClock())
    for token in planted:
        cache.get_or_fetch("ensembl.rest.lookup", "r1", {"gene": token}, licence_class, lambda: {"v": 1})
    return cache


by_licence_class = pytest.mark.parametrize(("licence_class", "rows"), [("A", COUNT), ("C", COUNT), ("D", 0)])


@by_licence_class
def test_a_canary_in_a_parameter_never_reaches_the_table_rows_or_the_export_list(licence_class, rows):
    planted = canaries(COUNT)
    cache = fill(licence_class, planted)
    assert cache.upstream_calls == COUNT and len(cache.table_rows()) == rows
    text = json.dumps(cache.table_rows(), sort_keys=True) + "\n" + "\n".join(cache.export_persistent())
    assert found(text, planted) == set()


def test_a_refused_parameter_does_not_repeat_the_canary_in_its_message():
    cache = SingleFlightCache(FakeClock())
    for token in canaries(20):
        with pytest.raises(KeyRuleViolation) as raised:
            cache.get_or_fetch("ensembl.rest.lookup", "r1", {"case_text": token}, "A", lambda: {"v": 1})
        assert token not in str(raised.value).lower() and token not in repr(raised.value).lower()
    assert cache.upstream_calls == 0 and cache.table_rows() == []


def test_the_scanner_finds_a_leak_in_any_letter_case_and_in_hexadecimal():
    planted = canaries(10)
    leaky = json.dumps([{"entry_id": "e", "params": {"gene": token}} for token in planted])
    assert found(leaky, planted) == set(planted)
    assert found(json.dumps(planted).upper(), planted) == set(planted)
    assert found(" ".join(token.encode("ascii").hex() for token in planted), planted) == set(planted)
    assert found(json.dumps(["zqc0000000000"]), planted) == set()
