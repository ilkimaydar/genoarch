"""S06 backlog task 2, the parts R12 left open: licence reads, decision D1 (share-alike taint) and GTEx publication dates (research use only).

`genoarch_mechanism.registry` (IMP28) holds the module rows, the operator-profile gate, the as-of pins and the attribution renderer; this module wraps it by
import and adds what the task flagged OWNER or LICENCE, each under the register's recommended default and labelled DEFAULT_ASSUMED:

* OD-031 (primary terms reads outstanding): a module whose terms S06 section 3 marks UNVERIFIED and that no human has recorded is class D, request-scoped,
  never persisted. A `LicenceRead` (a role and a date, never a name) replaces that default. Nothing here reads terms, accepts terms or contacts a provider.
* OD-001 (operator status, S06-D1): the deployment flag derives the effective operator profile; a case can only tighten it.
* OD-017 (D1): class C rows enter a report only when the caller opts in, never on a charged tier, and then in a separate attributed panel with a watermark.
* OD-002 (S06-D2): whether a value derived from class D content may be persisted.
* GTEx dates (section 6): without a human-recorded publication date GTEx stays out of as-of runs (`input_out_of_domain`), as in IMP28; a
`GtexDateRecord` opens it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal, Optional

from genoarch_mechanism.models import ModuleBlock
from genoarch_mechanism.registry import GTEX_DEFAULT_DATASET, MODULES, PinChoice, render_attribution, resolve_pin
from pydantic import BaseModel, ConfigDict, StringConstraints

from .defaults import ASSUMED, AssumedDefaults

Token = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
Role = Literal["owner", "counsel", "reviewer"]

SPEC_STATUS: dict[str, str] = {
    "gtex": "UNVERIFIED",  # S06 section 3: "Terms UNVERIFIED (official pages robots-disallowed, not worked around)"; class D
    "hpa": "DISPUTED",  # the page read said CC BY 4.0, A4 and A10 said CC BY-SA 3.0; kept class C pending D1
    "string": "SPEC_READ",  # "CC BY 4.0, AI use allowed; cite STRING and version"
    "alliance": "SPEC_READ_WITH_GAPS",  # "terms page needs JavaScript, UNVERIFIED"; member databases UNVERIFIED; class B
    "ucsc": "SPEC_READ",  # "free for public and commercial use, with exceptions"
    "spliceai": "SPEC_READ",  # "code PolyForm Strict, weights CC BY-NC 4.0, precomputed files academic only"; the class is IMP28's pick
    "pangolin": "UNVERIFIED",  # "code GPL-3.0, weights UNVERIFIED"
    "splicevault": "UNVERIFIED",  # "AbSplice, SpliceVault UNVERIFIED"
    "alphagenome": "SPEC_READ",  # "non-commercial organisations (A2); FAQ bars ML training and clinical decisions"
    "borzoi": "SPEC_READ",  # weights cc-by-4.0
}
"""How S06 section 3 describes each module's terms. Only `UNVERIFIED` modules fall under the OD-031 default; the others keep the class section 3 states."""
SHARE_ALIKE_PANEL = "share_alike_panel"
SHARE_ALIKE_UNKNOWN_TAINT = "UNVERIFIED-SHARE-ALIKE"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class LicenceRead(_Strict):
    """A human's recorded reading of one module's terms: a role and a date, never a name. The platform never reads or accepts terms for anyone."""

    module: Token
    licence_class: Literal["A", "B", "C", "D"]
    read_by_role: Role
    read_on: date
    evidence_ref: Token
    attribution_text: Optional[Annotated[str, StringConstraints(min_length=1, max_length=300)]] = None
    derived_values_persistable: bool = False


class GtexDateRecord(_Strict):
    """A human-recorded publication date of a GTEx dataset (S06 section 6 says no date was read, so the as-of resolver excludes GTEx until one is)."""

    dataset_id: Token
    published_at: date
    recorded_by_role: Role
    recorded_on: date
    evidence_ref: Token


@dataclass(frozen=True)
class EffectiveLicence:
    """The licence position of one module for one run."""

    module: str
    licence_class: str
    class_source: str
    status: str
    blocked: Optional[str]
    persist_raw: bool
    persist_derived: bool
    taint: Optional[str]
    labels: tuple[dict[str, str], ...]


