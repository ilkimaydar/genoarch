"""Command line: `python -m genoarch_omics example | s07 | 7d | 7e` (research use only; reads local files, prints JSON or text, no network).

`example` runs the worked example in `examples/` (all inputs SYNTHETIC) and prints a short summary; the same text is kept in
`examples/worked_example.golden.txt`, and `tests/test_examples.py` compares the two.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

from .calibration import CalibrationTable
from .engine import run_s07
from .longread import load_case as load_long_read_case
from .longread import run_7e
from .methylation import load_case as load_methylation_case
from .methylation import load_registry, run_7d
from .models import BundleInvalid, S07Input, parse_model

DEFAULT_EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


GOLDEN_HEADER = {
    "_label": "SYNTHETIC, not a real person. Golden output of the worked example (case SYN-0007); every input value is invented.",
    "_synthetic": True,
}


def golden_json_text(output: dict[str, Any]) -> str:
    """The text of `examples/S07_output.golden.json`: the output of the example under the SYNTHETIC header (keys sorted, final newline)."""
    return json.dumps({**GOLDEN_HEADER, **output}, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def pretty(value: Any) -> str:
    """Stable text for golden files: sorted keys, two-space indent, final newline."""
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def worked_example(examples: Path = DEFAULT_EXAMPLES) -> tuple[str, dict[str, Any]]:
    """Run the three synthetic example inputs; returns the summary text and the S07 output as plain JSON."""
    bundle = parse_model(S07Input, _read(examples / "S07_input.synthetic.json"), allow_synthetic_header=True)
    calibration = parse_model(CalibrationTable, _read(examples / "S07_calibration.synthetic.json"), allow_synthetic_header=True)
    output = run_s07(bundle, calibration)
    registry = load_registry(_read(examples / "M7D_registry.synthetic.json"), allow_synthetic_header=True)
    case_7d = load_methylation_case(_read(examples / "M7D_case.synthetic.json"), allow_synthetic_header=True)
    flagged = run_7d(registry, case_7d, calibration_release=True)
    v1 = run_7d(registry, case_7d, calibration_release=False)
    long_read = run_7e(load_long_read_case(_read(examples / "L7E_case.synthetic.json"), allow_synthetic_header=True))

    lines = [
        f"SYNTHETIC worked example, not a real person. Research use only. Case {output.case_id}, as of {output.knowledge_asof.isoformat()}.",
        f"S07 verdict: {output.verdict}; K = {output.k_tests} pre-specified tests; calibration table {output.calibration_version} (SYNTHETIC).",
    ]
    for candidate in output.candidates:
        lanes = ", ".join(f"{lane.lane} {lane.outcome}" for lane in candidate.lanes) or "no lane"
        lines.append(
            f"  {candidate.id} {candidate.gene_symbol} ({candidate.mechanism}): prior {candidate.prior} -> LR {candidate.lr} ({candidate.strength}; "
            f"{candidate.label}) -> posterior {candidate.posterior}; rank {candidate.prior_rank} -> {candidate.posterior_rank}; lanes: {lanes}"
        )
    lines.append(f"  none of the above: prior {output.nota_prior} -> posterior {output.nota_posterior}")
    for abstention in output.abstentions:
        lines.append(f"  abstention ({abstention.reason}): {abstention.detail}")
    for entry in output.next_evidence:
        lines.append(f"  next evidence {entry.kind} for rank {entry.target_ranks}: {entry.detail}; model power {entry.power_model}; EIG {entry.eig_bits} bits")
    ledger = output.risk_ledger
    lines.append(f"  risk ledger: {ledger.guarantee}, down-rank risk upper {ledger.down_rank_risk_upper}; output hash {output.output_hash()[:16]}")
    lines.append("7d methylation (SYNTHETIC registry, 14 candidates): hits and non-matches by candidate, calibrated release flag on, then v1 (off)")
    for with_flag, without in zip(flagged, v1):
        lines.append(
            f"  {with_flag['candidate_id']} {with_flag['gene']}: flag on {with_flag['outcome']} LR {with_flag['lr']} "
            f"{with_flag['label']} {with_flag['code'] or '-'}; "
            f"v1 {without['outcome']} LR {without['lr']} {without['label']} {without['code'] or '-'}"
        )
    lines.append("7e long-read evidence (SYNTHETIC, 15 candidates, 5 sets)")
    for record in long_read:
        if record["state"] == "abstained":
            lines.append(f"  {record['set_id']} abstained {record['code']}")
        else:
            counts: dict[str, int] = {}
            for candidate in record["candidates"]:
                counts[candidate["concordance"]] = counts.get(candidate["concordance"], 0) + 1
            phases = ", ".join(f"{pair['pair_id']} {pair['phase']}" for pair in record["pairs"])
            lines.append(
                f"  {record['set_id']} compared: {dict(sorted(counts.items()))}; phase: {phases}; long-read-only calls: {len(record['long_read_only'])}"
            )
    lines.append("No score is produced for 7e (p_calibrated null, guarantee none).")
    return "\n".join(lines) + "\n", output.to_json_dict()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m genoarch_omics", description="Step 7 multi-omics corroboration (research use only; SYNTHETIC examples only)"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    example = commands.add_parser("example", help="run the worked example in examples/ and print a summary")
    example.add_argument("--examples", type=Path, default=DEFAULT_EXAMPLES)
    example.add_argument("--json", action="store_true", help="print the S07 output as JSON instead of the summary")
    run = commands.add_parser("s07", help="run S07 on an input file and print the output JSON")
    run.add_argument("input", type=Path)
    run.add_argument("--calibration", type=Path)
    run.add_argument("--synthetic-header", action="store_true", help="accept the SYNTHETIC header of the example files")
    args = parser.parse_args(argv)
    if args.command == "example":
        text, output = worked_example(args.examples)
        sys.stdout.write(pretty(output) if args.json else text)
        return 0
    try:
        bundle = parse_model(S07Input, _read(args.input), allow_synthetic_header=args.synthetic_header)
        calibration = parse_model(CalibrationTable, _read(args.calibration), allow_synthetic_header=args.synthetic_header) if args.calibration else None
    except BundleInvalid as error:  # the message names places only, never values
        sys.stderr.write(f"{error}\n")
        return 2
    sys.stdout.write(pretty(run_s07(bundle, calibration).to_json_dict()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
