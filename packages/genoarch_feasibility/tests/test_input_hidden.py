"""VER16-12: a validation error of any S18 model, not only of the request, does not repeat the value that failed.

The request path already turns an error into paths and types (`reject_message`). The other models (note records, precedent records, the regulatory table and
the S09 shim) are validated outside that path, for example by the command line bundle runner, and a raw pydantic error repeats the failing value in its
text. The values below are invented markers, not data.
"""

from __future__ import annotations

import copy
import importlib
import pkgutil

import genoarch_feasibility
import pydantic
import pytest
from genoarch_feasibility import RegulatoryTable
from genoarch_feasibility.__main__ import run_bundle
from genoarch_feasibility.precedent import PubmedRecord
from genoarch_feasibility.s09_shim import S09Modalities

MARKER = "MARKER-VER16-12-QX"


def package_models():
    """Every pydantic model class that the package defines, by qualified name."""
    found = {}
    for info in pkgutil.walk_packages(genoarch_feasibility.__path__, "genoarch_feasibility."):
        if info.name.endswith("__main__"):
            continue
        module = importlib.import_module(info.name)
        for obj in vars(module).values():
            if isinstance(obj, type) and issubclass(obj, pydantic.BaseModel) and obj.__module__.startswith("genoarch_feasibility"):
                found[f"{obj.__module__}.{obj.__qualname__}"] = obj
    return found


def test_every_model_of_the_package_asks_pydantic_to_hide_the_failed_input():
    models = package_models()
    assert len(models) >= 50, sorted(models)  # the walk really found the models (56 when this test was written)
    missing = sorted(name for name, cls in models.items() if cls.model_config.get("hide_input_in_errors") is not True)
    assert not missing, missing


def test_the_regulatory_table_does_not_repeat_a_bad_value():
    with pytest.raises(pydantic.ValidationError) as caught:
        RegulatoryTable.model_validate({"table_version": MARKER * 3, "rows": []})  # a version token is at most 40 characters
    text = str(caught.value)
    assert "table_version" in text and "string_pattern_mismatch" in text
    assert MARKER not in text


def test_a_precedent_record_does_not_repeat_a_bad_value():
    with pytest.raises(pydantic.ValidationError) as caught:
        PubmedRecord.model_validate({"id": "P1", "title": "t", "retrieved_by": ["gene"], "entry_date": MARKER})
    text = str(caught.value)
    assert "entry_date" in text and MARKER not in text


def test_the_s09_shim_does_not_repeat_a_bad_row_name():
    with pytest.raises(pydantic.ValidationError) as caught:
        S09Modalities.model_validate({"supported": [MARKER]})
    text = str(caught.value)
    assert "supported" in text and MARKER not in text


def test_the_bundle_runner_lets_no_bad_value_out_through_its_regulatory_table(bundle):
    raw = copy.deepcopy(bundle)
    raw["regulatory_table"]["rows"][0]["recorded_at"] = MARKER
    with pytest.raises(pydantic.ValidationError) as caught:
        run_bundle(raw)
    text = str(caught.value)
    assert "recorded_at" in text and MARKER not in text
