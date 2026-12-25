"""VER16-11: a validation error of a landscape model does not repeat the value that failed.

A disease identifier, a free-text label or a local variant that fails validation would otherwise be copied into the text of the exception that the
unguarded runners let out, and from there into a log. `run_landscape_guarded` already keeps only the class name of a failure; these tests pin the unguarded
runners and the models themselves. The values below are invented markers, not data.
"""

import copy
import importlib
import pkgutil

import genoarch_landscape
import pydantic
import pytest
from genoarch_landscape.engine import run_landscape, run_population
from genoarch_landscape.sources import ReplaySources

MARKER = "MARKER-VER16-11-QX"


def package_models():
    """Every pydantic model class that the package defines, by qualified name."""
    found = {}
    for info in pkgutil.walk_packages(genoarch_landscape.__path__, "genoarch_landscape."):
        if info.name.endswith("__main__"):
            continue
        module = importlib.import_module(info.name)
        for obj in vars(module).values():
            if isinstance(obj, type) and issubclass(obj, pydantic.BaseModel) and obj.__module__.startswith("genoarch_landscape"):
                found[f"{obj.__module__}.{obj.__qualname__}"] = obj
    return found


def test_every_model_of_the_package_asks_pydantic_to_hide_the_failed_input():
    models = package_models()
    assert len(models) >= 40, sorted(models)  # the walk really found the record models (42 when this test was written)
    missing = sorted(name for name, cls in models.items() if cls.model_config.get("hide_input_in_errors") is not True)
    assert not missing, missing


def test_the_unguarded_node_one_runner_does_not_repeat_a_bad_disease_identifier(landscape_input, fixture_data):
    raw = copy.deepcopy(landscape_input)
    raw["candidates"][0]["disease"]["id"] = MARKER
    with pytest.raises(pydantic.ValidationError) as caught:
        run_landscape(raw, ReplaySources(fixture_data))
    text = str(caught.value)
    assert "candidates.0.disease.id" in text and "string_pattern_mismatch" in text  # the path and the kind of failure stay visible
    assert MARKER not in text


def test_the_unguarded_node_two_runner_does_not_repeat_a_local_variant_field(population_input, fixture_data):
    raw = copy.deepcopy(population_input)
    raw["targets"][0]["variants"] = [{"id": "V-1", "consequence": "missense_variant", "free_text": MARKER}]
    with pytest.raises(pydantic.ValidationError) as caught:
        run_population(raw, ReplaySources(fixture_data))
    text = str(caught.value)
    assert "extra_forbidden" in text
    assert MARKER not in text


def test_a_free_text_label_that_fails_the_length_rule_is_not_repeated(landscape_input, fixture_data):
    raw = copy.deepcopy(landscape_input)
    raw["candidates"][0]["disease"]["label"] = MARKER.lower() + "x" * 400  # the limit is 300 characters
    with pytest.raises(pydantic.ValidationError) as caught:
        run_landscape(raw, ReplaySources(fixture_data))
    text = str(caught.value)
    assert "string_too_long" in text
    assert MARKER.lower() not in text
