"""Self-check of the SYNTHETIC examples: prints PASS or FAIL per gate; the output is kept in `selftest.out.txt` and a test compares the two.

SYNTHETIC, not a real person. Offline and deterministic: fixed clock, replay fixtures, no network. Run from the repository root:

    P=packages; PYTHONPATH=$P/genoarch_mechanism:$P/genoarch_schema:$P/genoarch_prov:$P/genoarch_resources:$P/genoarch_connectors:$P/genoarch_interop \
        python3 packages/genoarch_mechanism/examples/selftest.py
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from genoarch_connectors import ReplayTransport
from genoarch_connectors.fixtures_io import load_directory
from genoarch_mechanism import CalibrationTables, RunContext, S06Input, S06Output, load_bundle, output_digest, run_s06, to_jsonable
from genoarch_mechanism.export import dump_json
from genoarch_mechanism.lint import forbidden_hits
from genoarch_mechanism.reference import load_json

HERE = Path(__file__).resolve().parent
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def context() -> RunContext:
    """The run context of the README example."""
    return RunContext(
        transport=ReplayTransport.from_directory(HERE / "fixtures"),
        clock=lambda: datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc),
        bundle=load_bundle(HERE / "reference" / "reference.synthetic.json"),
        tables=CalibrationTables.model_validate(load_json(HERE / "reference" / "calibration.synthetic.json")),
        min_null_size=20,
    )


def gates() -> list[tuple[str, bool, str]]:
    """Every gate as (name, passed, detail)."""
    results: list[tuple[str, bool, str]] = []
    fixtures = load_directory(HERE / "fixtures")
    results.append(
        (
            "fixtures are SYNTHETIC and named so",
            all(f.kind == "SYNTHETIC" and f.path.name.startswith("SYNTHETIC_") and f.path.parent.name == "synthetic" for f in fixtures),
            f"{len(fixtures)} fixtures",
        )
    )
    labelled = [HERE / "case_scenario1.synthetic.json", HERE / "reference" / "reference.synthetic.json", HERE / "reference" / "calibration.synthetic.json"]
    results.append(
        (
            "input and reference files carry the SYNTHETIC header",
            all(json.loads(p.read_text(encoding="utf-8"))["_label"].startswith("SYNTHETIC, not a real person") for p in labelled),
            f"{len(labelled)} files",
        )
    )
    case = S06Input.model_validate(load_json(HERE / "case_scenario1.synthetic.json"))
    results.append(("the case validates against the S06Input model", True, f"{len(case.candidates)} candidates"))
    out = run_s06(case, context())
    golden = (HERE / "golden_scenario1.synthetic.json").read_text(encoding="utf-8")
    results.append(("the run reproduces the golden file byte for byte", dump_json(to_jsonable(out)) == golden, f"digest {output_digest(out)[:16]}"))
    results.append(("the output validates against the S06Output model", S06Output.model_validate(to_jsonable(out)) == out, f"{len(out.verdicts)} verdicts"))
    again = run_s06(case, context())
    results.append(("a second run gives the same digest", output_digest(again) == output_digest(out), "replay, fixed clock and seed"))
    results.append(("the output holds no clinical wording (stand-in lint)", forbidden_hits(to_jsonable(out)) == [], "forbidden_hits is empty"))
    text = "".join(p.read_text(encoding="utf-8") for p in sorted(HERE.rglob("*.json")))
    results.append(("no example file holds an address", EMAIL.search(text) is None, f"{len(text)} characters scanned"))
    results.append(("the output says research use only", out.notice.startswith("Research use only"), "notice present"))
    return results


def main() -> int:
    """Print one line per gate and the totals; the exit status is 1 when a gate failed."""
    failed = 0
    for name, passed, detail in gates():
        print(f"{'PASS' if passed else 'FAIL'}  {name}  ({detail})")
        failed += not passed
    print(f"{'ALL GATES PASS' if not failed else f'{failed} GATE(S) FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
