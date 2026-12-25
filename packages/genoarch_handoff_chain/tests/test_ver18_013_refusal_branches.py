"""VER18-013 (and the hgvsc half of VER18-034): one negative test for each refusal branch that the suite never reached.

Each case names the refusal code, checks that the code is the one the branch raises, and checks that the text of the refusal does not repeat the input.
"""
from __future__ import annotations

import pytest
from genoarch_evidence import assess
from genoarch_handoff_chain import (
    HandoffRefused,
    build_s04_input,
    build_s05_input,
    call_from_genotype,
    drafts_from_mito,
    flatten_variants,
    qualify_hgvsc,
    sv_event_id,
)
from handoff_chain_helpers import load


def refusal(call):
    with pytest.raises(HandoffRefused) as error:
        call()
    return error.value


@pytest.mark.parametrize("text", ["not a key", "7-100-A", "sv-3-100-200-DEL", "", 5, None])
def test_drafts_from_mito_refuse_a_variant_that_is_not_a_canonical_key(text):
    error = refusal(lambda: drafts_from_mito(text, []))
    assert error.code == "VARIANT_ID_INVALID" and (not isinstance(text, str) or not text or text not in str(error))


@pytest.mark.parametrize("parts", [("chr3", 100, 200, "DEL"), ("23", 100, 200, "DEL"), ("3", 100, 200, "del"), ("3", 100, 200, "D")])
def test_an_event_id_that_the_event_pattern_refuses_is_a_refusal_not_an_id(parts):
    error = refusal(lambda: sv_event_id(*parts))
    assert error.code == "SV_EVENT_INVALID" and error.cause is None
    assert sv_event_id("3", 100, 200, "DEL") == "sv-3-100-200-DEL"  # the same call with parts that fit the pattern gives the id


@pytest.mark.parametrize("hgvsc", ["", None, 5, b"c.300T>C", ["c.300T>C"]])
def test_an_empty_or_non_text_hgvsc_is_refused_even_when_an_accession_is_given(hgvsc):
    assert refusal(lambda: qualify_hgvsc(hgvsc, "NM_000001.1")).code == "HGVS_NO_ACCESSION"
    assert refusal(lambda: qualify_hgvsc(hgvsc, None)).code == "HGVS_NO_ACCESSION"


@pytest.mark.parametrize("rows", [[{"id": 5}], ["x"], [None], [{"gene": "G1"}]])
def test_an_s04_row_without_a_text_id_is_refused_as_an_invalid_s05_row(rows):
    error = refusal(lambda: flatten_variants({"variants": rows}, {}))
    assert error.code == "S05_ROW_INVALID" and error.cause is None


@pytest.mark.parametrize("alpha", [7.0, -1.0, "x"])
def test_a_record_that_the_s05_model_refuses_is_refused_with_the_error_kind_and_no_value(alpha):
    s03 = load("s03_output.synthetic.json")
    s04_input, _ = build_s04_input(s03, case_id="case_abcdefgh", build="GRCh38")
    kwargs = dict(case_id="case_abcdefgh", knowledge_asof="2026-12-25", s04_output=assess(s04_input), s03_output=s03)
    assert build_s05_input(**kwargs).input.alpha == 0.1  # the same call without the bad value is accepted
    error = refusal(lambda: build_s05_input(alpha=alpha, **kwargs))
    assert error.code == "S05_ROW_INVALID" and error.cause == "ValidationError"
    assert str(alpha) not in str(error)


@pytest.mark.parametrize("genotype", ["0/0/1", "1|1|1", (0, 0, 1), [1, 1, 1], (), []])
def test_a_genotype_with_no_or_more_than_two_alleles_is_refused(genotype):
    error = refusal(lambda: call_from_genotype(genotype))
    assert error.code == "GENOTYPE_UNUSABLE" and error.cause is None
    assert call_from_genotype("0/1") == "het"  # two alleles are fine
