"""Paths and the render step shared by the golden-file tests. Run `python tests/golden_tools.py` from the package folder to rewrite the golden files.

The golden files are tier 0 (owner approves any change): a changed golden file means the wording, layout or hash of a dossier changed.
"""

import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from genoarch_dossier import FORMATS, build, load_json, render  # noqa: E402

EXAMPLES = PACKAGE_ROOT / "examples"
GOLDEN = Path(__file__).resolve().parent / "golden"
NAMES = ("full_reported", "abstained_ranking", "denied_stage")


def example_text(name: str) -> str:
    """The committed input file of a synthetic dossier."""
    return (EXAMPLES / f"{name}.input.json").read_bytes().decode("utf-8")


def regenerate(name: str) -> dict:
    """Build a committed example and render it in every format."""
    dossier = build(load_json(example_text(name)))
    return {fmt: render(dossier, fmt) for fmt in FORMATS}


def golden_bytes(name: str, fmt: str) -> bytes:
    """The committed golden file of a dossier in one format."""
    return (GOLDEN / f"{name}.{fmt}").read_bytes()


if __name__ == "__main__":
    GOLDEN.mkdir(exist_ok=True)
    for dossier_name in NAMES:
        for output_format, text in regenerate(dossier_name).items():
            (GOLDEN / f"{dossier_name}.{output_format}").write_bytes(text.encode("utf-8"))
            print(f"wrote {GOLDEN / f'{dossier_name}.{output_format}'}")
