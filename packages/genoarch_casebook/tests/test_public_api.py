"""Tests of the public surface: every exported name resolves and is documented, the output models are closed and round-trip the outputs."""

from __future__ import annotations

import inspect

import genoarch_casebook as package
import pytest
from genoarch_casebook import (
    A10_COLUMN,
    FORBIDDEN_KEYS,
    TEMPLATES,
    BuildReport,
    ChainIssue,
    LimitsInput,
    LimitsTemplates,
    LookupTexts,
    PlainCard,
    RecordResult,
    S5cOutput,
    S8iSummary,
    S17Fixed,
    S17fOutput,
    StatusSource,
    __version__,
    forbidden_key_paths,
)
from genoarch_casebook.worked_example import KNOWLEDGE_ASOF, build_8i, ledger_pin, load_17f, run_5c, run_17f
from pydantic import ValidationError

from .helpers import add_hypothesis, new_ledger


def test_every_exported_name_resolves_and_every_function_and_class_has_a_docstring():
    undocumented = []
    for name in package.__all__:
        value = getattr(package, name)  # raises AttributeError when an exported name is missing
        if (inspect.isfunction(value) or inspect.isclass(value)) and not (inspect.getdoc(value) or "").strip():
            undocumented.append(name)
    assert undocumented == [] and __version__ == "0.1.0" and len(package.__all__) == len(set(package.__all__))


def test_the_forbidden_names_of_spec_section_2_cannot_exist_in_any_output():
    for name in ("diagnosis", "dose", "route", "eligibility", "recommendation", "name", "contact"):
        assert name in FORBIDDEN_KEYS
    outputs = [*run_5c(), *run_17f().values()]
    assert all(forbidden_key_paths(output) == [] for output in outputs)
    for model in (S5cOutput, S17fOutput, S8iSummary):
        assert not set(model.model_fields) & FORBIDDEN_KEYS


def test_a10_column_covers_the_reasons_of_the_message_table():
    assert {template.a10 for template in TEMPLATES.values()} <= set(A10_COLUMN) and "none" in A10_COLUMN


def test_output_models_round_trip_every_output_and_are_closed():
    for output in run_5c():
        assert S5cOutput.model_validate(output).model_dump(mode="json", exclude_unset=True) == output
        with pytest.raises(ValidationError):
            S5cOutput.model_validate(dict(output, diagnosis="x"))
    for output in run_17f().values():
        assert S17fOutput.model_validate(output).model_dump(mode="json") == output
        with pytest.raises(ValidationError):
            S17fOutput.model_validate(dict(output, recommendation="x"))
    from genoarch_casebook import summarize

    summary = summarize(build_8i().entries, ledger_pin=ledger_pin(), knowledge_asof=KNOWLEDGE_ASOF)
    assert S8iSummary.model_validate(summary).model_dump(mode="json") == summary
    with pytest.raises(ValidationError):
        S8iSummary.model_validate(dict(summary, rate=0.5))  # the summary has no rate field


def test_limits_input_models_are_closed_and_round_trip():
    inp = load_17f()
    assert LimitsInput.model_validate(inp.model_dump()) == inp
    assert isinstance(inp.templates, LimitsTemplates) and isinstance(inp.templates.s17_fixed, S17Fixed) and isinstance(inp.cards[0].plain, PlainCard)
    with pytest.raises(ValidationError):
        PlainCard.model_validate(dict(inp.cards[0].plain.model_dump(), extra_field="x"))
    with pytest.raises(ValidationError):
        S17Fixed.model_validate({"no_dx": "a", "reading_negative": "b"})  # a statement is missing
    with pytest.raises(ValidationError):
        LookupTexts.model_validate({"lookup_header": "x", "few_rows": "y"})


def test_record_result_chain_issue_and_build_report_shapes():
    ledger = new_ledger()
    entry = add_hypothesis(ledger)
    ok = RecordResult(entry, None)
    assert ok.ok is True and RecordResult(None, {"status": "ABSTAINED"}).ok is False
    issue = ChainIssue("HASH_MISMATCH", 1, "message")
    assert (issue.code, issue.seq) == ("HASH_MISMATCH", 1)
    assert {"index", "n_rows", "n_cases", "n_without_usable_term", "n_terms_dropped", "dropped_field_counts"} <= set(BuildReport.__dataclass_fields__)


def test_a_status_source_is_any_callable_that_takes_one_reference():
    assert callable(StatusSource) or inspect.isclass(StatusSource)
    parameters = list(inspect.signature(StatusSource.__call__).parameters)
    assert parameters == ["self", "source"]  # one public identifier and nothing from the case


def test_helper_functions_sha256_text_hex_entry_to_body_and_normalise():
    import hashlib

    from genoarch_casebook.entries import entry_to_body, parse_entry, sha256_text_hex
    from genoarch_casebook.lint import normalise

    assert sha256_text_hex("ab") == hashlib.sha256(b"ab").hexdigest()
    entry = add_hypothesis(new_ledger())
    assert entry_to_body(parse_entry(entry)) == entry and "supersedes" not in entry_to_body(parse_entry(entry))  # optional nulls are left out
    assert normalise("\uff21\uff22\u200bC d") == "abc d"  # full-width letters fold to ASCII, zero-width characters go, case is lowered
