"""Schema CI and freeze candidate (SF1 task 1), the data flow summary (task 14) and the A10 change register and lint (SF2 task 10)."""

from __future__ import annotations

import copy

import genoarch_gov as gov
import pytest
from genoarch_governance_ext import (
    CHANGE_REQUESTS,
    DEFAULT_SETTINGS,
    SYNTHETIC_NOTICE,
    check_schema,
    compare_with_model,
    freeze_manifest,
    lint_ddl,
    render_data_flow_summary,
    schema_digest,
)
from genoarch_governance_ext.schema_freeze import NPOA_ID

from tests._helpers import FIXTURES, read, schema

# ---- schema CI ---------------------------------------------------------------------------------------------------------------------------


def test_the_spec_schema_passes_the_ci_checks_and_matches_the_model():
    assert check_schema(schema()) == [] and compare_with_model(schema()) == []


@pytest.mark.parametrize(
    ("edit", "check"),
    [
        (lambda s: s.__setitem__("additionalProperties", True), "closed_objects"),
        (lambda s: s["properties"].__setitem__("notes", {"type": "string"}), "no_free_text"),
        (lambda s: s.__setitem__("$schema", "http://json-schema.org/draft-07/schema#"), "draft"),
    ],
)
def test_each_ci_rule_fires_on_a_bad_schema(edit, check):
    bad = copy.deepcopy(schema())
    edit(bad)
    assert check in {f.check for f in check_schema(bad)}


def test_a_schema_that_drifted_from_the_model_is_reported():
    bad = copy.deepcopy(schema())
    del bad["properties"]["case_id"]
    assert {f.check for f in compare_with_model(bad)} == {"model_properties"}


def test_freeze_manifest_is_a_candidate_never_a_freeze():
    manifest = freeze_manifest(schema())
    assert manifest["frozen"] is False and manifest["clauses"] == 24 and manifest["schema_digest"] == schema_digest(schema())
    assert NPOA_ID in str(manifest) and "UNVERIFIED" in str(manifest)
    assert schema_digest(schema()) != schema_digest({**schema(), "title": "other"})
    assert {d["label"] for d in manifest["decisions"]} == {"DEFAULT_ASSUMED"}


# ---- the data flow summary ---------------------------------------------------------------------------------------------------------------


def test_data_flow_summary_matches_golden_and_changes_with_the_profile():
    expected = read(FIXTURES / "data_flow_summary.expected.md")
    assert expected == SYNTHETIC_NOTICE + "\n\n" + render_data_flow_summary(schema(), gov.PUBLIC_PROFILE, DEFAULT_SETTINGS)
    assert render_data_flow_summary(schema(), gov.INSTITUTION_PROFILE, DEFAULT_SETTINGS) != render_data_flow_summary(
        schema(), gov.PUBLIC_PROFILE, DEFAULT_SETTINGS
    )


def test_data_flow_summary_is_rendered_from_the_schema_not_typed():
    changed = copy.deepcopy(schema())
    changed["properties"]["data_class"]["enum"] = ["C0", "C1"]
    assert render_data_flow_summary(changed) != render_data_flow_summary(schema())


# ---- A10 changes -------------------------------------------------------------------------------------------------------------------------


def test_seven_change_requests_and_six_are_lintable():
    assert [c.cr_id for c in CHANGE_REQUESTS] == ["CR%d" % i for i in range(1, 8)]
    assert sum(c.lintable for c in CHANGE_REQUESTS) == 6 and not CHANGE_REQUESTS[5].lintable  # CR6 (keyed hashes) cannot be seen in text


def test_lint_finds_each_problem_in_the_before_ddl_and_nothing_in_the_after_ddl():
    before = lint_ddl(read(FIXTURES / "a10_reduced_before.synthetic.sql"))
    assert {f.cr_id for f in before} == {"CR1", "CR2", "CR3", "CR4", "CR5", "CR7"}
    assert [f.line for f in before] == sorted(f.line for f in before)
    assert lint_ddl(read(FIXTURES / "a10_reduced_after.synthetic.sql"), purge_covered=frozenset({"case_record.label"})) == []
    assert {f.cr_id for f in lint_ddl(read(FIXTURES / "a10_reduced_after.synthetic.sql"))} == {"CR5"}  # the label is content until the purge covers it
