"""VER22-023: a similarity on the lower edge of a band belongs to that band; on the upper edge it belongs to the next one; 1.0 belongs to the top band."""

from genoarch_compounds_ext import exposure

from .helpers import load

AUDIT = exposure.AuditIn.model_validate(load("sb10_14a_12a_exposure.synthetic.json")["audit"])


def test_the_lower_edge_is_in_the_band_and_just_below_it_is_in_the_band_before():
    bands = AUDIT.bands
    assert [b.lo for b in bands] == [0.0, 0.3, 0.5, 0.7]
    for index, band in enumerate(bands):
        assert exposure.band_of(AUDIT, band.lo) is band
        if index:
            assert exposure.band_of(AUDIT, band.lo - 1e-9) is bands[index - 1]


def test_the_upper_edge_is_in_the_next_band_and_one_is_in_the_top_band():
    bands = AUDIT.bands
    assert exposure.band_of(AUDIT, bands[0].hi) is bands[1]
    assert exposure.band_of(AUDIT, 0.999999) is bands[-1] and exposure.band_of(AUDIT, 1.0) is bands[-1]
    assert exposure.band_of(AUDIT, 1.0000001) is None and exposure.band_of(AUDIT, -0.0000001) is None
