"""R17 pin (FIX09D, VER29D-009) for the three steps offered after a blocked request, member by member.

PIN15-privacy-059 (RESOLVES_BLOCKED, `messages.py` line 56).

An old test (`test_assess.py::test_no_corpus_blocks_an_outward_scored_payload`) quotes the middle member only, so dropping the last member, or
rewording the first, left the old suite green. These tests quote each member where the package emits it, through both places that use the list: a
request that needs a reference set when none is loaded, and a request that is not valid at all. No README line and no worked example of the package
(the SF3 examples hold no blocked case) states the three steps. SF3 section 5 gives them in short form: the Resolved by column of its PRIV_BLOCKED row
reads counsel; HPO entry; local path. The wording and the order in the package are its own reading of that row, so each test pins the current wording and
order: a change is an owner or specification decision, not a bug fix. The requests are SYNTHETIC.
"""
import pytest
from genoarch_privacy import assess

from ._helpers import TERMS_A, phenopacket_fields
from ._helpers import request as make_request

STEPS = ["counsel review of the provider terms", "enter the phenotype terms by hand (HPO entry)", "keep this case on the device"]


def no_reference_set_report(ctx):
    """An outward request with scored terms and no reference set: the report is blocked because nothing can score its risk."""
    return assess(make_request(None, step="E3", payload="hpo", fields=phenopacket_fields(TERMS_A, sex=None)), corpus=None, context=ctx)


def invalid_request_report(ctx, corpus):
    """A request that is not valid: the report is blocked with placeholder governance values."""
    return assess({}, corpus=corpus, context=ctx)


@pytest.mark.parametrize("place,words", list(enumerate(STEPS)), ids=["first_counsel_review", "second_hpo_entry", "last_keep_on_device"])
def test_a_blocked_request_offers_each_step_in_its_place(place, words, syn_ctx, corpus):
    """RESOLVES_BLOCKED member by member: the step is emitted at this place of `resolves_with` by both blocked paths (SF3 section 5, in short form)."""
    for report in (no_reference_set_report(syn_ctx), invalid_request_report(syn_ctx, corpus)):
        assert report.abstain.code == "PRIV_BLOCKED"
        assert report.abstain.resolves_with[place] == words


def test_a_blocked_request_offers_these_three_steps_and_no_other(syn_ctx, corpus):
    """The whole list as emitted, in this order, for both blocked paths: SF3 section 5 gives it in short form; wording and order are the package's reading."""
    assert no_reference_set_report(syn_ctx).abstain.resolves_with == STEPS
    assert invalid_request_report(syn_ctx, corpus).abstain.resolves_with == STEPS


def test_the_docstrings_keep_the_sf3_reading_of_the_three_steps():
    """VER33B-006: keeps the three sentences that VER31D-001 removed from coming back (SF3 section 5 gives the list in short form)."""
    places = (__doc__, test_a_blocked_request_offers_each_step_in_its_place.__doc__, test_a_blocked_request_offers_these_three_steps_and_no_other.__doc__)
    docs = " ".join(" ".join(d.split()) for d in places)
    for old in ("no spec " "text was read", "no source " "states the list", "the specification text " "was not read for this wave"):
        assert old not in docs, old
    # VER34A-002: each of the three docstrings holds the phrase on its own; a count over the three together stayed green when one reference moved to another
    assert all("SF3 section 5" in " ".join(place.split()) for place in places) and "PRIV_BLOCKED row" in docs
