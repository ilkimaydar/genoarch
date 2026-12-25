"""A small docs-side stage registry that mirrors the stage list, and the checks that keep documentation from drifting (SL11 section 4.2; B8; DG01, DG13).

`StageEntry` holds what a method card needs (SL11 gate row DG01: inputs, outputs, failure classes, validation evidence, licences, version history,
limitations and the AI-use disclosure). `DocsRegistry` is the list of entries. `sync_with_dag` compares it with a `genoarch_dag.StageRegistry`, so a stage
that exists in code and has no card, or a card whose version lags the stage, is found by the build instead of by a reader (SL11 section 12, "Drift").

`data/stage_registry.json` mirrors the stage list of A10 section 2.2 (eleven stages plus `report_assemble`: name, tier, resources touched, typical cost).
Everything else a card needs is empty there, because no file read for this package states it: the build (`check_complete`) therefore fails for the real list
until each stage's author fills the entry. That is the true state, not a defect of the generator. A field that holds only the word UNVERIFIED counts as
empty. The entries of the worked example and the tests are SYNTHETIC (invented stages).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import Field

from ._base import ShortText, StageName, StrictModel, is_unverified
from .policy import Problem

REGISTRY_FILE = Path(__file__).resolve().parent / "data" / "stage_registry.json"
# SL11 gate row DG01 (docs_release_gate.example.json): what a card may not lack. Order is the order of the card.
CARD_FIELDS = ("inputs", "outputs", "failure_classes", "validation_evidence", "licences", "version_history", "limitations", "ai_use_disclosure")
REGISTRY_RULES: dict[str, str] = {
    "RG-01": (
        "a stage card has every required field (inputs, outputs, failure classes, validation evidence, licences, version history, limitations, "
        "AI-use disclosure)"
    ),
    "RG-02": "every stage in code has a card",
    "RG-03": "a card's version equals the stage's version in code",
    "RG-04": (
        "a card's inputs, outputs and resources equal the stage's requires, produces and resources, where the card states them "
        "(inputs and outputs only when the stage lists any in code: a stage with no requires reads the case input itself)"
    ),
    "RG-05": "every card names a stage that exists in code (a card for a planned stage is reported, not failed, unless required)",
    "RG-06": "stage names are distinct",
}


class LicenceRow(StrictModel):
    """One licence line of a card, copied from the licence register (`docs/LICENCE_REGISTER.md`): resource id and the licence string as the register has it."""

    resource: ShortText
    licence: ShortText


class StageEntry(StrictModel):
    """One stage's documentation record. Lists and the disclosure are empty until a stage author supplies them."""

    name: StageName
    step: ShortText
    tier: Literal["t1_cpu", "t2_gpu", "t3_batch"]
    resources: list[ShortText] = Field(default_factory=list)
    typical_cost: Optional[ShortText] = None
    version: Optional[ShortText] = None
    inputs: list[ShortText] = Field(default_factory=list)
    outputs: list[ShortText] = Field(default_factory=list)
    failure_classes: list[ShortText] = Field(default_factory=list)
    validation_evidence: list[ShortText] = Field(default_factory=list)
    licences: list[LicenceRow] = Field(default_factory=list)
    version_history: list[ShortText] = Field(default_factory=list)
    limitations: list[ShortText] = Field(default_factory=list)
    ai_use_disclosure: str = ""
    no_external_resources: bool = False
    synthetic: bool = False

    def missing_fields(self) -> list[str]:
        """The required card fields that are empty, or hold only the word UNVERIFIED, in card order. A stage that declares `no_external_resources` and lists
        none has no licences to state, so `licences` is not required for it (this package's reading of DG01; a stage with unknown resources does not
        qualify)."""
        missing = []
        for name in CARD_FIELDS:
            if name == "licences" and self.no_external_resources and not self.resources:
                continue
            value = getattr(self, name)
            if isinstance(value, str):
                empty = is_unverified(value)
            else:
                empty = not value or all(is_unverified(v) if isinstance(v, str) else False for v in value)
            if empty:
                missing.append(name)
        return missing


