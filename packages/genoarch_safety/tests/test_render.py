"""Step 15 rendering: the typed next step of each gap (section 5, "Resolving gaps"), the resolves_with items, and the coverage-first block."""

from __future__ import annotations

import pytest
from genoarch_safety import Coverage, next_action, render_step15, render_text, resolves_with, rules
from genoarch_safety.assemble import NAME_ONLY_ZERO, TRIALS_OFF
from genoarch_schema import ResolveWith

from .helpers import worked_result


def gap(status, reason, source="Some source"):
    return Coverage(source=source, status=status, reason=reason, message=rules.gap_message(source, reason))


CASES = [
    ("NOT_ASSESSED_ERROR", "HTTP 503", "retry_later"),
    ("NOT_ASSESSED_ERROR", "quota", "use_openfda_key"),
    ("NOT_ASSESSED_LICENCE", "Share-alike panel is off (owner decision D1)", "owner_decision_d1"),
    ("NOT_ASSESSABLE", "no_historical_release", "choose_later_asof"),
    ("NOT_ASSESSABLE", "no_clingen_record", "supply_carrier_evidence"),
    ("NOT_ASSESSABLE", NAME_ONLY_ZERO, "supply_exact_identifier"),
    ("NOT_ASSESSABLE", TRIALS_OFF, "enable_trials_module"),
    ("NOT_ASSESSABLE", "No verified endpoint for this source", None),
    ("NOT_APPLICABLE", "The compound has no US marketing record in this source", None),
]


@pytest.mark.parametrize("status,reason,action", CASES)
def test_each_gap_has_the_typed_next_step_the_specification_names(status, reason, action):
    row = gap(status, reason)
    assert next_action(row) == action
    if action is not None:
        assert ResolveWith(action=action).action == action  # the shared envelope accepts the token


def test_an_assessed_row_has_no_next_step():
    row = Coverage(source="Some source", status="ASSESSED", n_rows=3, pin="pin text")
    assert next_action(row) is None


def test_resolves_with_lists_only_gaps_that_have_a_typed_step():
    got = [resolves_with(o) for o in worked_result().outputs]
    assert got == [
        [{"source": "FinnGen R12 PheWeb, gene region", "action": "retry_later"}],
        [{"source": "ChEMBL safety-assay records", "action": "owner_decision_d1"}],
        [{"source": "ClinGen dosage sensitivity", "action": "supply_carrier_evidence"}],
    ]


def test_the_step15_block_gives_each_gap_its_plain_next_step_and_each_assessed_row_its_pin():
    block = render_step15(worked_result().outputs[0])
    by_source = {c["source"]: c for c in block["coverage"]}
    assert by_source["FinnGen R12 PheWeb, gene region"]["next_step"] == "Retry the request later."
    assert by_source["Mendelian-randomisation safety atlas (Ferolito26)"]["next_step"] == rules.NEXT_STEP_BY_STATUS["NOT_ASSESSABLE"]
    ok = by_source["Open Targets target query"]
    assert ok["status"] == "ASSESSED" and ok["n_rows"] == 41 and ok["pin"] and "next_step" not in ok and "message" not in ok
    assert block["resolves_with"] == resolves_with(worked_result().outputs[0])


def test_the_step15_flags_keep_the_output_order_and_carry_source_version_date_and_class():
    out = worked_result().outputs[1]
    block = render_step15(out)
    assert [f["id"] for f in block["flags"]] == [f.id for f in out.flags]
    for item, flag in zip(block["flags"], out.flags):
        assert (item["source"], item["version"], item["date"], item["licence_class"]) == (flag.source.name, flag.pin, flag.as_of_date, flag.licence_class)
        assert item["severity"] == (flag.severity.text or "not graded")


def test_the_text_form_names_the_next_step_of_each_gap_and_the_mismatched_flag():
    text = render_text(worked_result().outputs[0])
    assert "Next step: Retry the request later." in text and "F03 (triplosensitivity) applies to increase, not to the subject's direction (decrease)" in text
    assert "(1 row;" in text and "(41 rows;" in text
