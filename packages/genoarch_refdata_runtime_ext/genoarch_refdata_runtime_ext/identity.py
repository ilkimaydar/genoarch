"""SF5 4.4 allele identity, three layers (task T-11; OWNER D-SF5-6 under its default (a), label DEFAULT_ASSUMED).

1. Local key: the left-normalised variant from `genoarch_interop.normalise_variant`, tagged with its build (`GRCh38:7-100-C-T`).
2. A locally computed VRS-style identifier. The layout (an Allele whose location is a SequenceLocation over a refget sequence digest, hashed with the
   GA4GH `sha512t24u` over canonical JSON) is this package's reading of VRS 2.x and is UNVERIFIED: the VRS specification was not read in this session.
   `vrs_version` is recorded on every identifier because v1 and v2 ids differ (SF5 4.4). Equal ids across builds for equal sequence are the spec's own
   inference ("my inference, tested in T-11"); the tests here show it only on synthetic sequences. Only a minimal prefix and suffix trim is applied, not full
   VRS normalisation, so ids from this module must not be compared with another library's.
3. Optional ClinGen Allele Registry id (CAid) with its lookup date, because allele records can merge or split (Pawliczek 2018, named in SF5 4.4).
   Under D-SF5-6 option (a) a CAid is never looked up for a patient-derived variant, only for ClinVar-sourced public alleles. Every call is logged as
   field names, never values (`EgressLog`; G02-062). The transport is injected: this module opens no connection.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional

from genoarch_interop import normalise_variant

from ._common import Issue, canon
from .builds import sha512t24u
from .decisions import Settings
from .licence import evaluate
from .models import Registry

VRS_VERSION_RECORDED = "2.0-unverified-reading"
PUBLIC_SOURCE = "clinvar_public"
PATIENT_SOURCE = "case_derived"
CAID_RESOURCE = "clingen.allele_registry"


@dataclass(frozen=True)
class LocalKey:
    """A build-tagged normalised variant key, or a coded refusal from the interop normaliser."""

    ok: bool
    key: Optional[str]
    build: Optional[str]
    code: Optional[str] = None

    @property
    def tagged(self) -> Optional[str]:
        return f"{self.build}:{self.key}" if self.ok and self.key else None


def local_key(contig: str, pos: int, ref: str, alt: str, build: str, *, reference: Optional[Callable[[str, int, int], str]] = None) -> LocalKey:
    """Normalise one variant with `genoarch_interop` and tag its build. A refusal keeps the interop code and invents no key."""
    result = normalise_variant(contig, pos, ref, alt, build=build, reference=reference)
    if not result.ok:
        return LocalKey(False, None, result.build, result.code)
    return LocalKey(True, result.key, result.build)


def trim_allele(pos: int, ref: str, alt: str) -> tuple[int, str, str]:
    """Minimal trim: drop a shared prefix (moving the position) and then a shared suffix. Returns (pos, ref, alt) with possibly empty ref or alt."""
    while ref and alt and ref[0] == alt[0]:
        ref, alt, pos = ref[1:], alt[1:], pos + 1
    while ref and alt and ref[-1] == alt[-1]:
        ref, alt = ref[:-1], alt[:-1]
    return pos, ref, alt


@dataclass(frozen=True)
class VrsId:
    """A locally computed identifier with the version it was computed under and a flag that its layout is not yet checked against the specification."""

    identifier: str
    location_id: str
    vrs_version: str
    serialisation_verified: bool = False


def vrs_allele_id(sequence_digest_value: str, pos: int, ref: str, alt: str, *, vrs_version: str = VRS_VERSION_RECORDED) -> VrsId:
    """Identifier of an allele on a sequence given by its refget-style digest (`SQ.` and the digest). Position is 1-based, as in a VCF line."""
    new_pos, new_ref, new_alt = trim_allele(pos, ref.upper(), alt.upper())
    start0 = new_pos - 1
    location = {
        "end": start0 + len(new_ref),
        "sequenceReference": {"refgetAccession": sequence_digest_value, "type": "SequenceReference"},
        "start": start0,
        "type": "SequenceLocation",
    }
    location_digest = sha512t24u(canon(location).encode("utf-8"))
    allele = {"location": location_digest, "state": {"sequence": new_alt, "type": "LiteralSequenceExpression"}, "type": "Allele"}
    return VrsId("ga4gh:VA." + sha512t24u(canon(allele).encode("utf-8")), "ga4gh:SL." + location_digest, vrs_version)


@dataclass(frozen=True)
class EgressRecord:
    """One outbound call as the registry's `egress` block describes it: the field names sent, whether patient data was involved and that it was logged. No
    values."""

    service: str
    fields_sent: tuple[str, ...]
    patient_data: bool
    logged: bool = True
    outcome: str = "sent"

    def to_dict(self) -> dict[str, Any]:
        return {
            "service": self.service,
            "fields_sent": list(self.fields_sent),
            "patient_data": self.patient_data,
            "logged": self.logged,
            "outcome": self.outcome,
        }


@dataclass
class EgressLog:
    """Append-only list of `EgressRecord`. It stores field names only (`identity_issues` flags anything else) and a test holds that."""

    records: list[EgressRecord] = field(default_factory=list)

    def add(self, record: EgressRecord) -> None:
        self.records.append(record)

    def to_list(self) -> list[dict[str, Any]]:
        return [r.to_dict() for r in self.records]


@dataclass(frozen=True)
class CaidLookup:
    """A recorded CAid lookup: the local key it answered, the id, the date it was read and the registry release it came from (a pin date for the record)."""

    local_key: str
    caid: Optional[str]
    lookup_date: str
    source: str


@dataclass(frozen=True)
class CaidDecision:
    allowed: bool
    code: Optional[str]
    reason: Optional[str]


def caid_lookup_allowed(registry: Registry, source: str, settings: Settings = Settings()) -> CaidDecision:
    """Gate for one CAid lookup. D-SF5-6 (a): never for a patient-derived variant. The Allele Registry must also have an open route (class U fails closed)."""
    if source != PUBLIC_SOURCE and settings.caid_lookup_patient_variants == "never":
        return CaidDecision(False, "CAID_LOOKUP_OFF", "caid_off_for_patient_derived_variants")
    entry = registry.get(CAID_RESOURCE)
    if entry is None:
        return CaidDecision(False, "CAID_LOOKUP_OFF", "unregistered_resource")
    gate = evaluate(entry, None, settings)
    if not gate.route_open:
        return CaidDecision(False, "CAID_LOOKUP_OFF", gate.reason or "route_closed")
    return CaidDecision(True, None, None)


def lookup_caid(
    registry: Registry,
    tagged_key: str,
    hgvs: str,
    source: str,
    *,
    transport: Callable[[str], Mapping[str, Any]],
    log: EgressLog,
    today: str,
    settings: Settings = Settings(),
) -> tuple[Optional[CaidLookup], CaidDecision]:
    """Look one allele up through an injected transport. A refused lookup sends nothing and logs a `refused` record; an allowed one logs the field names
    sent."""
    decision = caid_lookup_allowed(registry, source, settings)
    patient = source != PUBLIC_SOURCE
    if not decision.allowed:
        log.add(EgressRecord(CAID_RESOURCE, (), patient, True, "refused"))
        return None, decision
    log.add(EgressRecord(CAID_RESOURCE, ("hgvs",), patient))
    answer = transport(hgvs)
    caid = answer.get("caid") if isinstance(answer, Mapping) else None
    return CaidLookup(tagged_key, caid if isinstance(caid, str) and caid else None, today, source), decision


def compare_lookups(old: Mapping[str, Optional[str]], new: Mapping[str, Optional[str]]) -> dict[str, list[Any]]:
    """Merge and split rule: compare two dated maps of local key to CAid.

    * `unchanged`: same CAid.  * `renamed`: one key, a different CAid, and neither CAid is shared with another key.
    * `merged`: several keys that had different CAids now share one.  * `split`: keys that shared a CAid now have different ones.
    * `gone`: the key has no CAid in the newer map (retired or not found)."""
    out: dict[str, list[Any]] = {"unchanged": [], "renamed": [], "merged": [], "split": [], "gone": []}
    keys = sorted(old)
    new_groups: dict[str, list[str]] = {}
    old_groups: dict[str, list[str]] = {}
    for key in keys:
        if old[key]:
            old_groups.setdefault(str(old[key]), []).append(key)
        if new.get(key):
            new_groups.setdefault(str(new[key]), []).append(key)
    for key in keys:
        before, after = old[key], new.get(key)
        if not after:
            out["gone"].append(key)
        elif before == after:
            out["unchanged"].append(key)
        elif len(new_groups[str(after)]) > 1 and len({old[k] for k in new_groups[str(after)]}) > 1:
            out["merged"].append(key)
        elif before and len(old_groups[str(before)]) > 1 and len({new.get(k) for k in old_groups[str(before)]}) > 1:
            out["split"].append(key)
        else:
            out["renamed"].append(key)
    return out


def identity_issues(log: EgressLog) -> list[Issue]:
    """Check the log: no record of a patient-derived lookup was sent (D-SF5-6 a), and no record holds anything but names."""
    out: list[Issue] = []
    for index, record in enumerate(log.records):
        if record.patient_data and record.outcome == "sent":
            out.append(Issue("EGRESS_PATIENT_SENT", f"$.egress[{index}]", "a patient-derived variant was sent to a third party"))
        if any(not f.isidentifier() for f in record.fields_sent):
            out.append(Issue("EGRESS_VALUE_LIKE", f"$.egress[{index}]", "fields_sent lists field names only"))
    return out
