"""Age-valued onsets of a local Phenopacket Store sample (read-only). Skipped unless GENOARCH_PHENOPACKET_STORE_DIR names a folder of `*/*.json` files.

Only counts are checked and nothing is copied. The store folder is read in place; no test writes to it.
"""
import os
from pathlib import Path

import pytest
from genoarch_intake.onset import classify_age, default_onset_table, format_scan, resolve_onset, scan_store

STORE = os.environ.get("GENOARCH_PHENOPACKET_STORE_DIR")
pytestmark = pytest.mark.skipif(not STORE or not Path(STORE).is_dir(), reason="GENOARCH_PHENOPACKET_STORE_DIR is not set to a folder")

# S19 section 7: disease onset forms among 10,377 Phenopacket Store records (version 0.1.27)
S19_COUNTS = {"ontologyClass": 3051, "age": 2759, "gestationalAge": 41, "none": 4526}


@pytest.fixture(scope="module")
def scan():
    return scan_store(STORE)


def test_every_record_is_counted_once(scan):
    assert scan.unreadable == 0 and scan.files > 0
    assert sum(scan.kinds.values()) == scan.diseases


def test_every_age_onset_gets_a_class_or_a_reason(scan):
    assert scan.age_classified + scan.age_not_classifiable == scan.kinds.get("age", 0)
    assert scan.gestational_classified + scan.gestational_not_classifiable == scan.kinds.get("gestationalAge", 0)
    assert sum(scan.reasons.values()) == scan.age_not_classifiable + scan.gestational_not_classifiable
    assert sum(scan.by_class.values()) == scan.age_classified + scan.gestational_classified


def test_classes_found_are_onset_classes_of_the_table(scan):
    table = default_onset_table()
    assert set(scan.by_class) <= {c.id for c in table.classes if c.domain != "event"}


def test_counts_equal_the_s19_section_7_numbers_when_the_sample_is_the_same_version(scan):
    if scan.diseases != 10377:
        pytest.skip("not the 10,377-record sample that S19 section 7 counted")
    assert scan.kinds == dict(sorted(S19_COUNTS.items()))


def test_the_report_is_printable(scan):
    text = format_scan(scan)
    assert f"disease records: {scan.diseases}" in text


def test_a_sample_record_resolves_the_same_way_twice():
    first = sorted(Path(STORE).glob("*/*.json"))[:1]
    assert first
    import json

    onset = (json.loads(first[0].read_text(encoding="utf-8")).get("diseases") or [{}])[0].get("onset")
    assert resolve_onset(onset) == resolve_onset(onset)
    assert classify_age("P1Y") == classify_age("P1Y")
