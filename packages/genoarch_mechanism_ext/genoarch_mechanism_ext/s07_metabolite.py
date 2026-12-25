"""S07 backlog task 8: the metabolite lane, corroboration only (research use only).

S07 section 4: per-feature z-scores against a reference plasma cohort, read by pathway; false negatives occur for some disorders, so version 1 only
corroborates. A metabolite hit may support a candidate; a clean result never counts against anything (the omics signature rule gives the lane `possible`,
never `expected`). The expectations come from a table of Reactome and Rhea style rows (candidate gene to expected feature and direction); both are open
(Reactome CC0, Rhea CC BY 4.0, section 3), HMDB is excluded (CC BY-NC 4.0) and ChEBI is UNVERIFIED, so a ChEBI row is class D and request-scoped under OD-031
option A, blocked under B and excluded under C. The table here is SYNTHETIC; no source is read.

Statistics: z = (value - reference mean) / reference sd per feature; for a candidate, the z-scores of its measured expected features are signed so that the
expected direction is positive and combined by Stouffer's method (sum / sqrt(k)); the one-sided p is the normal tail. A feature whose reference has
fewer than 30
samples is not used (S07 section 4 gate, "my pick"). Reading by pathway reports the same combination per pathway. `effect` is the mean signed z (S07 names no
metabolite effect; UNVERIFIED).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Literal, Optional

from genoarch_omics import Candidate, Lane, LaneRow, Reference, parse_model
from genoarch_omics.rules import N_REF_MIN
from pydantic import BaseModel, ConfigDict, Field

from .defaults import ASSUMED, AssumedDefaults
from .s07_registry import registry_class

Token = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
Symbol = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")]
SOURCE_RESOURCE = {"Reactome": "reactome", "Rhea": "rhea", "ChEBI": "chebi"}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Feature(_Strict):
    """One measured feature with its reference summary (plain tokens; no vendor id is required)."""

    feature_id: Token
    value: Annotated[float, Field(allow_inf_nan=False)]
    ref_mean: Annotated[float, Field(allow_inf_nan=False)]
    ref_sd: Annotated[float, Field(gt=0.0, allow_inf_nan=False)]
    n_ref: Annotated[int, Field(ge=0)]


class Expectation(_Strict):
    """What a candidate's mechanism predicts for one feature: direction and the pathway it is read under."""

    feature_id: Token
    direction: Literal["up", "down"]
    pathway: Token
    source: Literal["Reactome", "Rhea", "ChEBI"]


class ExpectationTable(_Strict):
    """Gene symbol to expectations. SYNTHETIC in this package."""

    label: Annotated[str, Field(min_length=8, max_length=300)]
    genes: dict[Symbol, tuple[Expectation, ...]]


@dataclass(frozen=True)
class MetaboliteCall:
    """The combined result for one candidate."""

    candidate_id: str
    features: tuple[str, ...]
    z_signed: tuple[float, ...]
    stouffer_z: float
    p: float


@dataclass(frozen=True)
class MetaboliteReport:
    """The lane's calls, the pathway readings and what was left out, with reasons."""

    calls: tuple[MetaboliteCall, ...]
    pathways: dict[str, float]
    skipped: tuple[tuple[str, str], ...]
    labels: tuple[dict[str, str], ...]


def z_score(feature: Feature) -> float:
    """(value - reference mean) / reference sd."""
    return (feature.value - feature.ref_mean) / feature.ref_sd


def normal_tail(z: float) -> float:
    """P(Z >= z) for a standard normal, from the complementary error function."""
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def stouffer(zs: Sequence[float]) -> float:
    """Stouffer's combined z: the sum divided by the square root of the count. Raises ValueError for no values."""
    if not zs:
        raise ValueError("no z-scores to combine")
    return sum(zs) / math.sqrt(len(zs))


def _usable(expectation: Expectation, settings: AssumedDefaults) -> Optional[str]:
    cls = registry_class(SOURCE_RESOURCE[expectation.source], settings)
    return cls.blocked


def build_metabolite_lane(
    candidates: Sequence[Candidate],
    features: Sequence[Feature],
    table: ExpectationTable,
    reference: Reference,
    pipeline: Mapping[str, str],
    qc: Mapping[str, float | bool] | None = None,
    settings: AssumedDefaults = ASSUMED,
) -> tuple[Optional[Lane], MetaboliteReport]:
    """The metabolite `Lane` for `genoarch_omics.run_s07` and a report. The lane is None when the reference is too small or no candidate can be tested."""
    labels = tuple(settings.labels("OD-031"))
    measured = {f.feature_id: f for f in features}
    skipped: list[tuple[str, str]] = []
    if reference.n_ref < N_REF_MIN:
        return None, MetaboliteReport((), {}, (("lane", f"input_out_of_domain: n_ref below {N_REF_MIN}"),), labels)
    calls: list[MetaboliteCall] = []
    by_pathway: dict[str, list[float]] = {}
    for candidate in sorted(candidates, key=lambda c: c.id):
        expectations = table.genes.get(candidate.gene_symbol, ())
        zs, names = [], []
        for expectation in expectations:
            blocked = _usable(expectation, settings)
            feature = measured.get(expectation.feature_id)
            if blocked is not None:
                skipped.append((f"{candidate.id}:{expectation.feature_id}", blocked))
            elif feature is None:
                skipped.append((f"{candidate.id}:{expectation.feature_id}", "not measured"))
            elif feature.n_ref < N_REF_MIN:
                skipped.append((f"{candidate.id}:{expectation.feature_id}", f"reference has fewer than {N_REF_MIN} samples"))
            else:
                z = z_score(feature) * (1.0 if expectation.direction == "up" else -1.0)
                zs.append(z)
                names.append(expectation.feature_id)
                by_pathway.setdefault(expectation.pathway, []).append(z)
        if not zs:
            skipped.append((candidate.id, "not_testable: no expected feature was usable"))
            continue
        combined = stouffer(zs)
        calls.append(MetaboliteCall(candidate.id, tuple(names), tuple(round(z, 4) for z in zs), round(combined, 4), normal_tail(combined)))
    pathways = {name: round(stouffer(zs), 4) for name, zs in sorted(by_pathway.items())}
    if not calls:
        return None, MetaboliteReport((), pathways, tuple(skipped), labels)
    rows = [LaneRow(candidate_id=c.candidate_id, p=min(1.0, max(0.0, c.p)), effect=round(sum(c.z_signed) / len(c.z_signed), 4)) for c in calls]
    lane = parse_model(  # a refusal names places only (BundleInvalid), never a value
        Lane,
        {
            "lane": "metabolite",
            "pipeline": dict(pipeline),
            "reference": reference.model_dump(mode="json"),
            "qc": dict(qc or {}),
            "rows": [r.model_dump(mode="json") for r in rows],
        },
    )
    return lane, MetaboliteReport(tuple(calls), pathways, tuple(skipped), labels)


def non_rna_reference(kind: Literal["byo", "public"], n_ref: int, sha256: str, licence_class: Literal["A", "B", "C", "D"], tissue: str) -> Reference:
    """A `Reference` for a lane that is not RNA. S07 section 2 gives every `Reference` the RNA fields build, annotation, strand, paired and library;
    for protein and
    metabolite lanes they carry no meaning, so they hold `not_applicable`, `False` and the placeholder `polyA` (a spec gap listed in the report)."""
    return Reference(
        kind=kind,
        n_ref=n_ref,
        sha256=sha256,
        licence_class=licence_class,
        build="not_applicable",
        annotation="not_applicable",
        strand="not_applicable",
        paired=False,
        library="polyA",
        tissue=tissue,
    )
