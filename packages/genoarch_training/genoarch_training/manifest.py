"""The demo-case manifest: one folder, one manifest (SL11 backlog B7; the R12 brief's note for this package).

`demo_cases/manifest.json` lists every demo case with its id, purpose, file digest, review status and its expected stage outputs as digests. Other
packages reuse the cases through this module and register their own stage's expected output with `with_expectation` (see the README).

Names: hash fields are `*_digest` (the repository's secret scanner fires on key-like names). A digest here is `sha256:` plus the SHA-256 of the record's
canonical JSON (`genoarch_schema.canonical`), so it does not depend on whitespace or key order in the file.

`golden_manifest` turns the manifest into a `genoarch_qa.GoldenManifest` (SL10 tier T1, `use: regression_only`, SL11 backlog B7), so the L10 golden
comparison can run on the same records.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, Literal, Optional

from genoarch_qa import GoldenCase, GoldenManifest
from genoarch_qa.models import Expected, FieldRule
from genoarch_qa.paths import get_path
from genoarch_schema.canonical import sha256_hex
from pydantic import Field, StringConstraints

from ._base import SYNTHETIC, HashRef, IsoDate, ShortText, StageName, StrictModel
from .democase import DemoCase
from .policy import Problem, lint_envelope, load_policy

DEMO_DIR = Path(__file__).resolve().parent / "demo_cases"
MANIFEST_FILE = "manifest.json"
MANIFEST_RULES: dict[str, str] = {
    "DM-01": "the manifest label starts with SYNTHETIC",
    "DM-02": "every listed file exists in the folder and every file of the folder is listed",
    "DM-03": "the case file passes the envelope lint and its digest equals the recorded one",
    "DM-04": "the recorded spec_hash equals the case file's spec_hash",
    "DM-05": "every expected file's digest equals the recorded output_digest and names the same case",
    "DM-06": "case ids are distinct and every expected stage is listed once per case",
}


def demo_cases_dir() -> Path:
    """The folder that holds the shipped demo cases and their manifest."""
    return DEMO_DIR


def digest_of(record: Any) -> str:
    """`sha256:` plus the SHA-256 of the canonical JSON of a record."""
    return "sha256:" + sha256_hex(record)


class FieldRuleSpec(StrictModel):
    """A comparison rule without its value: the value is read from the expected file, which stays the single source of truth."""

    path: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    rule: Literal["exact", "abs_tol", "rank_set"]
    abs_tol: Optional[Annotated[float, Field(ge=0.0, allow_inf_nan=False)]] = None


class ExpectedEntry(StrictModel):
    """The expected output of one stage on one demo case, by file and digest."""

    stage: StageName
    spec: Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9]{1,7}$")]
    file: ShortText
    output_digest: HashRef
    fields: list[FieldRuleSpec] = Field(default_factory=list, max_length=200)


class ManifestCase(StrictModel):
    """One demo case in the manifest."""

    case_id: Annotated[str, StringConstraints(pattern=r"^SYNTH-[0-9]{4}$")]
    kind: Literal["A_profile_sample"]
    purpose: ShortText
    case_file: ShortText
    case_file_digest: HashRef
    spec_hash: HashRef
    review: ShortText
    expected: list[ExpectedEntry] = Field(default_factory=list, max_length=50)


class DemoManifest(StrictModel):
    """The manifest file."""

    label: str = Field(alias="_label")
    manifest_version: ShortText
    synthetic_marker: Literal["SYNTHETIC"]
    cases: list[ManifestCase] = Field(min_length=1, max_length=500)

    def case(self, case_id: str) -> ManifestCase:
        """One case by id; raises KeyError for an unknown id."""
        for c in self.cases:
            if c.case_id == case_id:
                return c
        raise KeyError(case_id)

    def to_dict(self) -> dict[str, Any]:
        """The manifest with the file's own key names, rule values left out where they are None."""
        return json.loads(json.dumps(self.model_dump(mode="json", by_alias=True, exclude_none=True)))


def load_manifest(folder: Optional[Path] = None) -> DemoManifest:
    """Read `manifest.json` from a demo-case folder (the shipped one by default)."""
    folder = Path(folder) if folder is not None else DEMO_DIR
    return DemoManifest.model_validate(json.loads((folder / MANIFEST_FILE).read_text(encoding="utf-8")))


