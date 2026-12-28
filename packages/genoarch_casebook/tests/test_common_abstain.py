"""Tests of the shared building blocks (common.py, errors.py) and of the eight abstentions (abstain.py)."""

from __future__ import annotations

import pytest
from genoarch_casebook import (
    RESOLVES_NEW,
    RESOLVES_REUSED,
    RESOLVES_WITH,
    TEMPLATES,
    CasebookError,
    LedgerRefused,
    Pin,
    RuleViolation,
    SX3Abstention,
    assert_no_forbidden_keys,
    forbidden_key_paths,
    is_iso_date,
    lint_families,
    make_abstention,
    message_rows,
    object_hash,
    output_hash_of,
    pins_to_pinrefs,
    template_matches,
    text_hash,
    verify_output_hash,
)
from genoarch_casebook.common import StrictModel, check_date, is_hash, is_token
from genoarch_schema import canonical_json
from genoarch_schema.stage import KNOWN_RESOLVE_ACTIONS
from pydantic import ValidationError

from .helpers import refused

# ---------------------------------------------------------------- errors


def test_error_classes_relate_as_documented():
    assert issubclass(RuleViolation, CasebookError) and issubclass(RuleViolation, ValueError)
    assert issubclass(LedgerRefused, RuleViolation)
    error = RuleViolation("X-01", "text", "field.path")
    assert error.rule_id == "X-01" and error.path == "field.path"
    assert "X-01" in str(error) and "field.path" in str(error)


# ---------------------------------------------------------------- dates, hashes, tokens


@pytest.mark.parametrize("text", ["2026-12-25", "2024-02-29", "1999-01-01"])
def test_is_iso_date_accepts_real_dates(text):
    assert is_iso_date(text) and check_date(text) == text


@pytest.mark.parametrize("text", ["2026-13-01", "2025-02-29", "2026-1-1", "20261225", "2026-12-25T00:00:00Z", "", None, 20261225])
def test_is_iso_date_refuses_the_rest(text):
    assert not is_iso_date(text)


def test_check_date_negative_rule_c01():
    with refused("C-01"):
        check_date("2026-02-30", "recorded_at")


def test_is_hash_and_is_token():
    assert is_hash("sha256:" + "0" * 64) and not is_hash("0" * 64) and not is_hash("sha256:" + "A" * 64) and not is_hash("sha256:" + "0" * 63)
    assert is_token("SYN:0011") and is_token("NCT00000000") and is_token("SYN-APPL-0018")
    assert not is_token("has space") and not is_token("a|b") and not is_token("") and not is_token("x" * 129) and not is_token(5)


def test_object_hash_is_canonical_and_prefixed():
    assert object_hash({"b": 1, "a": 2}) == object_hash({"a": 2, "b": 1})
    assert object_hash({"a": 1.0}) == object_hash({"a": 1})  # the platform rule: 1.0 and 1 are one value
    assert object_hash({"a": 1}).startswith("sha256:") and len(object_hash({"a": 1})) == 7 + 64
    assert canonical_json({"a": 1}) == '{"a":1}'


def test_text_hash_is_plain_sha256_of_utf8():
    import hashlib

    assert text_hash("ab") == "sha256:" + hashlib.sha256(b"ab").hexdigest()
    assert text_hash("\u00e9") == "sha256:" + hashlib.sha256("\u00e9".encode()).hexdigest()


def test_output_hash_ignores_hash_and_label_fields_and_verifies():
    body = {"status": "ANSWERED", "rows": [1, 2]}
    stamped = dict(body, output_hash=output_hash_of(body), _label="SYNTHETIC, not a real person")
    assert output_hash_of(stamped) == stamped["output_hash"]
    assert verify_output_hash(stamped)
    assert not verify_output_hash(dict(stamped, status="ABSTAINED"))
    assert not verify_output_hash(body)


# ---------------------------------------------------------------- forbidden keys


def test_forbidden_key_paths_finds_nested_keys_in_lists():
    tree = {"rows": [{"ok": 1, "Diagnosis": "x"}, {"deep": {"dose": 1}}], "name": "n"}
    paths = forbidden_key_paths(tree)
    assert "$.rows[0].Diagnosis" in paths and "$.rows[1].deep.dose" in paths and "$.name" in paths


def test_assert_no_forbidden_keys_negative_rule_c02_names_path_not_value():
    with refused("C-02") as info:
        assert_no_forbidden_keys({"rows": [{"recommendation": "SECRET-VALUE-123"}]})
    assert "SECRET-VALUE-123" not in str(info.value) and "rows[0].recommendation" in str(info.value)
    assert_no_forbidden_keys({"rows": [{"recommended_by": "no"}]})  # a similar name is not the key


# ---------------------------------------------------------------- Pin


def test_pin_valid_and_bridges_to_pinref():
    pin = Pin(resource_id="synthetic_corpus", release_id="SYN-0.0.1", released_at="2026-01-01", date_quality="release", sha256="sha256:" + "ab" * 32)
    ref = pin.to_pinref(3)
    assert (ref.pin_id, ref.resource_id, ref.version_label, ref.sha256) == (3, "synthetic_corpus", "SYN-0.0.1", "ab" * 32)
    assert [item.pin_id for item in pins_to_pinrefs([pin, pin])] == [1, 2]


