"""VER22-019: the as-of text of the 12b profile is checked as a date before its year is cut; a text that is not a date is refused by a closed code."""

import pytest
from genoarch_compounds_ext import profile

from .helpers import PINS, profile_input

CANARY = "CANARYQZ7"


def build(as_of):
    inp = profile_input()
    return profile.build_profile(inp, sorted(inp.activities), retrieved=PINS["retrieved"], as_of=as_of)


@pytest.mark.parametrize(
    "as_of", ["Pat Smith 1990", CANARY, "2016-13-45", "2019-02-29", "20161231", "2016-1-1", "2016/12/31", "2016", "99999", 2016, ["2016"], b"2016-12-31"]
)
def test_an_as_of_that_is_not_a_date_is_refused_by_code_and_never_repeated(as_of):
    with pytest.raises(profile.ProfileError) as caught:
        build(as_of)
    assert caught.value.code == "AS_OF_NOT_A_DATE" and str(caught.value) == "AS_OF_NOT_A_DATE"
    assert "Pat" not in str(caught.value) and CANARY not in str(caught.value)


def test_a_calendar_date_is_still_read_and_no_as_of_still_means_none():
    assert build("2016-12-31")["asof"] == {"mode": "approximate", "date": "2016-12-31"}
    assert build("2020-02-29")["asof"] == {"mode": "approximate", "date": "2020-02-29"}
    assert build(None)["asof"] == {"mode": "none"}