def effective_profile(case_profile: str, settings: AssumedDefaults = ASSUMED) -> str:
    """OD-001 option A: one deployment flag. `non_commercial_org` only when the vehicle is non-commercial and the case does not say `commercial`."""
    if case_profile not in ("commercial", "non_commercial_org"):
        raise ValueError("unknown operator profile")
    return "non_commercial_org" if (settings.non_commercial_vehicle and case_profile == "non_commercial_org") else "commercial"


def effective_licence(module: str, reads: Mapping[str, LicenceRead] | None = None, settings: AssumedDefaults = ASSUMED) -> EffectiveLicence:
    """The class, source of the class, blocking reason and persistence rules of a module. A human read wins; then the OD-031 default; then section 3."""
    spec = MODULES[module]
    status = SPEC_STATUS[module]
    read = (reads or {}).get(module)
    persisted_by_spec = spec.persist_values
    if read is not None:
        letter, source, blocked = read.licence_class, "human_read", None
        derived = letter != "D" or (settings.persist_class_d_derived and read.derived_values_persistable)
        labels = settings.labels("OD-002") if letter == "D" else ()
    elif status == "UNVERIFIED":
        letter, source = "D", f"{'DEFAULT_ASSUMED' if settings.option('OD-031') == 'A' else 'OWNER_CHOSEN'}:OD-031"
        blocked = {"class_d": None, "block": "terms unread: blocked until a human records the class (OD-031)", "exclude": "excluded while unread (OD-031)"}[
            settings.unread_policy
        ]
        derived = settings.persist_class_d_derived and settings.option("OD-002") == "C"  # C: request-scoped expiry; B needs a read
        labels = settings.labels("OD-031", "OD-002")
    else:
        letter, source, blocked = spec.licence_class, "spec_section_3", None
        derived = letter != "D" or settings.option("OD-002") == "C"
        labels = settings.labels("OD-002") if letter == "D" else ()
    raw = letter != "D" and persisted_by_spec
    taint = (spec.taint or SHARE_ALIKE_UNKNOWN_TAINT) if letter == "C" else None
    return EffectiveLicence(module, letter, source, status, blocked, raw, derived, taint, tuple(labels))


def gate_module(module: str, case_profile: str, reads: Mapping[str, LicenceRead] | None = None, settings: AssumedDefaults = ASSUMED) -> Optional[ModuleBlock]:
    """None when the module may run, else the block with its reason. Profile rows of IMP28 apply; an unread module with no profile row (Pangolin,
    SpliceVault) may run request-scoped only on the non-commercial vehicle and only while OD-031 reads `class_d`."""
    spec = MODULES[module]
    profile = effective_profile(case_profile, settings)
    licence = effective_licence(module, reads, settings)
    if licence.blocked is not None:
        return ModuleBlock(module=module, reason=f"{licence.blocked}; operator_profile={profile}")
    read = (reads or {}).get(module)
    if read is not None:
        if read.licence_class == "D" and profile != "non_commercial_org":
            return ModuleBlock(module=module, reason=f"class D terms recorded by a {read.read_by_role}; operator_profile={profile}")
        return None
    if spec.profiles:
        return None if profile in spec.profiles else ModuleBlock(module=module, reason=f"{spec.block_reason}; operator_profile={profile}")
    if profile == "non_commercial_org":
        return None
    return ModuleBlock(module=module, reason=f"{spec.block_reason}; operator_profile={profile}")


@dataclass(frozen=True)
class TaintDecision:
    """Which class C modules enter the report and how they are marked (OD-017)."""

    included: tuple[str, ...]
    excluded: tuple[tuple[str, str], ...]
    licence_taint: Optional[str]
    panel: Optional[str]
    watermark: Optional[str]
    labels: tuple[dict[str, str], ...]


