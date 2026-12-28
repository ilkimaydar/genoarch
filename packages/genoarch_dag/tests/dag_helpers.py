"""Shared builders for the genoarch_dag tests. Everything is SYNTHETIC: no network, no wall clock, no real data."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Iterable

from genoarch_dag import (
    FakeClock,
    ResourcePin,
    Runner,
    RunRequest,
    StageRegistry,
    StageResult,
    StageSpec,
    allow_all_gate,
)

GOLDEN = Path(__file__).resolve().parent / "golden"


def req(stages: Iterable[str], *, ceiling: int = 100, asof: str | None = None, seed: int = 7, params: dict[str, Any] | None = None) -> RunRequest:
    """A run request with synthetic identifiers."""
    return RunRequest(case_ref="SYN-T", governance_id="SYN-GOV-T", stages=tuple(stages), ceiling_credits=ceiling, knowledge_asof=asof, root_seed=seed,
                      profile_name="synthetic-test", profile_params=params or {})


def make_runner(registry: StageRegistry, **kwargs: Any) -> Runner:
    """A runner with a fake clock and an allow-all gate unless told otherwise."""
    kwargs.setdefault("clock", FakeClock())
    kwargs.setdefault("gate", allow_all_gate)
    return Runner(registry, **kwargs)


def add(registry: StageRegistry, name: str, fn: Callable[..., Any] | None = None, *, requires: Iterable[str] = (), produces: Iterable[str] | None = None,
        version: str = "1.0.0", **options: Any) -> StageSpec:
    """Register a stage; the default function returns 1 for every produced artifact."""
    outputs = tuple(produces) if produces is not None else (f"{name}_out",)

    def default(ctx: Any) -> StageResult:
        return StageResult.ok({a: 1 for a in outputs})

    return registry.register(StageSpec(name=name, version=version, fn=fn or default, requires=tuple(requires), produces=outputs, **options))


def chain(names: Iterable[str] = ("a", "b", "c"), calls: list[str] | None = None, **options: Any) -> StageRegistry:
    """Stages that each require the previous one's output (the first requires the case artifact ``case_in``)."""
    reg = StageRegistry()
    previous = "case_in"
    for name in names:
        def fn(ctx: Any, _n: str = name, _prev: str = previous) -> StageResult:
            if calls is not None:
                calls.append(_n)
            return StageResult.ok({f"{_n}_out": ctx.inputs[_prev] + 1})
        add(reg, name, fn, requires=[previous], **options)
        previous = f"{name}_out"
    return reg


def scripted(steps: list[Any], produces: Iterable[str], seen: list[Any] | None = None) -> Callable[[Any], StageResult]:
    """A stage function that follows ``steps`` call by call: an exception instance is raised, a number advances the fake clock, anything else
    returns normally. After the script ends it succeeds."""
    queue = list(steps)
    outputs = tuple(produces)

    def fn(ctx: Any) -> StageResult:
        if seen is not None:
            seen.append((ctx.attempt, ctx.attempt_group, ctx.seed, ctx.idempotency_key))
        step = queue.pop(0) if queue else "ok"
        if isinstance(step, BaseException):
            raise step
        if isinstance(step, (int, float)) and not isinstance(step, bool):
            ctx.clock.advance(step)
        return StageResult.ok({a: 1 for a in outputs})

    return fn


def pin(resource: str, *, mode: str = "exact", retained: bool = True, url: str | None = None) -> ResourcePin:
    """A synthetic pin; the URL uses the reserved ``.invalid`` domain."""
    from genoarch_dag import AsofMode

    return ResourcePin(resource, "release_tag", AsofMode(mode), retained, pin=f"synthetic-{resource}", url=url or f"https://example.invalid/{resource}",
                       retrieved="2026-12-23", sha256="a" * 64 if retained else None, licence_class="B")


def check_golden(name: str, text: str) -> None:
    """Compare text with the golden file; set GENOARCH_UPDATE_GOLDEN=1 to rewrite it after a reviewed change."""
    path = GOLDEN / name
    if os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_text(encoding="utf-8") == text, f"golden file {name} differs; review the change and regenerate with GENOARCH_UPDATE_GOLDEN=1"
