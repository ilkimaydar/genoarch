"""Review VER21 (S07 task 3): tests that pin the registry rows of S07 section 3 and the as-of boundary, so that a changed row or boundary fails.
SYNTHETIC data only."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_mechanism_ext import REGISTRY, ResourceRefused, check_reference
from genoarch_mechanism_ext.s07_metabolite import non_rna_reference


def ref(letter="D", kind="public"):
    return non_rna_reference(kind, 60, "SYNTHETIC", letter, "synthetic_tissue")


# what S07 section 3 says of each row: (status, class, ingest, published, attribution)
SECTION_3 = {
    "byo_rows": ("SPEC_STATED", "D", True, None, False),
    "zenodo_4646823": ("SPEC_READ", "B", True, date(2021, 3, 30), True),
    "zenodo_4646827": ("UNVERIFIED", "D", True, None, False),
    "recount3_monorail": ("UNVERIFIED", "D", True, None, False),
    "gtex_individual": ("CONTROLLED", "D", False, None, False),
    "gtex_summaries": ("UNVERIFIED", "D", True, None, False),
    "pride": ("UNVERIFIED", "D", True, None, False),
    "metabolights": ("UNVERIFIED", "D", True, None, False),
    "metabolomics_workbench": ("UNVERIFIED", "D", True, None, False),
    "reactome": ("SPEC_READ", "A", True, None, False),
    "rhea": ("SPEC_READ", "B", True, None, True),
    "hmdb": ("EXCLUDED", "D", False, None, False),
    "chebi": ("UNVERIFIED", "D", True, None, False),
    "hpa": ("DISPUTED", "C", True, None, True),
}


def test_every_registry_row_says_what_section_3_says():
    assert set(REGISTRY) == set(SECTION_3)
    for rid, (status, letter, ingest, published, attribution) in SECTION_3.items():
        row = REGISTRY[rid]
        assert (row.status, row.spec_class, row.ingest, row.published_at, row.attribution_required) == (status, letter, ingest, published, attribution), rid


def test_a_reference_published_on_the_as_of_day_is_accepted_and_the_day_before_is_refused():
    assert check_reference("zenodo_4646823", ref("B"), date(2021, 3, 30)) is not None
    with pytest.raises(ResourceRefused) as caught:
        check_reference("zenodo_4646823", ref("B"), date(2021, 3, 29))
    assert caught.value.code == "PUBLISHED_AFTER_ASOF"
