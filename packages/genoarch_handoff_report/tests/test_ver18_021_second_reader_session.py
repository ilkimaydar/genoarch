"""VER18-021: the sign-off of a second reader is built from the reader's name alone; the check of that reader's session is SL08's, and the README says so.

`signoff_from_decision` checks the session of the decision it is given (`HR-SIGNOFF-HUMAN` for a session that is not interactive). The second read of an SL08
decision holds a name, a time and a verdict and no session, so the adapter cannot check the second reader's session. The finding records this as a dependency
on SL08, not as a defect here. Two of the tests are tripwires: they fail when SL08 adds a session field to the second read or when the adapter gets a way to be
given one, which is the time to replace the README sentence by a check.
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest
from genoarch_handoff_report import HandoffRefusal, signoff_from_decision, wording_digest
from genoarch_review.models import DecisionRevision, Session
from handoff_helpers import example_input


def build(kind=None):
    review = example_input()["review"]
    revision = DecisionRevision.model_validate(review["revision"])
    session = Session.model_validate({**review["session"], **({"kind": kind} if kind else {})})
    records = signoff_from_decision(
        revision, session, case_id="case_synth0001", signoff_id=review["signoff_id"], evidence="sha256:" + "a" * 64, wording=wording_digest()
    )
    return revision, records


def test_the_second_reader_record_repeats_the_decision_under_the_readers_name():
    revision, records = build()
    read = revision.decision.second_read
    assert len(records) == 2 and read is not None
    first, second = records
    assert second.signoff_id == f"{first.signoff_id}-2" and second.reviewer.account_id == read.by and second.decided_at == read.at
    assert (second.decision, second.reason_code, second.evidence_sha256, second.wording_sha256) == (
        first.decision, first.reason_code, first.evidence_sha256, first.wording_sha256
    )
    assert second.actor_type == "human_session" and second.reviewer.kind == "person" and second.reviewer.display_name is None


def test_the_session_that_the_adapter_checks_is_the_one_of_the_first_decision():
    for kind in ("api_key", "automation"):
        with pytest.raises(HandoffRefusal) as caught:
            build(kind)
        assert caught.value.code == "HR-SIGNOFF-HUMAN"


def test_tripwire_the_second_read_has_no_session_field_and_the_adapter_takes_no_second_session():
    revision, _ = build()
    assert "session" not in type(revision.decision.second_read).model_fields
    assert not [name for name in inspect.signature(signoff_from_decision).parameters if "second" in name]


def test_the_readme_states_the_dependency_on_the_recording_check_of_sl08():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert "second reader" in readme and "SL08" in readme and "has no session field" in readme
