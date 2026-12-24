"""Stage declarations, the ``@stage`` decorator and the registry (A10 section 2.2, SF6 section 4.5).

A stage declares the artifacts it ``requires`` and ``produces``; dependency edges are derived from those names, so the graph cannot
drift from the code. One artifact has one producer. ``determinism_class`` is one of exact, tolerance, replay_stored_output (SF6 4.5).
A stage that is not declared ``idempotent`` is never retried after a ``stage_error`` (SF6 CSV, EXECUTOR_ERROR row).
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping as AbcMapping
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Iterator, Mapping, TypeVar

from .enums import DeterminismClass, Placement
from .errors import DuplicateProducerError, DuplicateStageError, RegistryError, UnknownStageError
from .hashing import sha256_hex
from .records import StageContext

StageFn = Callable[[StageContext], Any]
F = TypeVar("F", bound=Callable[..., Any])

NAME = re.compile(r"[a-z][a-z0-9_]{0,62}")
VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,31}")
RESOURCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/@-]{0,127}")
CONTAINER = re.compile(r"sha256:[0-9a-f]{64}")
DEFAULT_REPLAY_SOURCE = "stored_output"


def _names(kind: str, owner: str, values: Iterable[str], pattern: re.Pattern[str]) -> tuple[str, ...]:
    out = tuple(values)
    for value in out:
        if not isinstance(value, str) or not pattern.fullmatch(value):
            raise RegistryError(f"{owner}: {kind} {value!r} does not match {pattern.pattern}")
    if len(set(out)) != len(out):
        raise RegistryError(f"{owner}: {kind} lists a name twice")
    return out


def _int(owner: str, name: str, value: Any, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise RegistryError(f"{owner}: {name} must be an integer >= {minimum}")
    return value


@dataclass(frozen=True)
class StageSpec:
    """A validated stage declaration."""

    name: str
    version: str
    fn: StageFn
    requires: tuple[str, ...] = ()
    produces: tuple[str, ...] = ()
    determinism_class: DeterminismClass = DeterminismClass.EXACT
    placement: Placement = Placement.T1_API
    timeout_s: int = 60
    max_attempts: int = 3
    idempotent: bool = False
    uses_seed: bool = False
    estimated_credits: int = 0
    resources: tuple[str, ...] = ()
    container: str | None = None
    tolerance: Mapping[str, float] | None = None
    unit: str | None = None
    replay_source: str | None = None

    def __post_init__(self) -> None:
        owner = str(self.name)
        if not isinstance(self.name, str) or not NAME.fullmatch(self.name):
            raise RegistryError(f"stage name {self.name!r} must match {NAME.pattern}")
        if not isinstance(self.version, str) or not VERSION.fullmatch(self.version):
            raise RegistryError(f"{owner}: version {self.version!r} must match {VERSION.pattern}")
        if not callable(self.fn):
            raise RegistryError(f"{owner}: fn must be callable")
        object.__setattr__(self, "requires", _names("requires", owner, self.requires, NAME))
        object.__setattr__(self, "produces", _names("produces", owner, self.produces, NAME))
        if not self.produces:
            raise RegistryError(f"{owner}: a stage must produce at least one artifact")
        try:
            object.__setattr__(self, "determinism_class", DeterminismClass(self.determinism_class))
            object.__setattr__(self, "placement", Placement(self.placement))
        except ValueError as exc:
            raise RegistryError(f"{owner}: {exc}") from exc
        _int(owner, "timeout_s", self.timeout_s, 1)
        _int(owner, "max_attempts", self.max_attempts, 1)
        _int(owner, "estimated_credits", self.estimated_credits, 0)
        if not isinstance(self.idempotent, bool) or not isinstance(self.uses_seed, bool):
            raise RegistryError(f"{owner}: idempotent and uses_seed must be booleans")
        object.__setattr__(self, "resources", _names("resources", owner, self.resources, RESOURCE))
        if self.container is not None and (not isinstance(self.container, str) or not CONTAINER.fullmatch(self.container)):
            raise RegistryError(f"{owner}: container must be a digest pin 'sha256:<64 hex>', never a tag (SF6 section 4.5)")
        if self.unit is not None and (not isinstance(self.unit, str) or not NAME.fullmatch(self.unit)):
            raise RegistryError(f"{owner}: unit must match {NAME.pattern}")
        self._check_class_fields(owner)

    def _check_class_fields(self, owner: str) -> None:
        if self.determinism_class is DeterminismClass.TOLERANCE:
            tol = self.tolerance
            if not isinstance(tol, AbcMapping) or not tol or set(tol) - {"rel", "abs"}:
                raise RegistryError(f"{owner}: a tolerance stage needs tolerance with 'rel' and/or 'abs'")
            clean: dict[str, float] = {}
            for key, value in tol.items():
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                    raise RegistryError(f"{owner}: tolerance {key} must be a finite number >= 0")
                clean[key] = float(value)
            object.__setattr__(self, "tolerance", clean)
        elif self.tolerance is not None:
            raise RegistryError(f"{owner}: tolerance is only meaningful for determinism_class 'tolerance'")
        if self.determinism_class is DeterminismClass.REPLAY_STORED_OUTPUT:
            if self.replay_source is None:
                object.__setattr__(self, "replay_source", DEFAULT_REPLAY_SOURCE)
            elif not isinstance(self.replay_source, str) or not NAME.fullmatch(self.replay_source):
                raise RegistryError(f"{owner}: replay_source must match {NAME.pattern}")
        elif self.replay_source is not None:
            raise RegistryError(f"{owner}: replay_source is only meaningful for replay_stored_output stages")

    def fingerprint_dict(self) -> dict[str, Any]:
        """The declaration facts that change what a replay would mean (not the function body, which no registry can hash honestly)."""
        return {
            "name": self.name, "version": self.version, "requires": list(self.requires), "produces": list(self.produces),
            "determinism_class": self.determinism_class.value, "tolerance": dict(self.tolerance) if self.tolerance else None,
            "container": self.container, "resources": list(self.resources), "uses_seed": self.uses_seed,
        }


class StageRegistry:
    """Stages by name, with the one-producer-per-artifact rule."""

    def __init__(self) -> None:
        self._specs: dict[str, StageSpec] = {}
        self._producers: dict[str, str] = {}

    def register(self, spec: StageSpec) -> StageSpec:
        """Add a stage; DuplicateStageError for a repeated name, DuplicateProducerError for an artifact that already has a producer."""
        if spec.name in self._specs:
            raise DuplicateStageError(f"stage {spec.name!r} is already registered")
        for artifact in spec.produces:
            if artifact in self._producers:
                raise DuplicateProducerError(f"artifact {artifact!r} is produced by {self._producers[artifact]!r} and by {spec.name!r}")
        self._specs[spec.name] = spec
        for artifact in spec.produces:
            self._producers[artifact] = spec.name
        return spec

    def stage(self, name: str, version: str, requires: Iterable[str] = (), produces: Iterable[str] = (),
              determinism_class: DeterminismClass | str = DeterminismClass.EXACT, **options: Any) -> Callable[[F], F]:
        """Decorator form of ``register``; the decorated function is returned unchanged and gains a ``stage_spec`` attribute."""
        def decorate(fn: F) -> F:
            spec = StageSpec(name=name, version=version, fn=fn, requires=tuple(requires), produces=tuple(produces),
                             determinism_class=determinism_class, **options)  # type: ignore[arg-type]
            self.register(spec)
            fn.stage_spec = spec  # type: ignore[attr-defined]
            return fn
        return decorate

    def get(self, name: str) -> StageSpec:
        """The spec called ``name``; UnknownStageError if there is none."""
        try:
            return self._specs[name]
        except KeyError:
            raise UnknownStageError(f"no stage named {name!r}") from None

    def producer_of(self, artifact: str) -> str | None:
        """Name of the stage that produces ``artifact``, or None."""
        return self._producers.get(artifact)

    def names(self) -> list[str]:
        """Registered stage names, sorted."""
        return sorted(self._specs)

    def __contains__(self, name: object) -> bool:
        return name in self._specs

    def __len__(self) -> int:
        return len(self._specs)

    def __iter__(self) -> Iterator[StageSpec]:
        return (self._specs[n] for n in self.names())

    def fingerprint(self) -> str:
        """SHA-256 over every spec's ``fingerprint_dict``, in name order."""
        return sha256_hex([s.fingerprint_dict() for s in self])


DEFAULT_REGISTRY = StageRegistry()


def stage(name: str, version: str, requires: Iterable[str] = (), produces: Iterable[str] = (),
          determinism_class: DeterminismClass | str = DeterminismClass.EXACT, *, registry: StageRegistry | None = None,
          **options: Any) -> Callable[[F], F]:
    """``@stage(name, version, requires, produces, determinism_class)``: register the function in ``registry`` (default: the module registry)."""
    target = registry if registry is not None else DEFAULT_REGISTRY  # an empty registry is falsy, so test for None
    return target.stage(name, version, requires, produces, determinism_class, **options)
