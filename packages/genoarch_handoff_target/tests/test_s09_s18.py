"""S09 to S18 (IFC03 rows 43 to 52): the run id and digest the orchestrator stamps, the target id and the request."""

from __future__ import annotations

import pytest
from genoarch_feasibility.engine import binding_problem
from genoarch_feasibility.s09_shim import S09Block
from genoarch_handoff_target import HandoffRefused, Settings
from genoarch_handoff_target.s09_s18 import bind_s09, s18_request, s18_target, target_id_for
from pydantic import ValidationError

from .helpers import s09_outputs

RUN = "RUN-SYNTH-1"


def build(index=0, **kwargs):
    out = s09_outputs()[index]
    binding = bind_s09(out, run_id=RUN, moi="AR", **kwargs)
    target = s18_target(binding, symbol=out["target"]["gene"]["symbol"], tissues=["UBERON:9999991"])
    request = s18_request("SYN-001", "2026-12-25", [binding], [target], run_id=RUN, usage_today=0, egress_ceiling="E0")
    return out, binding, target, request


def test_the_stamped_s09_object_is_the_one_the_run_recorded():
    _, binding, target, request = build()
    assert binding_problem(request, request.targets[0]) is None
    assert request.run_record.s09_sha256[binding.target_id] == binding.run_digest
    assert binding.source_digest != binding.run_digest
    assert target.target_id == "SYNTH:GENE_C__SYNTH:DIS_3"


def test_an_unstamped_s09_object_is_not_accepted_by_s18_as_it_is():
    """VER16-09: S09 writes no run id and no digest; S18 requires both, so the orchestrator stamps them."""
    with pytest.raises(ValidationError):
        S09Block(**s09_outputs()[0])


def test_changing_the_object_after_stamping_breaks_the_binding():
    _, binding, _, request = build()
    tampered = binding.block.model_copy(update={"direction": "decrease"})
    other = request.targets[0].model_copy(update={"s09": tampered})
    assert binding_problem(request, other) == "s09_unbound"


def test_the_input_object_is_not_changed_by_stamping():
    out = s09_outputs()[0]
    before = repr(out)
    bind_s09(out, run_id=RUN, moi="AR")
    assert repr(out) == before and "run_id" not in out


def test_an_abstaining_s09_object_binds_too_and_s18_sees_the_abstention():
    _, _, _, request = build(2)
    assert binding_problem(request, request.targets[0]) is None
    assert request.targets[0].s09.decision == "abstain"


def test_the_target_id_separator_is_a_named_choice_that_changes_the_output():
    default = target_id_for("SYNTH:GENE_C", "SYNTH:DIS_3")
    other = target_id_for("SYNTH:GENE_C", "SYNTH:DIS_3", Settings(target_id_separator="--"))
    assert default == "SYNTH:GENE_C__SYNTH:DIS_3" and other == "SYNTH:GENE_C--SYNTH:DIS_3"
    binding = bind_s09(s09_outputs()[0], run_id=RUN, settings=Settings(target_id_separator="--"))
    assert binding.target_id == other and any("target_id_separator=--" in label for label in binding.default_assumed)


def test_the_sketch_separator_cannot_be_set_and_a_too_long_id_is_refused():
    """The sketch of IFC03 A07 writes `gene|disease`; the S18 identifier pattern refuses the bar, so the setting refuses it too."""
    with pytest.raises(ValueError):
        Settings(target_id_separator="|")
    with pytest.raises(HandoffRefused) as caught:
        target_id_for("A" * 40, "B" * 40)
    assert caught.value.refusal.code == "HO_BAD_SHAPE"


def test_an_object_without_a_target_echo_is_refused():
    out = s09_outputs()[0]
    del out["target"]
    with pytest.raises(HandoffRefused) as caught:
        bind_s09(out, run_id=RUN)
    assert caught.value.refusal.code == "HO_BAD_SHAPE"
