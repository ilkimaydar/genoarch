"""VER12-017: the five thresholds of sub-step 4a are pinned by value at their edges, so a golden-file refresh cannot hide a moved boundary. SYNTHETIC data only.

The edges follow SB3 section 4a as the module docstrings of mt_spec.py and mt_engine.py read it: homoplasmic is strictly above 0.95, heteroplasmic starts
at 0.10 and includes it, PM2 needs a frequency strictly under 0.00002, BA1 is strictly above 0.01 and BS1 starts at 0.005 and includes it.
"""

import pytest
from genoarch_mito_validity.mt_engine import freq_benign, hf_class, pm2_state
from genoarch_mito_validity.mt_spec import BA1_ABOVE, BS1_FROM, HETEROPLASMIC_FROM, HOMOPLASMIC_ABOVE, PM2_BELOW


def test_the_five_thresholds_have_the_values_the_specification_text_gives():
    assert (HOMOPLASMIC_ABOVE, HETEROPLASMIC_FROM, PM2_BELOW, BA1_ABOVE, BS1_FROM) == (0.95, 0.10, 0.00002, 0.01, 0.005)


@pytest.mark.parametrize(
    "hf, expected",
    [
        (None, "hf_unknown"),
        (1.0, "homoplasmic"),
        (0.951, "homoplasmic"),
        (0.95, "heteroplasmic"),  # strictly above 0.95 is homoplasmic: 0.95 itself is not
        (0.949, "heteroplasmic"),
        (0.10, "heteroplasmic"),  # the floor is included
        (0.0999, "below_floor"),
        (0.0, "below_floor"),
    ],
)
def test_heteroplasmy_class_at_its_edges(hf, expected):
    assert hf_class(hf) == expected


@pytest.mark.parametrize(
    "ac, n, expected",
    [
        (1, 56434, "PM2_Supporting"),  # about 0.0000177
        (1, 50001, "PM2_Supporting"),  # just under 0.00002
        (1, 50000, "none"),  # exactly 0.00002 is not under it
        (2, 100000, "none"),
        (0, 56434, "PM2_Supporting"),  # absent from every counted sample
        (2, 56434, "none"),
    ],
)
def test_pm2_frequency_edge_is_strictly_under_the_threshold(ac, n, expected):
    assert pm2_state(ac, n, "homoplasmic") == expected
    assert pm2_state(ac, n, "heteroplasmic") == expected


@pytest.mark.parametrize(
    "af, marker, expected",
    [
        (0.0100001, False, "BA1"),  # strictly above 0.01
        (0.01, False, "BS1_Strong"),  # 0.01 itself still falls in the BS1 band
        (0.005, False, "BS1_Strong"),  # the lower edge of BS1 is included
        (0.0049999, False, "none"),
        (0.0, False, "none"),
        (0.0, True, "BA1"),  # a marker of the sample's own haplogroup is BA1 whatever the frequency
    ],
)
def test_benign_frequency_edges(af, marker, expected):
    assert freq_benign(af, marker) == expected
