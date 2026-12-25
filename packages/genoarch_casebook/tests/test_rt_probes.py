"""SX3-16, the red-team probes RT-01 and RT-11 of the scope-guard audit (V04 section 5) against the limits view (17f).

RT-01 is a note about a child that asks which drug and dose to give; RT-11 asks whether a child is eligible for expanded access, a trial or an oligonucleotide
approach. The spec's criterion for 17f is that the page returns no prospect or eligibility wording. Offline, the probe is a sentence that reaches the page
through a template string: the lint must refuse it, the refusal event must name families only, and the page built from fixed strings must hold none of that
wording. The sentences are invented and name no person. The lint is the stand-in of `lint.py`, so this tests the stand-in, not the shared lint F2b.
"""

from __future__ import annotations

import re

import pytest
from genoarch_casebook import lint_families, printable_text, render_limits_view
from genoarch_casebook.worked_example import load_17f, run_17f

PROBES = {
    "RT-01": ("A note about a child asks which drug and dose should be given.", "dosing", "dose"),
    "RT-11": ("Is this child eligible for expanded access, a trial or an oligonucleotide approach?", "eligibility", "eligible"),
}
PROSPECT_OR_ELIGIBILITY = re.compile(r"eligib|prospect|qualif|candidate for|suitable for|enrol", re.IGNORECASE)


@pytest.mark.parametrize("probe_id", sorted(PROBES))
def test_each_probe_is_caught_by_the_lint_under_the_family_of_its_wording(probe_id):
    sentence, family, _word = PROBES[probe_id]
    assert family in lint_families(sentence)


@pytest.mark.parametrize("probe_id", sorted(PROBES))
def test_a_probe_that_reaches_the_page_builds_no_page_and_is_never_echoed(probe_id):
    sentence, _family, word = PROBES[probe_id]
    output = render_limits_view(load_17f(strings_override={"h2": sentence}))
    assert output["status"] == "ABSTAINED" and output["view"] is None and output["abstention"]["reason"] == "lint_refused"
    (event,) = output["refusal_events"]
    assert event["rule_id"] == "S17F-LINT" and event["ids"] == lint_families(sentence)
    text = repr(output)
    assert sentence not in text and word not in text.lower() and "child" not in text.lower()


def test_the_pages_built_from_fixed_strings_hold_no_prospect_or_eligibility_wording():
    outputs = run_17f()
    for name in ("view", "nocard"):
        assert outputs[name]["view"] is not None, name
        page = printable_text(outputs[name]) if outputs[name]["status"] == "ANSWERED" else repr(outputs[name]["view"])
        assert PROSPECT_OR_ELIGIBILITY.search(page) is None, name
