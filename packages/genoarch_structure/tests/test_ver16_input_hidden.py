"""VER16: the printed error (str, repr) of a validation error must not repeat the value that failed (sibling packages: hide_input_in_errors).

A variant string or a record id that fails validation would otherwise be copied into the exception text and from there into logs. The flag hides the printed
error only: errors() and json() keep the typed value (VER33C-006), so a caller that serialises either must drop it. The test below reads str(err).
"""

from __future__ import annotations

import importlib
import pkgutil

import genoarch_structure
import pydantic

CANARY = "CANARY-7QX-VER16"


def _models() -> dict[str, type]:
    found: dict[str, type] = {}
    for info in pkgutil.walk_packages(genoarch_structure.__path__, "genoarch_structure."):
        if info.name.endswith("__main__"):
            continue
        module = importlib.import_module(info.name)
        for obj in vars(module).values():
            if isinstance(obj, type) and issubclass(obj, pydantic.BaseModel) and obj.__module__.startswith("genoarch_structure"):
                found[f"{obj.__module__}.{obj.__qualname__}"] = obj
    return found


def test_every_model_of_the_package_hides_the_failed_input_in_its_errors():
    models = _models()
    assert len(models) >= 3, sorted(models)
    missing = sorted(name for name, cls in models.items() if not cls.model_config.get("hide_input_in_errors"))
    assert not missing, missing


def test_a_validation_error_does_not_contain_the_value_that_failed():
    seen = 0
    for name, cls in sorted(_models().items()):
        try:
            cls.model_validate({"zz_canary": CANARY})
        except pydantic.ValidationError as err:
            seen += 1
            assert CANARY not in str(err), name
        except Exception:  # a model whose own validator raises another error type is outside this test
            continue
    assert seen >= 1
