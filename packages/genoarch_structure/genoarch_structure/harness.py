"""Case loading, golden text and the evaluation harness skeleton (backlog task 14), research use only.

A case file is one JSON object: `header` (the line "SYNTHETIC, not a real person"), `synthetic: true`, `input` (an S10Input), `evidence` (an S10Evidence in
which a model may name a `coordinates_file` instead of holding the table) and `calibrators` (artefact files, relative to the case file). A file without the
header or the flag is refused, so a real case cannot be loaded by accident.

`selfcheck` runs the checks of the spec's acceptance test that can run offline on synthetic cases (section 8, tests 1, 2, 4, 5 and 6) plus the golden
comparison, the schema and wording checks, and prints one line per check: PASS or FAIL, an id, the invariant, the evidence. It does not run the C1 and C2
targets (they need real reference data) and it does not call the 200-variant test (that needs real variants): both are reported as NOT RUN.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .calibration import Calibrator, CalibratorRegistry
from .config import DEFAULT_CONFIG
from .contract import S10Input, S10Output
from .evidence import NotSyntheticError, S10Evidence, parse_ca_tsv
from .licence import consumer_denial, may_persist
from .lint import lint_message
from .pipeline import S10Result, run_s10

HEADER = "SYNTHETIC, not a real person"
EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


@dataclass(frozen=True)
class LoadedCase:
    name: str
    path: Path
    inp: S10Input
    ev: S10Evidence
    registry: CalibratorRegistry
    raw: dict[str, Any]


def load_case(path: Path | str) -> LoadedCase:
    """Read and validate one SYNTHETIC case file; raises NotSyntheticError without the header and flag."""
    path = Path(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("header") != HEADER or raw.get("synthetic") is not True:
        raise NotSyntheticError(f"{path.name}: a case file needs the header {HEADER!r} and synthetic: true")
    evidence = json.loads(json.dumps(raw["evidence"]))
    for holder in [*evidence.get("afdb_candidates", []), *([evidence["user_candidate"]] if evidence.get("user_candidate") else [])]:
        ref = holder.pop("coordinates_file", None)
        if ref is not None:
            holder["coordinates"] = parse_ca_tsv((path.parent / ref).read_text(encoding="utf-8")).model_dump(mode="json")
    registry = CalibratorRegistry(
        [Calibrator.model_validate(json.loads((path.parent / ref).read_text(encoding="utf-8"))) for ref in raw.get("calibrators", [])]
    )
    stem = path.name.split(".")[0]
    return LoadedCase(stem, path, S10Input.model_validate(raw["input"]), S10Evidence.model_validate(evidence), registry, raw)


def run_case(case: LoadedCase) -> S10Result:
    return run_s10(case.inp, case.ev, case.registry)


def golden_text(result: S10Result) -> str:
    """The byte-stable text of a result: the S10 output and its trace, keys sorted, two-space indent, final newline."""
    return json.dumps({"output": result.output.model_dump(mode="json"), "trace": result.trace}, indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def case_files(directory: Path = EXAMPLES_DIR) -> list[Path]:
    return sorted(directory.glob("*.synthetic.json"))


def strip_ligand_identity(case: LoadedCase, mapping: dict[str, str]) -> LoadedCase:
    """A copy of the case with every ligand component id renamed through `mapping` (the canary of spec section 8: ligand identity must not matter)."""
    contacts = [c.model_copy(update={"ligand_id": mapping.get(c.ligand_id, c.ligand_id)}) for c in case.ev.ligand_contacts]
    exclusion = None if case.ev.ligand_exclusion is None else [mapping.get(i, i) for i in case.ev.ligand_exclusion]
    return LoadedCase(
        case.name, case.path, case.inp, case.ev.model_copy(update={"ligand_contacts": contacts, "ligand_exclusion": exclusion}), case.registry, case.raw
    )


def _numeric_view(output: S10Output) -> dict[str, Any]:
    """Everything in the output that could vary with ligand identity except the ligand ids themselves."""
    data = output.model_dump(mode="json")
    for site in data["sites"]:
        site.pop("ligands_seen", None)
    return data


def selfcheck(directory: Path = EXAMPLES_DIR) -> list[tuple[bool, str, str, str]]:
    """Run the offline checks over every case in `directory`; returns (passed, id, invariant, evidence) rows."""
    rows: list[tuple[bool, str, str, str]] = []

    def check(ident: str, invariant: str, ok: bool, evidence: str) -> None:
        rows.append((bool(ok), ident, invariant, evidence))

    cases = [load_case(p) for p in case_files(directory)]
    results = {c.name: run_case(c) for c in cases}
    check("A0", "there is at least one case", bool(cases), f"{len(cases)} cases in {directory.name}")
    for c in cases:
        out = results[c.name].output
        golden = directory / "golden" / f"{c.name}.golden.json"
        same = golden.exists() and golden.read_text(encoding="utf-8") == golden_text(results[c.name])
        check("A1", f"{c.name}: the output equals its golden file byte for byte", same, golden.name)
        check("A2", f"{c.name}: the output re-validates against the contract", S10Output.model_validate(out.model_dump(mode="json")) == out, "S10Output")
        gate = out.gate
        stopped = not gate.answered
        check(
            "A3",
            f"{c.name}: a stopped gate names reason, message and notice",
            (not stopped) or bool(gate.reason and gate.message and not lint_message(gate.message)),
            f"reason={gate.reason} detail={gate.detail_code}",
        )
        check(
            "A4",
            f"{c.name}: a structure-stage stop leaves sites empty (not resolved)",
            gate.stopped_at != "structure" or out.sites == [],
            f"sites={len(out.sites)}",
        )
        released = out.structure.released if out.structure is not None and out.structure.source == "pdb" else None
        check(
            "A5",
            f"{c.name}: no experimental entry released after knowledge_asof is returned",
            released is None or released <= c.inp.knowledge_asof,
            f"released={released}",
        )
        refs = out.structure.residues if out.structure is not None else []
        check(
            "A6",
            f"{c.name}: every residue of interest matches the reference residue or the run stopped",
            all(r.ref_matches for r in refs) or stopped,
            f"{len(refs)} residues",
        )
        weak = [r for r in results[c.name].trace.get("c1", []) if r["window_plddt"] is not None and r["window_plddt"] < DEFAULT_CONFIG.disorder_plddt]
        check(
            "A10",
            f"{c.name}: no residue with window-mean pLDDT under {DEFAULT_CONFIG.disorder_plddt:g} passed the gate (spec section 8, test 2)",
            not weak or stopped,
            f"{len(weak)} such residues, stopped={stopped}",
        )
        if c.ev.ligand_contacts:
            ids = {i.ligand_id for i in c.ev.ligand_contacts}
            renamed = strip_ligand_identity(c, {i: f"CNR{n:02d}" for n, i in enumerate(sorted(ids))})
            other = run_case(renamed).output
            check(
                "A7",
                f"{c.name}: canary, no output number or order varies with ligand identity",
                _numeric_view(out) == _numeric_view(other),
                f"{len(ids)} ligand ids renamed",
            )
        tainted = bool(out.provenance.use_restrictions)
        if tainted:
            denial = consumer_denial(out.provenance.use_restrictions, "docking")
            check(
                "A8",
                f"{c.name}: a tainted structure is refused downstream with licence_forbids and is never persisted",
                denial is not None and denial.code == "licence_forbids" and not may_persist(out.provenance.licence_class),
                f"licence_class={out.provenance.licence_class}",
            )
    check("A9", "no network was opened while the cases ran", _no_socket_opened(cases), "socket guard")
    rows.append(
        (
            False,
            "N1",
            "NOT RUN: the C1 and C2 calibration targets and the 200-variant reference test",
            "need real reference data; an owner or a later wave must supply it",
        )
    )
    return rows


def _no_socket_opened(cases: list[LoadedCase]) -> bool:
    """Run every case again with socket creation made to raise; True when none of them touched a socket."""
    import socket  # here and not at the top: importing the library must load no network module (VER16-25); only this self-check needs it

    original = socket.socket
    touched: list[int] = []

    def trap(*args: Any, **kwargs: Any) -> Any:
        touched.append(1)
        raise OSError("network refused")

    socket.socket = trap  # type: ignore[misc,assignment]
    try:
        for c in cases:
            run_case(c)
    finally:
        socket.socket = original  # type: ignore[misc]
    return not touched


def format_rows(rows: list[tuple[bool, str, str, str]]) -> str:
    """One line per check, PASS or FAIL, then a SUMMARY line."""
    lines = []
    for ok, ident, invariant, evidence in rows:
        status = "PASS" if ok else ("NOTRUN" if ident.startswith("N") else "FAIL")
        lines.append(f"{status} {ident} {invariant} [{evidence}]")
    failed = sum(1 for ok, ident, _, _ in rows if not ok and not ident.startswith("N"))
    passed = sum(1 for ok, _, _, _ in rows if ok)
    lines.append(f"SUMMARY pass={passed} fail={failed}")
    return "\n".join(lines) + "\n"


def exit_code(rows: list[tuple[bool, str, str, str]]) -> int:
    return 1 if any(not ok and not ident.startswith("N") for ok, ident, _, _ in rows) else 0
