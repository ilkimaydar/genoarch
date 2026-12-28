"""VER12-016: a refused input names the place and the kind of problem and never repeats the value, on the library path too. SYNTHETIC data only."""

import pytest
from genoarch_mito_validity import GeneRef, MtCall, S4aInput, S4cInput, S4dInput, Target
from pydantic import ValidationError

from ._helpers import sb3_4a_fields

SENTINEL = "LEAKCHECK 77"  # the space makes it fail every short-name rule, and a number field refuses it as text

BUILDS = {
    "4a case_id": lambda: S4aInput(**sb3_4a_fields(case_id=SENTINEL)),
    "4a hf given as text": lambda: MtCall(pos=5, ref="A", alt="G", hf=SENTINEL),
    "4a tissue": lambda: MtCall(pos=5, ref="A", alt="G", tissue=SENTINEL),
    "4c gene": lambda: GeneRef(hgnc=SENTINEL),
    "4c as_of": lambda: S4cInput(genes=(GeneRef(hgnc="GENE_A"),), as_of=SENTINEL),
    "4d case_id": lambda: S4dInput(case_id=SENTINEL, targets=(Target(gene="GENE_A"),)),
    "4d target gene": lambda: Target(gene=SENTINEL),
    "4d as_of": lambda: S4dInput(case_id="syn_case_0001", as_of=SENTINEL, targets=(Target(gene="GENE_A"),)),
}


@pytest.mark.parametrize("name", sorted(BUILDS))
def test_a_refused_input_never_repeats_the_value(name):
    with pytest.raises(ValidationError) as caught:
        BUILDS[name]()
    for text in (str(caught.value), repr(caught.value)):
        assert "LEAKCHECK" not in text and "input_value" not in text
    assert caught.value.error_count() >= 1  # still refused, and still a ValidationError for callers that catch it
