"""The reference tables a run reads besides its fixtures: organ-system table, stage table, tissue coverage, id maps and null sets.

In production each of these is data the owner or a later wave supplies (an organ-system table reviewed by a clinician, backlog task 3; the 200-gene matched
null sets, section 4.3; ortholog tables). This package ships one SYNTHETIC bundle for its example (`examples/reference/reference.synthetic.json`); a
bundle whose
`label` does not start with SYNTHETIC is the caller's responsibility. Nothing here is a real mapping.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

from pydantic import Field, StringConstraints, model_validator

from .models import ClId, HpoId, StrictModel, Symbol, Token, UberonId


class OrganTerm(StrictModel):
    """Where one HPO term acts: tissues, cell types and the organ-system branch used as the calibration stratum (section 4.1 and 5(b))."""

    uberon: tuple[UberonId, ...]
    cell_types: tuple[ClId, ...] = ()
    organ_system: Token


class Ortholog(StrictModel):
    """One model-organism ortholog of a human gene: its Alliance id, the species and the orthology rank (best first)."""

    id: Token
    species: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z_]{2,30}$")]
    rank: Annotated[int, Field(ge=1)]


class PinRow(StrictModel):
    """One dated release of a module's resource (section 6)."""

    version: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    published_at: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
    pin_kind: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,30}$")] = "release"


class SpliceRow(StrictModel):
    """One stored splice prediction of a variant: the four delta scores of a SpliceAI-class predictor (field names UNVERIFIED, from memory) and whether it was
    recomputed against MANE Select, which section 4.5 requires before a precomputed score is used."""

    ds_ag: Annotated[float, Field(ge=0.0, le=1.0)]
    ds_al: Annotated[float, Field(ge=0.0, le=1.0)]
    ds_dg: Annotated[float, Field(ge=0.0, le=1.0)]
    ds_dl: Annotated[float, Field(ge=0.0, le=1.0)]
    mane_select_recomputed: bool

    @property
    def max_delta(self) -> float:
        """The largest of the four delta scores, the usual single summary."""
        return max(self.ds_ag, self.ds_al, self.ds_dg, self.ds_dl)


class ReferenceBundle(StrictModel):
    """Everything a run needs that is neither the case nor a service response."""

    label: Annotated[str, StringConstraints(min_length=8, max_length=300)]
    organ_table: dict[HpoId, OrganTerm]
    stage_table: dict[HpoId, Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,40}$")]]
    stage_order: tuple[str, ...]
    information_content: dict[HpoId, Annotated[float, Field(gt=0.0, allow_inf_nan=False)]] = {}
    tissue_coverage: dict[Token, tuple[UberonId, ...]]
    gencode_ids: dict[Token, dict[Token, Token]] = {}
    hpa_tissue_names: dict[str, UberonId] = {}
    expression_background: dict[Token, dict[UberonId, tuple[float, ...]]] = {}
    network_seeds: dict[HpoId, tuple[Symbol, ...]] = {}
    network_null: dict[Symbol, tuple[Symbol, ...]] = {}
    orthologs: dict[Symbol, tuple[Ortholog, ...]] = {}
    pins: dict[Token, tuple[PinRow, ...]] = {}
    attribution: dict[str, str] = {}
    splice: dict[Token, dict[Token, SpliceRow]] = {}

    @model_validator(mode="after")
    def _stage_labels_known(self) -> ReferenceBundle:
        unknown = set(self.stage_table.values()) - set(self.stage_order)
        if unknown:
            raise ValueError("every stage label of the stage table is in stage_order")
        return self


def load_json(path: Path) -> dict:
    """Read a JSON file as UTF-8 and drop a leading `_label` or `_comment` key (the SYNTHETIC header that fixtures carry)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("a reference file holds one object")
    return {k: v for k, v in data.items() if k not in ("_label", "_comment")}


def load_bundle(path: Path) -> ReferenceBundle:
    """Read and validate a reference bundle."""
    return ReferenceBundle.model_validate(load_json(path))
