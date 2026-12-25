"""Golden-file helper: compare generated text with a stored file byte for byte (set MODEL01_UPDATE_GOLDEN=1 to rewrite the stored files)."""
import os
from pathlib import Path

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
UPDATE = os.environ.get("MODEL01_UPDATE_GOLDEN") == "1"


def check_golden(name: str, text: str) -> None:
    path = GOLDEN_DIR / name
    data = text.encode("utf-8")
    if UPDATE:
        GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return
    assert path.is_file(), f"golden file {name} is missing; run with MODEL01_UPDATE_GOLDEN=1 to create it"
    assert path.read_bytes() == data, f"golden file {name} differs from what is generated now"
