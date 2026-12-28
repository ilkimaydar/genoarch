"""The gene allow-list guard: tokens off the list become HOLD_SCHEMA with field paths only, and a listed case is triaged as before."""
import pytest
from genoarch_intake import triage
from genoarch_intake_ext import GeneAllowList, guarded_triage, screen_genes
from genoarch_schema import canonical_json
from pydantic import ValidationError

from ._helpers import example_models

ALLOW = GeneAllowList.from_symbols("synthetic-genes-1", ["GENEB", "GENEA", "GENEA"])


def test_the_list_is_sorted_and_distinct_and_matches_exactly():
    assert ALLOW.symbols == ("GENEA", "GENEB")
    assert ALLOW.allows("GENEA") and not ALLOW.allows("genea") and not ALLOW.allows("GENEAB")


def test_a_snapshot_id_outside_the_pattern_is_refused():
    with pytest.raises(ValidationError):
        GeneAllowList.from_symbols("x y", ["GENEA"])


def test_only_the_tokens_off_the_list_are_named_by_path():
    _case, intake, _result = example_models()
    assert screen_genes(intake, ALLOW) == ["intake.prior_variants.2.gene"]
    assert screen_genes(intake, GeneAllowList.from_symbols("synthetic-genes-2", ["GENEA", "GENEB", "GENEC"])) == []


def test_no_intake_has_nothing_to_screen():
    assert screen_genes(None, ALLOW) == []


def test_a_token_off_the_list_holds_the_case_with_paths_only_and_no_value():
    case, intake, _result = example_models()
    result = guarded_triage(case, intake, ALLOW)
    assert result.verdict == "HOLD" and result.abstention is not None and result.abstention.code == "HOLD_SCHEMA"
    assert result.abstention.fields == ["intake.prior_variants.2.gene"]
    assert (result.case_id, result.spec_hash, result.intake_hash, result.f1_case_ref) == (None, None, None, None)
    assert "GENEC" not in canonical_json(result) and result.requests == [] and result.checklist == []


def test_a_listed_case_gives_the_same_bytes_as_the_plain_triage():
    case, intake, _result = example_models()
    wide = GeneAllowList.from_symbols("synthetic-genes-2", ["GENEA", "GENEB", "GENEC"])
    assert canonical_json(guarded_triage(case, intake, wide)) == canonical_json(triage(case, intake))


def test_a_case_without_an_intake_is_triaged_as_before():
    case, _intake, _result = example_models()
    assert canonical_json(guarded_triage(case, None, ALLOW)) == canonical_json(triage(case, None))


def test_the_paths_are_capped_like_the_shipped_hold_schema():
    case, intake, _result = example_models()
    assert len(guarded_triage(case, intake, GeneAllowList.from_symbols("synthetic-genes-3", [])).abstention.fields) == 3
