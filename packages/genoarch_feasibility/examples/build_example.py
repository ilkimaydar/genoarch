"""Regenerate (or check) the worked example files. SYNTHETIC, not a real person; research use only.

    python examples/build_example.py --write    # rewrite s18_example.synthetic.json and the two golden files
    python examples/build_example.py --check    # exit 1 if a saved file differs from what the builders and the package produce now

The builders live in `tests/builders.py` (they use S09's reference table to make the S09 objects). Rerunning --write changes nothing.
"""

import json
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent
for entry in (PACKAGE_DIR.parent / "genoarch_schema", PACKAGE_DIR.parent / "genoarch_prov", PACKAGE_DIR, PACKAGE_DIR / "tests"):
    sys.path.insert(0, str(entry))
sys.dont_write_bytecode = True

import builders  # noqa: E402
from genoarch_feasibility.__main__ import render_run_markdown, run_bundle  # noqa: E402
from genoarch_feasibility.render import render_run_json  # noqa: E402

HERE = Path(__file__).resolve().parent
FILES = {"bundle": HERE / "s18_example.synthetic.json", "json": HERE / "s18_example.golden.json", "markdown": HERE / "s18_example.golden.md"}


def build() -> dict[str, str]:
    """The three files as text."""
    bundle = builders.make_example()
    result = run_bundle(bundle)
    label = bundle["_label"]
    return {
        "bundle": json.dumps(bundle, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
        "json": render_run_json(result, label),
        "markdown": render_run_markdown(result, label),
    }


def main(argv: list[str]) -> int:
    """--write saves the files; --check compares them."""
    built = build()
    if "--write" in argv:
        for key, path in FILES.items():
            path.write_text(built[key], encoding="utf-8")
        print("wrote", ", ".join(path.name for path in FILES.values()))
        return 0
    differs = [path.name for key, path in FILES.items() if not path.exists() or path.read_text(encoding="utf-8") != built[key]]
    print("differs: " + ", ".join(differs) if differs else "example files match")
    return 1 if differs else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
