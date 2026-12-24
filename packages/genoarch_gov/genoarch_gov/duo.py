"""DUO resolver, gate table and use-limit evaluation (SF1 section 4 "DUO gate", backlog task 7).

DUO is a vocabulary, not a compliance tool (SF1 section 3: the DUO README says so). This module holds:

* the pinned table `duo_pinned.json`: only the ids, abbreviations and kinds read in the SF1 plan files, with the release label SF1 names
  (2021-02-23). Long labels are the string UNVERIFIED because SF1 and its examples give none. The file is pinned by SHA-256 of its canonical
  JSON: editing it (for example to add the verified labels) is a deliberate change that also changes `PINNED_TABLE_SHA256`;
* a resolver (`resolve`, `display_label`, `attribution_notice`);
* the gate table `GATE_TABLE`: for each term, the actions it limits and the codes or conditions it can produce;
* `evaluate`: the rules of SF1 section 4, ported from the reference gate. Deny beats needs_human beats allow; an unknown term or an item that
  names another DUO release makes the outcome at best needs_human. The readings are SF1's own ("my readings, for counsel"), not legal advice.

Which actions read the use limits: egress (above E0), persistence (server only), model_call, purpose and export. licence_use and class_change
do not (the reference gate does not evaluate DUO there). The access register's own `duo` list is recorded, not evaluated (SF1: the register
"records approvals and checks dates; it grants nothing").
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Optional

from genoarch_schema.canonical import sha256_hex
from genoarch_schema.governance import GovCode, GovernanceRecord

from .contracts import Action, Context, Decision, make_allow, make_deny, make_human

TABLE_PATH = Path(__file__).with_name("duo_pinned.json")
# SHA-256 of the canonical JSON of duo_pinned.json. A change to the file must change this constant in the same commit.
PINNED_TABLE_SHA256 = "dc33bc0f8148dee987f5590833f194cb8bf1f735947fbee8474e7371b00312fd"


class DuoTableError(RuntimeError):
    """The pinned DUO table is missing, malformed, or does not match its pinned hash. The library then refuses to load (fail closed)."""


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        raise DuoTableError("the pinned DUO table has a duplicate key")
    return dict(pairs)


def _load_table() -> dict[str, Any]:
    try:
        data = json.loads(TABLE_PATH.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicate_keys)
    except (OSError, ValueError) as exc:
        raise DuoTableError("the pinned DUO table cannot be read") from exc
    if sha256_hex(data) != PINNED_TABLE_SHA256:
        raise DuoTableError("the pinned DUO table does not match PINNED_TABLE_SHA256; change the file and the constant together")
    return data


_TABLE = _load_table()
PINNED_RELEASE: str = _TABLE["release"]


@dataclass(frozen=True)
class DuoTerm:
    """One pinned term. `label` is the full DUO label where SF1 gives one; here it is "UNVERIFIED" for every term."""

    id: str
    abbrev: str
    kind: str
    label: str
    reference_name: str
    id_status: str


TERMS: dict[str, DuoTerm] = {
    item["id"]: DuoTerm(item["id"], item["abbrev"], item["kind"], item["label"], item["reference_name"], item["id_status"]) for item in _TABLE["terms"]
}
ID_OF: dict[str, str] = {term.abbrev: term.id for term in TERMS.values()}
PERMISSIONS: frozenset[str] = frozenset(term.id for term in TERMS.values() if term.kind == "permission")
MODIFIERS: frozenset[str] = frozenset(term.id for term in TERMS.values() if term.kind == "modifier")
RESEARCH_PERMISSIONS: frozenset[str] = frozenset(ID_OF[name] for name in ("NRES", "GRU", "HMB", "DS"))


def resolve(term_id: str) -> Optional[DuoTerm]:
    """The pinned entry for an id, or None when the id is not in the pinned table."""
    return TERMS.get(term_id)


def display_label(term_id: str) -> str:
    """What to show for an id: the abbreviation SF1 uses, or the id itself when it is not pinned. Full labels are UNVERIFIED."""
    term = TERMS.get(term_id)
    return term.abbrev if term else term_id


def attribution_notice() -> dict[str, Any]:
    """The attribution record: licence name, where SF1 states it, the proposed notice text and its UNVERIFIED status."""
    return dict(_TABLE["attribution"])


# ---- the gate table -----------------------------------------------------------------------------------------------------------------

DUO_ACTIONS: frozenset[Action] = frozenset({Action.EGRESS, Action.PERSISTENCE, Action.MODEL_CALL, Action.PURPOSE, Action.EXPORT})
_PURPOSE_ONLY: frozenset[Action] = frozenset({Action.PURPOSE})


@dataclass(frozen=True)
class GateEntry:
    """What the gate does with one term: the actions whose decision it can change, the platform purposes it applies to (None: all), and what it can
    produce. A permission that only permits (NRES, GRU) limits nothing, so its action set is empty."""

    abbrev: str
    role: str
    actions: frozenset[Action]
    purposes: Optional[frozenset[str]]
    outcomes: tuple[str, ...]
    reading: str


def _entry(abbrev: str, role: str, outcomes: tuple[str, ...], reading: str, *, actions: frozenset[Action] = DUO_ACTIONS,
           purposes: Optional[frozenset[str]] = None) -> tuple[str, GateEntry]:
    return ID_OF[abbrev], GateEntry(abbrev, role, actions, purposes, outcomes, reading)


GATE_TABLE: dict[str, GateEntry] = dict([
    _entry("NRES", "research_permission", (), "permits research and limits nothing", actions=frozenset()),
    _entry("GRU", "research_permission", (), "permits research and limits nothing", actions=frozenset()),
    _entry(
        "HMB", "research_permission", ("needs_human:GOV_DUO_AMBIGUOUS",),
        "permits research; excludes population-origins research by definition, so ancestry stratification goes to a human",
        actions=_PURPOSE_ONLY, purposes=frozenset({"ancestry_stratification"}),
    ),
    _entry(
        "DS", "research_permission", ("needs_human:GOV_DUO_DISEASE", "needs_human:GOV_DUO_AMBIGUOUS"),
        "permits research on a matching disease; else a human; ancestry stratification goes to a human",
    ),
    _entry("POA", "other_permission", ("deny:GOV_DUO_NO_PERMISSION",), "alone it is not a research permission"),
    _entry("CC", "other_permission", ("deny:GOV_DUO_NO_PERMISSION",), "alone it is not a research permission"),
    _entry(
        "NPOA", "restriction", ("deny:GOV_DUO_NO_ANCESTRY",), "denies ancestry stratification",
        actions=_PURPOSE_ONLY, purposes=frozenset({"ancestry_stratification"}),
    ),
    _entry("NMDS", "restriction", ("deny:GOV_DUO_NO_METHODS",), "denies method development", actions=_PURPOSE_ONLY, purposes=frozenset({"method_development"})),
    _entry("GSO", "restriction", ("deny:GOV_DUO_GENETIC_ONLY",), "denies a case that holds no genotype data"),
    _entry(
        "NPUNCU", "restriction", ("deny:GOV_DUO_NONCOMMERCIAL", "deny:GOV_DUO_NONPROFIT", "needs_human:GOV_DUO_SECTOR"),
        "denies a commercial or charging operator and a commercial use sector",
    ),
    _entry("NCU", "restriction", ("deny:GOV_DUO_NONCOMMERCIAL",), "denies a commercial or charging operator"),
    _entry("NPU", "restriction", ("deny:GOV_DUO_NONPROFIT", "needs_human:GOV_DUO_SECTOR"), "denies a commercial use sector"),
    _entry("IRB", "restriction", ("deny:GOV_DUO_IRB", "needs_human:GOV_DUO_IRB"), "needs an approval basis; an exemption goes to a human"),
    _entry("TS", "restriction", ("deny:GOV_EXPIRED", "needs_human:GOV_DUO_TIME_LIMIT"), "checks the end date; no date goes to a human"),
    _entry("US", "restriction", ("deny:GOV_DUO_PARTY", "needs_human:GOV_DUO_PARTY"), "checks the named users; a missing user goes to a human"),
    _entry("PS", "restriction", ("deny:GOV_DUO_PARTY", "needs_human:GOV_DUO_PARTY"), "checks the named projects; a missing project goes to a human"),
    _entry("IS", "restriction", ("deny:GOV_DUO_PARTY", "needs_human:GOV_DUO_PARTY"), "checks the named institutions; a missing institution goes to a human"),
    _entry("GS", "restriction", ("deny:GOV_DUO_REGION", "needs_human:GOV_DUO_REGION"), "checks the processing region; a missing region goes to a human"),
    _entry("RS", "restriction", ("needs_human:GOV_DUO_RESEARCH_TYPE",), "a research-type restriction goes to a human"),
    _entry("PUB", "obligation", ("condition:obligation:publication_required",), "comes back as a condition"),
    _entry("COL", "obligation", ("condition:obligation:collaboration_required",), "comes back as a condition"),
    _entry("MOR", "obligation", ("condition:obligation:publication_moratorium_until=<date>",), "comes back as a condition with the moratorium date"),
    _entry("RTN", "obligation", ("condition:obligation:return_derived_data",), "comes back as a condition"),
])


def terms_limiting(action: Action) -> frozenset[str]:
    """The abbreviations of the terms the gate table lists as limiting `action`."""
    return frozenset(entry.abbrev for entry in GATE_TABLE.values() if action in entry.actions)


# ---- evaluation ---------------------------------------------------------------------------------------------------------------------


def evaluate(rec: GovernanceRecord, purpose: str, ctx: Context, today: date, commercial_or_charging: bool) -> Decision:
    """The case's use limits for one platform purpose. Returns allow, allow_with_conditions, needs_human or deny; never a stamped decision.

    `commercial_or_charging` is true when the record's own operator block or the deployment's verified operator profile says so.
    """
    items = rec.use_limits.duo
    if not items:
        return make_allow()
    ids: set[str] = set()
    other_release = False
    for item in items:
        ids.add(item.id)
        ids.update(modifier.id for modifier in item.modifiers)
        other_release = other_release or item.version != PINNED_RELEASE
    unknown = ids - PERMISSIONS - MODIFIERS
    pending: Optional[tuple[GovCode, str]] = None
    if unknown:
        pending = (GovCode.GOV_DUO_UNMAPPED, "a use-limit term is not in the gate table: " + ",".join(sorted(unknown)))
    elif other_release:
        pending = (GovCode.GOV_DUO_UNMAPPED, "a use-limit item names a DUO release other than the pinned release " + PINNED_RELEASE)
    perms, mods = ids & PERMISSIONS, ids & MODIFIERS
    params, lic, basis = rec.use_limits.params, rec.licence, rec.legal_basis
    conditions: list[str] = []

    def first(code: GovCode, reason: str) -> None:
        nonlocal pending
        if pending is None:
            pending = (code, reason)

    if not (perms & RESEARCH_PERMISSIONS):
        if pending is not None:  # an unknown term may be the missing permission, so a person must read it
            return make_human(pending[0], pending[1])
        return make_deny(GovCode.GOV_DUO_NO_PERMISSION, "POA or CC alone is not a research permission on this platform")
    if ID_OF["DS"] in perms and not (perms & {ID_OF["NRES"], ID_OF["GRU"], ID_OF["HMB"]}):
        if not (set(ctx.disease_ids) & set(params.disease_ids)):
            first(GovCode.GOV_DUO_DISEASE, "disease-specific permission and no matching disease id")
    if purpose == "ancestry_stratification":
        if ID_OF["NPOA"] in mods:
            return make_deny(GovCode.GOV_DUO_NO_ANCESTRY, "ancestry research is prohibited by the use limits")
        if not (perms & {ID_OF["NRES"], ID_OF["GRU"]}):
            first(GovCode.GOV_DUO_AMBIGUOUS, "HMB and DS leave ancestry stratification to a human reading")
    if purpose == "method_development" and ID_OF["NMDS"] in mods:
        return make_deny(GovCode.GOV_DUO_NO_METHODS, "no general methods research")
    if ID_OF["GSO"] in mods and not rec.contains.genotype_data:
        return make_deny(GovCode.GOV_DUO_GENETIC_ONLY, "genetic studies only and this case holds no genotype data")
    if mods & {ID_OF["NPUNCU"], ID_OF["NCU"]} and commercial_or_charging:
        return make_deny(GovCode.GOV_DUO_NONCOMMERCIAL, "non-commercial use only and the operator is commercial or charging")
    if mods & {ID_OF["NPUNCU"], ID_OF["NPU"]}:
        if lic.use_sector == "commercial_org":
            return make_deny(GovCode.GOV_DUO_NONPROFIT, "not-for-profit use only and the use sector is commercial")
        if lic.use_sector == "unknown":
            first(GovCode.GOV_DUO_SECTOR, "not-for-profit use only and the use sector is unknown")
    if ID_OF["IRB"] in mods:
        if basis.basis in ("irb_approved", "other_ethics_approval") and basis.determination_ref:
            pass
        elif basis.basis in ("irb_exempt_determination", "non_human_subjects_determination"):
            first(GovCode.GOV_DUO_IRB, "ethics approval required and the basis is an exemption or non-human-subjects determination")
        else:
            return make_deny(GovCode.GOV_DUO_IRB, "ethics approval required and none is recorded")
    if ID_OF["TS"] in mods:
        if not params.valid_to:
            first(GovCode.GOV_DUO_TIME_LIMIT, "time-limited use and no end date recorded")
        elif today > date.fromisoformat(params.valid_to):
            return make_deny(GovCode.GOV_EXPIRED, "time limit on use has passed")
    for abbrev, approved, supplied, label in (
        ("US", params.users, ctx.user_id, "user_id"),
        ("PS", params.projects, ctx.project_id, "project_id"),
        ("IS", params.institutions, ctx.institution_id, "institution_id"),
    ):
        if ID_OF[abbrev] in mods:
            if supplied is None:
                first(GovCode.GOV_DUO_PARTY, label + " not supplied")
            elif supplied not in approved:
                return make_deny(GovCode.GOV_DUO_PARTY, label + " is not on the approved list")
    if ID_OF["GS"] in mods:
        if ctx.processing_region is None:
            first(GovCode.GOV_DUO_REGION, "processing region not supplied")
        elif ctx.processing_region not in params.regions:
            return make_deny(GovCode.GOV_DUO_REGION, "processing region is outside the approved regions")
    if ID_OF["RS"] in mods:
        first(GovCode.GOV_DUO_RESEARCH_TYPE, "research-type restriction needs a human reading")
    for abbrev, tag in (("PUB", "obligation:publication_required"), ("COL", "obligation:collaboration_required"), ("RTN", "obligation:return_derived_data")):
        if ID_OF[abbrev] in mods:
            conditions.append(tag)
    if ID_OF["MOR"] in mods:
        conditions.append("obligation:publication_moratorium_until=" + (params.moratorium_until or "unspecified"))
    if pending is not None:
        return make_human(pending[0], pending[1], tuple(conditions))
    return make_allow(tuple(conditions))
