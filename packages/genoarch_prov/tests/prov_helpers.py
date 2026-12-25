"""Shared builders for the genoarch_prov tests. Everything is SYNTHETIC: the example record is the genoarch_dag worked example (invented case, no real data)."""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
from typing import Any

from genoarch_prov import ProvenanceLog

GOLDEN = Path(__file__).resolve().parent / "golden"
PACKAGE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
RUN_ID = "run_t0"
KINDS = ("run_started", "stage_started", "credits_reserved", "stage_succeeded", "credits_settled", "stage_failed", "run_finished")


def example_record() -> dict[str, Any]:
    """A fresh copy of the genoarch_dag worked-example run record (SYNTHETIC)."""
    return json.loads((GOLDEN / "example_run_record.json").read_text(encoding="utf-8"))


def example_events() -> list[dict[str, Any]]:
    """The un-chained events that the runner emitted for that record (what a sink receives)."""
    return [json.loads(line) for line in (GOLDEN / "example_events.jsonl").read_text(encoding="utf-8").splitlines()]


def chain_into(log: ProvenanceLog, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Append plain sink events to a log and return the chained events."""
    return [log.append(e["kind"], **{k: v for k, v in e.items() if k != "kind"}) for e in events]


def example_chain(path: Path) -> tuple[ProvenanceLog, list[dict[str, Any]]]:
    """The example events written into a fresh log at ``path``."""
    log = ProvenanceLog(path)
    return log, chain_into(log, example_events())


def fill(log: ProvenanceLog, n: int, run_id: str = RUN_ID) -> list[dict[str, Any]]:
    """Append ``n`` small events of cycling kinds with fixed times."""
    out = []
    for i in range(n):
        kind = KINDS[i % len(KINDS)]
        out.append(log.append(kind, run_id=run_id, at=f"2026-12-23T10:00:{i % 60:02d}.000Z", stage=None if kind.startswith("run_") else "stage_a",
                              detail={"i": i}))
    return out


def lines_of(path: Path) -> list[str]:
    """The lines of a log file without their terminators."""
    return path.read_text(encoding="utf-8").splitlines()


def check_golden(name: str, text: str) -> None:
    """Compare text with the golden file; set GENOARCH_UPDATE_GOLDEN=1 to rewrite it after a reviewed change."""
    path = GOLDEN / name
    if os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_text(encoding="utf-8") == text, f"golden file {name} differs; review the change and regenerate with GENOARCH_UPDATE_GOLDEN=1"


def issue_codes_in_source() -> set[str]:
    """Every issue code that ``validate.py`` can raise, found in its syntax tree: first argument of ``add()`` or ``Issue()``, third of ``hash_ok()``."""
    tree = ast.parse((PACKAGE_DIR / "genoarch_prov" / "validate.py").read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        position = {"add": 0, "Issue": 0, "hash_ok": 2}.get(name)
        if position is not None and len(node.args) > position and isinstance(node.args[position], ast.Constant):
            found.add(node.args[position].value)
    return found
