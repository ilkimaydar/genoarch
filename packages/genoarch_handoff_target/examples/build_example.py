"""Rebuild `chain_input.synthetic.json` from the fixtures (two real S09 outputs: one that proceeds and one that abstains). Run from anywhere."""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURES = HERE.parent / "tests" / "fixtures"
NOTICE = "SYNTHETIC, not a real person"


def main() -> None:
    outputs = json.loads((FIXTURES / "s09_outputs.synthetic.json").read_text(encoding="utf-8"))["outputs"]
    proceeds, abstains = outputs[0], outputs[2]
    # The disease id is swapped for the one the S11 example uses, so that the S11 gate can accept it; nothing else is changed.
    proceeds["target"]["disease"]["id"] = "MONDO:0000000"
    document = {
        "synthetic_notice": NOTICE,
        "case_id": "SYN-001",
        "case_date": "2026-12-25",
        "run_id": "RUN-SYNTH-1",
        "s09_outputs": [proceeds, abstains],
    }
    (HERE / "chain_input.synthetic.json").write_text(json.dumps(document, indent=1, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
