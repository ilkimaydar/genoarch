"""The demo-case runner: check a stage's output against a demo case's expected output and say plainly what matched (SL11 acceptance test AT3, gate row DG02).

The comparison is `genoarch_qa`'s own (SL10 section 4.1): the canonical-JSON digest first, then the per-field rules `exact`, `abs_tol` and `rank_set`. This
module only builds the golden cases from the demo-case manifest, runs them and turns the results into a report with one line per case and stage, a line
for every failing field (rule, expected, actual) and a closing summary. It never changes an expected value: updating one is `genoarch_qa.apply_update`.

Statuses: PASS (digest identical), PASS_WITHIN_TOLERANCE (digest differs, every field rule passes), MISMATCH, NOT_RUN (no output was supplied for the case
and stage; a missing output is never a pass).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from genoarch_qa.golden import compare_manifest
from genoarch_qa.paths import get_path
from genoarch_schema.canonical import canonical_json

from .manifest import DEMO_DIR, digest_of, golden_manifest, load_manifest, read_json

PASS, PASS_TOL, MISMATCH, NOT_RUN = "PASS", "PASS_WITHIN_TOLERANCE", "MISMATCH", "NOT_RUN"
STATUSES = (PASS, PASS_TOL, MISMATCH, NOT_RUN)
StageFunction = Callable[[Mapping[str, Any]], Any]


@dataclass(frozen=True)
class FieldOutcome:
    """One field rule's result with the values shown (the values are synthetic demo output, so they may be printed)."""

    path: str
    rule: str
    ok: bool
    reason: str
    expected: str
    actual: str


@dataclass(frozen=True)
class CheckReport:
    """The result of checking one stage's output on one demo case."""

    case_id: str
    stage: str
    status: str
    expected_digest: str
    actual_digest: str
    fields: tuple[FieldOutcome, ...]
    note: str = ""

    @property
    def ok(self) -> bool:
        """True for PASS and PASS_WITHIN_TOLERANCE."""
        return self.status in (PASS, PASS_TOL)


def _show(value: Any, limit: int = 70) -> str:
    try:
        text = canonical_json(value)
    except (TypeError, ValueError, RecursionError):
        text = "(not representable)"
    return text if len(text) <= limit else text[: limit - 3] + "..."


def case_key(case_id: str, stage: str) -> str:
    """The key of one (case, stage) pair in the golden manifest and in the `outputs` mapping: `<case>.<stage>`."""
    return f"{case_id}.{stage}"


def check_outputs(outputs: Mapping[str, Any], folder: Optional[Path] = None) -> list[CheckReport]:
    """Compare stage outputs, keyed `<case id>.<stage>`, with the expectations of the demo-case folder. Every expectation yields one report, in manifest order;
    an output for a key that has no expectation is an error (it would otherwise be silently ignored)."""
    folder = Path(folder) if folder is not None else DEMO_DIR
    golden = golden_manifest(folder)
    known = {c.case_id for c in golden.cases}
    stray = sorted(set(outputs) - known)
    if stray:
        raise KeyError("outputs for pairs that have no expectation in the manifest: " + ", ".join(stray[:5]))
    reports: list[CheckReport] = []
    for case, result in zip(golden.cases, compare_manifest(golden, outputs)):
        case_id, _, stage = case.case_id.partition(".")
        expected_digest = case.expected.output_hash or ""
        if case.case_id not in outputs:
            reports.append(CheckReport(case_id, stage, NOT_RUN, expected_digest, "", (), "no output was supplied for this case and stage"))
            continue
        actual = outputs[case.case_id]
        outcomes = []
        for rule, fr in zip(case.expected.fields, result.fields):
            _, got = get_path(actual, rule.path)
            outcomes.append(
                FieldOutcome(
                    rule.path, rule.rule, fr.ok, fr.reason, _show(rule.value), _show(got) if fr.reason != "path absent in the actual output" else "(absent)"
                )
            )
        if result.hash_match:
            status = PASS
        elif result.identical:
            status = PASS_TOL
        else:
            status = MISMATCH
        reports.append(
            CheckReport(case_id, stage, status, expected_digest, "sha256:" + result.actual_hash if result.actual_hash else "", tuple(outcomes), result.note)
        )
    return reports


def replay_case(case_id: str, stage_functions: Mapping[str, StageFunction], folder: Optional[Path] = None) -> list[CheckReport]:
    """Run each registered stage function on the demo case and check its output. A stage in the manifest with no function is NOT_RUN.

    `stage_functions` maps a stage name to a callable that takes the demo-case dictionary (as stored) and returns the stage's output in the shape the
    expectation uses (the stage package owns that projection; see `step1.project_step1`). Nothing here calls the network or the clock.
    """
    folder = Path(folder) if folder is not None else DEMO_DIR
    manifest = load_manifest(folder)
    case = manifest.case(case_id)
    record = read_json(folder, case.case_file)
    outputs: dict[str, Any] = {}
    for entry in case.expected:
        function = stage_functions.get(entry.stage)
        if function is not None:
            outputs[case_key(case_id, entry.stage)] = function(record)
    reports = check_outputs(outputs, folder)
    return [r for r in reports if r.case_id == case_id]


def render_report(reports: list[CheckReport]) -> str:
    """The report as text: one line per case and stage, indented lines for failing fields, one summary line. Same input, same bytes."""
    lines: list[str] = []
    for r in reports:
        total = len(r.fields)
        failed = [f for f in r.fields if not f.ok]
        if r.status == PASS:
            detail = "digest identical"
        elif r.status == PASS_TOL:
            detail = f"digest differs; all {total} field rules pass"
        elif r.status == NOT_RUN:
            detail = r.note
        else:
            detail = f"digest differs; {len(failed)} of {total} field rules fail" if total else f"digest differs and there are no field rules ({r.note})"
        lines.append(f"{r.status} {r.case_id} {r.stage} ({detail})")
        for f in failed:
            lines.append(f"  {f.path} {f.rule}: {f.reason}; expected {f.expected}, actual {f.actual}")
    counts = {s: sum(1 for r in reports if r.status == s) for s in STATUSES}
    lines.append(f"SUMMARY {counts[PASS]} pass, {counts[PASS_TOL]} pass within tolerance, {counts[MISMATCH]} mismatch, {counts[NOT_RUN]} not run")
    return "\n".join(lines) + "\n"


def digest_matches(record: Any, expected_digest: str) -> bool:
    """True when a record's canonical digest equals a recorded `output_digest`."""
    return digest_of(record) == expected_digest
