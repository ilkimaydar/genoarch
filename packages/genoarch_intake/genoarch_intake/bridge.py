"""Bridge from the IMP06 browser case file to the shipped IMP01 contracts (task IMP17, S19 backlog "browser-page bridge").

The intake page (IMP06, file version 1.0) writes the S19 reference shape: a `case_spec` with HGVS g. strings, one `inheritance` value and the lists
`present_phenotypes` and `absent_phenotypes`, and a `case_intake` that still holds `f1_case_ref`, `prior_tests_status` and `prior_tests`. IMP01 ships
a different split: its CaseSpec v2 holds those three keys and the phenotype terms as one list with a status, and its CaseIntake does not. The shipped
`triage_raw` therefore answers HOLD_SCHEMA for every file the page writes. `convert` maps the file to the IMP01 objects, or refuses with a reason code
and field paths; it never guesses a value and never echoes one.

What is decided here, for the owner (all UNVERIFIED as owner decisions; each is reported as a note in the result):
* `case_id` is derived from `f1_case_ref` (letters only, so the identifier screen cannot trip on a digit run) unless the caller passes one; it is a
  pseudonym of this bridge, not an SF1 CGR case id.
* `variants` become keys `chrom-pos-ref-alt` with the proband call `nocall`: the file carries no genotypes.
* `requested_stages` defaults to `["case_intake"]`; the file does not say which stages to run.
* Duplicate phenotype terms are refused, not merged: merging would change the term count that rules R03 and R04 read.
* A file with the same term present and absent, or two variants with the same key, is refused with the IMP01 rule id (CS-01, CS-06).

Pure: no network, no clock, no environment.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from typing import Annotated, Any, Literal, Optional

from genoarch_schema import CaseIntake, CaseSpec, TriageConfig, TriageResult
from genoarch_schema.case import CASE_SPEC_RULES, CaseRef, PriorTest, PriorTestsStatus, identifier_shape
from genoarch_schema.intake import DEFAULT_CONFIG, INTAKE_RULES, HgvsG
from pydantic import Field, StringConstraints, ValidationError, model_validator

from ._models import MAX_PATHS, StrictModel, safe_path

FILE_TYPE = "genoarch.case_intake"  # web/js/intake_rules.js FILE_TYPE
FILE_VERSION = "1.0"  # web/js/intake_rules.js FILE_VERSION
MAX_FILE_CHARS = 262144  # web/js/intake_rules.js LIMITS.file_chars
DEFAULT_REQUESTED_STAGES: tuple[str, ...] = ("case_intake",)
ENVELOPE_KEYS = ("_label", "file_type", "file_version", "research_use_only", "provenance", "case_spec", "case_intake")
PROVENANCE_KEYS = ("tool", "hpo_ontology_version", "hpo_annotation_version")
MOVED_KEYS = ("f1_case_ref", "prior_tests_status", "prior_tests")  # in the S19 reference `case_intake`; IMP01 keeps them in `CaseSpec`
_LABEL = re.compile(r"SYNTHETIC - [A-Za-z0-9 .,()-]{0,80}")
_PROVENANCE_VALUE = re.compile(r"[A-Za-z0-9._ -]{1,60}")
_CASE_ID = re.compile(r"case_[0-9a-z]{8,26}")
_STAGE_TOKEN = re.compile(r"[a-z][a-z0-9_]{1,47}")
_HGVS_G = re.compile(r"(?:chr)?([0-9XYM]+):g\.([0-9]+)([ACGT]+)>([ACGT]+)")
_KEY_CONTIGS = frozenset([str(n) for n in range(1, 23)] + ["X", "Y", "MT"])
_KEY_POSITION = re.compile(r"[1-9][0-9]{0,9}")
MAX_ALLELE = 50  # the IMP01 variant key allows up to 50 bases per allele
CASE_ID_SALT = "genoarch-intake-bridge-1|case_id|"

RefusalCode = Literal[
    "NOT_TEXT", "TOO_LARGE", "NOT_JSON", "NOT_AN_OBJECT", "NOT_A_CASE_FILE", "ENVELOPE_INVALID", "PART_MISSING", "SPEC_SHAPE_INVALID",
    "INTAKE_SHAPE_INVALID", "BOTH_SHAPES_INVALID", "DUPLICATE_TERM", "VARIANT_NOT_REPRESENTABLE", "VARIANT_DUPLICATE", "CASE_SPEC_RULE_VIOLATION",
    "CASE_ID_INVALID", "REQUESTED_STAGES_INVALID",
]
Note = Literal[
    "CASE_ID_DERIVED", "CASE_ID_SUPPLIED", "CREATED_YEAR_FROM_INTAKE_YEAR", "INHERITANCE_WRAPPED_IN_LIST", "PRIOR_TESTS_MOVED_TO_CASE_SPEC",
    "REQUESTED_STAGES_DEFAULTED", "REQUESTED_STAGES_SUPPLIED", "VARIANT_CALLS_SET_NOCALL",
]
REFUSAL_MESSAGES: dict[str, str] = {
    "NOT_TEXT": "The input is not text.",
    "TOO_LARGE": f"The file is longer than {MAX_FILE_CHARS} characters.",
    "NOT_JSON": "The text is not valid JSON.",
    "NOT_AN_OBJECT": "The file is not a JSON object.",
    "NOT_A_CASE_FILE": "The file has none of the keys of a case file.",
    "ENVELOPE_INVALID": "Some envelope fields are not allowed or not as expected. Only the field paths are listed.",
    "PART_MISSING": "The file lacks the case_spec or the case_intake part.",
    "SPEC_SHAPE_INVALID": "Some case_spec fields are not allowed or not coded. Only the field paths are listed.",
    "INTAKE_SHAPE_INVALID": "Some case_intake fields are not allowed or not coded. Only the field paths are listed.",
    "BOTH_SHAPES_INVALID": "Some case_spec and case_intake fields are not allowed or not coded. Only the field paths are listed.",
    "DUPLICATE_TERM": "A phenotype list repeats a term; merging would change the term count, so the file is refused.",
    "VARIANT_NOT_REPRESENTABLE": "A variant cannot be written as a chrom-pos-ref-alt key (contig, position or allele length).",
    "VARIANT_DUPLICATE": "Two variants map to the same key.",
    "CASE_SPEC_RULE_VIOLATION": "The converted case breaks a CaseSpec rule; the rule ids are listed.",
    "CASE_ID_INVALID": "The case_id argument is not of the form case_ plus 8 to 26 lower-case letters or digits, or it looks like a personal identifier.",
    "REQUESTED_STAGES_INVALID": "The requested_stages argument is empty or has a token that is not a lower-case snake token.",
}
# Where each IMP01 rule shows in the source file, for the refusal paths (a rule error has no field location of its own).
RULE_SOURCE_PATHS: dict[str, tuple[str, ...]] = {
    "CS-01": ("case_spec.present_phenotypes", "case_spec.absent_phenotypes"),
    "CS-06": ("case_spec.variants",),
    "CS-07": ("case_intake.prior_tests_status", "case_intake.prior_tests"),
    "CS-08": ("case_intake.prior_tests",),
    "CS-11": ("case_intake.f1_case_ref",),
    "IN-02": ("case_intake.prior_variants_status", "case_intake.prior_variants"),
    "IN-03": ("case_intake.prior_variants",),
}
_RULE_ID = re.compile(r"(?:CS|IN)-[0-9]{2}")
_KNOWN_RULES = {**CASE_SPEC_RULES, **INTAKE_RULES}

HpoId = Annotated[str, StringConstraints(pattern=r"^HP:[0-9]{7}$")]


# ---- the two halves of the source file ------------------------------------------------------------------------------------------
class SourceSpec(StrictModel):
    """The `case_spec` half as the S19 reference (`CaseSpecLite`) and the page write it."""

    schema_version: Literal["1.0"] = "1.0"
    present_phenotypes: list[HpoId] = Field(default_factory=list, max_length=60)
    absent_phenotypes: list[HpoId] = Field(default_factory=list, max_length=60)
    variants: list[HgvsG] = Field(default_factory=list, max_length=25)
    assembly: Optional[Literal["GRCh38", "GRCh37"]] = None
    inheritance: Literal["AD", "AR", "XLD", "XLR", "MT", "unknown"] = "unknown"
    sex: Literal["F", "M", "unknown"] = "unknown"
    onset_hpo: Optional[HpoId] = None


class SourceIntake(CaseIntake):
    """The `case_intake` half as the S19 reference writes it: the IMP01 `CaseIntake` fields plus the three keys that IMP01 moved into `CaseSpec`.

    Derived from `CaseIntake` by subclassing, so the shared fields and the IN-01 to IN-03 rules cannot drift from the shipped model.
    """

    f1_case_ref: CaseRef
    prior_tests_status: PriorTestsStatus
    prior_tests: list[PriorTest] = Field(default_factory=list, max_length=30)



# ---- result ---------------------------------------------------------------------------------------------------------------------
class BridgeRefusal(StrictModel):
    """Why a file was not converted: a code, a fixed message, field paths (never values) and the IMP01 rule ids involved."""

    code: RefusalCode
    message: str
    paths: list[str]
    rules: list[str] = Field(default_factory=list)


class BridgeResult(StrictModel):
    """The converted objects, or a refusal. `notes` lists the choices the conversion made (see the module text)."""

    shape: Optional[Literal["envelope", "pair"]] = None
    label: Optional[str] = None
    case: Optional[CaseSpec] = None
    intake: Optional[CaseIntake] = None
    refusal: Optional[BridgeRefusal] = None
    notes: list[Note] = Field(default_factory=list)

    @model_validator(mode="after")
    def _one_outcome(self) -> "BridgeResult":
        if (self.refusal is None) != (self.case is not None and self.intake is not None):
            raise ValueError("a result holds either both objects or a refusal")
        return self

    @property
    def ok(self) -> bool:
        """True when the file was converted."""
        return self.refusal is None


def _refuse(code: str, paths: Sequence[str], *, rules: Sequence[str] = (), shape: Optional[str] = None, label: Optional[str] = None) -> BridgeResult:
    unique = sorted(set(paths))[:MAX_PATHS] or ["<model>"]
    refusal = BridgeRefusal(code=code, message=REFUSAL_MESSAGES[code], paths=unique, rules=sorted(set(rules)))  # type: ignore[arg-type]
    return BridgeResult(shape=shape, label=label, refusal=refusal)  # type: ignore[arg-type]


# ---- helpers --------------------------------------------------------------------------------------------------------------------
def hgvs_g_to_key(text: str) -> Optional[str]:
    """`chr1:g.100000001A>G` to the IMP01 variant key `1-100000001-A-G`; None when the string cannot be written as a key.

    The `chr` prefix is dropped and `M` becomes `MT`. Contigs outside 1 to 22, X, Y, MT, positions with a leading zero or of more than ten digits, and
    alleles of more than 50 bases are not representable.
    """
    match = _HGVS_G.fullmatch(text)
    if match is None:
        return None
    contig, position, ref, alt = match.groups()
    contig = "MT" if contig == "M" else contig
    if contig not in _KEY_CONTIGS or _KEY_POSITION.fullmatch(position) is None or len(ref) > MAX_ALLELE or len(alt) > MAX_ALLELE:
        return None
    return f"{contig}-{position}-{ref}-{alt}"


def derive_case_id(f1_case_ref: str) -> str:
    """A deterministic pseudonymous case id, `case_` plus 16 letters, from the F1 reference; not an SF1 CGR id.

    Letters only: a hex digest contains a run of nine or more digits often enough (about one in ten) to trip the CaseSpec identifier screen.
    The digest is re-drawn, with a counter, in the rare case the letters still look like an identifier.
    """
    for attempt in range(64):
        digest = hashlib.sha256(f"{CASE_ID_SALT}{attempt}|{f1_case_ref}".encode()).digest()
        candidate = "case_" + "".join(chr(97 + byte % 26) for byte in digest[:16])
        if identifier_shape(candidate) is None:
            return candidate
    raise RuntimeError("no case id candidate passed the identifier screen")  # pragma: no cover - 64 draws in a row is not reachable


def _loc_path(prefix: str, loc: Sequence[Any]) -> str:
    return f"{prefix}.{safe_path(loc)}" if loc else prefix


def _error_paths(error: ValidationError, prefix: str) -> tuple[list[str], list[str]]:
    """(paths, rule ids) of a shape error in one half of the file. A rule error without a location is placed on the source fields it concerns."""
    paths: list[str] = []
    rules: list[str] = []
    for item in error.errors(include_input=False, include_url=False):
        kind = str(item["type"])
        if _RULE_ID.fullmatch(kind) and kind in _KNOWN_RULES:
            rules.append(kind)
            if item["loc"]:
                paths.append(_loc_path(prefix, item["loc"]))
            else:
                paths.extend(RULE_SOURCE_PATHS.get(kind, (prefix,)))
        else:
            paths.append(_loc_path(prefix, item["loc"]))
    return paths, rules


def _case_stage_paths(error: ValidationError) -> tuple[list[str], list[str]]:
    """(source paths, rule ids) of an error raised when the converted dictionary is validated as a `CaseSpec`.

    The CaseSpec field names are not the file's: `prior_tests`, `prior_tests_status` and `f1_case_ref` come from `case_intake`, so a location there is
    moved back; a rule id is placed on the source fields it concerns.
    """
    paths: list[str] = []
    rules: list[str] = []
    for item in error.errors(include_input=False, include_url=False):
        kind = str(item["type"])
        loc = list(item["loc"])
        if _RULE_ID.fullmatch(kind) and kind in _KNOWN_RULES:
            rules.append(kind)
            paths.extend(RULE_SOURCE_PATHS.get(kind, ("case_spec",)))
        elif loc and loc[0] in MOVED_KEYS:
            paths.append(_loc_path("case_intake", loc))
        else:
            paths.append(_loc_path("case_spec", loc))
    return paths, rules


def _envelope_paths(doc: Mapping[str, Any]) -> list[str]:
    """Problems with the envelope keys, checked only for the keys that are present (a bare `{case_spec, case_intake}` pair is accepted)."""
    paths = [safe_path([key]) for key in doc if key not in ENVELOPE_KEYS]
    if "file_type" in doc and doc["file_type"] != FILE_TYPE:
        paths.append("file_type")
    if "file_version" in doc and doc["file_version"] != FILE_VERSION:
        paths.append("file_version")
    if "research_use_only" in doc and not (isinstance(doc["research_use_only"], str) and len(doc["research_use_only"]) <= 300):
        paths.append("research_use_only")
    if "_label" in doc and not (isinstance(doc["_label"], str) and _LABEL.fullmatch(doc["_label"])):
        paths.append("_label")
    if "provenance" in doc:
        provenance = doc["provenance"]
        if not isinstance(provenance, Mapping):
            paths.append("provenance")
        else:
            for key, value in provenance.items():
                if key not in PROVENANCE_KEYS:
                    paths.append("provenance." + safe_path([key]))
                elif not (isinstance(value, str) and _PROVENANCE_VALUE.fullmatch(value)):
                    paths.append(f"provenance.{key}")
    return paths


def _duplicates(items: Sequence[str]) -> bool:
    return len(set(items)) != len(items)


# ---- conversion -----------------------------------------------------------------------------------------------------------------
def convert(doc: Any, *, case_id: Optional[str] = None, requested_stages: Sequence[str] = DEFAULT_REQUESTED_STAGES) -> BridgeResult:
    """Convert a parsed case file (an envelope, or a bare `{case_spec, case_intake}` pair) to the IMP01 `CaseSpec` and `CaseIntake`.

    Returns a result with `ok` True and both objects, or a refusal with a reason code, field paths and rule ids; never raises on bad input.
    `case_id` overrides the derived id; `requested_stages` is the stage list written into the CaseSpec.
    """
    if not isinstance(doc, Mapping):
        return _refuse("NOT_AN_OBJECT", ["<model>"])
    if not any(key in doc for key in ("case_spec", "case_intake", "file_type")):
        return _refuse("NOT_A_CASE_FILE", ["<model>"])
    shape = "envelope" if "file_type" in doc else "pair"
    label = doc["_label"] if isinstance(doc.get("_label"), str) and _LABEL.fullmatch(doc["_label"]) else None
    problems = _envelope_paths(doc)
    if problems:
        return _refuse("ENVELOPE_INVALID", problems, shape=shape)
    missing = [key for key in ("case_spec", "case_intake") if key not in doc]
    if missing:
        return _refuse("PART_MISSING", missing, shape=shape, label=label)
    stages = list(requested_stages)
    if not stages or not all(isinstance(s, str) and _STAGE_TOKEN.fullmatch(s) for s in stages):
        return _refuse("REQUESTED_STAGES_INVALID", ["requested_stages"], shape=shape, label=label)
    if case_id is not None and not (isinstance(case_id, str) and _CASE_ID.fullmatch(case_id) and identifier_shape(case_id) is None):
        return _refuse("CASE_ID_INVALID", ["case_id"], shape=shape, label=label)

    spec_paths: list[str] = []
    intake_paths: list[str] = []
    rules: list[str] = []
    source_spec = source_intake = None
    try:
        source_spec = SourceSpec.model_validate(doc["case_spec"])
    except ValidationError as exc:
        spec_paths, spec_rules = _error_paths(exc, "case_spec")
        rules += spec_rules
    try:
        source_intake = SourceIntake.model_validate(doc["case_intake"])
    except ValidationError as exc:
        intake_paths, intake_rules = _error_paths(exc, "case_intake")
        rules += intake_rules
    if spec_paths or intake_paths:
        code = "BOTH_SHAPES_INVALID" if spec_paths and intake_paths else "SPEC_SHAPE_INVALID" if spec_paths else "INTAKE_SHAPE_INVALID"
        return _refuse(code, spec_paths + intake_paths, rules=rules, shape=shape, label=label)
    assert source_spec is not None and source_intake is not None  # for the type checker: both validated above

    duplicate_lists = [name for name in ("present_phenotypes", "absent_phenotypes") if _duplicates(getattr(source_spec, name))]
    if duplicate_lists:
        return _refuse("DUPLICATE_TERM", [f"case_spec.{name}" for name in duplicate_lists], shape=shape, label=label)
    keys = [hgvs_g_to_key(text) for text in source_spec.variants]
    unrepresentable = [f"case_spec.variants.{i}" for i, key in enumerate(keys) if key is None]
    if unrepresentable:
        return _refuse("VARIANT_NOT_REPRESENTABLE", unrepresentable, shape=shape, label=label)
    if _duplicates([k for k in keys if k is not None]):
        return _refuse("VARIANT_DUPLICATE", ["case_spec.variants"], rules=["CS-06"], shape=shape, label=label)

    notes: list[str] = ["PRIOR_TESTS_MOVED_TO_CASE_SPEC", "CREATED_YEAR_FROM_INTAKE_YEAR", "INHERITANCE_WRAPPED_IN_LIST"]
    if keys:
        notes.append("VARIANT_CALLS_SET_NOCALL")
    notes.append("CASE_ID_SUPPLIED" if case_id is not None else "CASE_ID_DERIVED")
    notes.append("REQUESTED_STAGES_DEFAULTED" if tuple(stages) == DEFAULT_REQUESTED_STAGES else "REQUESTED_STAGES_SUPPLIED")
    raw_case = {
        "schema_version": "2.0",
        "case_id": case_id if case_id is not None else derive_case_id(source_intake.f1_case_ref),
        "created_year": source_intake.intake_year,
        "f1_case_ref": source_intake.f1_case_ref,
        "phenotype_terms": [{"hpo_id": h, "status": "present"} for h in source_spec.present_phenotypes]
        + [{"hpo_id": h, "status": "excluded"} for h in source_spec.absent_phenotypes],
        "onset_hpo": source_spec.onset_hpo,
        "sex": source_spec.sex,
        "assembly": source_spec.assembly,
        "inheritance_models": [source_spec.inheritance],
        "variants": [{"key": key, "calls": {"P": "nocall"}} for key in keys],
        "prior_tests_status": source_intake.prior_tests_status,
        "prior_tests": [test.model_dump(mode="json") for test in source_intake.prior_tests],
        "requested_stages": stages,
    }
    try:
        case = CaseSpec.model_validate(raw_case)
        intake = CaseIntake.model_validate({name: getattr(source_intake, name) for name in CaseIntake.model_fields})
    except ValidationError as exc:
        paths, found = _case_stage_paths(exc)
        return _refuse("CASE_SPEC_RULE_VIOLATION", paths, rules=found, shape=shape, label=label)
    return BridgeResult(shape=shape, label=label, case=case, intake=intake, notes=notes)  # type: ignore[arg-type]


def convert_text(text: Any, *, case_id: Optional[str] = None, requested_stages: Sequence[str] = DEFAULT_REQUESTED_STAGES) -> BridgeResult:
    """Parse the text of a case file (limit and codes as the page's `parseFile`), then `convert`."""
    if not isinstance(text, str):
        return _refuse("NOT_TEXT", ["<model>"])
    if len(text) > MAX_FILE_CHARS:
        return _refuse("TOO_LARGE", ["<model>"])

    def reject(_name: str) -> Any:
        raise ValueError("NaN and Infinity are not JSON")

    try:
        doc = json.loads(text, parse_constant=reject)
    except (ValueError, RecursionError):
        return _refuse("NOT_JSON", ["<model>"])
    return convert(doc, case_id=case_id, requested_stages=requested_stages)


def triage_file(
    doc: Any,
    *,
    config: TriageConfig = DEFAULT_CONFIG,
    case_id: Optional[str] = None,
    requested_stages: Sequence[str] = DEFAULT_REQUESTED_STAGES,
    engine: Any = None,
) -> TriageResult:
    """Convert a parsed case file and triage it. A refused file gives the HOLD_SCHEMA result of the shipped contract, listing the refusal paths."""
    from .engine import RuleEngine

    runner = engine if engine is not None else RuleEngine()
    result = convert(doc, case_id=case_id, requested_stages=requested_stages)
    if result.ok:
        assert result.case is not None and result.intake is not None
        return runner.triage(result.case, result.intake, config=config)
    assert result.refusal is not None
    supplied = isinstance(doc, Mapping) and "case_intake" in doc
    return runner.hold_schema(result.refusal.paths, case_id=None, f1_case_ref=None, spec_hash=None, intake_hash=None, supplied=supplied)


__all__ = [
    "BridgeRefusal", "BridgeResult", "DEFAULT_REQUESTED_STAGES", "FILE_TYPE", "FILE_VERSION", "MAX_FILE_CHARS", "Note", "REFUSAL_MESSAGES", "RefusalCode",
    "SourceIntake", "SourceSpec", "convert", "convert_text", "derive_case_id", "hgvs_g_to_key", "triage_file",
]
