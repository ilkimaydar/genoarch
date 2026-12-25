"""VER16-10: a validation error of a compound model must not echo the value that failed (the convention of the sibling packages).

A gene id, a compound id or a free label that fails validation would otherwise be copied into the exception text and from there into logs. The
inputs here are public gene and compound records, so the finding was P2; the convention is still the same for every model of the package.
"""

from __future__ import annotations

import importlib
import pkgutil

import genoarch_compounds
import pydantic
from genoarch_compounds.models import GeneRef
from genoarch_compounds.treatment_reports.models import Intervention

CANARY = "CANARY-7QX-VER16-10"


def _models() -> dict[str, type]:
    found: dict[str, type] = {}
    for info in pkgutil.walk_packages(genoarch_compounds.__path__, "genoarch_compounds."):
        if info.name.endswith("__main__"):
            continue
        module = importlib.import_module(info.name)
        for obj in vars(module).values():
            if isinstance(obj, type) and issubclass(obj, pydantic.BaseModel) and obj.__module__.startswith("genoarch_compounds"):
                found[f"{obj.__module__}.{obj.__qualname__}"] = obj
    return found


def test_every_model_of_the_package_hides_the_failed_input_in_its_errors():
    models = _models()
    assert len(models) >= 30, sorted(models)  # the walk found the models of both modules, not an empty set
    missing = sorted(name for name, cls in models.items() if not cls.model_config.get("hide_input_in_errors"))
    assert not missing, missing


def test_a_whole_record_that_fails_is_not_copied_into_the_error():
    seen = 0
    for name, cls in sorted(_models().items()):
        try:
            cls.model_validate({"zz_canary": CANARY})
        except pydantic.ValidationError as err:
            seen += 1
            assert CANARY not in str(err), name
        except Exception:  # a model whose own validator raises another error type is outside this test
            continue
    assert seen >= 30


def test_a_bad_value_in_a_named_field_is_not_copied_into_the_error():
    with_space = f"{CANARY} with space"  # fails the id pattern of GeneRef
    try:
        GeneRef.model_validate({"ensembl": with_space})
    except pydantic.ValidationError as err:
        assert CANARY not in str(err)
        assert "ensembl" in str(err)  # the location and the rule stay visible, only the value is withheld
    else:
        raise AssertionError("a gene id with a space was accepted")


def test_the_model_that_sets_its_own_config_hides_the_input_too():
    """Intervention replaces the base config (it needs populate_by_name), so it must carry the flag itself."""
    try:
        Intervention.model_validate({"label": "x", "class": CANARY, "offset": [0, 1]})
    except pydantic.ValidationError as err:
        assert CANARY not in str(err)
    else:
        raise AssertionError("an unknown intervention class was accepted")
