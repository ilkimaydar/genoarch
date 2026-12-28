"""R15 pins for five vocabularies of constants.py that no code of the package reads.

A scan of the package finds each name only at its definition (two of them also in an import and an `__all__` list of models.py). The same words are
written a second time as `Literal` types and field names of models.py, which do the real checking. So each test ties the constant to the model's
own copy: they must stay equal, in the same order. constants.py says each tuple is copied from SL10 section 2 or 8.2 (the spec was not read here).
"""
from typing import Literal, get_args, get_origin

import pytest
from genoarch_qa import constants, models


def _literal_values(annotation):
    """The values of the first Literal inside an annotation (Optional is looked through)."""
    if get_origin(annotation) is Literal:
        return tuple(get_args(annotation))
    for part in get_args(annotation):
        found = _literal_values(part)
        if found:
            return found
    return ()


PAIRS = [
    ("PIN15-qa-026", "GOLDEN_DIFF_KEYS", constants.GOLDEN_DIFF_KEYS, tuple(models.GoldenDiff.model_fields)),
    ("PIN15-qa-027", "USES", constants.USES, _literal_values(models.GoldenCase.model_fields["use"].annotation)),
    ("PIN15-qa-028", "FIELD_RULES", constants.FIELD_RULES, _literal_values(models.FieldRule.model_fields["rule"].annotation)),
    ("PIN15-qa-029", "LABEL_TYPES", constants.LABEL_TYPES, _literal_values(models.Declared.model_fields["label_type"].annotation)),
    ("PIN15-qa-030", "INTERVENTION_KINDS", constants.INTERVENTION_KINDS, _literal_values(models.Intervention.model_fields["kind"].annotation)),
]


@pytest.mark.parametrize(("row", "name", "constant", "model_copy"), PAIRS, ids=[item[1] for item in PAIRS])
def test_the_unused_constant_equals_the_models_copy_of_the_same_words(row, name, constant, model_copy):
    """Row PIN15-qa-026 to 030: the constant lists the same words, in the same order, as the model that enforces them.

    The words: golden diff keys (the three fields of GoldenDiff), golden-case uses, field rules, label types and intervention kinds.
    The test only ties two copies together: a change of either one is a spec or owner decision, not a bug.
    """
    assert len(model_copy) >= 2, f"{row}: the model copy of {name} was not found"
    assert tuple(constant) == tuple(model_copy)
