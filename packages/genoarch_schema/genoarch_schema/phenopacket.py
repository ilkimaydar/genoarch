"""GA4GH Phenopacket v2 converter for the subset Step 1 uses: present and excluded HPO terms, sex, and the metadata block.

Sources: `SF4 - Standards and interoperability.md` with `SF4_examples/sf4_import_reference.py` (refusal codes, the dropped-path report, the export
shape), `core/genoarch_core/phenopackets.py` (the repository's Step 1 reader: `phenotypicFeatures[].type.id` and `.excluded`) and SF3 (dates about a
case stay at year precision). The Phenopacket schema text itself was not read (UNVERIFIED): field names follow the SF4 sketch and were compared
with Phenopacket Store 0.1.27 files (see the tests).

A CaseSpec is pseudonymous, so neither `id` nor `subject.id` of an imported file is copied: the caller supplies `case_id`. The import report
lists generalised paths and counts, never values, and every path segment is checked so that a key cannot carry a value into the report.
Families, cohorts, variants and interpretations are outside this subset (SF4's wider importer and exporter are ENG-032 and ENG-034).
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator, Sequence
from typing import Annotated, Any, Literal, Optional

from pydantic import Field, StrictInt, StringConstraints, ValidationError, field_validator, model_validator
from pydantic_core import PydanticCustomError

from ._types import SpecHash, StrictModel
from ._version import __version__
from .case import CaseSpec, identifier_shape
from .stage import Abstention, AbstentionReason, VersionLabel

PROFILE = "genoarch_schema.phenopacket.step1/0.1"
DEFAULT_CREATED_BY = f"genoarch_schema {__version__}"
MAX_DEPTH = 64
MAX_REPORTED_PATHS = 200

PHENOPACKET_RULES: dict[str, str] = {"PH-01": "an import result holds exactly one of a case (with its report) and a refusal"}

# SF4 refusal codes (E_COHORT, E_VERSION, E_CONTRADICTION) and four added here (E_DOCUMENT, E_FAMILY, E_TERM, E_CASESPEC).
REFUSALS: dict[str, str] = {
    "E_DOCUMENT": "the document is not a Phenopacket object",
    "E_COHORT": "a Cohort holds many cases; split it into one Phenopacket per case",
    "E_FAMILY": "a Family is outside the phenotype-only subset; import the proband's Phenopacket on its own",
    "E_VERSION": "the schema version is not 2.x; convert the file to Phenopacket v2 first",
    "E_TERM": "a phenotypic feature is not a valid HPO term entry",
    "E_CONTRADICTION": "a term is both present and excluded; remove one of the two entries",
    "E_CASESPEC": "the CaseSpec rules refused the terms",
}

HP_RESOURCE = {
    "id": "hp", "name": "human phenotype ontology", "url": "http://purl.obolibrary.org/obo/hp.owl", "namespacePrefix": "HP",
    "iriPrefix": "http://purl.obolibrary.org/obo/HP_",
}
_SEX_OUT = {"F": "FEMALE", "M": "MALE"}
_SEX_IN = {"FEMALE": "F", "MALE": "M"}

# Generalised paths the importer reads (list positions are `[]`); every other path in a file is reported as dropped.
_MAPPED = frozenset({
    "phenotypicFeatures[].type.id", "phenotypicFeatures[].type.label", "phenotypicFeatures[].excluded", "subject.sex", "metaData.phenopacketSchemaVersion",
    "metaData.resources[].id", "metaData.resources[].version",
})
_REWRITTEN = ("metaData.resources", "metaData.created", "metaData.phenopacketSchemaVersion")  # rebuilt on export, so not information loss
# SF4's list, plus `id` (a packet id can be a record id) and `subject.timeAtLastEncounter` (an age): both are my additions.
_IDENTIFIER_CLASS = (
    "id", "subject.id", "subject.dateOfBirth", "subject.alternateIds", "subject.timeAtLastEncounter", "metaData.createdBy", "metaData.submittedBy",
    "metaData.externalReferences", "files", "biosamples",
)
_ANSWER_BEARING = (
    "interpretations[].diagnosis.disease", "interpretations[].progressStatus", "diseases", "interpretationStatus", "acmgPathogenicityClassification",
)

_SEGMENT = re.compile(r"^[A-Za-z0-9_]{1,40}$")
_PACKET_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._:+-]{0,63}$")
_CREATED = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
_HPO = re.compile(r"^HP:[0-9]{7}$")
_CALLER_FIELDS = frozenset({"case_id", "created_year", "knowledge_asof", "f1_case_ref", "requested_stages"})

DroppedPath = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.<>\[\]]{1,300}$")]


class ImportNote(StrictModel):
    """A non-fatal observation: a code and how many times it happened (no values)."""

    code: Literal["SEX_FOLDED_TO_UNKNOWN", "NON_HPO_FEATURE_DROPPED", "HPO_VERSION_UNREADABLE"]
    count: Annotated[StrictInt, Field(ge=1)]


class ImportReport(StrictModel):
    """What the importer read and what it dropped (SF4 import report, trimmed to the phenotype subset). Holds paths and counts only."""

    profile: Literal["genoarch_schema.phenopacket.step1/0.1"] = PROFILE
    source_type: Literal["Phenopacket"] = "Phenopacket"
    warnings: list[ImportNote]
    dropped: dict[DroppedPath, Annotated[StrictInt, Field(ge=1)]]
    identifier_class_dropped: list[DroppedPath]
    answer_bearing_fields_ignored: list[DroppedPath]
    hpo_resource_version: Optional[VersionLabel]
    hpo_terms_checked_against_release: Literal[False] = False  # needs the F5 snapshot; only the id pattern is checked
    spec_hash: SpecHash

    @field_validator("hpo_terms_checked_against_release", mode="before")
    @classmethod
    def _a_boolean_only(cls, value: object) -> object:
        """Python reads 0 as False, so the Literal alone lets the integer 0 and the float 0.0 through; the exported schema refuses them."""
        if not isinstance(value, bool):
            raise ValueError("hpo_terms_checked_against_release is a boolean, not a number")
        return value


class ImportResult(StrictModel):
    """The outcome of an import: a CaseSpec with its report, or a refusal in the Abstention shape (`input_out_of_domain`, SF4)."""

    case: Optional[CaseSpec] = None
    report: Optional[ImportReport] = None
    refusal: Optional[Abstention] = None

    @model_validator(mode="after")
    def _case_xor_refusal(self) -> "ImportResult":
        if (self.case is None) == (self.refusal is None) or (self.case is None) != (self.report is None):
            raise PydanticCustomError("PH-01", PHENOPACKET_RULES["PH-01"])
        return self


class _Refuse(Exception):
    def __init__(self, code: str, where: Optional[str] = None, extra: Optional[str] = None):
        super().__init__(code)
        self.code, self.where, self.extra = code, where, extra

    def abstention(self) -> Abstention:
        detail = f"{self.code}: {REFUSALS[self.code]}"
        if self.where:
            detail += f" (at {self.where})"
        if self.extra:
            detail += f" ({self.extra})"
        return Abstention(reason=AbstentionReason.INPUT_OUT_OF_DOMAIN, detail=detail[:300], code=self.code)


# ---- import ----------------------------------------------------------------------------------------------------------------


def _leaf_paths(value: Any, prefix: str = "", depth: int = 0) -> Iterator[str]:
    """Generalised leaf paths of a JSON value; a key that is not a short identifier is written `<invalid_key>`."""
    if depth > MAX_DEPTH:
        yield prefix + ".<too_deep>"
    elif isinstance(value, dict):
        if not value and prefix:
            yield prefix
        for key, item in value.items():
            part = key if isinstance(key, str) and _SEGMENT.match(key) else "<invalid_key>"
            yield from _leaf_paths(item, f"{prefix}.{part}" if prefix else part, depth + 1)
    elif isinstance(value, list):
        if not value and prefix:
            yield prefix + "[]"
        for item in value:
            yield from _leaf_paths(item, prefix + "[]", depth + 1)
    else:
        yield prefix


def _under(path: str, root: str) -> bool:
    return path == root or path.startswith((root + ".", root + "["))


def _dropped_paths(doc: dict) -> dict[str, int]:
    counts: Counter = Counter()
    for path in _leaf_paths(doc):
        if path in _MAPPED or any(_under(path, root) for root in _REWRITTEN):
            continue
        counts[path] += 1
    if len(counts) > MAX_REPORTED_PATHS:
        keep = dict(sorted(counts.items())[:MAX_REPORTED_PATHS])
        keep["<other_paths>"] = sum(counts.values()) - sum(keep.values())
        return keep
    return dict(sorted(counts.items()))


def _terms(doc: dict) -> tuple[set[str], set[str], int]:
    features = doc.get("phenotypicFeatures", [])
    if not isinstance(features, list):
        raise _Refuse("E_DOCUMENT", "phenotypicFeatures")
    present: set[str] = set()
    absent: set[str] = set()
    non_hpo = 0
    for index, feature in enumerate(features):
        where = f"phenotypicFeatures[{index}]"
        term = feature.get("type") if isinstance(feature, dict) else None
        term_id = term.get("id") if isinstance(term, dict) else None
        if not isinstance(term_id, str):
            raise _Refuse("E_TERM", where)
        if not term_id.startswith("HP:"):
            non_hpo += 1
            continue
        excluded = feature.get("excluded", False)
        if not _HPO.match(term_id) or not isinstance(excluded, bool):
            raise _Refuse("E_TERM", where)
        (absent if excluded else present).add(term_id)
    return present, absent, non_hpo


def _hpo_version(doc: dict) -> tuple[Optional[str], bool]:
    """The `hp` resource version if it is a short plain label; the flag says a version was present but unusable."""
    resources = (doc.get("metaData") or {}).get("resources")
    for resource in resources if isinstance(resources, list) else []:
        if isinstance(resource, dict) and resource.get("id") == "hp":
            version = resource.get("version")
            if isinstance(version, str) and _LABEL.match(version) and identifier_shape(version, digit_runs=False, phone=False) is None:
                return version, False
            return None, version is not None
    return None, False


def _import(
    doc: Any, case_id: str, created_year: int, requested_stages: Sequence[str], knowledge_asof: Optional[str], f1_case_ref: Optional[str]
) -> ImportResult:
    if not isinstance(doc, dict):
        raise _Refuse("E_DOCUMENT")
    if "members" in doc:
        raise _Refuse("E_COHORT")
    if "proband" in doc:
        raise _Refuse("E_FAMILY")
    meta = doc.get("metaData")
    version = meta.get("phenopacketSchemaVersion") if isinstance(meta, dict) else None
    if not (isinstance(version, str) and version.startswith("2")):
        raise _Refuse("E_VERSION")
    present, absent, non_hpo = _terms(doc)
    if present & absent:
        raise _Refuse("E_CONTRADICTION")
    subject = doc.get("subject")
    raw_sex = subject.get("sex") if isinstance(subject, dict) else None
    sex = _SEX_IN.get(raw_sex, "unknown") if isinstance(raw_sex, str) else "unknown"
    notes: list[ImportNote] = []
    if sex == "unknown" and raw_sex not in (None, "UNKNOWN_SEX"):
        notes.append(ImportNote(code="SEX_FOLDED_TO_UNKNOWN", count=1))
    if non_hpo:
        notes.append(ImportNote(code="NON_HPO_FEATURE_DROPPED", count=non_hpo))
    hpo_version, unusable = _hpo_version(doc)
    if unusable:
        notes.append(ImportNote(code="HPO_VERSION_UNREADABLE", count=1))
    terms = [{"hpo_id": t, "status": "present"} for t in sorted(present)] + [{"hpo_id": t, "status": "excluded"} for t in sorted(absent)]
    try:
        case = CaseSpec.model_validate({
            "case_id": case_id, "created_year": created_year, "knowledge_asof": knowledge_asof, "f1_case_ref": f1_case_ref,
            "phenotype_terms": terms, "sex": sex, "requested_stages": list(requested_stages),
        })
    except ValidationError as exc:
        errors = exc.errors(include_input=False)
        if any(e["loc"] and e["loc"][0] in _CALLER_FIELDS for e in errors):
            raise
        raise _Refuse("E_CASESPEC", extra="rules: " + ", ".join(sorted({str(e["type"]) for e in errors})[:8])) from None
    dropped = _dropped_paths(doc)
    report = ImportReport(
        warnings=sorted(notes, key=lambda n: n.code),
        dropped=dropped,
        identifier_class_dropped=sorted(p for p in dropped if any(_under(p, root) for root in _IDENTIFIER_CLASS)),
        answer_bearing_fields_ignored=sorted(p for p in dropped if any(a in p for a in _ANSWER_BEARING)),
        hpo_resource_version=hpo_version,
        spec_hash=case.spec_hash(),
    )
    return ImportResult(case=case, report=report)


def from_phenopacket(
    doc: Any,
    *,
    case_id: str,
    created_year: int,
    requested_stages: Sequence[str] = ("phenotype_rank",),
    knowledge_asof: Optional[str] = None,
    f1_case_ref: Optional[str] = None,
) -> ImportResult:
    """Read present and excluded HPO terms and sex from a Phenopacket v2 object into a CaseSpec, or refuse in the Abstention shape.

    The caller supplies the pseudonymous `case_id`, the year, and the stages; nothing identifying in `doc` is copied. A non-HPO feature is
    dropped with a warning, a malformed HPO id is a refusal. Caller mistakes (a bad `case_id`, say) raise `ValidationError` instead.
    """
    try:
        return _import(doc, case_id, created_year, requested_stages, knowledge_asof, f1_case_ref)
    except _Refuse as refusal:
        return ImportResult(refusal=refusal.abstention())


# ---- export ----------------------------------------------------------------------------------------------------------------


def _plain(name: str, value: str, pattern: re.Pattern, *, label: bool = False) -> str:
    """`value` if it matches `pattern` and does not look like a personal identifier; a label (a version, a tool name) may look like a date."""
    shape = identifier_shape(value, digit_runs=False, phone=False) if label and isinstance(value, str) else identifier_shape(str(value))
    if not isinstance(value, str) or not pattern.match(value) or shape is not None:
        raise ValueError(f"{name} is not a plain label or id")
    return value


def to_phenopacket(
    case: CaseSpec,
    *,
    hpo_version: str,
    packet_id: Optional[str] = None,
    subject_id: Optional[str] = None,
    created: Optional[str] = None,
    created_by: str = DEFAULT_CREATED_BY,
) -> dict[str, Any]:
    """The phenotype-only Phenopacket v2 object for a CaseSpec: present terms, then excluded terms with `excluded: true`, sex, and metadata.

    `hpo_version` is required because the HPO release is not known to the CaseSpec. `packet_id` and `subject_id` default to the pseudonymous
    case id. `created` defaults to January 1 of `created_year` (year precision, SF3); pass a full timestamp to override it. Variants,
    pedigree and interpretations have no slot here (SF4 level 1 leaves them out too).
    """
    packet = _plain("packet_id", packet_id if packet_id is not None else case.case_id, _PACKET_ID)
    subject = _plain("subject_id", subject_id if subject_id is not None else packet, _PACKET_ID)
    stamp = created if created is not None else f"{case.created_year:04d}-01-01T00:00:00Z"
    if not isinstance(stamp, str) or not _CREATED.match(stamp):
        raise ValueError("created is not a UTC timestamp of the form YYYY-MM-DDTHH:MM:SSZ")
    features = [{"type": {"id": t}} for t in case.present_phenotypes] + [{"type": {"id": t}, "excluded": True} for t in case.absent_phenotypes]
    return {
        "id": packet,
        "subject": {"id": subject, "sex": _SEX_OUT.get(case.sex, "UNKNOWN_SEX")},
        "phenotypicFeatures": features,
        "metaData": {
            "created": stamp,
            "createdBy": _plain("created_by", created_by, _LABEL, label=True),
            "resources": [{**HP_RESOURCE, "version": _plain("hpo_version", hpo_version, _LABEL, label=True)}],
            "phenopacketSchemaVersion": "2.0",
        },
    }


__all__ = [
    "DEFAULT_CREATED_BY", "HP_RESOURCE", "PHENOPACKET_RULES", "PROFILE", "REFUSALS", "ImportNote", "ImportReport", "ImportResult", "from_phenopacket",
    "to_phenopacket",
]
