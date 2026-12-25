"""S16-16: the mapping of the internal pedigree to the GA4GH Pedigree format, deferred to its 1.0 release (S16 section 3; owner decision D-S16-3).

The recommended default of D-S16-3 is the Phenopacket Family block now and the Pedigree mapping later, so by default this module only says so
(`DEFERRED_D_S16_3`). What is built is the part that needs no knowledge of the target format: a table-driven mapper. The names of the target fields are *not*
in any file read for this package (the GA4GH Pedigree page was stored but its fields were not read; the repository has no root licence file, UNVERIFIED), so
the mapper takes them from a mapping table that a person fills in after reading the format. The shipped table is SYNTHETIC and holds placeholder
names, and every
output of a mapping run says `target_names: UNVERIFIED`.

S16 omits names and birth dates (S16 section 3, "holds names and birth dates, which S16 omits"): the internal pedigree has no slot for either, and a table that
names a target field for one is refused (`MAPPING_FORBIDDEN_TARGET`). Research use only.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_pedigree import NOTICE, Pedigree

from .decisions import Settings, assumed, default_settings
from .errors import WITHHELD, ExtRefused

INTERNAL_FIELDS = ("family_id", "person_id", "father_id", "mother_id", "sex", "affected_status", "proband_id")
VALUE_VOCABULARIES: dict[str, tuple[str, ...]] = {"sex": ("M", "F", "U"), "affected_status": ("A", "N", "?")}  # the internal words of genoarch_pedigree
FORBIDDEN_TARGET_PARTS = ("name", "birth", "dob", "address", "email", "phone")  # S16 carries no names or dates; a target field for one is refused


@dataclass(frozen=True)
class MappingTable:
    """Internal field -> target field, and for the coded fields internal word -> target word. `verified` says whether a person read the format."""

    version_label: str
    verified: bool
    fields: Mapping[str, str]
    values: Mapping[str, Mapping[str, str]]


def load_mapping(table: Any) -> MappingTable:
    """Validate a mapping table (a mapping with `version_label`, `verified`, `fields` and `values`); refuse (`MAPPING_TABLE_INVALID`) anything else."""
    if not isinstance(table, Mapping) or not isinstance(table.get("fields"), Mapping) or not isinstance(table.get("version_label"), str):
        raise ExtRefused("MAPPING_TABLE_INVALID")
    fields = table["fields"]
    values = table.get("values") or {}
    ok = (
        set(fields) == set(INTERNAL_FIELDS)
        and all(isinstance(v, str) and v for v in fields.values())
        and len(set(fields.values())) == len(fields)
        and isinstance(values, Mapping)
        and all(
            k in VALUE_VOCABULARIES and set(v) == set(VALUE_VOCABULARIES[k]) and all(isinstance(x, str) and x for x in v.values()) for k, v in values.items()
        )
        and isinstance(table.get("verified", False), bool)
    )
    if not ok:
        raise ExtRefused("MAPPING_TABLE_INVALID")
    if any(part in target.lower() for target in fields.values() for part in FORBIDDEN_TARGET_PARTS):
        raise ExtRefused("MAPPING_FORBIDDEN_TARGET")
    return MappingTable(table["version_label"], bool(table.get("verified", False)), dict(fields), {k: dict(v) for k, v in values.items()})


def map_pedigree(pedigree: Pedigree, *, settings: Optional[Settings] = None, table: Any = None) -> dict[str, Any]:
    """The pedigree in the target field names of `table`, or, under the default of D-S16-3, a statement that the mapping is deferred."""
    s = settings or default_settings()
    base: dict[str, Any] = {
        "schema": "udp.report_ext.s16_ga4gh_mapping/1",
        "research_use_only": True,
        "notice": NOTICE,
        "default_assumed": assumed(s, "D-S16-3"),
    }
    if s.s16_pedigree_exchange != "pedigree_mapping":
        return {**base, "status": "DEFERRED", "code": "DEFERRED_D_S16_3", "message": WITHHELD["DEFERRED_D_S16_3"]}
    mapping = load_mapping(table)
    f, v = mapping.fields, mapping.values
    persons = [
        {
            f["family_id"]: pedigree.family_id,
            f["person_id"]: p.id,
            f["father_id"]: p.father or "0",
            f["mother_id"]: p.mother or "0",
            f["sex"]: v.get("sex", {}).get(p.sex, p.sex),
            f["affected_status"]: v.get("affected_status", {}).get(p.status, p.status),
        }
        for p in pedigree.persons
    ]
    return {
        **base,
        "status": "MAPPED" if mapping.verified else "MAPPED_UNVERIFIED",
        "target_names": "verified" if mapping.verified else "UNVERIFIED",
        "table_version_label": mapping.version_label,
        "family": {f["family_id"]: pedigree.family_id, f["proband_id"]: pedigree.proband},
        "persons": persons,
    }


__all__ = ["FORBIDDEN_TARGET_PARTS", "INTERNAL_FIELDS", "MappingTable", "VALUE_VOCABULARIES", "load_mapping", "map_pedigree"]
