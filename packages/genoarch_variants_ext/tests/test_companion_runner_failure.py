"""VER20-20: a pipeline runner that fails for any reason gives one fixed refusal; the text of the error never leaves the companion.

Every input is SYNTHETIC. A marker string stands for text from the input.
"""

import pytest
from genoarch_variants_ext import run_job

ERRORS = [RuntimeError("MARKER take 5 mg daily"), ValueError("MARKER"), KeyError("MARKER"), OSError("MARKER"), AssertionError("MARKER")]


@pytest.mark.parametrize("error", ERRORS, ids=[type(e).__name__ for e in ERRORS])
def test_a_pipeline_error_of_any_kind_becomes_one_fixed_refusal_that_repeats_nothing(error):
    def failing(text):
        raise error

    out = run_job("x", failing, interfaces=["lo"])
    assert out["status"] == "refused" and out["code"] == "RUNNER_FAILED" and out["report"] is None
    assert "MARKER" not in repr(out) and "5 mg" not in repr(out) and type(error).__name__ not in repr(out)
    assert out["text"] == "The job could not finish, so nothing was written. Nothing was sent off your device."


def test_the_other_refusals_keep_their_codes_and_the_runner_is_not_called_on_a_machine_with_a_network():
    calls = []

    def runner(text):
        calls.append(text)
        return {}

    assert run_job("x", runner, interfaces=["lo", "eth0"])["code"] == "NOT_ISOLATED" and calls == []
    assert run_job("x", runner, interfaces=["lo"])["status"] == "ok" and calls == ["x"]
