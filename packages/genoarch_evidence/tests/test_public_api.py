"""The package's public names resolve, and its modules have docstrings."""

from __future__ import annotations

import importlib

import genoarch_evidence as ge

from ._helpers import PACKAGE_DIR


def test_every_name_in_all_resolves():
    assert ge.__version__ == "0.1.0"
    for name in ge.__all__:
        assert hasattr(ge, name), name


def test_every_module_has_a_docstring_and_every_public_function_too():
    for path in sorted((PACKAGE_DIR / "genoarch_evidence").glob("*.py")):
        module = importlib.import_module(f"genoarch_evidence.{path.stem}" if path.stem != "__init__" else "genoarch_evidence")
        assert module.__doc__ and module.__doc__.strip(), path.name
        for name, value in vars(module).items():
            if callable(value) and getattr(value, "__module__", None) == module.__name__ and not name.startswith("_") and not isinstance(value, type):
                assert value.__doc__, f"{path.stem}.{name}"
