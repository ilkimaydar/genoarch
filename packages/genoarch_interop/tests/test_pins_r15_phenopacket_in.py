"""R15 pin for the feature-count cap of the Phenopacket importer (row PIN15-interop-004).

`MAX_FEATURES` is tested at the boundary: 1000 features are read and 1001 are refused with the code the importer already uses. The source comment calls the
number a pick and no other source states it, so the test pins the current value: a change is a spec or owner decision, not a bug. The documents are
synthetic and built in the test (the shared builders of this package); nothing reads a file or the network.
"""

from genoarch_interop import import_phenopacket

from .helpers import phenopacket

CASE = {"case_id": "case_synth00001", "created_year": 2026}


def _refusal_codes(result):
    return [finding.code for finding in result.findings if finding.severity == "refusal"]


def test_a_phenopacket_with_1000_features_is_read_and_one_with_1001_is_refused_as_over_the_caps():
    """`MAX_FEATURES` (phenopacket_in.py) is 1000 phenotypic features in one file, counted before terms are de-duplicated; the source comment calls it a pick.

    Repeating one term keeps the present-term and excluded-term caps out of the way, so only the feature count can trigger `E_CAP_TERMS`.
    """
    at_cap = phenopacket()
    at_cap["phenotypicFeatures"] = [{"type": {"id": "HP:0001250", "label": "term"}} for _ in range(1000)]
    inside = import_phenopacket(at_cap, **CASE)
    assert "E_CAP_TERMS" not in _refusal_codes(inside) and inside.case is not None
    over_cap = phenopacket()
    over_cap["phenotypicFeatures"] = [{"type": {"id": "HP:0001250", "label": "term"}} for _ in range(1001)]
    outside = import_phenopacket(over_cap, **CASE)
    assert "E_CAP_TERMS" in _refusal_codes(outside) and outside.case is None
