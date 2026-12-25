"""Provenance of a Step 10 run (backlog tasks 10 and 13): the `Provenance` record, the resource pins and the workflow events.

The record follows the contract (spec section 2) and the list of what is recorded per run (section 6). Pins are built with `genoarch_schema.PinRef`
and events are written with `genoarch_prov.ProvenanceLog`, so this package adds no provenance format of its own. Resource ids in the pins are
package-chosen slugs (the register's row ids are not slugs; mapping them is an integration step, UNVERIFIED).
"""

import hashlib
from collections.abc import Sequence
from typing import Any, Protocol

from genoarch_schema import PinRef, sha256_hex

from .asof import predictor_postdates_asof, training_cutoff
from .calibration import Calibrator
from .contract import Provenance, S10Input, Site
from .evidence import S10Evidence
from .licence import SITE_BASIS_SOURCE, SOURCE_CLASS, combine, taints_for
from .select import Choice, Selection


class EventSink(Protocol):
    """Anything with the `append` of `genoarch_prov.ProvenanceLog`."""

    def append(self, kind: str, **fields: Any) -> dict[str, Any]: ...


def sequence_digest(sequence: str) -> str:
    """SHA-256 of the reference sequence text (section 4, step 1: fetch the reference sequence and hash it)."""
    return hashlib.sha256(sequence.encode("ascii")).hexdigest()


def build_provenance(inp: S10Input, ev: S10Evidence, selection: Selection, sites: Sequence[Site], extra_flags: Sequence[str]) -> Provenance:
    """The provenance record for a run: versions and dates of what was used, the licence class, the taint and the contamination flags."""
    chosen: Choice | None = selection.chosen
    asof = inp.knowledge_asof
    afdb = chosen.candidate if chosen is not None and chosen.source == "afdb" else None
    classes = []
    if chosen is not None:
        classes.append(SOURCE_CLASS[chosen.source])
    for site in sites:
        source = SITE_BASIS_SOURCE.get(site.basis)
        if source is not None:
            classes.append(SOURCE_CLASS[source])
    flags = list(selection.provenance_flags) + list(extra_flags)
    predictor_key = "alphafold_db" if afdb is not None else None
    if predictor_key is not None:
        released = [c.initial_release_date for c in ev.pdb_candidates]
        if predictor_postdates_asof(predictor_key, asof, released):
            flags.append("predictor_postdates_asof")
    restrictions = taints_for(inp.user_structure.origin) if chosen is not None and chosen.source == "user_upload" and inp.user_structure is not None else []
    return Provenance(
        knowledge_asof=asof,
        asof_exact=not (chosen is not None and chosen.model_postdates_asof),
        pdb_snapshot=ev.pdb_snapshot,
        sifts_snapshot=ev.sifts_snapshot,
        afdb_version=afdb.version if afdb is not None else None,
        afdb_model_created=afdb.model_created if afdb is not None else None,
        uniprot_seq_sha256=sequence_digest(ev.uniprot.sequence),
        predictor=None,
        predictor_rev=None,
        predictor_training_cutoff=training_cutoff(predictor_key) if predictor_key is not None else None,
        use_restrictions=restrictions,
        licence_class=combine(classes),
        contamination_flags=sorted(set(flags)),
    )


def build_pins(ev: S10Evidence, selection: Selection, calibrators: Sequence[Calibrator]) -> list[PinRef]:
    """Pins for what the run used, numbered from 1 in a fixed order: reference sequence, structure snapshots, model version, calibrators."""
    pins: list[PinRef] = []

    def add(resource_id: str, label: str, published: str | None, quality: str | None, sha: str | None) -> None:
        pins.append(PinRef(pin_id=len(pins) + 1, resource_id=resource_id, version_label=label, published_at=published, date_quality=quality, sha256=sha))

    add(
        "uniprot_rest",
        f"UniProt retrieved {ev.uniprot.retrieved.isoformat()}",
        ev.uniprot.retrieved.isoformat(),
        "observed",
        sequence_digest(ev.uniprot.sequence),
    )
    if ev.pdb_snapshot is not None:
        add("rcsb_pdb", f"PDB snapshot {ev.pdb_snapshot.isoformat()}", ev.pdb_snapshot.isoformat(), "observed", None)
    if ev.sifts_snapshot is not None:
        add("pdbe_sifts", f"SIFTS snapshot {ev.sifts_snapshot.isoformat()}", ev.sifts_snapshot.isoformat(), "observed", None)
    chosen = selection.chosen
    if chosen is not None and chosen.source == "afdb":
        add("alphafold_db", f"AlphaFold DB version {chosen.candidate.version}", chosen.candidate.model_created.isoformat(), "release", None)
    for cal in sorted(calibrators, key=lambda c: c.calibration_id):
        add("s10_calibrator", cal.calibration_id, cal.created.isoformat(), "release", sha256_hex(cal.model_dump(mode="json")))
    return pins


def record_events(
    sink: EventSink, *, run_id: str, at: str, stage: str, status: str, output_hash: str, params_hash: str, detail: dict[str, Any] | None = None
) -> None:
    """Write `stage_started` and the end event of one stage to a provenance log: `stage_succeeded` or `stage_abstained` or `stage_denied`.

    `at` is supplied by the caller (the log never reads a clock). `status` is `succeeded`, `abstained` or `denied`.
    """
    end = {"succeeded": "stage_succeeded", "abstained": "stage_abstained", "denied": "stage_denied"}[status]
    sink.append("stage_started", run_id=run_id, at=at, stage=stage, params_hash=params_hash)
    sink.append(end, run_id=run_id, at=at, stage=stage, params_hash=params_hash, output_hash=output_hash, detail=detail or {})


__all__ = ["EventSink", "build_pins", "build_provenance", "record_events", "sequence_digest"]
