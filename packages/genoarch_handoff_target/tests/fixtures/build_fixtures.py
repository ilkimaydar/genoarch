"""Rebuild the fixtures of this folder from the example files of the sibling packages (run from anywhere; paths are relative to the repository).

Every output file starts with the key `synthetic_notice`. The stage outputs are copied unchanged; only a wrapper is added.
"""

from __future__ import annotations

import json
from pathlib import Path

NOTICE = "SYNTHETIC, not a real person"
PACKAGES = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent

SOURCES = {
    "s09_outputs.synthetic.json": ("genoarch_target/examples/golden_output.json", None),
    "s11_output.synthetic.json": ("genoarch_compounds/examples/s11_case.golden.json", None),
    "s14_outputs.synthetic.json": ("genoarch_safety/examples/golden/s14_output.golden.json", None),
}
S10_CASES = (
    "case01_answered_experimental",
    "case02_stop_low_confidence_model",
    "case03_stop_reference_mismatch",
    "case04_stop_no_structure",
    "case05_stop_no_site_above_threshold",
    "case06_user_upload_tainted",
    "case07_asof_filter_and_model",
)


def main() -> None:
    for name, (source, _) in SOURCES.items():
        data = json.loads((PACKAGES / source).read_text(encoding="utf-8"))
        wrapped = {"synthetic_notice": NOTICE, "source": source, "outputs": data}
        (HERE / name).write_text(json.dumps(wrapped, indent=1, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")
    cases = {}
    for case in S10_CASES:
        source = f"genoarch_structure/examples/golden/{case}.golden.json"
        cases[case] = json.loads((PACKAGES / source).read_text(encoding="utf-8"))["output"]
    wrapped = {"synthetic_notice": NOTICE, "source": "genoarch_structure/examples/golden/*.golden.json (key output)", "outputs": cases}
    (HERE / "s10_outputs.synthetic.json").write_text(json.dumps(wrapped, indent=1, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