def taint_decision(
    used: Iterable[str], include_share_alike: bool, reads: Mapping[str, LicenceRead] | None = None, settings: AssumedDefaults = ASSUMED
) -> TaintDecision:
    """Apply the share-alike policy to the modules a run used. Class A, B and D modules are not touched."""
    included: list[str] = []
    excluded: list[tuple[str, str]] = []
    taints: list[str] = []
    mode = settings.share_alike_mode
    for module in sorted(set(used)):
        licence = effective_licence(module, reads, settings)
        if licence.licence_class != "C":
            continue
        if mode == "never":
            excluded.append((module, "class C sources are excluded (OD-017 option C)"))
        elif mode == "opt_in" and settings.charged_tier:
            excluded.append((module, "share-alike evidence is off for a charged tier (OD-017 option A)"))
        elif mode == "opt_in" and not include_share_alike:
            excluded.append((module, "share-alike evidence was not opted in (OD-017 option A)"))
        else:
            included.append(module)
            taints.append(licence.taint or SHARE_ALIKE_UNKNOWN_TAINT)
    taint = taints[0] if taints else None
    return TaintDecision(
        tuple(included),
        tuple(excluded),
        taint,
        SHARE_ALIKE_PANEL if included else None,
        f"licence_taint: {taint}" if taint else None,
        tuple(settings.labels("OD-017")),
    )


@dataclass(frozen=True)
class AttributionResult:
    """Attribution strings, verbatim, and the used class B or C resources that have none."""

    rendered: dict[str, str]
    missing: tuple[str, ...]

    @property
    def complete(self) -> bool:
        """True when every used class B or C resource has its attribution text."""
        return not self.missing


def attribution_for(used: Iterable[str], strings: Mapping[str, str], reads: Mapping[str, LicenceRead] | None = None) -> AttributionResult:
    """Render attribution through IMP28's renderer; a human read's `attribution_text` fills in for a resource that the strings lack. Text is never edited."""
    merged = dict(strings)
    for module, read in (reads or {}).items():
        if read.attribution_text and MODULES[module].resource not in merged:
            merged[MODULES[module].resource] = read.attribution_text
    names = [MODULES[m].resource for m in used]
    rendered, missing = render_attribution(merged, names)
    # a class B or C position recorded by a human also needs text, even where section 3 states class D
    for module, read in (reads or {}).items():
        resource = MODULES[module].resource
        if resource in names and read.licence_class in ("B", "C") and resource not in rendered and resource not in missing:
            missing.append(resource)
    return AttributionResult(rendered, tuple(sorted(missing)))


def resolve_pin_ext(
    module: str,
    as_of: Optional[date],
    pins: Mapping[str, Iterable[Mapping[str, str]]],
    gtex_records: Iterable[GtexDateRecord] = (),
    settings: AssumedDefaults = ASSUMED,
) -> tuple[Optional[PinChoice], Optional[ModuleBlock]]:
    """IMP28's resolver plus recorded GTEx dates. Without a record GTEx is excluded from an as-of run (section 6); with one dated on or before the
    as-of date it is pinned."""
    if module != "gtex" or as_of is None:
        return resolve_pin(module, as_of, pins)
    records = sorted((r for r in gtex_records if r.dataset_id == GTEX_DEFAULT_DATASET), key=lambda r: r.published_at)
    if not records:
        return resolve_pin(module, as_of, pins)
    record = records[-1]
    if record.published_at > as_of:
        return None, ModuleBlock(
            module=module, reason=f"stage_denied: {record.dataset_id} was published after {as_of.isoformat()} (recorded by a {record.recorded_by_role})"
        )
    gap = (as_of - record.published_at).days
    return PinChoice(module, record.dataset_id, record.published_at.isoformat(), "recorded_by_human", gap), None


def resource_rows(
    used: Iterable[str],
    pins: Mapping[str, PinChoice],
    strings: Mapping[str, str],
    reads: Mapping[str, LicenceRead] | None = None,
    settings: AssumedDefaults = ASSUMED,
) -> list[dict[str, object]]:
    """The `resources` list of the S06 output (L2): name, version, effective class, attribution text and the label of the rule that set the class."""
    rows: list[dict[str, object]] = []
    for module in sorted(set(used)):
        licence = effective_licence(module, reads, settings)
        pin = pins.get(module)
        attribution = attribution_for([module], strings, reads)
        rows.append(
            {
                "name": MODULES[module].resource,
                "version": pin.version if pin else None,
                "licence_class": licence.licence_class,
                "class_source": licence.class_source,
                "attribution_req": attribution.rendered.get(MODULES[module].resource),
                "persist_raw": licence.persist_raw,
                "persist_derived": licence.persist_derived,
                "default_assumed": [dict(label) for label in licence.labels],
            }
        )
    return rows
