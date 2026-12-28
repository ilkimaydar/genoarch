"""The documentation gate: checks DG01 to DG15 that the L10 release gate can call (SL11 section 4.6; backlog B16, offline parts).

`data/docs_release_gate.json` is the SL11 design sketch (fifteen checks, their classes, six manual tasks). This module does two things with it:

1. `docs_gate_registry()` turns the fifteen rows into a `genoarch_qa` registry (an **integration shim**: SL10 section 8.1 gains this gate only as a proposed
   amendment, "not applied", and its release target is not stated, so R1 is this package's choice, UNVERIFIED). A row whose check needs a browser, a
   person or the network has `test_exists` false, so `genoarch_qa.evaluate` reports it NOT_RUN and a release is not decided until someone supplies it.
2. `run_docs_gate(...)` runs the checks that can run offline on what the caller supplies and returns one `Measurement` per row (`genoarch_qa.Measurement`),
   ready for `genoarch_qa.evaluate`. A check whose input is missing is NOT_RUN with a note, never a pass. A check that can only be partly covered returns
   FAIL when the part it covers fails and NOT_RUN, not PASS, when it passes but part of the criterion was not measured.

Built here: DG01, DG02, DG03, DG04, DG05, DG06 (the check of a supplied network log), DG07, DG11, DG13 (partly), DG14 (partly). Not built: DG08 (axe in
a browser), DG09 (a person with screen readers), DG10 (colour-vision renders), DG12 (links and DOIs need the network), DG15 (the issue form, B17).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlsplit

from genoarch_qa import GateVerdict, Measurement, evaluate
from genoarch_qa.registry import Criterion, RegistryFile, SourceInfo
from genoarch_qa.wording import RUO_VARIANT
from genoarch_schema.canonical import sha256_hex

from .catalogue import Catalogue, coverage_problems, map_problems, sync_problems, wording_problems
from .manifest import verify_manifest
from .readability import MAX_GRADE, reading_grade
from .registry import DocsRegistry, check_complete, limitation_problems, sync_with_dag
from .runner import CheckReport

GATE_FILE = Path(__file__).resolve().parent / "data" / "docs_release_gate.json"
EXAMPLE_FILE_IN_SPEC = "SL11_examples/docs_release_gate.example.json"
# Rows that have no acceptance test in this package: they need a browser, a person or the network (SL11 backlog B1, B14, B15, B17).
NOT_BUILT = {
    "DG08": "needs axe-core in a real browser on every page and demo state (backlog B14, B15)",
    "DG09": "needs a person with keyboard only and two screen readers (backlog B15)",
    "DG10": "needs charts rendered through colour-vision filters in a browser (backlog B14)",
    "DG12": "needs the network: link checking and DOI resolution at Crossref (backlog B13)",
    "DG15": "needs the issue form and a posted test report (backlog B17)",
}


def load_gate(path: Optional[Path] = None) -> dict[str, Any]:
    """Read the gate file (the packaged copy of the SL11 sketch by default)."""
    return json.loads(Path(path or GATE_FILE).read_text(encoding="utf-8"))


def docs_gate_registry(gate: Optional[Mapping[str, Any]] = None) -> RegistryFile:
    """The fifteen rows as a `genoarch_qa` registry for target R1. Thresholds are the rows' own `how` text from the gate file (SET), except rows with no
    acceptance test here, which are UNSET with the reason."""
    gate = gate if gate is not None else load_gate()
    criteria = []
    for check in gate["checks"]:
        built = check["id"] not in NOT_BUILT
        section = "4.6"
        criteria.append(
            Criterion.model_validate(
                {
                    "criterion_id": check["id"],
                    "stage": "SL11",
                    "target": "R1",
                    "class": check["class"],
                    "alpha": None,
                    "threshold_ref": {"spec": "SL11", "section": section, "text": check["how"][:1900]},
                    "threshold_status": "SET" if built else "UNSET",
                    "threshold_basis": None if built else NOT_BUILT[check["id"]],
                    "id_source": "spec",
                    "test_exists": built,
                    "class_basis": (
                        "SL11 section 4.6 and docs_release_gate.example.json give the class; release target R1 is this package's choice (UNVERIFIED): "
                        "SL10 section 8.1 gains this gate only as a proposed amendment"
                    ),
                }
            )
        )
    digest = "sha256:" + sha256_hex(dict(gate))
    return RegistryFile.model_validate(
        {
            "registry_version": "1",
            "read_on": "2026-12-25",
            "note": "SL11 docs gate rows DG01 to DG15 as a registry for genoarch_qa.evaluate; a proposed amendment to SL10 section 8.1, not applied.",
            "sources": {"SL11": SourceInfo(file=EXAMPLE_FILE_IN_SPEC, sha256=digest)},
            "criteria": criteria,
        }
    )


def gate_sync_problems(stages_dir: Path, gate: Optional[Mapping[str, Any]] = None) -> list[str]:
    """Compare the packaged gate file with the SL11 example file in a spec directory: a check that differs in `how` or `class` is reported. Empty when equal."""
    gate = gate if gate is not None else load_gate()
    path = Path(stages_dir) / EXAMPLE_FILE_IN_SPEC
    if not path.is_file():
        return [f"{EXAMPLE_FILE_IN_SPEC} not found in the spec directory"]
    theirs = {c["id"]: c for c in json.loads(path.read_text(encoding="utf-8"))["checks"]}
    out = []
    for check in gate["checks"]:
        other = theirs.get(check["id"])
        if other is None or other["how"] != check["how"] or other["class"] != check["class"]:
            out.append(f"{check['id']} differs from the spec example file")
    out += [f"{cid} is in the spec example file only" for cid in sorted(set(theirs) - {c["id"] for c in gate["checks"]})]
    return out


@dataclass(frozen=True)
class DocsGateInputs:
    """What the caller can supply; every field is optional and a missing one makes the row NOT_RUN."""

    registry: Optional[DocsRegistry] = None
    dag_registry: Optional[Iterable[Any]] = None
    replay_reports: Optional[Sequence[CheckReport]] = None
    catalogue: Optional[Catalogue] = None
    stages_dir: Optional[Path] = None
    shown_licences: Optional[Mapping[str, str]] = None
    register_licences: Optional[Mapping[str, str]] = None
    ruo_notice: Optional[str] = None
    surfaces: Optional[Mapping[str, str]] = None
    network_log: Optional[Sequence[str]] = None
    docs_origin: Optional[str] = None
    gallery_dir: Optional[Path] = None
    release_notes: Optional[str] = None
    changed_golden_ids: Optional[Sequence[str]] = None
    unverified_register_supplied: bool = False
    abstention_ledger_supplied: bool = False


def _m(
    cid: str, status: str, measured: Any = None, note: Optional[str] = None, reason: Optional[str] = None, pins: Optional[Mapping[str, str]] = None
) -> Measurement:
    return Measurement(
        criterion_id=cid,
        status=status,
        measured=measured,
        reason_code=reason,
        note=(note[:300] if note else None),
        pins=dict(pins) if pins is not None else None,
    )


def _not_run(cid: str, note: str, pins: Optional[Mapping[str, str]], reason: str = "NOT_RUN") -> Measurement:
    return _m(cid, "NOT_RUN", None, note, reason, pins)


def _partial(cid: str, problems: Sequence[Any], what: str, unmeasured: Sequence[str], pins: Optional[Mapping[str, str]]) -> Measurement:
    """FAIL on any finding; NOT_RUN when nothing failed but part of the criterion was not measured; else PASS."""
    if problems:
        return _m(cid, "FAIL", f"{len(problems)} finding(s)", f"first: {problems[0]}", None, pins)
    if unmeasured:
        return _not_run(cid, f"{what} passed; not measured: " + "; ".join(unmeasured), pins)
    return _m(cid, "PASS", f"{what}: no finding", None, None, pins)


def run_docs_gate(inputs: DocsGateInputs, pins: Optional[Mapping[str, str]] = None) -> list[Measurement]:
    """One `Measurement` for each of DG01 to DG15, in order. `pins` is the candidate's pin set, copied into every measurement so the engine can see drift."""
    out: dict[str, Measurement] = {}
    # DG01 and DG13 read the stage registry.
    if inputs.registry is None:
        out["DG01"] = _not_run("DG01", "no stage registry was supplied", pins)
        out["DG13"] = _not_run("DG13", "no stage registry was supplied", pins)
    else:
        found = check_complete(inputs.registry) + (sync_with_dag(inputs.registry, inputs.dag_registry) if inputs.dag_registry is not None else [])
        out["DG01"] = _partial(
            "DG01",
            found,
            f"{len(inputs.registry.stages)} stage card(s) complete",
            [] if inputs.dag_registry is not None else ["sync with the stage code was not run"],
            pins,
        )
        lacking = []
        if not inputs.unverified_register_supplied:
            lacking.append("the UNVERIFIED register")
        if not inputs.abstention_ledger_supplied:
            lacking.append("the abstention ledger")
        out["DG13"] = _partial("DG13", limitation_problems(inputs.registry), "every stage lists a limitation", lacking, pins)
    # DG02: the replay reports.
    reports = inputs.replay_reports
    if not reports:
        out["DG02"] = _not_run("DG02", "no replay report was supplied", pins)
    elif any(r.status == "MISMATCH" for r in reports):
        bad = [f"{r.case_id} {r.stage}" for r in reports if r.status == "MISMATCH"]
        out["DG02"] = _m("DG02", "FAIL", f"{len(bad)} of {len(reports)} mismatch", "first: " + bad[0], None, pins)
    elif any(r.status == "NOT_RUN" for r in reports):
        out["DG02"] = _not_run("DG02", f"{sum(r.status == 'NOT_RUN' for r in reports)} of {len(reports)} case and stage pairs had no output", pins)
    else:
        out["DG02"] = _m("DG02", "PASS", f"{len(reports)} of {len(reports)} match", None, None, pins)
    # DG03 and DG11 read the explanation store.
    if inputs.catalogue is None:
        out["DG03"] = _not_run("DG03", "no catalogue was supplied", pins)
        out["DG11"] = _not_run("DG11", "no catalogue was supplied", pins)
    else:
        cat = inputs.catalogue
        found = coverage_problems(cat) + map_problems(cat) + [p for p in wording_problems(cat, MAX_GRADE)[0] if p.rule == "CT-07"]
        unmeasured: list[str] = []
        if inputs.stages_dir is None:
            unmeasured.append("verbatim sync with the stage specs (no spec directory)")
        else:
            found += sync_problems(cat, inputs.stages_dir)
        out["DG03"] = _partial("DG03", found, f"{len(cat.cards)} card(s) cover the A10 reasons and statuses", unmeasured, pins)
        probs, grades = wording_problems(cat, MAX_GRADE)
        over = [p for p in probs if p.rule == "CT-08"]
        out["DG11"] = _m(
            "DG11",
            "REPORTED",
            f"max grade {max(grades.values()):.1f}, {len(over)} part(s) above {MAX_GRADE}",
            "heuristic smoke test, not WCAG 3.1.5",
            None,
            pins,
        )
    # DG04: licence strings.
    if inputs.shown_licences is None or inputs.register_licences is None:
        out["DG04"] = _not_run("DG04", "the shown licence strings or the register's were not supplied", pins)
    else:
        diff = [f"{rid}" for rid, shown in sorted(inputs.shown_licences.items()) if inputs.register_licences.get(rid) != shown]
        out["DG04"] = _partial("DG04", diff, f"{len(inputs.shown_licences)} licence string(s) equal the register", [], pins)
    # DG05: the research-use-only notice, byte-identical on every surface.
    if not inputs.ruo_notice:
        out["DG05"] = _not_run(
            "DG05", "the approved research-use-only notice was not supplied (A9's is a draft awaiting legal review)", pins, "OWNER_INPUT_MISSING"
        )
    elif not inputs.surfaces:
        out["DG05"] = _not_run("DG05", "no surface text was supplied", pins)
    else:
        bad = []
        for name, text in sorted(inputs.surfaces.items()):
            stripped = text.replace(inputs.ruo_notice, "")
            if inputs.ruo_notice not in text or RUO_VARIANT.search(stripped):
                bad.append(name)
        out["DG05"] = _partial("DG05", bad, f"{len(inputs.surfaces)} surface(s) carry the notice verbatim", [], pins)
    # DG06: third-party hosts in a supplied network log.
    if inputs.network_log is None or not inputs.docs_origin:
        out["DG06"] = _not_run("DG06", "needs a headless-browser network log and the docs origin", pins)
    else:
        origin = urlsplit(inputs.docs_origin).netloc.lower()
        foreign = sorted({h for h in (urlsplit(u).netloc.lower() for u in inputs.network_log) if h != origin})
        out["DG06"] = _partial("DG06", foreign, f"{len(inputs.network_log)} request(s) all to the docs origin", [], pins)
    # DG07: the gallery.
    if inputs.gallery_dir is None:
        out["DG07"] = _not_run("DG07", "no demo-case folder was supplied", pins)
    else:
        out["DG07"] = _partial("DG07", verify_manifest(inputs.gallery_dir), "every gallery file passes the lint and its digest", [], pins)
    # DG14: plain release notes.
    if inputs.release_notes is None:
        out["DG14"] = _not_run("DG14", "no release notes were supplied", pins)
    else:
        missing = [cid for cid in (inputs.changed_golden_ids or []) if cid not in inputs.release_notes]
        unmeasured = [] if inputs.changed_golden_ids is not None else ["the list of changed golden cases"]
        unmeasured.append("deprecations (no input lists them)")
        out["DG14"] = _partial(
            "DG14",
            [f"{cid} not named" for cid in missing],
            f"every changed output is named (reading grade {reading_grade(inputs.release_notes):.1f})",
            unmeasured,
            pins,
        )
    for cid, why in NOT_BUILT.items():
        out[cid] = _not_run(cid, why, pins)
    return [out[c["id"]] for c in load_gate()["checks"]]


def evaluate_docs_gate(measurements: Sequence[Measurement], pins: Mapping[str, str], release_id: str = "docs-gate-SYNTHETIC") -> GateVerdict:
    """Run `genoarch_qa.evaluate` over the docs-gate registry. The verdict abstains (ABSTAINED_NO_DECISION) while a blocker row has no measurement. A row
    with no acceptance test here (DG08, DG09, DG10, DG12, DG15) takes no measurement in the engine, so those measurements are left out and the row is
    NOT_RUN with the engine's own note."""
    registry = docs_gate_registry()
    testable = {c.criterion_id for c in registry.criteria if c.test_exists}
    return evaluate(registry, "R1", release_id, pins, [m for m in measurements if m.criterion_id in testable])
