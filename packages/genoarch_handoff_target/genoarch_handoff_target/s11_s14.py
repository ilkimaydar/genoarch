"""S11 to S14 (IFC03 rows 36 to 42; sketch A06): a retrieved compound becomes an S14 compound subject.

S11 names the compound by `parent_chembl` with an optional single `name`; S14 wants a `chembl_id`, a list of `names` and the application numbers.
The approved-product list travels in `handoff.s14.approved` of the S11 output (IFC03 row 39). The `exposure` block of SB10 has no slot in S14 and is
not built (row 41, owner or spec choice). VER16-21 asks for one compound reference shape; until then this adapter is that shape.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

import genoarch_safety.models as s14m
from pydantic import ValidationError

from .errors import refuse
from .gate import as_dict


def compound_subject(row: Any, approved: Sequence[Any] = (), *, disease: Optional[s14m.DiseaseRef] = None) -> s14m.Subject:
    """One S14 compound subject from an S11 compound row (a `compounds[]` item, as a dictionary or model).

    `approved` is `handoff.s14.approved` (items with `parent_chembl` and `application`); only the entries of this compound are kept. A row without a
    `parent_chembl` is refused. The role is `repurposing`, the only S11 role (S14 schema). S14 allows no gene and no direction on a compound subject, so
    neither is passed. S14 needs one name at least and S11 may have none: the ChEMBL parent id then stands as the display name (a choice of this adapter,
    listed in PATCH_NOTES.md for genoarch_safety).
    """
    data = as_dict(row)
    compound = data.get("compound") or {}
    chembl = compound.get("parent_chembl")
    if not chembl:
        raise refuse("HO_BAD_SHAPE", "the S11 row has no parent_chembl", rows=("IFC03-L036",))
    applications = []
    for entry in approved:
        item = as_dict(entry)
        if item.get("parent_chembl") == chembl and item.get("application") and item["application"] not in applications:
            applications.append(item["application"])
    names = [compound["name"]] if compound.get("name") else [chembl]
    try:
        return s14m.Subject(
            kind="compound",
            disease=disease,
            compound=s14m.CompoundRef(
                names=names,
                chembl_id=chembl,
                inchikey=compound.get("inchikey"),
                application_numbers=applications or None,
                role="repurposing",
            ),
        )
    except ValidationError as exc:
        raise refuse("HO_BAD_SHAPE", f"S14 rejected the compound subject: {type(exc).__name__}", rows=("IFC03-L036", "IFC03-L037", "IFC03-L039")) from exc


def compound_subjects(s11_out: Any, **context: Any) -> list[s14m.Subject]:
    """Subjects for every ranked compound of an S11 output; rows below the floor and excluded rows are not passed on."""
    out = as_dict(s11_out)
    approved = (out.get("handoff") or {}).get("s14", {}).get("approved", [])
    return [compound_subject(row, approved, **context) for row in out.get("compounds") or []]
