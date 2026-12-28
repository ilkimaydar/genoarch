"""Regenerate (or check) the golden output of the worked example. Usage: python build_examples.py [--check]

Run from any folder; paths are relative to this file. The input file is hand-assembled and committed; only the golden output is generated.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
for sibling in ("genoarch_schema", "genoarch_prov", "genoarch_resources", "genoarch_connectors", "genoarch_target", "genoarch_structure"):
    sys.path.insert(0, str(HERE.parent.parent / sibling))

from genoarch_target_ext.example_run import dumps, run_worked_example  # noqa: E402


def build() -> str:
    doc = json.loads((HERE / "worked_example.synthetic.json").read_text(encoding="utf-8"))
    return dumps(run_worked_example(doc))


def main(argv: list) -> int:
    text = build()
    target = HERE / "golden_output.json"
    if "--check" in argv:
        same = target.exists() and target.read_text(encoding="utf-8") == text
        print("golden output matches" if same else "golden output differs")
        return 0 if same else 1
    target.write_text(text, encoding="utf-8")
    print(f"wrote golden_output.json ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
