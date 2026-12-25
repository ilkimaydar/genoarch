"""The two registry nodes of S21 on `genoarch_dag` (task B1: "two registry nodes; edges from S05, S08, S09; optional flag").

The upstream artifact names below are INTEGRATION SHIMS: no S05, S08 or S09 package exists yet and the artifact names those stages produce are not in the spec
(UNVERIFIED). `genoarch_dag.StageSpec` has no `optional` field, so "registered optional" (spec section 2) is expressed only through `plan(...,
allow_partial=True)`;
a proposed `optional` field is written in docs/impl/IMP46/PATCH_NOTES.md. Credits per candidate or target (spec section 9, D-S21-10) are not set: the
price is an open decision.
"""

from __future__ import annotations

from typing import Any, Callable

from genoarch_dag import DeterminismClass, Placement, StageRegistry, StageSpec

from ._version import __version__
from .vocab import NODE_LANDSCAPE, NODE_POPULATION

UPSTREAM_CANDIDATES = "candidate_diseases"  # shim: produced by S05 or S08 (name UNVERIFIED)
UPSTREAM_TARGETS = "target_assessment"  # shim: produced by S09 (name UNVERIFIED)
LANDSCAPE_RESOURCES = ("orphadata_science", "fda_oopd_snapshot", "open_targets_platform", "pubmed_eutils", "treatable_seed", "clinicaltrials_gov_api_v2")
POPULATION_RESOURCES = ("clinvar_eutils",)


def build_registry(landscape_fn: Callable[[Any], Any], population_fn: Callable[[Any], Any]) -> StageRegistry:
    """A fresh registry (the default one is left alone) with the two S21 nodes, `t1_api` placement, exact determinism, no GPU and nothing in the browser."""
    registry = StageRegistry()
    registry.register(
        StageSpec(
            name=NODE_LANDSCAPE,
            version=__version__,
            fn=landscape_fn,
            requires=(UPSTREAM_CANDIDATES,),
            produces=(NODE_LANDSCAPE,),
            determinism_class=DeterminismClass.EXACT,
            placement=Placement.T1_API,
            idempotent=True,
            resources=LANDSCAPE_RESOURCES,
        )
    )
    registry.register(
        StageSpec(
            name=NODE_POPULATION,
            version=__version__,
            fn=population_fn,
            requires=(UPSTREAM_TARGETS,),
            produces=(NODE_POPULATION,),
            determinism_class=DeterminismClass.EXACT,
            placement=Placement.T1_API,
            idempotent=True,
            resources=POPULATION_RESOURCES,
        )
    )
    return registry
