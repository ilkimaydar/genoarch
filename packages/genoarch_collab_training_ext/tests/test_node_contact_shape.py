"""The contact in a node file is a one-line name and a link that starts with https:// or mailto:, with no space, markup or control character.

Finding VER24-IMP81-011. The file is JSON for the person to take to a node and is not rendered here, but a node that renders the link must not be handed a
script link or markup. Every positive is built from pieces; a refusal does not repeat what it refused.
"""

import pytest
from genoarch_collab_training_ext import build_node_payload

from ._helpers import CASE, example_input

CANARY = "CANARY" + "QZ7"
AT = chr(64)
MAIL = "mailto:" + "contact" + AT + "example.invalid"
ARGS = {"case_ref": CASE, "node": "NODE-SYN", **example_input()["node_file"]}


def build(**contact):
    base = dict(example_input()["node_file"]["contact"])
    return build_node_payload(**{**ARGS, "contact": {**base, **contact}})


@pytest.mark.parametrize(
    "href",
    [
        "javascript:alert(1)",
        "JavaScript:alert(1)",
        "  javascript:alert(1)",
        "data:text/html,x",
        "vbscript:x",
        "http://example.invalid/x",
        "//example.invalid/x",
        "ftp://example.invalid/x",
        "file:///x",
        "x",
        "https://",
        "mailto:",
        "https://example.invalid/a b",
        "https://example.invalid/a\nb",
        "https://example.invalid/a\tb",
        "https://example.invalid/<b>",
        'https://example.invalid/"x',
        "https://example.invalid/'x",
        "https://example.invalid/\u202ex",
        "https://example.invalid/" + "a" * 501,
        MAIL + " x",
    ],
)
def test_a_link_that_is_not_https_or_mailto_or_holds_a_space_or_markup_is_refused(href):
    out = build(href=href)
    assert (out.ok, out.code) == (False, "BAD_PAYLOAD")
    assert out.record is None and "javascript" not in out.message.lower() and "<b>" not in out.message


@pytest.mark.parametrize("name", ["<b>x</b>", "<script>x</script>", "line one\nline two", "a\x00b", "a\rb", "a\x7fb", "x" * 121, "\u202e" + "x"])
def test_a_name_with_markup_a_line_break_or_a_control_character_is_refused(name):
    out = build(name=name)
    assert (out.ok, out.code) == (False, "BAD_PAYLOAD") and out.record is None
    assert name not in out.message


def test_a_refusal_never_repeats_the_value():
    out = build(name=CANARY + "<b>", href="javascript:" + CANARY)
    assert out.code == "BAD_PAYLOAD" and CANARY not in out.message and CANARY not in repr(out)


@pytest.mark.parametrize("href", ["https://example.invalid/synthetic-contact", "HTTPS://example.invalid/x?a=1&b=2#frag", MAIL, MAIL + "?subject=Hello%20there"])
def test_an_https_or_mailto_link_is_accepted_and_written_as_typed(href):
    out = build(href=href)
    assert out.ok, out
    assert out.record["payload"]["patient"]["contact"]["href"] == href


@pytest.mark.parametrize("name", ["SYNTHETIC SUBMITTER", "Dr. A. O'Brien-Smith", "Zo\u00eb Example", "x", "y" * 120])
def test_an_ordinary_one_line_name_is_accepted(name):
    out = build(name=name)
    assert out.ok and out.record["payload"]["patient"]["contact"]["name"] == name


def test_the_example_contact_still_builds_the_same_file():
    out = build_node_payload(**ARGS)
    assert out.ok and out.record["payload"]["patient"]["contact"] == {"name": "SYNTHETIC SUBMITTER", "href": "https://example.invalid/synthetic-contact"}
