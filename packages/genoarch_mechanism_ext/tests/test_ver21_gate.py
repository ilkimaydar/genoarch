"""Review VER21 (S07 task 3): the declaration decorator must run the registry gate however it is called. SYNTHETIC data only."""

from __future__ import annotations

from datetime import date

import pytest
from genoarch_mechanism_ext import ResourceRefused, reference_resource
from genoarch_mechanism_ext.s07_metabolite import non_rna_reference


def ref(letter="D", kind="public"):
    return non_rna_reference(kind, 60, "SYNTHETIC", letter, "synthetic_tissue")


def _calls(resource_id):
    @reference_resource(resource_id)
    def use(reference=None, as_of=None, settings=None):
        return "body ran"

    return use


def test_the_gate_runs_whatever_way_the_reference_is_passed():
    use = _calls("hmdb")  # an excluded source (S07 section 3)
    with pytest.raises(ResourceRefused) as named_call:
        use(reference=ref("D"))
    with pytest.raises(ResourceRefused) as positional_call:
        use(ref("D"))
    assert named_call.value.code == positional_call.value.code == "RESOURCE_EXCLUDED"


@pytest.mark.parametrize("missing", [None, {"kind": "public"}, "reference"])
def test_a_call_without_a_reference_is_refused_not_run_unchecked(missing):
    use = _calls("hmdb")
    with pytest.raises(ResourceRefused) as caught:
        use(reference=missing) if missing != "reference" else use()
    assert caught.value.code == "REFERENCE_MISSING"


def test_a_function_without_a_reference_parameter_cannot_be_declared():
    with pytest.raises(TypeError):

        @reference_resource("reactome")
        def no_reference(as_of=None):
            return None


def test_as_of_given_by_position_is_enforced():
    use = _calls("zenodo_4646823")
    with pytest.raises(ResourceRefused) as caught:
        use(ref("B"), date(2021, 3, 29))  # the record was published 2021-03-30 (S07 section 3)
    assert caught.value.code == "PUBLISHED_AFTER_ASOF"
    assert use(ref("B"), date(2021, 3, 30)) == "body ran"  # the day of publication counts
