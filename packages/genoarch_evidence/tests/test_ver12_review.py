"""Regression tests added by the independent review VER12 (2026-12-25). Everything here is SYNTHETIC."""

from __future__ import annotations

import pytest
from genoarch_evidence import assess

from ._helpers import make_input, variant


@pytest.mark.parametrize(
    "consequence",
    ["inframe_insertion&splice_region_variant", "inframe_deletion&splice_region_variant", "protein_altering_variant&inframe_deletion"],
)
@pytest.mark.parametrize("repeat", [None, False, True])
def test_a_multi_term_inframe_consequence_is_assessed_and_does_not_crash(consequence, repeat):
    """VEP joins several terms with an ampersand; the router splits them, so the in-frame branch must accept the joined text in its message."""
    output = assess(make_input([variant(consequence=consequence, scores={}, in_repeat_region=repeat)]))
    assert "NO_PREDICTOR_IN_DOMAIN" in [a["code"] for a in output["abstentions"]]
    assert all("&" not in a["message"] for a in output["abstentions"])
