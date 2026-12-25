"""Identifier adapters: case id, member ids, variant keys (MT included), structural event ids, HGVS qualification.

Rows: IFC01-CASEID, IFC01-MEMBERID, IFC01-S03SAMPLEID, IFC01-VARKEY_MT, IFC01-SVID, IFC01-S03IDFORM, IFC01-HGVSFORM; themes TH01, TH02, TH03 of IFC04.
Each function composes a shipped package (`genoarch_intake.bridge.derive_case_id`, `genoarch_interop.build_pedigree` and `normalise_key_text`,
`genoarch_svcnv.merge.event_id`, `genoarch_reconcile` VariantId) and adds only the missing step.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Optional

import genoarch_interop
from genoarch_intake.bridge import derive_case_id
from genoarch_interop import PedigreeError, Person, build_pedigree, is_canonical_key
from genoarch_schema import identifier_shape
from genoarch_svcnv.merge import event_id as _svcnv_event_id
from pydantic import TypeAdapter, ValidationError

from .errors import HandoffRefused

CASE_ID = re.compile(r"^case_[0-9a-z]{8,26}$")  # genoarch_schema.case.CaseId, restated for a cheap pre-check; the schema model stays the validator of record
MAX_LABEL = 64
_CONTIG = r"(?:[1-9]|1[0-9]|2[0-2]|X|Y|MT)"
# S20 section 2: sv-<chrom>-<start>-<end>-<type>; the type list is UNVERIFIED
SV_EVENT = re.compile(rf"^sv-({_CONTIG})-([1-9][0-9]{{0,9}})-([1-9][0-9]{{0,9}})-([A-Z]{{2,12}})$")
VariantIdKind = Literal["variant_key", "sv_event"]


# ---- A01: case id ----------------------------------------------------------------------------------------------------------------


def case_id_for(label: str) -> str:
    """The platform `CaseId` for a case label such as the `SYN-0001` that the stage specs print (IFC01-CASEID).

    A label that already is a `CaseId` is returned unchanged, so the call is idempotent. Any other label goes through the intake bridge's
    `derive_case_id`, so a case that came through S19 and a spec fixture with the same text get the same id. The label itself belongs in a label field
    and is never an id or a join key (IFC04 amendment AM03).
    """
    if not isinstance(label, str) or not 1 <= len(label) <= MAX_LABEL or label != label.strip() or identifier_shape(label) is not None:
        raise HandoffRefused("CASE_LABEL_INVALID")
    return label if CASE_ID.match(label) else derive_case_id(label)


def case_id_table(labels: Iterable[str]) -> dict[str, str]:
    """Label to `CaseId` for several labels; two labels that map to one id would make one case of two, so that is refused."""
    table = {label: case_id_for(label) for label in labels}
    if len(set(table.values())) != len(table):
        raise HandoffRefused("CASE_LABEL_INVALID", cause="two labels give one id")
    return table


# ---- A02: sample ids to member ids -----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SampleMembers:
    """The translation between S02 sample pseudonyms (`S1` ... `Sn`, in file order) and CaseSpec member ids (`P`, `F`, `M`, `S1` ...).

    The same string means different things on the two sides (S02's `S1` is the first sample; a member `S1` is the first other relative), so every
    reading goes through `sample_to_member` and never reuses a string. `name_to_member` holds the file's own sample names and stays on the device
    (S02 never exports them). `unmapped` lists the S02 pseudonyms whose sample is not in the pedigree: they are reported, never dropped silently.
    """

    sample_to_member: dict[str, str]
    name_to_member: dict[str, str]
    members: list[dict[str, Any]]
    unmapped: tuple[str, ...]

    def member_to_sample(self) -> dict[str, str]:
        """The inverse of `sample_to_member`."""
        return {member: sample for sample, member in self.sample_to_member.items()}


def sample_members(sample_map: Mapping[str, str], pedigree: Sequence[Any], proband_name: str) -> SampleMembers:
    """Place the samples of an S02 `VariantSet.sample_map` (pseudonym to file name) in a pedigree and give each person the CaseSpec member id.

    `pedigree` holds objects or mappings with `id` (the file's sample name), `father`, `mother` and optionally `sex` ("M", "F", "unknown") and
    `affected` ("affected", "unaffected", "unknown") - the shape of S02's `PedMember`. The member ids come from `genoarch_interop.build_pedigree`:
    the proband is `P`, its father `F`, its mother `M`, everyone else `S1` ... in the order of their names.
    """
    if not isinstance(sample_map, Mapping) or not sample_map or not all(isinstance(k, str) and isinstance(v, str) for k, v in sample_map.items()):
        raise HandoffRefused("SAMPLE_MAP_INVALID")
    if proband_name not in sample_map.values():
        raise HandoffRefused("PROBAND_SAMPLE_UNKNOWN")
    people = []
    for item in pedigree:
        get = item.get if isinstance(item, Mapping) else (lambda key, default=None, _o=item: getattr(_o, key, default))
        people.append(Person(key=str(get("id")), father=get("father"), mother=get("mother"), sex=get("sex", "unknown") or "unknown",
                             affected=get("affected", "unknown") or "unknown"))
    try:
        built = build_pedigree(people, proband_name)
    except PedigreeError as exc:
        raise HandoffRefused("PEDIGREE_INVALID", cause=exc.reason) from exc
    sample_to_member = {pseudo: built.id_map[name] for pseudo, name in sample_map.items() if name in built.id_map}
    unmapped = tuple(sorted(pseudo for pseudo, name in sample_map.items() if name not in built.id_map))
    return SampleMembers(sample_to_member, dict(built.id_map), built.members, unmapped)


# ---- A03: variant ids ------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SvEventParts:
    """The parts of an S20 event id."""

    chrom: str
    start: int
    end: int
    svtype: str


def sv_event_id(chrom: str, start: int, end: int, svtype: str) -> str:
    """The S20 event id `sv-<chrom>-<start>-<end>-<type>` (the format of `genoarch_svcnv.merge.event_id`), refused when a part is out of range.

    The contig set is the one of the variant key (1 to 22, X, Y, MT); the type must be 2 to 12 upper-case letters (the value list is UNVERIFIED:
    the S20 spec names DEL and INV in its example and gives no closed list).
    """
    if isinstance(start, bool) or isinstance(end, bool) or not isinstance(start, int) or not isinstance(end, int) or start < 1 or end < start:
        raise HandoffRefused("SV_EVENT_INVALID")
    text = _svcnv_event_id(str(chrom), start, end, str(svtype))
    if SV_EVENT.match(text) is None:
        raise HandoffRefused("SV_EVENT_INVALID")
    return text


def parse_sv_event(text: Any) -> SvEventParts:
    """The parts of an event id, or `VARIANT_ID_INVALID`."""
    match = SV_EVENT.match(text) if isinstance(text, str) else None
    if match is None or int(match.group(3)) < int(match.group(2)):
        raise HandoffRefused("VARIANT_ID_INVALID")
    return SvEventParts(match.group(1), int(match.group(2)), int(match.group(3)), match.group(4))


def classify_variant_id(text: Any) -> Optional[VariantIdKind]:
    """`variant_key` for a canonical key, `sv_event` for an event id, None for anything else. A key and an event id never overlap (`sv-` is not a contig)."""
    if is_canonical_key(text):
        return "variant_key"
    match = SV_EVENT.match(text) if isinstance(text, str) else None
    if match is not None and int(match.group(3)) >= int(match.group(2)):
        return "sv_event"
    return None


def variant_key_for(text: Any, **options: Any) -> str:
    """The canonical `chrom-pos-ref-alt` key for a variant written as one string, the mitochondrion included (`chrM:100:A:G` and `M-100-A-G` give `MT-100-A-G`).

    An event id is returned unchanged (S20 keeps its own id form); anything the key library refuses raises `VARIANT_ID_INVALID` with the library's code
    as `cause`. `options` go to `genoarch_interop.normalise_key_text` (for example `build`).
    """
    if classify_variant_id(text) == "sv_event":
        return text
    result = genoarch_interop.normalise_key_text(text, **options)
    if not result.ok or result.key is None:
        raise HandoffRefused("VARIANT_ID_INVALID", cause=result.code)
    return result.key


@dataclass(frozen=True)
class IdSplit:
    """Ids sorted by kind. `invalid` keeps the position of each refused id (never its text)."""

    keys: tuple[str, ...]
    events: tuple[str, ...]
    invalid: tuple[int, ...]


def split_variant_ids(ids: Iterable[Any]) -> IdSplit:
    """Split a mixed list into variant keys, event ids and refused positions. Nothing is dropped: every input position lands in exactly one place."""
    keys: list[str] = []
    events: list[str] = []
    invalid: list[int] = []
    for position, item in enumerate(ids):
        kind = classify_variant_id(item)
        if kind == "variant_key":
            keys.append(item)
        elif kind == "sv_event":
            events.append(item)
        else:
            invalid.append(position)
    return IdSplit(tuple(keys), tuple(events), tuple(invalid))


def _s05_variant_id_adapter() -> TypeAdapter:
    from genoarch_reconcile._base import VariantId  # imported late: genoarch_reconcile needs core/ on the path

    return TypeAdapter(VariantId)


def s05_accepts(variant_id: str) -> bool:
    """True when S05's own `VariantId` pattern takes the id. Asked of the installed model each time, so a later widening of that pattern (patch note
    AM01) opens the gate without a change here. Today it refuses `MT-` keys and event ids (IFC01-VARKEY_MT, IFC01-SVID)."""
    try:
        _s05_variant_id_adapter().validate_python(variant_id)
    except ValidationError:
        return False
    return True


@dataclass(frozen=True)
class S05IdGate:
    """`accepted` may go into an S05 input; `held` may not yet (the id form is refused by S05), each with the reason code. Nothing is rewritten or dropped."""

    accepted: tuple[str, ...]
    held: tuple[tuple[str, str], ...]


def s05_id_gate(ids: Iterable[str]) -> S05IdGate:
    """Hold back the ids that S05's pattern refuses instead of letting the whole S05 input fail. Held ids keep their text so a caller can report them."""
    accepted: list[str] = []
    held: list[tuple[str, str]] = []
    for item in ids:
        kind = classify_variant_id(item)
        if kind is None:
            held.append((str(item), "ID_FORM_UNKNOWN"))
        elif s05_accepts(item):
            accepted.append(item)
        else:
            held.append((item, "S05_PATTERN_REFUSES_MT" if kind == "variant_key" and item.startswith("MT-") else "S05_PATTERN_REFUSES_EVENT_ID"))
    return S05IdGate(tuple(accepted), tuple(held))


# ---- A10: HGVS accession form ----------------------------------------------------------------------------------------------------


def qualify_hgvsc(hgvsc: str, mane_select: Optional[str]) -> str:
    """S03 prints a bare `c.` text; the HGVS gate wants `accession:c.`. The MANE Select accession S03 also prints is put in front. Never a join key: join on
    the variant key (IFC01-HGVSFORM). A text that already has an accession is returned unchanged."""
    if not isinstance(hgvsc, str) or not hgvsc:
        raise HandoffRefused("HGVS_NO_ACCESSION")
    if ":" in hgvsc:
        return hgvsc
    if not isinstance(mane_select, str) or not mane_select:
        raise HandoffRefused("HGVS_NO_ACCESSION")
    return f"{mane_select}:{hgvsc}"


__all__ = [
    "CASE_ID", "IdSplit", "S05IdGate", "SV_EVENT", "SampleMembers", "SvEventParts", "VariantIdKind", "case_id_for", "case_id_table", "classify_variant_id",
    "parse_sv_event", "qualify_hgvsc", "s05_accepts", "s05_id_gate", "sample_members", "split_variant_ids", "sv_event_id", "variant_key_for",
]
