"""VER13-021: the four SB5 input defaults live in constants.py and the input models read them, so editing a constant changes the behaviour and these
pins fail on the edit (before the fix the constants were never read and a changed value left the whole suite green)."""
import pytest
from genoarch_reconcile import S5aInput, S5bInput
from genoarch_reconcile import constants as C

# (model, field, constant name, the value SB5 gives: 5a floor SB5 section 5 (SB5-D9); 5b noise floor SB5 section 4 item 3; seed: the SB5 reference input)
PINS = [
    (S5aInput, "min_terms", "MIN_TERMS_5A", 5),
    (S5bInput, "null_draws", "NULL_DRAWS", 2000),
    (S5bInput, "null_quantile", "NULL_QUANTILE", 0.95),
    (S5bInput, "seed", "NULL_SEED", 20261223),
]


@pytest.mark.parametrize(("model", "field", "constant", "value"), PINS, ids=[p[2] for p in PINS])
def test_each_constant_has_the_spec_value_and_is_the_default_of_its_field(model, field, constant, value):
    assert getattr(C, constant) == value
    assert model.model_fields[field].default == getattr(C, constant)


def test_the_models_read_the_constants_by_name_and_do_not_copy_the_number():
    """models_sb5 names each constant as an attribute of the constants module, so one edit in constants.py is the only edit."""
    import ast
    import inspect

    from genoarch_reconcile import models_sb5

    tree = ast.parse(inspect.getsource(models_sb5))
    read = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "C"}
    assert {"MIN_TERMS_5A", "NULL_DRAWS", "NULL_QUANTILE", "NULL_SEED"} <= read
