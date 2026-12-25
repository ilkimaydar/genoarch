"""SB12-23 leftovers: fixture readers for Cellosaurus, hPSCreg, IMPC and the Chemical Probes Portal, with licence labels and the share-alike taint.

No live reader exists: the request paths of these services are not in the plan files, and their terms are LICENCE-flagged, so a reader here takes a
SYNTHETIC record list and nothing else. Labels follow SB12 section 3 (R13 brief item 9; theme TH08 and TH09 default: the register wins): Cellosaurus
and IMPC terms UNVERIFIED, the hPSCreg API page states no licence, and the Chemical Probes Portal is CC BY-SA 4.0, share-alike, so everything from it
carries a taint and stays out of release 1 (SB12-D9 default, DEFAULT_ASSUMED). A fixture cannot supply a licence: the reader assigns it.
``ResourceDb`` of the sibling package has no value for the Chemical Probes Portal, so its records live in a local ``ProbeRecord`` model, never in a
plan card (a spec conflict, listed in the report).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Literal

from genoarch_translation.models import ResourceRef

from .base import Ext, unverified
from .defaults import DEFAULT_SETTINGS, DefaultLabel, DefaultSettings, label, licence_label

ID_SHAPE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9:._-]{0,63}$")
PROBES_DB = "ChemicalProbesPortal"
# db -> (record kinds a fixture may carry, licence label of SB12 section 3, register note id)
READERS: Dict[str, Any] = {
    "Cellosaurus": (("cell_line_record",), "UNVERIFIED", "LICENCE:cellosaurus_impc"),
    "hPSCreg": (("ipsc_line_record",), "not_stated", "LICENCE:hpscreg"),
    "IMPC": (("existing_model_record", "existing_allele_record"), "UNVERIFIED", "LICENCE:cellosaurus_impc"),
}


class ReaderRefused(ValueError):
    """A fixture record broke a reader rule; the message names the rule and the position, never the value."""


class ProbeRecord(Ext):
    """integration shim: a Chemical Probes Portal record (no ``ResourceDb`` value exists for it)."""

    record_id: str
    licence: Literal["BY-SA-4.0"] = "BY-SA-4.0"
    taint: Literal["CC-BY-SA-4.0"] = "CC-BY-SA-4.0"


class ResourceReadout(Ext):
    refs: List[ResourceRef]
    probes: List[ProbeRecord]
    n_probes_excluded: int
    export_taint: List[str]
    default_assumed: List[DefaultLabel]
    unverified: List[str]


def read_resource_records(doc: Dict[str, Any], settings: DefaultSettings = DEFAULT_SETTINGS) -> ResourceReadout:
    """Read a synthetic record list ``{"records": [{"db", "kind", "id", "url"?}]}`` into ``ResourceRef`` values (and probe records when allowed)."""
    refs: List[ResourceRef] = []
    probes: List[ProbeRecord] = []
    excluded = 0
    notes = {"LICENCE:probes_portal"}
    for index, rec in enumerate(doc.get("records", [])):
        where = f"records/{index}"
        if "licence" in rec or "taint" in rec:
            raise ReaderRefused(f"{where}: a fixture cannot supply a licence or a taint")
        db, rid = rec.get("db"), rec.get("id")
        if not isinstance(rid, str) or not ID_SHAPE.fullmatch(rid):
            raise ReaderRefused(f"{where}: id_shape")
        if db == PROBES_DB:
            if settings.d9_probes == "excluded":
                excluded += 1
            else:
                probes.append(ProbeRecord(record_id=rid))
            continue
        if db not in READERS:
            raise ReaderRefused(f"{where}: db_not_in_list")
        kinds, licence, note = READERS[db]
        if rec.get("kind") not in kinds:
            raise ReaderRefused(f"{where}: kind_not_allowed_for_db")
        notes.add(note)
        refs.append(ResourceRef(db=db, kind=rec["kind"], id=rid, url=None, licence=licence))
    flags = [unverified("15g", "cellosaurus_impc_terms_unread"), unverified("15g", "reader_paths_not_in_plan_files")]
    return ResourceReadout(
        refs=sorted(refs, key=lambda r: (r.db, r.id)),
        probes=sorted(probes, key=lambda p: p.record_id),
        n_probes_excluded=excluded,
        export_taint=sorted({p.taint for p in probes} | {r.taint for r in refs if r.taint}),
        default_assumed=[label("SB12-D9", settings), *(licence_label(n) for n in sorted(notes))],
        unverified=flags,
    )
