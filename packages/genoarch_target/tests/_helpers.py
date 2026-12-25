"""Shared test helpers: fixture loading, the worked-example bundle, and a small builder for targets, slices and the S09 worked example."""

from __future__ import annotations

import copy
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from genoarch_target import CaseBundle, OpenTargetsSlice, Target
from genoarch_target.assess import assess_target
from genoarch_target.models import Params, SubstepInputs, Tier3Input

PACKAGE_DIR = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXAMPLES = PACKAGE_DIR / "examples"
RUN_UTC = "2026-12-25T00:00:00Z"
AS_OF = "2026-12-25"


def spec_file_or_skip(name: str, environ: Mapping[str, str] | None = None) -> Path:
    """The planning spec file `name` from the folder that GENOARCH_SPEC_DIR names. The file is outside the repository, so a missing variable or file
    skips the test and says why; it never lets a comparison pass by doing nothing (VER16-15). The message never repeats the caller's path."""
    root = (os.environ if environ is None else environ).get("GENOARCH_SPEC_DIR", "")
    if not root:
        pytest.skip(f"GENOARCH_SPEC_DIR is not set; it must name the planning stages folder that holds {name!r}")
    path = Path(root) / name
    if not path.is_file():
        pytest.skip(f"GENOARCH_SPEC_DIR is set but its folder does not hold {name!r}; it must name the planning stages folder")
    return path


def load(rel: str) -> Any:
    path = FIXTURES / rel
    return json.loads(path.read_text(encoding="utf-8"))


def sb9(name: str) -> Any:
    return load(f"sb9/{name}")


def bundle_dict() -> dict[str, Any]:
    return json.loads((EXAMPLES / "worked_example.synthetic.json").read_text(encoding="utf-8"))


def bundle() -> CaseBundle:
    return CaseBundle.model_validate(bundle_dict())


def make_target(
    consequence: str = "missense_variant",
    *,
    moi: str = "AD",
    zygosity: str = "het",
    nmd: str | None = "not_applicable",
    splice: bool | None = None,
    symbol: str = "GENE_T",
    disease_label: str = "synthetic syndrome T",
    tissues: tuple[str, ...] = ("UBERON:9999991",),
    extra: dict[str, Any] | None = None,
    variants: list[dict[str, Any]] | None = None,
) -> Target:
    """A synthetic target with one variant (or the given variants)."""
    raw: dict[str, Any] = {
        "gene": {"symbol": symbol, "ensembl": f"SYNTH:{symbol}"},
        "disease": {"id": "SYNTH:DIS_T", "label": disease_label},
        "moi": moi,
        "variants": variants
        if variants is not None
        else [{"id": "SYN-VT", "consequence": consequence, "zygosity": zygosity, "nmd": nmd, "splice_evidence": splice}],
        "affected_tissues": list(tissues),
    }
    raw.update(extra or {})
    return Target.model_validate(raw)


def make_slice(**overrides: Any) -> OpenTargetsSlice:
    base: dict[str, Any] = {
        "status": "ok",
        "version": "26.09",
        "released": "2026-09-17",
        "retrieved_utc": RUN_UTC,
        "lof_oe_upper": 0.74,
        "is_essential": False,
        "tractability": {"small_molecule": False, "antibody": False, "protac": False},
        "safety_liabilities": [],
        "evidence_rows": [],
    }
    base.update(overrides)
    return OpenTargetsSlice.model_validate(base)


def assess(
    target: Target,
    *,
    ot: OpenTargetsSlice | None = None,
    tier3: Tier3Input | None = None,
    sub: SubstepInputs | None = None,
    alpha: float = 0.1,
    params: Params | None = None,
    **kwargs: Any,
):
    return assess_target(
        target, case_id="SYNTH-TEST-001", alpha=alpha, params=params or Params(), as_of=AS_OF, run_utc=RUN_UTC, ot=ot, tier3=tier3, sub=sub, **kwargs
    )


def s4c_full() -> dict[str, Any]:
    return copy.deepcopy(sb9("s4c_mock.synthetic.json"))
