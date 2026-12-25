"""Licence lanes, taint, watermark and typed negatives for S11 (backlog S11 B13), composed with the resource register of `genoarch_resources`.

What `genoarch_compounds` already does (class C removal with the share-alike lane off, the watermark when on, the typed `no_measured_actives` negative) is not
rebuilt. This module adds the three parts that package left open:

1. `licence_ledger`: every S11 source with the class its spec names (S11 section 3) beside the class the register gives, and the class to use. Decision
   TH09 of the interface decisions (default (a)) says the register wins until the owner decides, and TH08 says an unresolved class (U) fails closed. The
   register rows are read from the seed files of `genoarch_resources` by id (L02A-32, 33, 37, 38, 39, 42, 43, 44, which were read in this session). VER16-17
   found that a row model defaulted the Drugs@FDA class to A where the register says B; here no default exists: the class comes from the ledger.
2. `typed_negatives`: the typed negatives of S11 section 5 with the rule that VER16-03 found missing in the base (a lane error with rows from other lanes
   gives one NOT_ASSESSED_ERROR negative per errored lane). The claim name `no_measured_actives_<lane>` is a pick (UNVERIFIED): the spec fixes the status only.
3. `licence_denial`: the denial record for a closed lane. VER16-07 and decision TH14 (default (a)) put `licence_forbids` on `Denial.code`, not in the
   abstention reason enum, so this module never asks for a new enum value.

BindingDB, DrugCentral and UniChem terms are read from fixtures only: their classes stay UNVERIFIED (flag LICENCE). The share-alike default is decision
S11-D1 (also called OD-017 in SB10); it is a setting, and every output built from the default carries DEFAULT_ASSUMED.
"""

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from genoarch_compounds import vocab as base_vocab
from genoarch_compounds.models import NegativeEvidence
from genoarch_schema import ResolveWith
from genoarch_schema.runs import Denial

from .defaults import DEFAULTS, Settings, assumed_ids

CLASS_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3, "U": 4}  # U is unresolved and fails closed (TH08)
# S11 section 3, column "Class". A pair means the source holds rows of both classes (BindingDB: curated B, ChEMBL-derived C).
SPEC_CLASSES: Dict[str, Tuple[str, ...]] = {
    "chembl": ("C",),
    "bindingdb": ("B", "C"),
    "pubchem": ("A",),
    "drugs_fda": ("A",),
    "openfda_label": ("A",),
    "open_targets": ("A", "C"),
    "drugcentral": ("D",),
    "pharos": ("D",),  # S11 section 3 keeps Pharos in S09's panel; SB10 section 3 lists it as class D (L02A-33)
}
# Register ids read from packages/genoarch_resources/seed/L02A_data_resources.tsv in this session.
REGISTER_IDS: Dict[str, str] = {
    "chembl": "L02A-38",
    "bindingdb": "L02A-39",
    "pubchem": "L02A-37",
    "drugs_fda": "L02A-44",
    "openfda_label": "L02A-43",
    "open_targets": "L02A-32",
    "drugcentral": "L02A-42",
    "pharos": "L02A-33",
}
LANES_OF_CLASS = {"A": "open", "B": "open", "C": "share_alike", "D": "restricted", "U": "restricted"}
STATES = ("RAN", "OFF_LICENCE", "OFF_PARAM", "ERROR")  # S11 section 2 `lanes`
LANE_NAMES = ("open", "share_alike", "graph", "signature")


@dataclass(frozen=True)
class LedgerRow:
    """One source of the ledger: the spec's class letters, the register's class letter, the class to use and what disagrees."""

    source: str
    spec_letters: Tuple[str, ...]
    register_id: str
    register_class: str
    effective_class: str
    agrees: bool
    looser_than_spec: bool
    lane: str
    note: str

    def as_dict(self) -> Dict[str, Any]:
        """JSON-ready form."""
        return {
            "source": self.source,
            "spec_letters": list(self.spec_letters),
            "register_id": self.register_id,
            "register_class": self.register_class,
            "effective_class": self.effective_class,
            "agrees": self.agrees,
            "looser_than_spec": self.looser_than_spec,
            "lane": self.lane,
            "note": self.note,
        }


def register_class_letter(register: Any, register_id: str) -> str:
    """The platform class letter of a register row (A, B, C, D) or U when the row is missing or its class is unresolved."""
    row = register.get(register_id) if register is not None else None
    if row is None:
        return "U"
    return row.licence_class.platform_class