class DocsRegistry(StrictModel):
    """The docs-side stage registry."""

    label: str = Field(alias="_label")
    source: ShortText
    stages: list[StageEntry] = Field(min_length=1, max_length=200)

    def names(self) -> list[str]:
        """Stage names in registry order."""
        return [s.name for s in self.stages]

    def get(self, name: str) -> StageEntry:
        """One entry by stage name; raises KeyError."""
        for s in self.stages:
            if s.name == name:
                return s
        raise KeyError(name)


def load_registry(path: Optional[Path] = None) -> DocsRegistry:
    """Read a docs registry file (the packaged mirror of the A10 stage list by default)."""
    return DocsRegistry.model_validate(json.loads(Path(path or REGISTRY_FILE).read_text(encoding="utf-8")))


def check_complete(registry: DocsRegistry) -> list[Problem]:
    """RG-01 and RG-06: one finding per (stage, missing field), and one per duplicate stage name. Empty means the cards can be built."""
    problems: list[Problem] = []
    names = registry.names()
    for name in sorted({n for n in names if names.count(n) > 1}):
        problems.append(Problem("RG-06", f"/stages/{name}", REGISTRY_RULES["RG-06"]))
    for stage in registry.stages:
        for fld in stage.missing_fields():
            problems.append(Problem("RG-01", f"/stages/{stage.name}/{fld}", REGISTRY_RULES["RG-01"]))
    return problems


def sync_with_dag(registry: DocsRegistry, dag_registry: Iterable[Any], *, require_all_cards_in_code: bool = False) -> list[Problem]:
    """Compare the docs registry with a `genoarch_dag.StageRegistry` (anything iterable that yields stage specs with name, version, requires, produces and
    resources).

    RG-02 for a stage in code without a card; RG-03 for a version that differs; RG-04 for inputs, outputs or resources that differ where the card states
    them (inputs and outputs are compared only when the stage lists any in code); RG-05 for a card without a stage in code, only when
    `require_all_cards_in_code` is true (the shipped list includes planned stages).
    """
    problems: list[Problem] = []
    in_code: dict[str, Any] = {spec.name: spec for spec in dag_registry}
    cards = {s.name: s for s in registry.stages}
    for name in sorted(in_code):
        spec = in_code[name]
        card = cards.get(name)
        if card is None:
            problems.append(Problem("RG-02", f"/stages/{name}", REGISTRY_RULES["RG-02"]))
            continue
        if card.version != spec.version:
            problems.append(Problem("RG-03", f"/stages/{name}/version", REGISTRY_RULES["RG-03"]))
        for fld, actual in (("inputs", spec.requires), ("outputs", spec.produces), ("resources", spec.resources)):
            stated = getattr(card, fld)
            if fld != "resources" and not actual:
                # a stage with no requires (or no produces) in code reads (or writes) the case itself; the card describes that, nothing to compare
                continue
            if stated and sorted(stated) != sorted(actual):
                problems.append(Problem("RG-04", f"/stages/{name}/{fld}", REGISTRY_RULES["RG-04"]))
    if require_all_cards_in_code:
        for name in sorted(set(cards) - set(in_code)):
            problems.append(Problem("RG-05", f"/stages/{name}", REGISTRY_RULES["RG-05"]))
    return problems


def planned_only(registry: DocsRegistry, dag_registry: Iterable[Any]) -> list[str]:
    """Names of cards that have no stage in code yet (planned stages), for the build log."""
    in_code = {spec.name for spec in dag_registry}
    return [s.name for s in registry.stages if s.name not in in_code]


def limitation_problems(registry: DocsRegistry) -> list[Problem]:
    """DG13: a stage with no limitations fails the build (the page is generated from each stage's limitations)."""
    return [
        Problem("RG-01", f"/stages/{s.name}/limitations", "the known-limitations page needs at least one limitation per stage")
        for s in registry.stages
        if "limitations" in s.missing_fields()
    ]


def stage_mapping(registry: DocsRegistry) -> Mapping[str, StageEntry]:
    """Entries keyed by name."""
    return {s.name: s for s in registry.stages}
