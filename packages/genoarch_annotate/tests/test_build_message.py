"""VER11-010: the build named in BUILD_UNSUPPORTED is repeated only when it is one short token; any other text gets a fixed sentence.

A typed string such as advice-like text must not appear inside a system message. Every input is SYNTHETIC.
"""

import json
from pathlib import Path

import pytest
from genoarch_annotate import S03Input, Sources, run_s03

EXAMPLE_INPUT = Path(__file__).resolve().parent.parent / "examples" / "s03_trio_input.synthetic.json"
UNRECOGNISED = "Annotation is not available for an unrecognised build."


def build_abstention(build):
    raw = json.loads(EXAMPLE_INPUT.read_text(encoding="utf-8"))
    raw["build"] = build
    result = run_s03(S03Input.from_dict(raw), Sources())
    assert result["verdict"] == "abstained" and [row["code"] for row in result["abstentions"]] == ["BUILD_UNSUPPORTED"]
    return result["abstentions"][0]


@pytest.mark.parametrize("typed", ["take 5 mg daily", "JaneRoe was born 1980-01-01", "0123456789abcdef0", "a b", "hg19\n", "MARKER;drop"])
def test_a_build_that_is_not_one_short_token_is_not_repeated_in_the_message(typed):
    row = build_abstention(typed)
    assert row["message"] == UNRECOGNISED and typed.strip() not in row["message"]
    assert row["resolves_with"] == [{"action": "lift the variants over to GRCh38 or GRCh37 (Step 2)", "quantity": None}]


@pytest.mark.parametrize("build", ["hg19", "T2T-CHM13", "CHM13", "NCBI36", "0123456789abcdef"])
def test_a_build_written_as_one_short_token_is_still_named_in_the_message(build):
    assert build_abstention(build)["message"] == "Annotation is not available for build %s." % build
