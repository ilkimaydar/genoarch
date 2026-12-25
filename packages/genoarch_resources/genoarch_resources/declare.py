"""The ``@resource`` decorator: a stage function declares which register rows it uses.

This is declaration only. The decorated function is returned unchanged (the same object) and nothing is looked up, fetched or
enforced when it is called. A planner reads the declarations (``resources_of`` and ``ResourceDeclarations``) and asks the register
about them (``Register.licence_conflicts``). Runtime enforcement of licence classes, as A10 section 4.1 describes it, is not part
of this package.
"""

import re
from typing import Callable, Dict, Iterable, List, Optional, Tuple, TypeVar

from .register import Register

F = TypeVar("F", bound=Callable[..., object])

ATTRIBUTE = "__genoarch_resources__"
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+\-]{0,127}$")


class ResourceDeclarations:
    """A collection of ``function -> resource ids`` declarations. The module keeps one default instance; tests may use their own."""

    def __init__(self) -> None:
        self._items: Dict[str, Tuple[str, ...]] = {}

    def add(self, func: Callable[..., object], ids: Iterable[str]) -> None:
        """Record (or extend) the ids declared for ``func``."""
        key = f"{getattr(func, '__module__', '?')}.{getattr(func, '__qualname__', repr(func))}"
        merged = set(self._items.get(key, ())) | set(ids)
        self._items[key] = tuple(sorted(merged))

    def by_function(self) -> Dict[str, Tuple[str, ...]]:
        """``module.qualname -> ids`` for every declared function, sorted by name."""
        return {key: self._items[key] for key in sorted(self._items)}

    def resource_ids(self) -> Tuple[str, ...]:
        """Every declared id once, sorted."""
        return tuple(sorted({rid for ids in self._items.values() for rid in ids}))

    def functions_using(self, resource_id: str) -> List[str]:
        """Names of the functions that declared ``resource_id``."""
        return [key for key in sorted(self._items) if resource_id in self._items[key]]

    def unknown_ids(self, register: Register) -> List[str]:
        """Declared ids that have no row in ``register`` (the planner treats each as a BLOCK)."""
        return [rid for rid in self.resource_ids() if rid not in register]

    def clear(self) -> None:
        """Forget every declaration."""
        self._items.clear()


DEFAULT_DECLARATIONS = ResourceDeclarations()


def resource(*ids: str, declarations: Optional[ResourceDeclarations] = None) -> Callable[[F], F]:
    """Declare the register rows that a function uses: ``@resource("L02A-02", "DS02-005")``.

    Ids are checked for form only (the register is not consulted here). Several decorators on one function merge their ids.
    Raises ``TypeError`` when used without parentheses or with a non-string id, and ``ValueError`` for no ids or a malformed id.
    """
    if len(ids) == 1 and callable(ids[0]):
        raise TypeError("@resource needs resource ids in parentheses, for example @resource('L02A-02')")
    if not ids:
        raise ValueError("@resource needs at least one resource id")
    for rid in ids:
        if not isinstance(rid, str):
            raise TypeError(f"resource ids must be strings, got {type(rid).__name__}")
        if not _ID_RE.match(rid):
            raise ValueError(f"{rid!r} is not a valid resource id")
    target = declarations if declarations is not None else DEFAULT_DECLARATIONS

    def decorate(func: F) -> F:
        if not callable(func):
            raise TypeError("@resource can only decorate a function or other callable")
        merged = tuple(sorted(set(getattr(func, ATTRIBUTE, ())) | set(ids)))
        setattr(func, ATTRIBUTE, merged)
        target.add(func, ids)
        return func

    return decorate


def resources_of(func: Callable[..., object]) -> Tuple[str, ...]:
    """The ids declared for ``func`` (sorted, unique); an empty tuple when it carries no declaration."""
    return tuple(getattr(func, ATTRIBUTE, ()))
