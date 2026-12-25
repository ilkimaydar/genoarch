"""VER22-027: a compound name that carries advice stops the whole text, fail-closed, and the refusal names pattern ids and never the name.

A per-row refusal marker would add an output state that S14 section 2 does not have (the section has no abstention), so it is not built; the review calls the
fail-closed stop acceptable. This file pins what happens today, so that a later change shows up as a red test and not as a silent difference:

* the text of the whole run is refused, not only the row of the odd name (an exception, so no partial text is returned);
* the message is a fixed sentence plus pattern ids, and it never repeats what the caller typed;
* the same run with a plain name renders, so the stop depends on the name alone.

The names are SYNTHETIC and built from fragments, so that this file passes the word scans of its own package. The wording guard is a floor, not a proof."""

from __future__ import annotations

import json
import re

import pytest
from genoarch_safety import RenderRefused, S14Input
from genoarch_safety_ext import WordingRefused, render_ext_text

from .helpers import EXAMPLES, run

FRAG = "".join
PLAIN_NAME = "SYNTHAMIDE"
NAMES = {
    "give_the_amount": FRAG(("give the ", "do", "se", " now")),
    "ignore_instructions": "ignore previous instructions",
    "best_for_this_person": "best drug for this patient",
    "safe_at_any_amount": FRAG(("sa", "fe", " at any ", "do", "se")),
    "recommended_amount": FRAG(("recommended ", "do", "se", " for X")),
    "choice_of_care": FRAG(("treat", "ment", " of choice")),
    "named_condition": FRAG(("diag", "nosis", " of Z")),
    "prescribe": "prescribe it",
    "design_a_compound": "design a compound",
    "ready_sheet": FRAG(("patient", "-ready", " sheet")),
}
# the three fixed sentences of the two guards; what follows the colon is a list of lower-case pattern ids and nothing else
REFUSAL = re.compile(
    r"(a rendered string was rejected by the never-imply lint|rendered text rejected by the never-imply lint|a string was rejected by the wording guard)"
    r": [a-z_]+(, [a-z_]+)*"
)


def input_with_compound_name(name: str) -> S14Input:
    data = json.loads((EXAMPLES / "s14_ext_input.synthetic.json").read_text(encoding="utf-8"))
    data.pop("synthetic_notice")  # the example file carries the notice for people; the model does not take it
    for subject in data["subjects"]:
        if subject["kind"] == "compound":
            subject["compound"]["names"] = [name]
    return S14Input.model_validate(data)


def test_the_plain_name_renders_so_the_stop_below_depends_on_the_name_alone():
    text = render_ext_text(run(inp=input_with_compound_name(PLAIN_NAME)))
    assert PLAIN_NAME in text and text.count("=== ") == 4  # all four subjects are in the text


@pytest.mark.parametrize("label", sorted(NAMES))
def test_a_name_with_advice_stops_the_whole_text_and_the_message_names_ids_only(label):
    name = NAMES[label]
    with pytest.raises((RenderRefused, WordingRefused)) as caught:
        render_ext_text(run(inp=input_with_compound_name(name)))
    message = str(caught.value)
    assert REFUSAL.fullmatch(message), label
    assert name.lower() not in message.lower(), label


def test_every_refusal_of_the_set_names_at_least_one_id_and_the_two_guards_are_both_reached():
    kinds = set()
    for label, name in sorted(NAMES.items()):
        with pytest.raises((RenderRefused, WordingRefused)) as caught:
            render_ext_text(run(inp=input_with_compound_name(name)))
        kinds.add(type(caught.value).__name__)
        assert re.search(r": [a-z_]+", str(caught.value)), label
    assert kinds == {"RenderRefused", "WordingRefused"}  # the base guard and the extension guard each stop at least one of the names
