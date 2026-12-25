"""Shared helpers for the tests: example loaders, the hash scheme that the SX3 example files use (restated here, to compare content) and a rule matcher."""

from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

import pytest
from genoarch_casebook import Ledger, RuleViolation
from genoarch_casebook.worked_example import EXAMPLES_DIR, GOLDEN_DIR, ledger_pin, read_json
from pydantic import ValidationError

PACKAGE_DIR = Path(__file__).resolve().parent.parent
TEST_GOLDEN = Path(__file__).resolve().parent / "golden"
SPEC_DIR_VARIABLE = "GENOARCH_SPEC_DIR"  # optional: the folder of the SX3 specification examples (`SX3_examples`), for the byte-parity tests
HASH_EXCLUDED = ("output_hash", "_label")

DOSSIER = "sha256:" + "ab" * 32
OTHER_DOSSIER = "sha256:" + "cd" * 32


def parts(n: int = 1) -> dict[str, str]:
    """Five invented public key fields; `n` makes them distinct."""
    return {"stage": "S11", "subject": f"SYNGENE_{n}", "predicate": "retrieval:candidate", "object": f"SYN-COMPOUND-{n:02d}", "source": "synthetic_registry"}


def new_ledger(**kwargs: Any) -> Ledger:
    """An empty ledger that knows two invented dossier hashes."""
    return Ledger([DOSSIER, OTHER_DOSSIER], ledger_pin=ledger_pin(), **kwargs)


def add_hypothesis(
    ledger: Ledger,
    n: int = 1,
    *,
    asof: str = "2025-06-01",
    recorded_at: str = "2025-06-02",
    dossier: str = DOSSIER,
    case_ref: Optional[str] = None,
    tier: str = "T2",
) -> dict[str, Any]:
    """Record invented hypothesis number `n` and return its entry."""
    result = ledger.record_hypothesis(
        entry_id=f"h{n:02d}", case_ref=case_ref or f"cr_{n:02d}", dossier_sha256=dossier, key_parts=parts(n), asof=asof, tier=tier, recorded_at=recorded_at
    )
    assert result.entry is not None
    return result.entry


@contextmanager
def refused(rule_id: str) -> Iterator[Any]:
    """Expect a refusal that names `rule_id`: a `RuleViolation`, or the `ValidationError` pydantic makes of one raised inside a model validator."""
    with pytest.raises((RuleViolation, ValidationError)) as info:
        yield info
    assert rule_id in str(info.value), f"expected {rule_id} in: {info.value}"


def reference_hash(obj: dict[str, Any]) -> str:
    """The `output_hash` scheme of the SX3 example files: Python `json.dumps` with sorted keys and ASCII escapes, without `output_hash` and `_label`."""
    body = {key: value for key, value in obj.items() if key not in HASH_EXCLUDED}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()


def without_hashes(output: dict[str, Any]) -> dict[str, Any]:
    """An output without `output_hash`, `_label` and the digest of each pin (those depend on the hash scheme; the content does not)."""
    cleaned = {key: value for key, value in output.items() if key not in HASH_EXCLUDED}
    if "pins" in cleaned:
        cleaned["pins"] = [{key: value for key, value in pin.items() if key != "sha256"} for pin in cleaned["pins"]]
    return cleaned


def rename_key(obj: Any, old: str, new: str) -> Any:
    """A copy of a JSON tree with every key `old` renamed to `new`."""
    if isinstance(obj, dict):
        return {(new if key == old else key): rename_key(value, old, new) for key, value in obj.items()}
    if isinstance(obj, list):
        return [rename_key(item, old, new) for item in obj]
    return obj


def spec_example(name: str) -> dict[str, Any]:
    """A stored SX3 example output. They are read from the specification folder named by GENOARCH_SPEC_DIR, else from `tests/golden/spec`."""
    import os

    folder = os.environ.get(SPEC_DIR_VARIABLE)
    path = Path(folder) / name if folder else TEST_GOLDEN / "spec" / name
    if not path.exists():
        pytest.skip(f"the stored SX3 example {name} is not available (set {SPEC_DIR_VARIABLE})")
    return read_json(path)


__all__ = [
    "DOSSIER",
    "EXAMPLES_DIR",
    "GOLDEN_DIR",
    "OTHER_DOSSIER",
    "PACKAGE_DIR",
    "TEST_GOLDEN",
    "add_hypothesis",
    "new_ledger",
    "parts",
    "read_json",
    "reference_hash",
    "refused",
    "rename_key",
    "spec_example",
    "without_hashes",
]
