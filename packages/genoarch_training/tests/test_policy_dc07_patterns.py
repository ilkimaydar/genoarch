"""DC-07 and DC-11 see the forms that the ISO-date and plain-address patterns missed (V17-IMP49-002).

Every positive is built from pieces so that this file holds no address-shaped, phone-shaped or date-shaped text of its own. The phone numbers use the 555-01xx
range that is kept for fiction, and the hosts use a reserved example domain. Names and advice sentences cannot be matched by a pattern: the rule text says so.
"""

import copy

import pytest
from genoarch_training import lint_envelope
from genoarch_training.policy import LINT_RULES

from ._helpers import DEMO_DIR, load

AT = "@"
FULL_AT = "\uff20"
ZWSP = "\u200b"
HOST = "clinic.example.org"
BASE = load(sorted(DEMO_DIR.glob("demo_case_SYNTH-*.synthetic.json"))[0])

DATES = {
    "slash month first": "seen on 03/04/1980",
    "slash two-digit year": "seen on 3/4/80",
    "dot day first": "seen on 04.03.1980",
    "dash day first": "seen on 25-12-1980",
    "year first slashes": "seen on 1980/03/04",
    "month name first": "born March 4, 1980",
    "month name short": "born Mar. 4 1980",
    "day first month name": "born 4 March 1980",
    "ordinal day": "born 4th of March 1980",
    "full-width digits": "seen on " + "".join(chr(0xFF10 + int(c)) for c in "03/04/1980".replace("/", "")) + "",
}
EMAILS = {
    "full-width at": "a.b" + FULL_AT + HOST,
    "zero-width inside": "a.b" + ZWSP + AT + HOST,
    "zero-width in the domain": "a.b" + AT + "clinic" + ZWSP + ".example.org",
    "bracketed at and dot": "a.b [at] clinic dot org",
    "parenthesis at": "a.b (at) clinic.example.org",
    "spelled out": "a.b at clinic dot org",
}
NUMBERS = {
    "dashed phone": "call 202-555-0143",
    "parenthesis phone": "call (202) 555-0143",
    "plus country code": "call +1 202 555 0143",
    "dotted phone": "call 202.555.0143",
    "record number": "MRN 00481516",
    "full-width record number": "MRN " + "".join(chr(0xFF10 + int(c)) for c in "00481516"),
    "ten digits": "ref 2025550143",
}


def with_basis(text):
    env = copy.deepcopy(BASE)
    env["known_answer"]["basis"] = text
    return env


def rules_of(env):
    return {p.rule for p in lint_envelope(env)}


@pytest.mark.parametrize("name", sorted({**DATES, **EMAILS, **NUMBERS}))
def test_a_constructed_positive_is_refused_by_dc_07(name):
    text = {**DATES, **EMAILS, **NUMBERS}[name]
    assert "DC-07" in rules_of(with_basis(text)), name


@pytest.mark.parametrize("name", sorted(EMAILS))
def test_an_address_in_any_of_these_forms_is_refused_everywhere_by_dc_11(name):
    env = copy.deepcopy(BASE)
    env["attribution"].append(EMAILS[name])
    assert "DC-11" in rules_of(env), name


@pytest.mark.parametrize(
    "text",
    [
        "the disease whose annotation profile was sampled",
        "ORPHA:558 and OMIM:154700, schema 1.0, seven terms at 0.5 frequency",
        "terms HP:0001166 and HP:0000001 drawn from an annotation profile",
        "meet at noon; one of the dot-blot figures",
        "release 0.1.27 of the store",
        "7 present terms and 1 distractor, 1 excluded term",
    ],
)
def test_ordinary_synthetic_text_is_not_refused(text):
    assert rules_of(with_basis(text)) == set()


def test_the_shipped_cases_are_still_clean():
    for path in sorted(DEMO_DIR.glob("demo_case_SYNTH-*.synthetic.json")):
        assert lint_envelope(load(path)) == [], path.name


def test_the_folding_and_the_address_check_are_reachable_helpers():
    from genoarch_training.policy import email_like, folded

    assert folded("a" + FULL_AT + "b" + ZWSP) == "a" + AT + "b" and email_like("x" + FULL_AT + "y.example.org") and not email_like("plain words")


def test_the_rule_text_says_what_a_pattern_cannot_catch():
    text = LINT_RULES["DC-07"]
    assert "phone" in text and "name" in text and "human review" in text
