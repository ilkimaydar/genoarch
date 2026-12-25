"""Write the SYNTHETIC example inputs and the golden output of genoarch_variants_ext (rerunning changes nothing: the bytes are fixed).

Usage, from the repository root and with the sibling packages importable (the test conftest does that for the tests):

    python packages/genoarch_variants_ext/examples/make_examples.py

`inputs/` holds the input files; `golden/worked_example.json` is what `genoarch_variants_ext.walkthrough.run` returns for them, with no cipher supplied.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGES = HERE.parent.parent
for name in ("genoarch_variants_ext", "genoarch_variants", "genoarch_schema", "genoarch_prov", "genoarch_resources", "genoarch_interop", "genoarch_gov",
             "genoarch_privacy", "genoarch_report", "genoarch_qa", "genoarch_dossier"):  # fmt: skip
    sys.path.insert(0, str(PACKAGES / name))

from genoarch_variants_ext import dump, walkthrough  # noqa: E402


def main() -> None:
    names = walkthrough.build_inputs(HERE / "inputs")
    golden = HERE / "golden"
    golden.mkdir(exist_ok=True)
    (golden / "worked_example.json").write_text(dump(walkthrough.run(HERE / "inputs")), encoding="ascii", newline="\n")
    print(f"wrote {len(names)} input files and the golden output")


if __name__ == "__main__":
    main()
