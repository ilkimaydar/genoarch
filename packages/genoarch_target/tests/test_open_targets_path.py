"""The Open Targets path is a configurable field: the S09 default is pinned, and a value the caller sets is the value the output records (VER16-23).

The specs disagree on the path: S09 section 3 gives /graphql and says the path is configurable; S14 gives /api/v4/graphql (S21 too, per the finding).
Nothing here decides between them: the specs are aligned by their owner, and the package then needs a different value in one field, not a code change.
"""

import copy

import pytest
from genoarch_target.models import OpenTargetsSlice

from ._helpers import assess, make_slice, make_target

S09_URL = "https://api.platform.opentargets.org/graphql"  # S09 section 3
S14_URL = "https://api.platform.opentargets.org/api/v4/graphql"  # S14 data-source table; S09 section 3 names this path as what a live check used


def _recorded(output):
    return next(r for r in output["resources"] if r["name"] == "Open Targets Platform GraphQL")


def test_the_default_path_is_the_one_s09_section_3_gives():
    assert OpenTargetsSlice().endpoint == S09_URL


@pytest.mark.parametrize("url", [S09_URL, S14_URL])
def test_the_path_the_caller_sets_is_the_path_the_output_records(url):
    assert _recorded(assess(make_target(), ot=make_slice(endpoint=url)).output)["endpoint"] == url


def test_the_path_is_the_only_field_that_changes_with_it():
    plain = assess(make_target(), ot=make_slice(endpoint=S09_URL)).output
    other = copy.deepcopy(assess(make_target(), ot=make_slice(endpoint=S14_URL)).output)
    _recorded(other)["endpoint"] = S09_URL
    assert other == plain
