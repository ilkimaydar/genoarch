"""Property tests (hypothesis; skipped by conftest when it is not installed)."""

from __future__ import annotations

import copy
import math
import re

from genoarch_training import ReliabilityBin, check_outputs, digest_of, jaccard, lint_envelope, natural_frequency_sentence, reading_grade
from genoarch_training._base import md_code, md_text
from genoarch_training.runner import MISMATCH, PASS, PASS_TOL
from genoarch_training.step1 import POSTERIOR_TOL
from hypothesis import given, settings
from hypothesis import strategies as st

from .test_manifest_runner import expected_outputs

JSON_LEAF = st.none() | st.booleans() | st.integers(-(10**6), 10**6) | st.floats(allow_nan=False, allow_infinity=False, width=32) | st.text(max_size=20)
JSON_VALUE = st.recursive(JSON_LEAF, lambda kids: st.lists(kids, max_size=4) | st.dictionaries(st.text(max_size=8), kids, max_size=4), max_leaves=12)
TERMS = st.frozensets(st.from_regex(r"HP:99[0-9]{5}", fullmatch=True), max_size=12)
ESCAPED = re.compile(r"\\.", re.S)
RAW_SPECIALS = re.compile(r"[`*_\[\]<>&|#~\\]")
OUTPUTS = expected_outputs()


@settings(max_examples=50)
@given(TERMS, TERMS)
def test_jaccard_is_symmetric_bounded_and_one_only_for_equal_nonempty_sets(a, b):
    value = jaccard(a, b)
    assert value == jaccard(b, a) and 0.0 <= value <= 1.0
    assert (value == 1.0) == (a == b and bool(a))
    assert (value == 0.0) == (not (a & b))


@given(st.text(max_size=60))
def test_markdown_escaping_leaves_no_raw_special_and_no_control_character(text):
    out = md_text(text)
    assert not RAW_SPECIALS.search(ESCAPED.sub("", out))
    assert not re.search(r"[\x00-\x1f\x7f]", out)


@given(st.text(max_size=40))
def test_inline_code_round_trips_the_text_apart_from_control_characters_and_padding(text):
    out = md_code(text)
    fence = re.match(r"`+", out).group(0)
    inner = out[len(fence) : -len(fence)]
    clean = re.sub(r"[\x00-\x1f\x7f]+", " ", text).strip() or " "
    assert inner in (clean, " " + clean + " ")
    assert "\n" not in out
    for run in re.findall(r"`+", clean):
        assert len(run) < len(fence)  # the fence is longer than any backtick run inside


@given(JSON_VALUE)
def test_the_digest_ignores_key_order(value):
    def reorder(v):
        if isinstance(v, dict):
            return {k: reorder(v[k]) for k in reversed(list(v))}
        if isinstance(v, list):
            return [reorder(x) for x in v]
        return v

    assert digest_of(value) == digest_of(reorder(value))


@given(JSON_VALUE)
def test_the_lint_never_raises_and_always_returns_a_list(value):
    result = lint_envelope(value)
    assert isinstance(result, list) and all(hasattr(p, "rule") for p in result)


@given(st.integers(1, 10**6), st.floats(0.0, 1.0), st.floats(0.0, 0.5), st.floats(0.5, 1.0))
def test_a_sentence_states_the_counts_it_was_given(n, accuracy, lo, hi):
    row = ReliabilityBin(round(min(lo, hi - 0.01), 2), round(hi, 2), n, accuracy)
    text = natural_frequency_sentence(row)
    assert f"{n:,}" in text and f"{round(accuracy * n):,}" in text and text.startswith("Of ") and text.endswith(".")


@given(st.text(max_size=200))
def test_the_reading_grade_is_a_finite_number(text):
    assert math.isfinite(reading_grade(text))


@settings(max_examples=25)
@given(st.floats(-POSTERIOR_TOL, POSTERIOR_TOL))
def test_a_move_inside_the_tolerance_is_never_a_mismatch(delta):
    outputs = copy.deepcopy(OUTPUTS)
    outputs["SYNTH-0002.phenotype_rank"]["top5"][0]["posterior"] += delta
    assert check_outputs(outputs)[1].status in (PASS, PASS_TOL)


@settings(max_examples=25)
@given(st.floats(3 * POSTERIOR_TOL, 0.2) | st.floats(-0.2, -3 * POSTERIOR_TOL))
def test_a_move_beyond_the_tolerance_is_always_a_mismatch(delta):
    outputs = copy.deepcopy(OUTPUTS)
    outputs["SYNTH-0002.phenotype_rank"]["top5"][0]["posterior"] += delta
    assert check_outputs(outputs)[1].status == MISMATCH
