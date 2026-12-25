"""The worked example: from one SYNTHETIC input file in `examples/` to a printed result.

Run from the package folder (the one that holds `genoarch_translation_ext/`):

    python -m genoarch_translation_ext.worked_example
    python -m genoarch_translation_ext.worked_example --out /tmp/udp_sb13_example   # also writes the blocks and the level-1 TSV export

The input is `examples/worked_example_input.synthetic.json` (header "SYNTHETIC, not a real person") plus the other synthetic files beside it. The printed
result is byte-stable: it is the golden file `tests/golden/worked_example.stdout.txt`. Research use only; nothing here recommends a treatment.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from .contract import ExportRequest
from .export import export
from .extract import ExtractSchema
from .pipeline import EXAMPLES_DIR, build_all, load_claims, load_json
from .shared import lint_block, sha_json
from .shims import CaseView, DocRegister, RegTable, TrialSnapshot, Upstream

ROWS = {"s15h": "pathways", "s15i": "elements", "s15j": "rows", "s15k": "rows", "s15l": "rows", "s15n": "rows"}


def run(examples: Path = EXAMPLES_DIR, out: Optional[Path] = None) -> str:
    """Build every block and the level-1 TSV export from the example files, return the printed text, and write files when `out` is given."""
    bundle = load_json(examples / "worked_example_input.synthetic.json")
    if "SYNTHETIC" not in bundle.get("_header", ""):
        raise ValueError("the example input must carry the SYNTHETIC header line")
    case = CaseView.model_validate(bundle["case"])
    up = Upstream.model_validate(bundle["upstream"])
    claims, env = load_claims(examples / "claims.synthetic.json")
    blocks = build_all(
        case, up,
        register=DocRegister.model_validate(load_json(examples / "document_register.draft.json")),
        table=RegTable.model_validate(load_json(examples / "regulatory_pathways.dated.json")),
        snapshot=TrialSnapshot.model_validate(load_json(examples / "ctgov_records.synthetic.json")),
        claims=claims, env=env, claims_pin=140,
        extract_text=(examples / "extract_good.synthetic.csv").read_text(encoding="utf-8"),
        extract_schema=ExtractSchema.model_validate(load_json(examples / "extract_schema.synthetic.json")),
    )  # fmt: skip
    request = ExportRequest(run_id=case.run_id, target="tsv", level=1)
    files, export_block = export(case, blocks, request, s09_decision=up.s09.decision if up.s09 else "not_run")
    lines = [
        "genoarch_translation_ext worked example (SYNTHETIC, not a real person; research use only)",
        f"case {case.case_id}  as-of {case.knowledge_asof}  profile {case.profile}",
        "",
        f"{'block':<6} {'status':<10} {'abstentions':>11} {'unverified':>10} {'rows':>5} {'lint':>5}  digest",
    ]
    for key, block in blocks.items():
        lines.append(
            f"{key:<6} {block['status']:<10} {len(block['abstentions']):>11} {len(block['unverified']):>10} {len(block[ROWS[key]]):>5} "
            f"{len(lint_block(block)):>5}  {sha_json(block)[7:19]}"
        )
    lines += ["", "level-1 TSV export: " + str(len(files)) + " files, content digest " + export_block["result"]["content_sha256"][7:19]]
    lines += ["  " + f"{e['name']:<22} {e['sha256'][7:19]}" for e in export_block["result"]["artefact"]]
    lines += ["", "stop classes: " + ", ".join(f"{r['nct_id'][-2:]}={'+'.join(r['stop_classes'])}" for r in blocks["s15k"]["rows"])]
    lines += [
        "claim audit: "
        + f"{blocks['s15l']['n_fail']['value']} of {blocks['s15l']['n_claims']['value']} claims failed; export gate {blocks['s15l']['export_gate']}"
    ]
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        (out / "blocks.json").write_text(json.dumps(blocks, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        for name, data in files.items():
            (out / name).write_bytes(data)
    return "\n".join(lines) + "\n"


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run the SB13 worked example on the SYNTHETIC files in examples/.")
    parser.add_argument("--examples", type=Path, default=EXAMPLES_DIR)
    parser.add_argument("--out", type=Path, default=None, help="write blocks.json and the TSV export here")
    args = parser.parse_args(argv)
    sys.stdout.write(run(args.examples, args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
