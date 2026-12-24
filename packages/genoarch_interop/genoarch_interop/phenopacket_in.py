"""Phenopacket v2 importer, strict and report modes (SF4 tasks 6; sections 2, 4.2, 5 and 7), built on IMP01's `from_phenopacket` by composition.

IMP01 already reads the terms, the sex and the HPO version of one Phenopacket, drops everything else with a path-and-count report, and refuses a
Cohort (`E_COHORT`), a Family (`E_FAMILY`), a non-2 version label (`E_VERSION`, loosely: any label starting with 2), a term that is both present and
excluded (`E_CONTRADICTION`), a bad HPO id (`E_TERM`), and anything over the CaseSpec caps (`E_CASESPEC`, rule CS-09). This module calls it for the proband
and adds
what the SF4 profile needs on top: Families with a checked pseudonymous pedigree, variants from `vcfRecord` (and `hgvs.g` expressions) through the
variant key library and the HGVS gate, mixed-build refusal, explicit cap codes, a strict version rule, the consanguinity flag, a report-mode that lists every
refusal and creates no case, and a drop report that also covers relatives and the family-level fields.

Rules kept here (the numbers refer to SF4):

* Strict mode is all-or-nothing: the first refusal, in the fixed order of the checks, is returned as an `Abstention` (`input_out_of_domain`, with its code and a
  `resolves_with` action) and no case is made. Report mode never makes a case: it lists every refusal and warning it found, with generalised paths only.
* A Cohort, a v1 or unlabelled file, a term both present and excluded, mixed builds, a proband missing from the pedigree and anything over the caps are refused.
  Version labels `2`, `2.0`, `2.0.2` (any `2`, `2.N`, `2.N.N`) are accepted; an export always writes `2.0`.
* A variant without a usable key is listed as unresolved with a code and counted (`VARIANT_NEEDS_NORMALISATION`), never guessed. Calls come from the GENO
  allelic state.
* Ids are pseudonymised (P, F, M, S1 ...); the map from original ids is returned separately as `client_only` and never enters a report, a case or a refusal.
* Identifier-class and answer-bearing fields are dropped and listed by path; no value is echoed anywhere. The camelCase protobuf-JSON names are read (the form
  Phenopacket Store files use); snake_case field names are not (UNVERIFIED that no tool writes them).
* `consanguinousParents` (the schema's own misspelling) is read; true adds the HPO term HP:0025820 as S19 maps it, and the correct spelling is accepted
  with a warning.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Optional

from genoarch_schema import Abstention, AbstentionReason, CaseSpec, ResolveWith, from_phenopacket
from genoarch_schema.case import MAX_EXCLUDED_TERMS, MAX_PRESENT_TERMS
from pydantic import ValidationError

from . import _paths
from .contigs import build_status
from .hgvs_gate import gate_hgvs
from .pedigree import MAX_PEDIGREE, PedigreeError, Person, build_pedigree
from .variant_key import normalise_variant

PROFILE_IN = "phenopacket-v2/in/1"
SCHEMA_VERSION_WRITTEN = "2.0"
MODES = ("strict", "report")
MAX_VARIANTS = 25  # the CaseSpec `variants` field limit; a test keeps the two equal
MAX_FEATURES = 1000  # my pick: a file with more phenotypic features than this is refused as over the caps
CONSANGUINITY_TERM = "HP:0025820"  # S19 maps parental consanguinity YES to this feature
REPORT_CASE_ID = "case_reportmode0"  # stands in for the caller's id in report mode, where no case is made
REPORT_YEAR = 2000
GENO_CALLS = {"GENO:0000135": "het", "GENO:0000136": "hom", "GENO:0000134": "hemi"}
_VERSION = re.compile(r"^2(?:\.[0-9]{1,3}){0,2}$")
_CAUSAL_STATUSES = ("CAUSATIVE", "CONTRIBUTORY")
_SPELLINGS = ("consanguinousParents", "consanguinous_parents")  # the schema's own spelling, JSON and proto names
_CORRECT_SPELLINGS = ("consanguineousParents", "consanguineous_parents")
_GI = "interpretations[].diagnosis.genomicInterpretations[]"
_VD = _GI + ".variantInterpretation.variationDescriptor"

IMPORT_CODES: dict[str, tuple[str, tuple[str, ...]]] = {
    "E_DOCUMENT": ("the document is not a Phenopacket or Family object, or a field has the wrong type", ()),
    "E_COHORT": ("a Cohort holds many cases; import one Phenopacket or Family per case", ("split_cohort_per_case",)),
    "E_VERSION": ("the schema version is missing or is not 2.x; convert the file to Phenopacket v2 first", ("convert_phenopacket_v1",)),
    "E_TERM": ("a phenotypic feature is not a valid HPO term entry", ()),
    "E_CONTRADICTION": ("a term is both present and excluded; remove one of the two entries", ("remove_one_of_two_entries",)),
    "E_PEDIGREE": ("the pedigree cannot be placed (proband missing, repeated id, unlisted parent or a loop)", ("fix_pedigree_ids",)),
    "E_ASSEMBLY": ("variants use more than one genome build", ("lift_over_to_one_build",)),
    "E_CAP_TERMS": ("more phenotype terms than the caps allow (60 present, 120 excluded)", ()),
    "E_CAP_VARIANTS": ("more than 25 keyed variants", ("choose_variants_to_analyse",)),
    "E_CAP_PEDIGREE": ("more than 12 people in the pedigree", ()),
    "E_CASESPEC": ("the CaseSpec rules refused the assembled case", ()),
}
_ORDER = list(IMPORT_CODES)  # the order of the checks, which is also the order strict mode reports the first refusal in


@dataclass(frozen=True)
class Finding:
    """A refusal or a warning: a code, a count and, for a refusal, a generalised location. Never a value."""

    code: str
    severity: str
    where: Optional[str] = None
    count: int = 1


@dataclass(frozen=True)
class ClientOnly:
    """What only the caller may keep: original ids mapped to pseudonyms. It is never part of a report, a case, a refusal or the `repr` of an import."""

    id_map: dict[str, str]


@dataclass(frozen=True)
class InteropImport:
    """The outcome of an import. Strict mode: a `case` with its `report`, or a `refusal`. Report mode: a `report` and no case, ever."""

    mode: str
    case: Optional[CaseSpec]
    report: Optional[dict[str, Any]]
    refusal: Optional[Abstention]
    findings: list[Finding]
    client_only: Optional[ClientOnly] = field(repr=False)


@dataclass
class _Variant:
    owner: str
    prefix: str
    key: Optional[str] = None
    code: Optional[str] = None
    call: str = "nocall"
    consumed: list[str] = field(default_factory=list)
    from_hgvs: bool = False


class _Stop(Exception):
    """Raised inside the analysis when later checks cannot make sense of the document."""


def _abstention(finding: Finding) -> Abstention:
    message, actions = IMPORT_CODES[finding.code]
    detail = f"{finding.code}: {message}" + (f" (at {finding.where})" if finding.where else "")
    return Abstention(
        reason=AbstentionReason.INPUT_OUT_OF_DOMAIN, detail=detail[:300], code=finding.code, resolves_with=[ResolveWith(action=a) for a in actions],
    )


def _dict_or_none(value: Any) -> Optional[dict]:
    return value if isinstance(value, dict) else None


def _scalar(value: Any) -> bool:
    return isinstance(value, (str, int, float, bool)) and value is not None


class _Import:
    """One import run; holds the findings and warnings while the checks go."""

    def __init__(self, options: dict[str, Any]):
        self.options = options
        self.refusals: list[Finding] = []
        self.warnings: Counter = Counter()
        self._consanguinity: Optional[str] = None

    def refuse(self, code: str, where: Optional[str] = None) -> None:
        if not any(f.code == code and f.where == where for f in self.refusals):
            self.refusals.append(Finding(code, "refusal", where))

    # ---- structure -------------------------------------------------------------------------------------------------

    def classify(self, doc: Any) -> tuple[str, dict, list[dict]]:
        if not isinstance(doc, dict):
            self.refuse("E_DOCUMENT")
            raise _Stop
        if "members" in doc:
            self.refuse("E_COHORT")
            raise _Stop
        if "proband" not in doc:
            return "Phenopacket", doc, []
        proband = _dict_or_none(doc["proband"])
        relatives = doc.get("relatives", [])
        if proband is None or not isinstance(relatives, list) or not all(isinstance(r, dict) for r in relatives):
            self.refuse("E_DOCUMENT", "proband")
            raise _Stop
        if len(relatives) > MAX_PEDIGREE - 1:
            self.refuse("E_CAP_PEDIGREE", "relatives")
            raise _Stop
        return "Family", proband, relatives

    def versions(self, doc: dict, proband: dict, relatives: list[dict]) -> Optional[str]:
        labels: list[str] = []
        blocks = [doc] if doc is not proband else []
        for holder in blocks + [proband] + relatives:
            meta = holder.get("metaData")
            if meta is None:
                continue
            label = meta.get("phenopacketSchemaVersion") if isinstance(meta, dict) else None
            if label is None and isinstance(meta, dict):
                continue
            if not (isinstance(label, str) and _VERSION.match(label)):
                self.refuse("E_VERSION")
                raise _Stop
            labels.append(label)
        if not labels:
            self.refuse("E_VERSION")
            raise _Stop
        return labels[0]

    def proband_view(self, doc: dict, proband: dict, kind: str) -> dict:
        """A copy of the proband that IMP01 can read: a usable `metaData` (version and resources borrowed from the family) and the consanguinity feature."""
        view = dict(proband)
        meta = _dict_or_none(proband.get("metaData")) or {}
        if "phenopacketSchemaVersion" not in meta or "resources" not in meta:
            borrowed = (_dict_or_none(doc.get("metaData")) or {}) if kind == "Family" else {}
            meta = {**{k: v for k, v in borrowed.items() if k in ("phenopacketSchemaVersion", "resources")}, **meta}
            meta.setdefault("phenopacketSchemaVersion", SCHEMA_VERSION_WRITTEN)
        view["metaData"] = meta
        if kind == "Family" and self.consanguinity(doc) == "YES" and isinstance(view.get("phenotypicFeatures", []), list):
            view["phenotypicFeatures"] = list(view.get("phenotypicFeatures") or []) + [{"type": {"id": CONSANGUINITY_TERM}}]
        return view

    def consanguinity(self, doc: dict) -> str:
        """`YES`, `NO` or `UNKNOWN` from the Family flag, read once (the schema's misspelling first, the correct spelling with a warning)."""
        if self._consanguinity is None:
            self._consanguinity = "UNKNOWN"
            for name in _SPELLINGS + _CORRECT_SPELLINGS:
                if name in doc:
                    value = doc[name]
                    if not isinstance(value, bool):
                        self.warnings["CONSANGUINITY_UNREADABLE"] += 1
                    else:
                        if name in _CORRECT_SPELLINGS:
                            self.warnings["CONSANGUINITY_SPELLING_NOT_IN_SCHEMA"] += 1
                        self._consanguinity = "YES" if value else "NO"
                    break
        return self._consanguinity

    def term_caps(self, proband: dict) -> None:
        features = proband.get("phenotypicFeatures")
        if features is None:
            return
        if not isinstance(features, list):
            self.refuse("E_DOCUMENT", "phenotypicFeatures")
            return
        present: set[str] = set()
        absent: set[str] = set()
        for feature in features:
            term = _dict_or_none(feature.get("type")) if isinstance(feature, dict) else None
            term_id = term.get("id") if term else None
            if isinstance(term_id, str) and term_id.startswith("HP:"):
                (absent if feature.get("excluded") is True else present).add(term_id)
        if len(features) > MAX_FEATURES or len(present) > MAX_PRESENT_TERMS or len(absent) > MAX_EXCLUDED_TERMS:
            self.refuse("E_CAP_TERMS", "phenotypicFeatures")

    # ---- pedigree -------------------------------------------------------------------------------------------------

    def pedigree(self, doc: dict, proband: dict, relatives: list[dict]) -> tuple[list[dict], dict[str, str]]:
        pedigree = _dict_or_none(doc.get("pedigree"))
        persons = pedigree.get("persons") if pedigree else None
        subject = _dict_or_none(proband.get("subject"))
        proband_id = subject.get("id") if subject else None
        if not isinstance(persons, list) or not all(isinstance(p, dict) for p in persons) or not isinstance(proband_id, str):
            self.refuse("E_PEDIGREE", "pedigree" if not isinstance(persons, list) else "proband")
            return [], {}
        people: list[Person] = []
        for person in persons:
            name = person.get("individualId")
            if not isinstance(name, str) or not name:
                self.refuse("E_PEDIGREE", "pedigree.persons")
                return [], {}
            people.append(Person(
                key=name, father=_parent(person.get("paternalId")), mother=_parent(person.get("maternalId")),
                sex={"MALE": "M", "FEMALE": "F"}.get(person.get("sex"), "unknown"),
                affected={"AFFECTED": "affected", "UNAFFECTED": "unaffected"}.get(person.get("affectedStatus"), "unknown"),
            ))
        try:
            built = build_pedigree(people, proband_id)
        except PedigreeError as error:
            self.refuse(error.code, "pedigree")
            return [], {}
        for index, relative in enumerate(relatives):
            rel_subject = _dict_or_none(relative.get("subject"))
            rel_id = rel_subject.get("id") if rel_subject else None
            if not isinstance(rel_id, str) or rel_id not in built.id_map or rel_id == proband_id:
                self.refuse("E_PEDIGREE", f"relatives[{index}]")
        return built.members, built.id_map

    # ---- variants -------------------------------------------------------------------------------------------------

    def variants_of(self, person: dict, owner: str, prefix: str) -> tuple[list[_Variant], set[str]]:
        """The variants a person's Phenopacket carries, as keyed or unresolved, and the builds their records name."""
        found: list[_Variant] = []
        builds: set[str] = set()
        subject = _dict_or_none(person.get("subject"))
        subject_id = subject.get("id") if subject else None
        for interpretation in person.get("interpretations") or []:
            diagnosis = _dict_or_none(interpretation.get("diagnosis")) if isinstance(interpretation, dict) else None
            for gi in (diagnosis.get("genomicInterpretations") or []) if diagnosis else []:
                if not isinstance(gi, dict):
                    found.append(_Variant(owner, prefix, code="VARIANT_UNREADABLE"))
                    continue
                if gi.get("interpretationStatus") in _CAUSAL_STATUSES:
                    self.warnings["VARIANT_STATUS_CAUSAL_IN_SOURCE"] += 1
                interp = _dict_or_none(gi.get("variantInterpretation"))
                if interp is None:
                    continue  # a gene-level interpretation holds no variant
                found.append(self.one_variant(gi, interp, owner, prefix, subject_id, builds))
        return found, builds

    def one_variant(self, gi: dict, interp: dict, owner: str, prefix: str, subject_id: Any, builds: set[str]) -> _Variant:
        item = _Variant(owner, prefix)
        descriptor = _dict_or_none(interp.get("variationDescriptor"))
        if descriptor is None:
            item.code = "VARIANT_UNREADABLE"
            return item
        claimed = gi.get("subjectOrBiosampleId")
        if claimed is not None and (not isinstance(claimed, str) or (isinstance(subject_id, str) and claimed != subject_id)):
            item.code = "VARIANT_SUBJECT_MISMATCH"
            return item
        state = _dict_or_none(descriptor.get("allelicState"))
        state_id = state.get("id") if state else None
        if state_id is not None and state_id not in GENO_CALLS:
            self.warnings["ALLELIC_STATE_UNMAPPED"] += 1
        item.call = GENO_CALLS.get(state_id, "nocall") if isinstance(state_id, str) else "nocall"
        extra = ([_GI + ".subjectOrBiosampleId"] if claimed is not None else []) + ([_VD + ".allelicState.id"] if state_id is not None else [])
        record = _dict_or_none(descriptor.get("vcfRecord"))
        if record is not None:
            tag = record.get("genomeAssembly")
            tagged, _ = build_status(tag)
            if tagged:
                builds.add(tagged)
            pos = record.get("pos")
            pos = int(pos) if isinstance(pos, str) and pos.isascii() and pos.isdigit() and len(pos) <= 12 else pos
            if tag is None:
                item.code = "E_BUILD_UNKNOWN"
                return item
            result = normalise_variant(
                record.get("chrom"), pos, record.get("ref"), record.get("alt"), build=tag,
                assume_left_aligned=self.options["assume_left_aligned"], reference=self.options["reference"],
            )
            if result.ok:
                item.key = result.key
                item.consumed = [f"{_VD}.vcfRecord.{name}" for name in ("genomeAssembly", "chrom", "pos", "ref", "alt") if _scalar(record.get(name))] + extra
            else:
                item.code = result.code
            return item
        for expression in descriptor.get("expressions") or []:
            if not isinstance(expression, dict) or not isinstance(expression.get("value"), str):
                continue
            syntax = expression.get("syntax")
            if syntax == "hgvs.g":
                gate = gate_hgvs(expression["value"])
                if gate.build:
                    builds.add(gate.build)
                if gate.status == "keyed":
                    item.key, item.from_hgvs = gate.key, True
                    item.consumed = [_VD + ".expressions[].syntax", _VD + ".expressions[].value"] + extra
                    return item
                item.code = gate.code
                return item
            if syntax == "hgvs.c":
                gate = gate_hgvs(expression["value"])
                item.code = "HGVS_NEEDS_TRANSCRIPT_SNAPSHOT" if gate.code in (None, "E_HGVS_BUILD_MISSING", "HGVS_NEEDS_TRANSCRIPT_SNAPSHOT") else gate.code
                return item
        item.code = "VARIANT_NO_RECORD"
        return item


def _parent(value: Any) -> Optional[str]:
    """A parent id, or None for a founder (absent, empty or the PED founder id `0`)."""
    return value if isinstance(value, str) and value not in ("", "0") else None


def _merge_calls(items: list[_Variant], warnings: Counter) -> dict[str, dict[str, str]]:
    calls: dict[str, dict[str, str]] = {}
    for item in items:
        if item.key is None:
            continue
        slot = calls.setdefault(item.key, {})
        previous = slot.get(item.owner)
        if previous is not None and previous != item.call:
            warnings["CALL_CONFLICT"] += 1
            slot[item.owner] = "nocall"
        else:
            slot[item.owner] = item.call
    for slot in calls.values():
        if "P" not in slot:
            slot["P"] = "nocall"
            warnings["PROBAND_CALL_ADDED_NOCALL"] += 1
    return calls


def import_phenopacket(
    doc: Any,
    *,
    case_id: Optional[str] = None,
    created_year: Optional[int] = None,
    mode: str = "strict",
    requested_stages: Sequence[str] = ("phenotype_rank",),
    knowledge_asof: Optional[str] = None,
    f1_case_ref: Optional[str] = None,
    engine_mode: str = "blended",
    universe: Optional[Sequence[str]] = None,
    assume_left_aligned: bool = False,
    reference: Any = None,
) -> InteropImport:
    """Import a Phenopacket v2 object or Family into a CaseSpec (`mode="strict"`) or into a findings report with no case (`mode="report"`).

    Strict mode needs the caller's pseudonymous `case_id` and `created_year` (a wrong one raises `ValidationError`, as in IMP01); report mode makes no case and
    ignores them. `assume_left_aligned` and `reference` go to the variant key library for insertions and deletions that can slide left; without either, such
    records are unresolved. `engine_mode` and `universe` are run options carried into the case unchanged.
    """
    if mode not in MODES:
        raise ValueError("mode must be 'strict' or 'report'")
    if mode == "strict" and (case_id is None or created_year is None):
        raise ValueError("strict mode needs case_id and created_year")
    run = _Import({"assume_left_aligned": assume_left_aligned, "reference": reference})
    report: dict[str, Any] = {"profile": PROFILE_IN, "mode": mode, "source_type": None, "schema_version_written": SCHEMA_VERSION_WRITTEN}
    case: Optional[CaseSpec] = None
    client_only: Optional[ClientOnly] = None
    try:
        kind, proband, relatives = run.classify(doc)
        report["source_type"] = kind
        report["schema_version_read"] = run.versions(doc, proband, relatives)
        run.term_caps(proband)
        members, id_map = run.pedigree(doc, proband, relatives) if kind == "Family" else ([], {})
        base_case, base_report = None, None
        if not any(f.code in ("E_CAP_TERMS", "E_DOCUMENT") for f in run.refusals):
            imported = from_phenopacket(
                run.proband_view(doc, proband, kind), case_id=case_id if mode == "strict" else REPORT_CASE_ID,
                created_year=created_year if mode == "strict" else REPORT_YEAR, requested_stages=requested_stages, knowledge_asof=knowledge_asof,
                f1_case_ref=f1_case_ref,
            )
            if imported.refusal is not None:
                run.refuse(imported.refusal.code if imported.refusal.code in IMPORT_CODES else "E_CASESPEC")
            else:
                base_case, base_report = imported.case, imported.report
        subject = _dict_or_none(proband.get("subject"))
        own_id = subject.get("id") if subject else None
        client_only = ClientOnly(dict(id_map) if kind == "Family" else ({own_id: "P"} if isinstance(own_id, str) and own_id else {}))
        owners = [("P", "", proband)] + ([(id_map.get(_subject_id(r), ""), "relatives[].", r) for r in relatives] if kind == "Family" else [])
        items: list[_Variant] = []
        builds: set[str] = set()
        for owner, prefix, person in owners:
            if not owner:
                continue  # a relative missing from the pedigree is already refused
            found, seen = run.variants_of(person, owner, prefix)
            items += found
            builds |= seen
        if len(builds) > 1:
            run.refuse("E_ASSEMBLY")
        if len({i.key for i in items if i.key}) > MAX_VARIANTS:
            run.refuse("E_CAP_VARIANTS", "variants")
        unresolved = Counter(i.code for i in items if i.key is None and i.code)
        if unresolved:
            run.warnings["VARIANT_NEEDS_NORMALISATION"] += sum(unresolved.values())
        calls = _merge_calls([i for i in items if i.key], run.warnings)
        if members and any(len(c) == 1 for c in calls.values()):
            run.warnings["SEGREGATION_NOT_DERIVABLE"] += sum(1 for c in calls.values() if len(c) == 1)
        if base_report is not None:
            run.warnings["VOCAB_NEWER_THAN_ASOF"] += _vocab_newer(base_report.hpo_resource_version, knowledge_asof)
        report.update(_summary(doc, kind, relatives, items, calls, unresolved, builds, members, run, base_report))
        if mode == "strict" and not run.refusals and base_case is not None:
            case = _assemble(base_case, builds, calls, members, engine_mode, universe, run)
            report["spec_hash"] = case.spec_hash() if case is not None else None
    except _Stop:
        pass
    findings = sorted(run.refusals, key=lambda f: (_ORDER.index(f.code), f.where or ""))
    findings += [Finding(c, "warning", None, n) for c, n in sorted(run.warnings.items()) if n]
    refusals = [f for f in findings if f.severity == "refusal"]
    report["refusals"] = [{"code": f.code, "where": f.where} for f in refusals]
    report["warnings"] = [{"code": f.code, "count": f.count} for f in findings if f.severity == "warning"]
    if mode == "report":
        return InteropImport(mode, None, report, None, findings, client_only)
    if refusals:
        return InteropImport(mode, None, None, _abstention(refusals[0]), findings, None)
    if case is None:  # defensive: a strict run without refusals always assembles a case
        return InteropImport(mode, None, None, _abstention(Finding("E_CASESPEC", "refusal")), findings, None)
    return InteropImport(mode, case, report, None, findings, client_only)


def _subject_id(person: dict) -> str:
    subject = _dict_or_none(person.get("subject"))
    value = subject.get("id") if subject else None
    return value if isinstance(value, str) else ""


def _vocab_newer(version: Optional[str], asof: Optional[str]) -> int:
    if not version or not asof:
        return 0
    match = re.search(r"([0-9]{4}-[0-9]{2}-[0-9]{2})", version)
    return 1 if match and match.group(1) > asof else 0


def _assemble(
    base: CaseSpec, builds: set[str], calls: dict[str, dict[str, str]], members: list[dict], engine_mode: str, universe: Optional[Sequence[str]], run: _Import
) -> Optional[CaseSpec]:
    data = base.model_dump(mode="json")
    data["assembly"] = next(iter(builds)) if calls else None
    data["variants"] = [{"key": key, "calls": dict(sorted(slot.items()))} for key, slot in sorted(calls.items())]
    data["pedigree"] = members
    data["engine_mode"] = engine_mode
    if universe is not None:
        data["universe"] = list(universe)
    try:
        return CaseSpec.model_validate(data)
    except ValidationError as error:
        rules = sorted({str(e["type"]) for e in error.errors(include_input=False) if re.fullmatch(r"CS-[0-9]{2}", str(e["type"]))})
        run.refuse("E_CASESPEC", ("rules: " + ", ".join(rules)) if rules else None)
        return None


def _summary(
    doc: dict, kind: str, relatives: list[dict], items: list[_Variant], calls: dict, unresolved: Counter, builds: set[str], members: list[dict],
    run: _Import, base_report: Any,
) -> dict[str, Any]:
    dropped: Counter = Counter()
    if base_report is not None:
        dropped.update(_paths.sanitise_counts(base_report.dropped))  # IMP01 echoes any short key, a subject id used as a map key included
    for item in items:
        if item.key:
            for path in item.consumed:
                dropped[item.prefix + path] -= 1
    if kind == "Family":
        for relative in relatives:
            dropped.update(_paths.count_paths(relative, "relatives[]."))
        shell = {k: v for k, v in doc.items() if k not in ("proband", "relatives")}
        shell_counts = _paths.count_paths(shell, "family.")
        for consumed in ("pedigree.persons[].paternalId", "pedigree.persons[].maternalId", "pedigree.persons[].sex", "pedigree.persons[].affectedStatus",
                         *_SPELLINGS, *_CORRECT_SPELLINGS):
            shell_counts.pop("family." + consumed, None)
        dropped.update(shell_counts)
    for key in [k for k, v in dropped.items() if v <= 0]:
        del dropped[key]
    capped = _paths.cap_paths(dict(dropped))
    id_class, answer = _paths.classify(sorted(capped))
    if base_report is not None:
        id_class = sorted(set(id_class) | {q for q in map(_paths.sanitise_path, base_report.identifier_class_dropped) if q in capped})
        answer = sorted(set(answer) | {q for q in map(_paths.sanitise_path, base_report.answer_bearing_fields_ignored) if q in capped})
    for note in base_report.warnings if base_report is not None else []:
        run.warnings[note.code] += note.count
    return {
        "dropped": capped, "identifier_class_dropped": id_class, "answer_bearing_fields_ignored": answer,
        "hpo_resource_version": base_report.hpo_resource_version if base_report is not None else None, "hpo_terms_checked_against_release": False,
        "variants": {
            "keyed": len({i.key for i in items if i.key}), "unresolved": sum(unresolved.values()), "unresolved_by_code": dict(sorted(unresolved.items())),
            "from_hgvs_g": sum(1 for i in items if i.from_hgvs),
        },
        "pedigree": {"members": len(members)} if members else None, "consanguinity": run.consanguinity(doc) if kind == "Family" else "UNKNOWN",
        "assembly": next(iter(builds)) if len(builds) == 1 and calls else None, "spec_hash": None,
    }


__all__ = [
    "IMPORT_CODES", "MAX_FEATURES", "MAX_VARIANTS", "PROFILE_IN", "SCHEMA_VERSION_WRITTEN", "ClientOnly", "Finding", "InteropImport", "import_phenopacket",
]
