"""INT09: the output of the real S05 package goes through the S07 package's candidate mapper (hand-off S05 to S07).

IMP37 (genoarch_omics) wrote a reduced local model of the S05 output (`S05Ranked`) because no S05 package existed. IMP27 (genoarch_reconcile) now exists.
These tests run the real S05 on its shipped synthetic example and give the real output object to `candidates_from_s05`, which reads attributes only.
All data is SYNTHETIC; nothing here touches the network. Research use only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
for _name in ("genoarch_reconcile", "genoarch_omics", "genoarch_schema", "genoarch_phenotyping", "genoarch_interop", "genoarch_prov", "genoarch_dag",
              "genoarch_resources", "genoarch_qa"):
    _path = str(PACKAGES / _name)
    if _path not in sys.path:
        sys.path.append(_path)
if str(ROOT / "core") not in sys.path:
    sys.path.append(str(ROOT / "core"))

from genoarch_omics.shims import S05Ranked, candidates_from_s05  # noqa: E402
from genoarch_reconcile import CalibrationCertificate, S05Input, S05Resources, reconcile  # noqa: E402
from pydantic import ValidationError  # noqa: E402

EXAMPLES = PACKAGES / "genoarch_reconcile" / "examples"


def _example(name: str) -> dict:
    doc = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    doc.pop("_label", None)
    return doc


@pytest.fixture(scope="module")
def real_output():
    result = reconcile(S05Input(**_example("s05_answered.input.json")), S05Resources(**_example("s05_resources.synthetic.json")),
                       CalibrationCertificate(**_example("s05_certificate.synthetic.json")))
    return result.output


def test_the_real_s05_output_goes_through_the_s07_mapper_and_every_hypothesis_is_kept_or_named_as_left_out(real_output):
    candidates, nota_prior, left_out = candidates_from_s05(real_output)
    assert len(real_output.hypotheses) >= 1
    assert len(candidates) + len(left_out) == len(real_output.hypotheses)
    assert nota_prior == real_output.nota_mass


def test_each_candidate_carries_the_s05_posterior_as_its_prior_and_an_unknown_mechanism_until_s06_emits_one(real_output):
    """IFC04 theme TH20: S06 emits no mechanism per gene yet, so the shim leaves it unknown (a lane can then never contradict)."""
    candidates, _, _ = candidates_from_s05(real_output)
    by_rank = {h.rank: h for h in real_output.hypotheses}
    assert candidates
    for cand in candidates:
        rank = int(cand.id.removeprefix("h"))
        assert cand.prior == by_rank[rank].posterior
        assert cand.gene_symbol == by_rank[rank].gene_symbol
        assert cand.variant == by_rank[rank].variants[0]
        assert cand.mechanism == "unknown"


def test_the_strict_s07_shim_refuses_a_dumped_s05_output_because_the_real_model_has_more_fields(real_output):
    """Pins today's gap: S05Ranked forbids extra keys, the real S05Output has more (gate, graph_edges, risk_ledger ...).

    Delete this test when the shim is replaced.
    """
    with pytest.raises(ValidationError):
        S05Ranked.model_validate(real_output.model_dump(mode="json"))
