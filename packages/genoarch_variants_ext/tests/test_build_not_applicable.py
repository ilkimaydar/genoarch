"""VER20-23: the build value NOT_APPLICABLE (array and RNA tests carry no build) is refused as an unknown build until the owner decides IFC01-S02BUILD.

Mapping it to a state of its own means adding it to SB1 or dropping those tests before step 2b; neither is decided, so the refusal is pinned here and written in
the README.
"""

import pytest
from genoarch_variants_ext import IngestError, normalise_build_label
from genoarch_variants_ext._common import s02_build_label


@pytest.mark.parametrize("value", ["NOT_APPLICABLE", "not_applicable", "N/A"])
def test_the_build_value_not_applicable_is_refused_as_an_unknown_build(value):
    assert normalise_build_label(value) == "UNKNOWN"
    with pytest.raises(IngestError) as caught:
        s02_build_label(value)
    assert caught.value.code == "BUILD_UNKNOWN" and value not in str(caught.value)
