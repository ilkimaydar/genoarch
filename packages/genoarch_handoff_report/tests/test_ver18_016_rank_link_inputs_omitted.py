"""VER18-016: with `inputs` omitted, `rank_link` joins on the gene symbol alone; the variant is compared only when the S07 input candidates are given.

The docstring and the README used to say that the join is on the gene symbol and the variant key. That is true only with `inputs`. This file pins both halves
on the synthetic worked example, where each hypothesis has its own gene: a candidate whose S07 variant belongs to another hypothesis is linked without
`inputs` (the variant is never read) and refused with them.
"""

from __future__ import annotations

import copy

import pytest
from genoarch_handoff_report import HandoffRefusal, rank_link
from genoarch_omics.models import Candidate
from genoarch_omics.outputs import S07Output
from genoarch_reconcile.models_s05 import S05Output
from handoff_helpers import example_input


def parts():
    data = example_input()
    return data, S05Output.model_validate(data["s05_output"]).hypotheses, S07Output.model_validate(data["s07_output"]).candidates


def test_without_inputs_the_variant_is_not_compared():
    _, hypotheses, candidates = parts()
    assert rank_link(candidates, hypotheses) == {"c1": 1, "c2": 2, "c3": 3}  # no inputs: no variant is read, the gene symbol decides


def test_with_inputs_a_variant_that_belongs_to_another_hypothesis_is_refused():
    data, hypotheses, candidates = parts()
    inputs = [Candidate.model_validate(c) for c in data["s07_candidates_in"]]
    assert rank_link(candidates, hypotheses, inputs=inputs) == {"c1": 1, "c2": 2, "c3": 3}
    swapped = copy.deepcopy(data["s07_candidates_in"])
    swapped[0]["variant"] = swapped[1]["variant"]
    with pytest.raises(HandoffRefusal) as caught:
        rank_link(candidates, hypotheses, inputs=[Candidate.model_validate(c) for c in swapped])
    assert caught.value.code == "HR-RANK-LINK"


def test_the_docstring_and_the_readme_say_gene_alone_when_inputs_are_omitted():
    from pathlib import Path

    assert "gene symbol alone" in (rank_link.__doc__ or "")
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert "gene alone" in readme