def licence_ledger(register: Any) -> List[LedgerRow]:
    """The ledger for the S11 sources, in source order. `register` is a `genoarch_resources.Register` (its seed files are read by the caller)."""
    rows = []
    for source, spec in SPEC_CLASSES.items():
        rid = REGISTER_IDS[source]
        reg = register_class_letter(register, rid)
        strictest = max(spec, key=CLASS_ORDER.__getitem__)
        effective = reg  # TH09 default (a): the register wins; TH08: U stays U
        agrees = reg in spec
        looser = CLASS_ORDER[reg] < CLASS_ORDER[strictest] and not agrees
        note = "agrees with the spec" if agrees else ("register is looser than the spec: owner review" if looser else "register is stricter than the spec")
        if reg == "U":
            note = "unresolved in the register: fails closed"
        rows.append(LedgerRow(source, spec, rid, reg, effective, agrees, looser, LANES_OF_CLASS[effective], note))
    return rows


def effective_class(register: Any, source: str) -> str:
    """The class to use for a source: the register's, never a default. An unknown source is U."""
    if source not in REGISTER_IDS:
        return "U"
    return register_class_letter(register, REGISTER_IDS[source])


def bindingdb_row_class(provenance: Optional[str], document_in_chembl: bool) -> str:
    """The class of one BindingDB row (S11 section 3): a row whose document is also in ChEMBL is class C; a curated row is B; a PubChem-derived row
    names no licence."""
    if document_in_chembl or provenance == "chembl_derived":
        return "C"
    if provenance == "curated":
        return "B"
    return "D"  # pubchem_derived or not stated: no licence named, so restricted until read (UNVERIFIED)


def lane_states(
    settings: Settings = DEFAULTS, *, errored: Iterable[str] = (), pubchem: bool = False, graph: bool = False, signature: bool = False
) -> Dict[str, str]:
    """The state of each lane (S11 section 2): RAN, OFF_LICENCE (share-alike off), OFF_PARAM (a display-only lane not asked for) or ERROR."""
    bad = set(errored)
    unknown = bad - set(LANE_NAMES)
    if unknown:
        raise ValueError("unknown lane")
    states = {
        "open": "RAN",
        "share_alike": "RAN" if settings.share_alike_panel else "OFF_LICENCE",
        "graph": "RAN" if graph else "OFF_PARAM",
        "signature": "RAN" if signature else "OFF_PARAM",
    }
    for lane in bad:
        states[lane] = "ERROR"
    return states


def taint(classes: Iterable[str]) -> bool:
    """True when any row carries class C: the output is then share-alike and carries the watermark (S11 section 3)."""
    return any(c == "C" for c in classes)


def watermark(classes: Iterable[str]) -> Optional[str]:
    """The share-alike watermark text of `genoarch_compounds` when the output holds class C rows, else None."""
    return base_vocab.SHARE_ALIKE_WATERMARK if taint(classes) else None


def typed_negatives(
    *,
    kept_rows: int,
    states: Mapping[str, str],
    resources: Sequence[str],
    as_of: Optional[str],
) -> List[NegativeEvidence]:
    """The typed negatives of S11 section 5 for one target.

    The base claim `no_measured_actives` is PRESENT with rows, NOT_ASSESSED_ERROR when a lane errored and nothing remains, NOT_ASSESSED_LICENCE when the
    share-alike lane is off and nothing remains, and CONFIRMED_ABSENT only when every lane that was asked ran and found nothing. With rows from other
    lanes, each
    errored lane adds its own NOT_ASSESSED_ERROR negative (VER16-03): a lane error is never read as absence.
    """
    errored = sorted(lane for lane, state in states.items() if state == "ERROR")
    if kept_rows:
        status = "PRESENT"
    elif errored:
        status = "NOT_ASSESSED_ERROR"
    elif states.get("share_alike") == "OFF_LICENCE":
        status = "NOT_ASSESSED_LICENCE"
    else:
        status = "CONFIRMED_ABSENT"
    names = list(resources)
    rows = [NegativeEvidence(claim="no_measured_actives", status=status, resources=names, as_of=as_of)]  # type: ignore[arg-type]
    if kept_rows:
        # type: ignore[arg-type]
        rows += [NegativeEvidence(claim=f"no_measured_actives_{lane}", status="NOT_ASSESSED_ERROR", resources=names, as_of=as_of) for lane in errored]
    return rows


def licence_denial(source: str = "chembl") -> Denial:
    """The denial record for a closed share-alike lane when nothing else remains: `Denial(code='licence_forbids')` as decision TH14 and VER16-07 ask.

    `resolves_with` names the one action that would resolve it: the owner enabling the source (the closed kind `source_enabled` of SB10 section 5).
    """
    if source not in REGISTER_IDS:
        raise ValueError("unknown source")
    return Denial(
        code="licence_forbids",
        detail=f"the {source} rows are share-alike and the share-alike panel is off; no request was sent",
        resolves_with=[ResolveWith(action="source_enabled")],
    )


def settings_ids(settings: Settings = DEFAULTS) -> List[str]:
    """The decision ids that a lane or ledger output relied on (S11-D1 and OD-017 while the share-alike setting has its default)."""
    return assumed_ids(settings, ("share_alike_panel",))
