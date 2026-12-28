"""Every public function of the package carries type hints for its parameters and its result (VER14-F24: `top_hypothesis` had no return annotation)."""

from __future__ import annotations

import importlib
import inspect
import pkgutil

import genoarch_report


def _public_functions():
    """Functions named in the package's `__all__` or in the `__all__` of any of its modules, each once."""
    owners = [("genoarch_report", genoarch_report)]
    owners += [(info.name, importlib.import_module(f"genoarch_report.{info.name}")) for info in pkgutil.iter_modules(genoarch_report.__path__)]
    seen = set()
    for label, module in owners:
        for name in getattr(module, "__all__", ()):
            obj = getattr(module, name)
            if inspect.isfunction(obj) and obj not in seen:
                seen.add(obj)
                yield f"{label}.{name}", obj


def test_every_function_named_in_an_all_list_has_annotated_parameters_and_result():
    functions = list(_public_functions())
    assert len(functions) >= 30
    gaps = []
    for label, func in functions:
        signature = inspect.signature(func)
        if signature.return_annotation is inspect.Signature.empty:
            gaps.append(f"{label}: return")
        gaps.extend(f"{label}: {p.name}" for p in signature.parameters.values() if p.annotation is inspect.Parameter.empty)
    assert gaps == []


def test_top_hypothesis_says_it_may_return_none():
    from genoarch_report.compose import top_hypothesis

    assert inspect.signature(top_hypothesis).return_annotation == "Optional[S05Hypothesis]"
