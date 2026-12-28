"""Property tests (hypothesis): invariants over generated inputs. Skipped when hypothesis is not installed (see conftest.py)."""

import json
import re

from genoarch_dossier import build, numbers, pii, render_json, wording
from genoarch_dossier.assemble import assemble
from genoarch_dossier.canonical import canonical_json, format_number, sha256_hex
from genoarch_dossier.model import parse_input
from genoarch_dossier.render_html import esc
from genoarch_dossier.render_md import md_cell, md_text
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ._helpers import raw

settings.register_profile("dossier", max_examples=40, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
settings.load_profile("dossier")

JSON_VALUES = st.recursive(
    st.none() | st.booleans() | st.integers(-(10**12), 10**12) | st.floats(allow_nan=False, allow_infinity=False) | st.text(max_size=12),
    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=6), inner, max_size=4),
    max_leaves=12,
)
NAMES = st.sampled_from(["full_reported", "abstained_ranking", "denied_stage"])


@given(st.text(max_size=80))
def test_normalise_is_idempotent_and_collapses_white_space(text):
    once = wording.normalise(text)
    assert wording.normalise(once) == once and "  " not in once and once == once.strip()


@given(st.text(max_size=120))
def test_the_wording_guard_never_fails_and_reads_only_the_normalised_text(text):
    first = {rule.id for rule, _ in wording.find_violations(text)}
    assert first == {rule.id for rule, _ in wording.find_violations(wording.normalise(text))}


@given(st.sampled_from(wording.load_rules().rules), st.sampled_from(["", "Note: ", "Row. ", "(see below) "]), st.sampled_from(["", " End.", " Again."]))
def test_a_positive_example_is_still_caught_inside_other_text(rule, before, after):
    for example in rule.positive:
        assert rule.id in {r.id for r, _ in wording.find_violations(before + example + after)}


@given(JSON_VALUES)
def test_canonical_json_round_trips_and_the_hash_ignores_key_order(value):
    assert json.loads(canonical_json(value)) == value
    if isinstance(value, dict):
        assert sha256_hex(value) == sha256_hex(dict(reversed(list(value.items()))))


@given(st.floats(allow_nan=False, allow_infinity=False))
def test_format_number_round_trips_and_never_uses_an_exponent(value):
    text = format_number(value)
    assert float(text) == value and "e" not in text.lower()


@given(st.integers(-(10**15), 10**15))
def test_format_number_of_an_integer_is_its_digits(value):
    assert format_number(value) == str(value)


@given(st.lists(st.integers(0, 10**9), min_size=1, max_size=5), st.integers(0, 10**9))
def test_a_number_in_prose_is_backed_exactly_when_the_input_holds_it(values, other):
    text = "Values " + " and ".join(str(v) for v in values) + " were read."
    allowed = numbers.allowed_numbers({"leaves": values})
    assert numbers.find_unbacked(text, allowed, ()) == []
    extra = numbers.find_unbacked(f"Also {other}.", allowed, ())
    assert bool(extra) == (other not in values)


@given(st.text(alphabet=st.characters(whitelist_categories=("Lu", "Ll")), min_size=1, max_size=40))
def test_letters_alone_are_never_personal_data_and_are_numbers_only_as_number_words(text):
    assert pii.classify_text(text) == []
    expected = [text] if text.lower() in numbers.WORD_NUMBERS else []
    assert [token.written for token in numbers.tokens_in(text)] == expected


@given(
    st.text(alphabet="abcdefghij0123456789", min_size=1, max_size=12),
    st.text(alphabet="abcdefghij", min_size=2, max_size=8),
    st.sampled_from(["com", "org", "invalid"]),
)
def test_anything_shaped_like_an_email_is_found(local, domain, tld):
    text = "Contact " + local + "@" + domain + "." + tld + " now."
    assert "email address" in pii.classify_text(text)


@given(st.text(max_size=60))
def test_escaped_text_cannot_carry_markup_or_break_a_table(text):
    assert not re.search(r"[<>]", esc(text)) and '"' not in esc(text) and "'" not in esc(text)
    cell = md_cell(text)
    assert "\n" not in cell and "<" not in cell and ">" not in cell and not re.search(r"(?<!\\)\|", cell)
    assert md_text(text) == " ".join(md_text(text).split())


@given(NAMES, st.randoms(use_true_random=False))
def test_the_dossier_does_not_depend_on_the_order_of_steps_or_pins_in_the_input(name, shuffler):
    data = raw(name)
    reference = sha256_hex(data)
    shuffled = raw(name)
    shuffler.shuffle(shuffled["steps"])
    shuffler.shuffle(shuffled["pins"])
    assert assemble(parse_input(shuffled), reference) == assemble(parse_input(data), reference)


@given(NAMES)
def test_building_twice_gives_byte_identical_json(name):
    assert render_json(build(raw(name))) == render_json(build(raw(name)))
