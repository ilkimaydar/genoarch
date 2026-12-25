"""F1b and Step 19: the way out of a question ("enter a case") leads to the intake engine.

`genoarch_intake` is imported here and never copied. The library does not import it: SX1 section 2 has no call into Step 19, and the intake engine
loads a YAML reader that a question run does not need. What this file proves is the hand-over: every case-bound step of a question dossier names
`enter_case`, that action is one the schema package knows, the intake engine accepts its own SYNTHETIC example offline, and running it leaves the
question's dossier as it was.
"""

from __future__ import annotations

import json

from genoarch_entry import ReplayStepClient, run_question
from genoarch_intake import convert, triage
from genoarch_schema.stage import KNOWN_RESOLVE_ACTIONS

from ._helpers import NOW_GATES, PACKAGE_DIR, allowlist, valid_question

INTAKE_EXAMPLE = PACKAGE_DIR.parent / "genoarch_intake" / "tests" / "fixtures" / "s19_reference" / "example_incomplete.input.json"  # SYNTHETIC, read only


def _question_run():
    return run_question(valid_question(), allowlist(), NOW_GATES, "owner", ReplayStepClient(), attestation_made=True)


def test_every_case_bound_step_names_enter_case_and_the_schema_package_knows_that_action():
    envelopes = [e for e in _question_run().dossier["envelopes"] if e.get("skip_reason") == "no_case"]
    assert len(envelopes) == 7 and "enter_case" in KNOWN_RESOLVE_ACTIONS
    assert all(e["resolves_with"] == {"kind": "enter_case"} for e in envelopes)


def test_the_way_out_runs_the_intake_engine_on_its_synthetic_example_and_leaves_the_question_untouched():
    run = _question_run()
    digest = run.dossier["dossier_digest"]
    doc = json.loads(INTAKE_EXAMPLE.read_text(encoding="utf-8"))
    assert "SYNTHETIC" in json.dumps(doc)[:2000] or doc.get("example_marker")
    bridged = convert({"case_spec": doc["case_spec"], "case_intake": doc["case_intake"]})
    result = triage(bridged.case, bridged.intake)
    assert isinstance(result.verdict, str) and result.verdict and isinstance(result.requests, list)
    assert run.dossier["dossier_digest"] == digest and run.dossier["case"]["case_id"] is None
    assert run.record is not None and run.record.question_id == run.dossier["case"]["question_id"]


def test_a_question_run_is_repeatable_after_the_intake_engine_ran():
    first = _question_run().dossier["dossier_digest"]
    doc = json.loads(INTAKE_EXAMPLE.read_text(encoding="utf-8"))
    bridged = convert({"case_spec": doc["case_spec"], "case_intake": doc["case_intake"]})
    triage(bridged.case, bridged.intake)
    assert _question_run().dossier["dossier_digest"] == first
