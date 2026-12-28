"""VER15-13: every example input carries its exact synthetic marker, and the worked-example runner refuses an input that has none.

The earlier loop accepted any file that held the word `synthetic` anywhere, in any case. Each example file now has one named key and one exact value: the
three files copied from the SX1 and SX2 examples keep the marker those files carry, and the package's own input carries the header line of this project. A new
example file without an entry here fails the test. The runner (`build_report`) used to raise a bare KeyError on a missing `label`; it now raises a ValueError
with a fixed text, and also for a label that is not the header.
"""
import json

import pytest
from genoarch_runpolicy.worked_example import build_report, load_input

from .helpers import EXAMPLES

HEADER = "SYNTHETIC, not a real person"
MARKERS = {
    "f6d_local_profile.synthetic.json": ("label", "SYNTHETIC EXAMPLE. Invented cases, labels, keys and numbers; no real data."),
    "guard_corpus.synthetic.json": ("example_marker", "SYNTHETIC_EXAMPLE_NOT_REAL_DATA"),
    "run_policies.synthetic.json": ("example_marker", "SYNTHETIC_EXAMPLE_NOT_REAL_DATA"),
    "worked_example_input.synthetic.json": ("label", HEADER),
}


def test_every_example_input_is_listed_here_and_nothing_else_is_there():
    assert sorted(path.name for path in EXAMPLES.glob("*.json")) == sorted(MARKERS)


@pytest.mark.parametrize("name", sorted(MARKERS))
def test_each_example_input_carries_its_exact_marker_under_its_named_key(name):
    key, value = MARKERS[name]
    data = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    assert data.get(key) == value


@pytest.mark.parametrize(
    "data",
    [{}, {"label": "a real-looking label"}, {"label": 5}, {"label": "synthetic, not a real person"}, {"example_marker": "SYNTHETIC_EXAMPLE_NOT_REAL_DATA"}],
)
def test_the_runner_refuses_an_input_without_the_exact_header_with_a_clear_message(data):
    with pytest.raises(ValueError, match="must carry the label") as caught:
        build_report(data)
    assert not isinstance(caught.value, KeyError)


def test_the_packaged_input_still_runs():
    assert build_report(load_input()).startswith(HEADER + "\n")
