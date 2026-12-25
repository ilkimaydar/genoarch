"""The example runner refuses an input file that lacks the synthetic header, with a fixed message (VER15-31)."""

import json

import pytest
from genoarch_review import example

from ._helpers import EXAMPLES

CANARY = "CANARY-OTTER-" + "9902"


def shipped():
    return json.loads((EXAMPLES / "walkthrough.input.json").read_text(encoding="utf-8"))


def without_header():
    data = shipped()
    data.pop("header")
    return data


def wrong_header():
    data = shipped()
    data["header"] = CANARY
    return data


@pytest.mark.parametrize("build", [without_header, wrong_header, lambda: [shipped()], lambda: "text"], ids=["missing", "wrong", "list", "string"])
def test_an_input_without_the_synthetic_header_is_refused_with_a_fixed_message(build, tmp_path, capsys):
    target = tmp_path / "input.json"
    target.write_text(json.dumps(build()), encoding="utf-8")
    assert example.main([str(target)]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and "SYNTHETIC, not a real person" in captured.err and CANARY not in captured.err


def test_the_shipped_input_is_still_accepted(capsys):
    assert example.main([str(EXAMPLES / "walkthrough.input.json")]) == 0
    assert capsys.readouterr().out.startswith("SYNTHETIC, not a real person")
