"""Schema versions and shared vocabularies across the packages (INT01, cross-module check).

Where two packages state the same thing it must be the same thing. Where they do not, the difference is pinned here, so that closing it
(or widening it) is a visible change. The disagreements found are listed in docs/impl/INT01/INTEGRATION_REPORT.md.
"""
from __future__ import annotations

import json
import re
from enum import Enum

import pytest
from int01_support import FIXTURES, ROOT

pytest.importorskip("pydantic")

from genoarch_dag import enums as dag_enums  # noqa: E402
from genoarch_dossier import constants as dossier_constants  # noqa: E402
from genoarch_schema import case as schema_case  # noqa: E402
from genoarch_schema import governance as schema_governance  # noqa: E402
from genoarch_schema import intake as schema_intake  # noqa: E402
from genoarch_schema import runs as schema_runs  # noqa: E402
from genoarch_schema import stage as schema_stage  # noqa: E402


def values(enum: type[Enum]) -> set[str]:
    return {member.value for member in enum}


@pytest.mark.parametrize(
    ("schema_enum", "dag_enum"),
    [
        (schema_runs.StageStatus, dag_enums.StageStatus),
        (schema_runs.RunStatus, dag_enums.RunStatus),
        (schema_stage.DeterminismClass, dag_enums.DeterminismClass),
        (schema_runs.FailureClass, dag_enums.FailureClass),
        (schema_runs.Placement, dag_enums.Placement),
    ],
)
def test_the_schema_package_and_the_workflow_engine_use_the_same_run_vocabulary(schema_enum, dag_enum):
    assert values(schema_enum) == values(dag_enum)


def test_the_abstention_reasons_differ_by_exactly_one_value():
    """Known gap (IMP02 report, mapping table): the schema package has ``evidence_conflict``; the engine does not."""
    assert values(schema_stage.AbstentionReason) - values(dag_enums.AbstentionReason) == {"evidence_conflict"}
    assert values(dag_enums.AbstentionReason) - values(schema_stage.AbstentionReason) == set()


def test_the_dossier_status_map_covers_every_stage_status_of_the_schema_package():
    assert set(dossier_constants.UPSTREAM_STATUS) == values(schema_runs.StageStatus)
    assert set(dossier_constants.UPSTREAM_STATUS.values()) <= set(dossier_constants.STATUSES)


def test_the_intake_schema_version_and_the_ruleset_version_agree_between_the_page_and_the_schema_package():
    page = json.loads((FIXTURES / "golden_complete.synthetic.json").read_text(encoding="utf-8"))
    assert page["case_intake"]["schema_version"] == schema_intake.INTAKE_SCHEMA_VERSION == "1.0"
    js = (ROOT / "web" / "js" / "intake_rules.js").read_text(encoding="utf-8")
    assert re.search(r"RULESET_VERSION\s*=\s*['\"]" + re.escape(schema_intake.RULESET_VERSION) + r"['\"]", js)
    for example in ("complete", "hold", "incomplete", "schema_violation"):
        out = json.loads((FIXTURES / "s19" / f"example_{example}.output.json").read_text(encoding="utf-8"))
        assert out["ruleset_version"] == schema_intake.RULESET_VERSION
        assert out["schema_version"] == schema_intake.INTAKE_SCHEMA_VERSION


def test_the_case_spec_version_differs_between_the_page_and_the_schema_package():
    """Known gap 1 (pinned): the page writes the S19 reference CaseSpec 1.0; the schema package holds CaseSpec 2.0. A converter is needed."""
    page = json.loads((FIXTURES / "golden_complete.synthetic.json").read_text(encoding="utf-8"))
    assert page["case_spec"]["schema_version"] == "1.0"
    assert schema_case.CASE_SPEC_SCHEMA_VERSION == "2.0"
    page_schema = json.loads((ROOT / "web" / "data" / "case_intake.schema.json").read_text(encoding="utf-8"))
    assert page_schema["$defs"]["CaseSpecLite"]["properties"]["schema_version"] == {"const": "1.0"}


def test_the_page_file_names_its_own_version():
    page_schema = json.loads((ROOT / "web" / "data" / "case_intake.schema.json").read_text(encoding="utf-8"))
    assert page_schema["properties"]["file_type"] == {"const": "genoarch.case_intake"}
    assert page_schema["properties"]["file_version"] == {"const": "1.0"}


def test_the_governance_record_version_is_stated_once():
    assert schema_governance.SCHEMA_VERSION == "cgr/1.0"
