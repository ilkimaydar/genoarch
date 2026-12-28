"""R15 tie pin for two constants of phenopacket_out.py that no code reads (rows PIN15-interop-005 and PIN15-interop-006; VER29E-005).

A scan of the repository finds `DEFAULT_ENGINE_MODE` and `DEFAULT_UNIVERSE` only at their definitions: neither is in `__all__` and the exporter reads
`case.engine_mode` and `case.universe`. The same two values are the defaults of `CaseSpec` in genoarch_schema, which does the real work. So the test ties the
two copies together, as the qa package does for its unused constants: they must stay equal. A change of either value is a spec or owner decision, not a bug.
"""

from genoarch_interop import phenopacket_out
from genoarch_schema import CaseSpec


def test_the_unused_engine_mode_constant_equals_the_casespec_default():
    assert phenopacket_out.DEFAULT_ENGINE_MODE == CaseSpec.model_fields["engine_mode"].default


def test_the_unused_universe_constant_equals_the_casespec_default():
    assert phenopacket_out.DEFAULT_UNIVERSE == CaseSpec.model_fields["universe"].default_factory()
