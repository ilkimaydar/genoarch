"""The closed vocabularies: IMP03 licence names, SL06 codes, verdict order and the revision check."""
import ast
from pathlib import Path

import pytest
from genoarch_models import ReasonCode, ResponseStatus, RuleCode, Verdict
from genoarch_models.vocab import (
    ABSTENTION_STATUSES,
    BLOCKING_RULES,
    FORBIDDEN_REVISIONS,
    GATING_RULES,
    NC_QUALIFYING_ORG_TYPES,
    PROPOSED_ACTIONS,
    PROPOSED_REASON_CODES,
    RESTRICTED_CLASSES,
    SL06_ACTIONS,
    SL06_REASON_CODES,
    ActionName,
    CommercialUse,
    Cost,
    LicenceClass,
    MayCall,
    OrgType,
    revision_problem,
)

IMP03_LICENCE_CLASSES = [
    "OPEN_CC0", "OPEN_CC_BY", "OPEN_ATTRIBUTION_OTHER", "OPEN_SHAREALIKE", "NONCOMMERCIAL_ONLY", "ACADEMIC_ONLY", "RESTRICTED_DUA", "PAID", "UNKNOWN",
]
# IMP03's module ships in this repository as the sibling package genoarch_resources; it is read by a path relative to this file, so no machine path is needed
IMP03_ENUMS = Path(__file__).resolve().parents[2] / "genoarch_resources" / "genoarch_resources" / "enums.py"


def test_licence_classes_use_the_imp03_names_and_values():
    assert [member.name for member in LicenceClass] == IMP03_LICENCE_CLASSES
    assert [member.value for member in LicenceClass] == IMP03_LICENCE_CLASSES


def test_cost_and_commercial_use_vocabularies():
    assert {member.value for member in Cost} == {"FREE", "FREE_REGISTRATION", "FREE_ACADEMIC", "PAID", "UNKNOWN"}
    assert {member.value for member in CommercialUse} == {"YES", "NO", "NEEDS_LICENCE", "UNKNOWN"}


@pytest.mark.skipif(not IMP03_ENUMS.is_file(), reason="the sibling package genoarch_resources is not in this checkout, so its enums.py cannot be read")
def test_licence_classes_agree_with_the_imp03_source_when_it_is_present():
    tree = ast.parse(IMP03_ENUMS.read_text(encoding="utf-8"))
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name in ("LicenceClass", "Cost", "CommercialUse"):
            found[node.name] = [t.id for stmt in node.body if isinstance(stmt, ast.Assign) for t in stmt.targets if isinstance(t, ast.Name)]
    assert found["LicenceClass"] == IMP03_LICENCE_CLASSES
    assert found["Cost"] == [member.name for member in Cost]
    assert found["CommercialUse"] == [member.name for member in CommercialUse]


@pytest.mark.parametrize(
    "klass,letter",
    [("OPEN_CC0", "A"), ("OPEN_CC_BY", "B"), ("OPEN_ATTRIBUTION_OTHER", "B"), ("OPEN_SHAREALIKE", "C"), ("NONCOMMERCIAL_ONLY", "D"),
     ("ACADEMIC_ONLY", "D"), ("RESTRICTED_DUA", "D"), ("PAID", "D"), ("UNKNOWN", "U")],
)
def test_platform_class_letters(klass, letter):
    assert LicenceClass(klass).platform_class == letter


def test_restricted_classes_are_the_ones_that_limit_who_may_use_the_material():
    expected = {LicenceClass.NONCOMMERCIAL_ONLY, LicenceClass.ACADEMIC_ONLY, LicenceClass.RESTRICTED_DUA, LicenceClass.PAID, LicenceClass.UNKNOWN}
    assert RESTRICTED_CLASSES == expected


def test_verdict_rank_orders_allow_below_deny():
    ranks = [Verdict.ALLOW.rank, Verdict.CONDITIONAL.rank, Verdict.NEEDS_HUMAN.rank, Verdict.DENY.rank]
    assert ranks == sorted(ranks) and len(set(ranks)) == 4


def test_every_rule_is_blocking_gating_or_a_use_rule():
    use_rules = {RuleCode.NO_CLINICAL, RuleCode.NO_ML_TRAINING_ON_OUTPUT, RuleCode.NO_CACHE_OUTPUT, RuleCode.NO_DOCKING_FEED}
    assert set(RuleCode) == set(BLOCKING_RULES) | set(GATING_RULES) | use_rules
    assert not set(BLOCKING_RULES) & set(GATING_RULES)


def test_sl06_reason_codes_are_in_the_imp01_list_and_the_rest_are_proposals():
    from genoarch_schema.runs import SL06_DENY_REASONS

    assert {code.value for code in SL06_REASON_CODES} <= set(SL06_DENY_REASONS)
    assert PROPOSED_REASON_CODES == set(ReasonCode) - SL06_REASON_CODES - {ReasonCode.OK}
    assert ReasonCode.MODEL_UNAVAILABLE in PROPOSED_REASON_CODES


def test_sl06_actions_are_in_the_imp01_known_list_and_the_rest_are_proposals():
    from genoarch_schema.stage import KNOWN_RESOLVE_ACTIONS

    assert {action.value for action in SL06_ACTIONS} <= set(KNOWN_RESOLVE_ACTIONS)
    assert PROPOSED_ACTIONS == set(ActionName) - SL06_ACTIONS
    assert not {action.value for action in PROPOSED_ACTIONS} & set(KNOWN_RESOLVE_ACTIONS)


def test_abstention_statuses_are_the_three_of_the_brief():
    assert set(ABSTENTION_STATUSES) == {ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE, ResponseStatus.BLOCKED_BY_LICENCE, ResponseStatus.NEEDS_USER_KEY}
    assert ResponseStatus.OK not in ABSTENTION_STATUSES


def test_enum_str_is_the_value_on_every_python_version():
    assert str(Verdict.DENY) == "deny" and str(MayCall.UNVERIFIED) == "UNVERIFIED" and str(LicenceClass.PAID) == "PAID"


def test_non_commercial_organisation_types():
    assert NC_QUALIFYING_ORG_TYPES == {OrgType.ACADEMIC, OrgType.NONPROFIT, OrgType.GOVERNMENT}


@pytest.mark.parametrize("label", sorted(FORBIDDEN_REVISIONS) + ["MAIN", " main ", "origin/main", "refs/heads/dev", "Latest"])
def test_revision_problem_refuses_branch_names_and_floating_labels(label):
    assert revision_problem(label) is not None


@pytest.mark.parametrize("label", ["0" * 40, "a" * 40, "r1.10", "Zenodo record 10813168 (v3)", "synthetic-model-id-0", "v2.1.0"])
def test_revision_problem_accepts_pins(label):
    assert revision_problem(label) is None


def test_revision_problem_refuses_empty():
    assert revision_problem("   ") is not None
