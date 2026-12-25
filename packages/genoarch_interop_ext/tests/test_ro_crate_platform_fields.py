"""The platform-set text fields of the run record that reach the crate unchanged (VER19-016): `engine.name`, `engine.version` and `hash_scheme`. A sentence in
one of them left the platform as the export's own wording; the export now refuses a value that is not a plain token, as `build_notebook` does for a run id and a
pin. The free-text `label` is not checked (what it may say is a design choice, see the README). Every record here is SYNTHETIC."""

import copy

import pytest
from genoarch_interop_ext import RoCrateError, export_ro_crate

from .helpers import load_example

SENTENCE = "start 50 mg daily"
PATHS = [("engine", "name"), ("engine", "version"), ("hash_scheme",)]


def record_with(path, value):
    record = copy.deepcopy(load_example("run_record.synthetic.json"))
    target = record
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return record


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("bad", [SENTENCE, "two words", "", " ", "x" * 80, 7, ["sha256"], {"a": 1}])
def test_a_value_that_is_not_a_plain_token_in_a_platform_set_field_is_refused_without_echo(path, bad):
    with pytest.raises(RoCrateError) as caught:
        export_ro_crate(record_with(path, bad))
    assert caught.value.code == "E_RC_RECORD_FIELD"
    assert "mg" not in str(caught.value) and "daily" not in str(caught.value) and "words" not in str(caught.value)


def test_the_values_the_platform_really_sets_are_accepted():
    ok = export_ro_crate(record_with(("hash_scheme",), "hmac-sha256"))
    assert ok.version_used == "1.3"
    assert export_ro_crate(record_with(("engine", "version"), "0.1.0+local.2")).version_used == "1.3"
    assert export_ro_crate(load_example("run_record.synthetic.json")).version_used == "1.3"


def test_a_record_that_is_not_a_mapping_or_has_a_non_mapping_engine_is_refused():
    for bad in ("run_f87e73f1b1b3", None, [1]):
        with pytest.raises(RoCrateError) as caught:
            export_ro_crate(bad)
        assert caught.value.code == "E_RC_RECORD_FIELD"
    with pytest.raises(RoCrateError) as caught:
        export_ro_crate(record_with(("engine",), SENTENCE))
    assert caught.value.code == "E_RC_RECORD_FIELD" and "mg" not in str(caught.value)