def test_pin_negative_rules_c01_c03_c04():
    base = {"resource_id": "r", "release_id": "v", "released_at": "2026-01-01", "date_quality": "release"}
    with refused("C-01"):
        Pin(**dict(base, released_at="2026-13-45"))
    with refused("C-03"):
        Pin(**dict(base, date_quality="guessed"))
    with refused("C-04"):
        Pin(**dict(base, sha256="abc"))
    with pytest.raises(ValidationError):
        Pin(**dict(base, extra_field=1))  # closed model


def test_strict_models_are_frozen_and_hide_input():
    class Probe(StrictModel):
        value: int

    probe = Probe(value=1)
    with pytest.raises(ValidationError):
        probe.value = 2  # type: ignore[misc]
    with pytest.raises(ValidationError) as info:
        Probe(value="PRIVATE-TEXT")  # type: ignore[arg-type]
    assert "PRIVATE-TEXT" not in str(info.value)
    assert probe.to_json_dict() == {"value": 1}


# ---------------------------------------------------------------- abstentions (spec section 5)

REASONS = (
    "phenotype_nonspecific",
    "corpus_pin_missing",
    "no_case_above_floor",
    "card_missing",
    "lint_refused",
    "dossier_unverified",
    "candidate_unconfirmed",
    "outcome_not_reported",
)
FILLS = {"no_case_above_floor": {"release": "SYN-0.0.1"}, "card_missing": {"n": 3}, "candidate_unconfirmed": {"n": 2}, "outcome_not_reported": {"n": 4}}


def test_there_are_exactly_eight_reasons_with_a_row_each():
    assert tuple(TEMPLATES) == REASONS
    assert [row["reason"] for row in message_rows()] == list(REASONS)
    assert {row["row"] for row in message_rows()} == {"5c", "17f", "8i"}


def test_resolves_with_lists_follow_spec_section_5():
    assert RESOLVES_NEW == ("pin_corpus", "card_added", "dossier_hash", "person_confirm")
    assert RESOLVES_REUSED == ("extra_hpo_terms", "report_template_issue", "enter_outcome")
    assert RESOLVES_WITH == RESOLVES_REUSED + RESOLVES_NEW
    assert set(RESOLVES_WITH) <= set(KNOWN_RESOLVE_ACTIONS)  # the schema package already lists the members
    assert {template.resolves_with for template in TEMPLATES.values()} <= set(RESOLVES_WITH)


@pytest.mark.parametrize("reason", REASONS)
def test_make_abstention_builds_each_row_and_its_texts_pass_the_wording_lint(reason):
    item = make_abstention(reason, {"n": 3}, **FILLS.get(reason, {}))
    assert item.reason == reason and item.resolves_with == TEMPLATES[reason].resolves_with
    assert template_matches(TEMPLATES[reason].detail, item.detail) and template_matches(TEMPLATES[reason].next_action, item.next_action)
    assert lint_families(item.detail) == [] and lint_families(item.next_action) == []  # X9: every fixed text passes the shared lint stand-in
    assert item.next_action.endswith("Research use only.") or "Research use only; not a treatment recommendation." in item.next_action
    assert item.model_dump(mode="json")["statistic"] == {"n": 3.0}


def test_a10_column_and_platform_bridge():
    assert {r: t.a10 for r, t in TEMPLATES.items()} == {
        "phenotype_nonspecific": "input_out_of_domain",
        "corpus_pin_missing": "input_out_of_domain",
        "no_case_above_floor": "no_evidence_found",
        "card_missing": "none",
        "lint_refused": "none",
        "dossier_unverified": "input_out_of_domain",
        "candidate_unconfirmed": "no_evidence_found",
        "outcome_not_reported": "no_evidence_found",
    }
    bridged = make_abstention("corpus_pin_missing").to_platform()
    assert bridged is not None and bridged.code == "corpus_pin_missing" and bridged.reason.value == "input_out_of_domain"
    assert bridged.resolves_with[0].action == "pin_corpus"
    assert make_abstention("card_missing", n=2).to_platform() is None  # A10 `none`: a refused page is no stage abstention
    assert make_abstention("lint_refused").to_platform() is None


def test_abstention_negative_rules_ab01_to_ab05():
    good = make_abstention("corpus_pin_missing").model_dump()
    with refused("AB-01"):
        SX3Abstention(**dict(good, reason="made_up_reason"))
    with refused("AB-01"):
        make_abstention("made_up_reason")
    with refused("AB-02"):
        SX3Abstention(**dict(good, resolves_with="extra_hpo_terms"))
    with refused("AB-03"):
        SX3Abstention(**dict(good, detail="No corpus."))
    with refused("AB-04"):
        SX3Abstention(**dict(good, next_action="Do something else."))
    with refused("AB-05"):
        make_abstention("no_case_above_floor")  # the {release} placeholder is not given


def test_template_matches_requires_the_whole_text():
    assert template_matches("{n} things happened.", "3 things happened.")
    assert not template_matches("{n} things happened.", "3 things happened. And more.")
    assert not template_matches("{n} things happened.", " things happened.")
