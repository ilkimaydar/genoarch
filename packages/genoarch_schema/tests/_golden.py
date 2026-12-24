"""Golden-file helper: compare to the committed file, or rewrite it when GENOARCH_UPDATE_GOLDEN=1 is set."""
import os
from pathlib import Path

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"


def assert_golden(name: str, text: str) -> None:
    path = GOLDEN_DIR / name
    if os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1":
        path.write_text(text, encoding="utf-8", newline="\n")
        return
    assert path.exists(), f"golden file {name} is missing; run with GENOARCH_UPDATE_GOLDEN=1 to create it"
    assert path.read_text(encoding="utf-8") == text, f"golden file {name} differs from the current output"
