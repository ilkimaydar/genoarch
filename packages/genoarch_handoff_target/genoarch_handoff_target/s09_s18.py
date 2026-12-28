"""S09 to S18 (IFC03 rows 43 to 51; sketch A07, amendment AM16): the S09 object bound to the run, so that S18 admits it.

S18 refuses any S09 object that has no run id and no digest recorded for it (rule RT-06). IMP39 emits neither and defines no digest rule (VER16-09), so the
orchestrator side stamps them here: the run id goes into the object, the digest is `genoarch_feasibility.digest_of_raw` (canonical JSON of
`genoarch_schema.sha256_hex`) over the object as it is passed to S18, and the run record keeps the digest by target id. `moi` is an S09 input that the
output does not echo (row 45); it is copied into `mechanism.moi` before the digest is taken, and the digest of the object as S09 wrote it is kept apart.
The target id rule is a proposal (row 44): gene and disease joined by a separator that the S18 identifier pattern accepts.
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Optional, Sequence

from genoarch_feasibility import S09Block, digest_of_raw
from genoarch_feasibility.models import DiseaseRef, GeneRef, RunRecordRef, S18Request
from genoarch_feasibility.models import Target as S18Target
from genoarch_schema import sha256_hex
from pydantic import BaseModel, ConfigDict, ValidationError

from .errors import refuse
from .gate import as_dict
from .settings import Settings

_IDENT = re.compile(r"^[A-Za-z0-9_.:\-]{1,64}$")  # the S18 identifier pattern; a test compares it with the sibling


class S18Binding(BaseModel):
    """One S09 object bound to a run: the id, the object S18 reads, the digest the run records and the digest of the object as S09 wrote it."""

    model_config = ConfigDict(extra="forbid", frozen=True, arbitrary_types_allowed=True)

    target_id: str
    block: S09Block
    run_digest: str
    source_digest: str
    default_assumed: tuple[str, ...] = ()


def target_id_for(ensembl: str, disease_id: str, settings: Settings = Settings()) -> str:
    """The proposed target id (IFC03 row 44): gene id, separator, disease id. Refused when it does not fit the S18 identifier pattern."""
    candidate = f"{ensembl}{settings.target_id_separator}{disease_id}"
    if not _IDENT.match(candidate):
        raise refuse("HO_BAD_SHAPE", "the gene and disease ids do not make a valid S18 target id", rows=("IFC03-L044",))
    return candidate


def bind_s09(s09_out: Any, *, run_id: str, moi: Optional[str] = None, settings: Settings = Settings()) -> S18Binding:
    """Stamp `run_id` (and `mechanism.moi` when given) on a copy of the S09 object and take its digest; the input is not changed."""
    out = as_dict(s09_out)
    echo = out.get("target") or {}
    ensembl = (echo.get("gene") or {}).get("ensembl")
    disease_id = (echo.get("disease") or {}).get("id")
    if not ensembl or not disease_id:
        raise refuse("HO_BAD_SHAPE", "the S09 object has no target echo, so no target id can be made", rows=("IFC03-L044", "IFC03-L063"))
    raw = {**out, "run_id": run_id}
    if moi is not None and isinstance(out.get("mechanism"), Mapping):
        raw["mechanism"] = {**out["mechanism"], "moi": moi}
    run_digest = digest_of_raw(raw)
    try:
        block = S09Block(**raw, sha256=run_digest)
    except ValidationError as exc:
        raise refuse("HO_BAD_SHAPE", f"S18 rejected the S09 object: {type(exc).__name__}", rows=("IFC03-L043",)) from exc
    return S18Binding(
        target_id=target_id_for(ensembl, disease_id, settings),
        block=block,
        run_digest=run_digest,
        source_digest=sha256_hex(out),
        default_assumed=tuple(settings.labels("target_id_separator")),
    )


def s18_target(
    binding: S18Binding,
    *,
    symbol: str,
    tissues: Sequence[str],
    mesh: Optional[str] = None,
) -> S18Target:
    """The S18 target for a binding. The symbol and the tissues come from S09's gene echo and the affected tissues (S06 or the case)."""
    echo = binding.block.model_extra or {}
    gene = (echo.get("target") or {}).get("gene") or {}
    disease = (echo.get("target") or {}).get("disease") or {}
    try:
        return S18Target(
            target_id=binding.target_id,
            gene=GeneRef(symbol=symbol, ensembl=gene["ensembl"], species="human"),
            disease=DiseaseRef(id=disease["id"], mesh=mesh),
            s09=binding.block,
            tissues=list(tissues),
        )
    except (KeyError, ValidationError) as exc:
        raise refuse("HO_BAD_SHAPE", f"S18 rejected the target: {type(exc).__name__}", rows=("IFC03-L044",)) from exc


def s18_request(
    case_id: str,
    asof: str,
    bindings: Sequence[S18Binding],
    targets: Sequence[S18Target],
    *,
    run_id: str,
    usage_today: int,
    egress_ceiling: str,
) -> S18Request:
    """The S18 request with the run record holding each binding's digest by target id. `usage_today` and `egress_ceiling` have no default here."""
    record = RunRecordRef(run_id=run_id, s09_sha256={binding.target_id: binding.run_digest for binding in bindings})
    try:
        return S18Request(
            case_ref=case_id,
            purpose="drug_development_research",
            asof=asof,
            run_record=record,
            usage_today=usage_today,
            egress_ceiling=egress_ceiling,
            targets=list(targets),
        )
    except ValidationError as exc:
        raise refuse("HO_BAD_SHAPE", f"S18 rejected the request: {type(exc).__name__}", rows=("IFC03-L043",)) from exc
