"""Rows without an acceptance test and the R1 scope decision D-SL10-8 (SL10 sections 8.1 and 10): DEFAULT_ASSUMED, no row enters R1 without a test.

The registry of `genoarch_qa` marks a row with `test_exists` false and the engine makes it NOT_RUN, so the gate abstains until the test exists. This
module lists those rows per stage and, when the owner picks `accept_without_test`, returns the registry the gate would evaluate without them. The
tracker owner moves rows between releases; nothing here edits a tracker (SL10 section 10, D-SL10-8).
"""

from __future__ import annotations

from dataclasses import dataclass

from genoarch_qa import RegistryFile

from .constants import DEFAULT_ASSUMED, DEFAULT_SETTINGS, GateSettings

DECISION_ID = "D-SL10-8"


@dataclass(frozen=True)
class CoverageReport:
    """R1 criteria counted by whether an acceptance test exists, and the ids that have none, sorted."""

    target: str
    total: int
    with_test: int
    without_test: tuple[str, ...]
    policy: str
    label: str = DEFAULT_ASSUMED
    decision_id: str = DECISION_ID

    @property
    def share_with_test(self) -> float:
        """The share of the target's criteria that have a test (0.0 for an empty target)."""
        return self.with_test / self.total if self.total else 0.0


def coverage_report(registry: RegistryFile, target: str = "R1", settings: GateSettings = DEFAULT_SETTINGS) -> CoverageReport:
    """Count the criteria of `target` with and without an acceptance test."""
    rows = [c for c in registry.criteria if c.target == target]
    missing = tuple(sorted(c.criterion_id for c in rows if not c.test_exists))
    return CoverageReport(target, len(rows), len(rows) - len(missing), missing, settings.r1_without_test)


def registry_for_gate(registry: RegistryFile, settings: GateSettings = DEFAULT_SETTINGS) -> RegistryFile:
    """The registry the gate evaluates. Default (`no_row_without_test`): unchanged, so every R1 row without a test stays NOT_RUN and the gate abstains.
    With `accept_without_test`: the R1 rows without a test are left out, as the owner's acceptance of R1 without them."""
    if settings.r1_without_test == "no_row_without_test":
        return registry
    kept = [c for c in registry.criteria if c.test_exists or c.target != "R1"]
    return registry.model_copy(update={"criteria": kept})
