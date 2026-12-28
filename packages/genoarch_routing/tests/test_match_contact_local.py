"""SB7-14, the contact-data class: third-party contact details in a pasted reply stay local (SB7 section 7, failure rule for 8g).

A pasted matchmaking reply may carry the sender's contact details (a name, a page address, an institution). The worksheet reads a fixed list of fields from
each reply and writes drafts from fixed templates, so those details must reach neither the sealed output, nor a draft, nor the outcome log. The tests plant
strings in the contact fields of every reply and look for them in everything the module returns. A pin: the rule holds by construction, and these tests fail
if a later change copies a reply's fields wholesale into a row, a draft or the log.
"""

from __future__ import annotations

import copy
import json

from genoarch_routing import triage_matches

from ._helpers import SB7, load

PLANTED = ("Synthetic Sender Zed", "https://example.invalid/sb7-contact-page", "Synthetic Institute Of Nothing")


def _inputs():
    return load(SB7, "8g_input.synthetic.json")


def _run(matches, data):
    return triage_matches(
        data["export"],
        matches,
        draft_requests=[{"match_id": d["match_id"], "template_id": d["template_id"]} for d in data["drafts_to_test"]],
        universe_genes=data["case_universe"]["genes"],
        pins=[{"pin_id": 44, "resource": "hpo", "version_label": "v2026-09-01", "published_at": "2026-09-03", "date_quality": "release"}],
    )


def _with_contact(matches):
    """A copy of the replies in which every reply carries the planted contact details, nested as an MME reply writes them and as flat fields."""
    planted = copy.deepcopy(matches)
    for reply in planted:
        reply["contact"] = {"name": PLANTED[0], "href": PLANTED[1], "institution": PLANTED[2]}
        reply["contact_name"] = PLANTED[0]
        reply["contact_href"] = PLANTED[1]
    return planted


def _everything_returned(result):
    """One string holding the sealed output and every draft text, so a planted value is found wherever it lands."""
    return json.dumps(result["output"], sort_keys=True) + "\n" + "\n".join(result["draft_texts"][k] for k in sorted(result["draft_texts"]))


def test_the_scan_finds_a_planted_value_wherever_it_lands():
    clean = _run(_inputs()["matches"], _inputs())
    assert all(value not in _everything_returned(clean) for value in PLANTED)
    leaked = {"output": {"rows": [{"note": PLANTED[1]}]}, "draft_texts": {"m1": "hello " + PLANTED[0]}}
    assert PLANTED[0] in _everything_returned(leaked) and PLANTED[1] in _everything_returned(leaked)


def test_contact_details_in_every_reply_reach_no_row_no_draft_and_no_log_entry():
    data = _inputs()
    result = _run(_with_contact(data["matches"]), data)
    assert result["draft_texts"], "the fixture asks for drafts, so the scan has texts to read"
    text = _everything_returned(result)
    for value in PLANTED:
        assert value not in text
    for key in ("contact", "contact_name", "contact_href"):
        assert key not in text


def test_contact_details_change_nothing_in_the_sealed_output():
    data = _inputs()
    plain = _run(data["matches"], data)
    planted = _run(_with_contact(data["matches"]), data)
    assert planted["output"] == plain["output"]
    assert planted["output"]["output_hash"] == plain["output"]["output_hash"]
    assert planted["draft_texts"] == plain["draft_texts"]