def write_manifest(manifest: DemoManifest, folder: Path) -> Path:
    """Write the manifest as indented UTF-8 JSON with a final newline (the same bytes for the same manifest)."""
    path = Path(folder) / MANIFEST_FILE
    path.write_text(json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def read_json(folder: Path, name: str) -> Any:
    """Read one JSON file of a demo-case folder."""
    return json.loads((Path(folder) / name).read_text(encoding="utf-8"))


def verify_manifest(folder: Optional[Path] = None) -> list[Problem]:
    """Check a demo-case folder against its manifest (acceptance test AT1 for the gallery): labels, lint, digests and unlisted files. Returns findings."""
    folder = Path(folder) if folder is not None else DEMO_DIR
    problems: list[Problem] = []

    def add(rule: str, path: str) -> None:
        problems.append(Problem(rule, path, MANIFEST_RULES[rule]))

    try:
        manifest = load_manifest(folder)
    except (OSError, ValueError):
        return [Problem("DM-02", MANIFEST_FILE, MANIFEST_RULES["DM-02"])]
    if not manifest.label.startswith(SYNTHETIC):
        add("DM-01", "/_label")
    listed = {MANIFEST_FILE}
    policy = load_policy()
    ids = [c.case_id for c in manifest.cases]
    if len(set(ids)) != len(ids):
        add("DM-06", "/cases")
    for case in manifest.cases:
        where = f"/cases/{case.case_id}"
        listed.add(case.case_file)
        if not (folder / case.case_file).is_file():
            add("DM-02", where + "/case_file")
            continue
        raw = read_json(folder, case.case_file)
        if lint_envelope(raw, policy) or digest_of(raw) != case.case_file_digest:
            add("DM-03", where + "/case_file")
        if not isinstance(raw, Mapping) or raw.get("spec_hash") != case.spec_hash:
            add("DM-04", where + "/spec_hash")
        stages = [e.stage for e in case.expected]
        if len(set(stages)) != len(stages):
            add("DM-06", where + "/expected")
        for entry in case.expected:
            listed.add(entry.file)
            if not (folder / entry.file).is_file():
                add("DM-02", where + f"/expected/{entry.stage}")
                continue
            record = read_json(folder, entry.file)
            if digest_of(record) != entry.output_digest or not isinstance(record, Mapping) or record.get("case_id") != case.case_id:
                add("DM-05", where + f"/expected/{entry.stage}")
    present = {p.name for p in folder.iterdir() if p.is_file()}
    for extra in sorted(present - listed):
        problems.append(Problem("DM-02", f"/{extra}", "a file of the folder that the manifest does not list: " + MANIFEST_RULES["DM-02"]))
    return problems


def expectation_from_output(
    case: ManifestCase | str, stage: str, spec: str, output: Mapping[str, Any], file_name: str, fields: list[FieldRuleSpec]
) -> ExpectedEntry:
    """The manifest entry for a stage's expected output (the way a stage package registers its demo output: write `output` to `file_name` in the folder,
    then add this entry with `with_expectation`). `case` is only used for its id in the error message when the output names another case."""
    case_id = case if isinstance(case, str) else case.case_id
    if output.get("case_id") != case_id:
        raise ValueError("the expected output must carry the id of the case it belongs to (case_id)")
    for rule in fields:
        found, _ = get_path(output, rule.path)
        if not found:
            raise ValueError(f"the field rule {rule.path!r} names a path that the expected output does not have")
    return ExpectedEntry(stage=stage, spec=spec, file=file_name, output_digest=digest_of(output), fields=fields)


def with_expectation(manifest: DemoManifest, case_id: str, entry: ExpectedEntry) -> DemoManifest:
    """A new manifest in which the case's expectation for `entry.stage` is replaced or added (the original is not changed)."""
    cases = []
    for c in manifest.cases:
        if c.case_id == case_id:
            kept = [e for e in c.expected if e.stage != entry.stage]
            c = c.model_copy(update={"expected": kept + [entry]})
        cases.append(c)
    if all(c.case_id != case_id for c in manifest.cases):
        raise KeyError(case_id)
    return manifest.model_copy(update={"cases": cases})


def new_case_entry(case: DemoCase, case_file: str, purpose: str, review: str) -> ManifestCase:
    """A manifest entry for a case file that is already in the folder (no expectations yet)."""
    return ManifestCase(
        case_id=case.case_id,
        kind=case.kind,
        purpose=purpose,
        case_file=case_file,
        case_file_digest=digest_of(case.to_dict()),
        spec_hash=case.spec_hash,
        review=review,
    )


def golden_manifest(
    folder: Optional[Path] = None, *, approved_on: IsoDate = "2026-12-25", approver: str = "UNREVIEWED: no person has approved these expected values"
) -> GoldenManifest:
    """The manifest as an SL10 `GoldenManifest` (tier T1, synthetic, `regression_only`). One golden case per (demo case, stage): id `<case>.<stage>`.

    Licence class B is this package's reading (HPO and Orphadata terms ask for attribution) and is UNVERIFIED; `approved_by` says that nobody approved
    the values, because the review the spec asks for (D-SL11-1) has not happened.
    """
    folder = Path(folder) if folder is not None else DEMO_DIR
    manifest = load_manifest(folder)
    cases: list[GoldenCase] = []
    for mc in manifest.cases:
        for exp in mc.expected:
            record = read_json(folder, exp.file)
            rules = []
            for spec in exp.fields:
                _, value = get_path(record, spec.path)
                rules.append(FieldRule(path=spec.path, rule=spec.rule, value=value, abs_tol=spec.abs_tol))
            cases.append(
                GoldenCase(
                    case_id=f"{mc.case_id}.{exp.stage}",
                    tier="T1",
                    synthetic=True,
                    input_ref=mc.case_file,
                    spec_hash=mc.spec_hash,
                    stage_scope=[exp.spec],
                    expected=Expected(output_hash=exp.output_digest, fields=rules),
                    licence_class="B",
                    use="regression_only",
                    approved_by=[approver],
                    approved_on=approved_on,
                    note="demo case expectation; licence class B is a reading, UNVERIFIED",
                )
            )
    return GoldenManifest.model_validate(
        {
            "_label": "SYNTHETIC golden manifest built from the demo-case manifest of genoarch_training. Research use only.",
            "manifest_version": manifest.manifest_version,
            "pins": {},
            "tiers": {"T1": "invented cases drawn from disease-level annotations (SL10 section 4.1)"},
            "cases": cases,
        }
    )


__all__ = [
    "DEMO_DIR",
    "DemoManifest",
    "ExpectedEntry",
    "FieldRuleSpec",
    "MANIFEST_RULES",
    "ManifestCase",
    "demo_cases_dir",
    "digest_of",
    "expectation_from_output",
    "golden_manifest",
    "load_manifest",
    "new_case_entry",
    "read_json",
    "verify_manifest",
    "with_expectation",
    "write_manifest",
]
