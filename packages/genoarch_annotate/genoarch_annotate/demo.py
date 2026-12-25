"""Run the SYNTHETIC worked examples of the README from the command line.

    python -m genoarch_annotate.demo s03 examples/s03_trio_input.synthetic.json examples/s03_annotation_fixture.synthetic.json
    python -m genoarch_annotate.demo 3b tests/data/synthetic_reference.json tests/data/hgvs_cases.json
    python -m genoarch_annotate.demo 3c tests/data/synthetic_panels.json tests/data/case_3c_input.json

No network, no clock and no randomness: the annotation sources are replay fixtures. Research use only.
"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional

from .hgvs3b import Reference, run_3b
from .inputs import S03Input
from .panels3c import run_3c
from .pipeline import Sources, run_s03
from .sources import load_fixture

RUN_UTC_3B = "2026-12-23T00:00:00Z"  # the SYNTHETIC examples are stamped with this day
LABEL = (
    "SYNTHETIC: invented genes, transcripts, counts and panels; no real person, sample or file. Added by the demo after the run (not part of output_digest)."
)


def _load(path: str) -> Any:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _labelled(result: Dict[str, Any]) -> Dict[str, Any]:
    """The example outputs say they are synthetic."""
    return dict(result, synthetic=True, label=LABEL)


def run_s03_example(input_path: str, fixture_path: str) -> Dict[str, Any]:
    """S03 on the SYNTHETIC trio with the replay fixture. The input file's `_header` says it is not a real person."""
    inp = S03Input.from_dict(_load(input_path))
    with open(fixture_path, encoding="utf-8") as handle:
        replay = load_fixture(handle.read(), inp.build)
    return _labelled(run_s03(inp, Sources(**replay)))


def run_3b_example(reference_path: str, cases_path: str) -> Dict[str, Any]:
    """Sub-step 3b on the 42 frozen SYNTHETIC cases (offline lane only)."""
    reference = Reference(_load(reference_path))
    cases = _load(cases_path)
    items = [{"ref": case["id"], "text": case["text"], "origin": case.get("origin", "patient")} for case in cases["cases"]]
    return _labelled(run_3b(reference, items, case_id="SYN-0002", build=cases["case_build"], run_utc=RUN_UTC_3B))


def run_3c_example(panels_path: str, case_path: str, use: Optional[List[str]] = None, mode: str = "tier") -> Dict[str, Any]:
    """Sub-step 3c on the SYNTHETIC panels. The class U panel needs a recorded terms decision, so the example records one on its own copy."""
    panels = _load(panels_path)
    snapshots = json.loads(json.dumps(panels["snapshots"]))
    for snapshot in snapshots:
        if snapshot["panel_id"] == "SYN-PA-100":
            snapshot["terms_recorded"] = True
    genes = _load(case_path.replace("case_3c_input.json", "synthetic_reference.json"))["genes"]
    return _labelled(run_3c(snapshots, genes, _load(case_path), use=use or ["SYN-PA-100", "SYN-GC-0001"], run_utc=RUN_UTC_3B, mode=mode))


def main(argv: List[str]) -> int:
    if len(argv) != 4 or argv[1] not in ("s03", "3b", "3c"):
        sys.stderr.write(__doc__ or "")
        return 2
    runner = {"s03": run_s03_example, "3b": run_3b_example, "3c": run_3c_example}[argv[1]]
    sys.stdout.write(json.dumps(runner(argv[2], argv[3]), sort_keys=True, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
