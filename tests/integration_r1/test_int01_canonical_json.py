"""Canonical JSON in four packages (INT01, cross-module check).

``genoarch_schema``, ``genoarch_dag`` and ``genoarch_prov`` state one rule (ECMAScript number text for floats). ``genoarch_dossier`` was written
independently and writes Python's float text. For anything without a float the four agree byte for byte. For floats they differ on the probes
below; the differences are pinned, so that the swap that the IMP07 report describes (two functions, then the golden files) is a visible change.
The engine and the schema package should call the rule of ``genoarch_schema``; the dossier hashes of its input differ from it for any input
that holds a float such as 1e-05 (all three IMP07 examples do).
"""
from __future__ import annotations

import pytest
from int01_support import add_package_paths

add_package_paths()
pytest.importorskip("pydantic")

from genoarch_dag import hashing as dag_hashing  # noqa: E402
from genoarch_dossier import canonical as dossier_canonical  # noqa: E402
from genoarch_prov import canonical as prov_canonical  # noqa: E402
from genoarch_schema import canonical as schema_canonical  # noqa: E402

NO_FLOAT_PROBES = [
    {"b": 1, "a": [True, False, None], "c": {"z": "x", "y": "é"}},
    {"seed": 18446744073709551615, "text": "tab\there \"quoted\" \\ back", "nested": {"k": [1, 2, {"m": "n"}]}},
    [],
    {},
    "plain",
    0,
    -7,
]
FLOAT_PROBES = [1.0, -0.0, 0.5, 0.1, 1e-05, 1e-07, 123456789.125, 1.5e21, 100.0]


def renderers():
    return {
        "schema": schema_canonical.canonical_json,
        "dag": dag_hashing.canonical_json,
        "prov": prov_canonical.canonical_json,
        "dossier": dossier_canonical.canonical_json,
    }


@pytest.mark.parametrize("probe", NO_FLOAT_PROBES, ids=lambda p: repr(p)[:40])
def test_all_four_agree_on_every_input_without_a_float(probe):
    outputs = {name: fn(probe) for name, fn in renderers().items()}
    assert len(set(outputs.values())) == 1, outputs


@pytest.mark.parametrize("probe", FLOAT_PROBES)
def test_schema_dag_and_prov_agree_on_floats(probe):
    fns = renderers()
    assert fns["schema"](probe) == fns["dag"](probe) == fns["prov"](probe)


def test_the_dossier_differs_from_the_other_three_on_exactly_these_floats():
    fns = renderers()
    differing = [p for p in FLOAT_PROBES if fns["dossier"](p) != fns["schema"](p)]
    assert differing == [1.0, -0.0, 1e-05, 1e-07, 100.0]  # measured: 0.5, 0.1, 123456789.125 and 1.5e21 give the same text in all four
    assert fns["schema"](1.0) == "1" and fns["dossier"](1.0) == "1.0"
    assert fns["schema"](1e-05) == "0.00001" and fns["dossier"](1e-05) == "1e-05"


def test_the_sha256_of_an_input_with_a_float_differs_between_the_dossier_and_the_schema_package():
    value = {"threshold": 1e-05, "n": 3}
    assert dossier_canonical.sha256_hex(value) != schema_canonical.sha256_hex(value)
    assert dossier_canonical.sha256_hex({"n": 3}) == schema_canonical.sha256_hex({"n": 3})
