"""Command line for the worked example: `python -m genoarch_mito_validity <example.json>` prints the three outputs as canonical JSON.

The input file is a synthetic case with three sections (see examples/synthetic_case.json). The literature source is a replay of the records in the file;
nothing is searched and nothing leaves the machine.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .common import dump
from .lit_engine import FunctionSource, run_4d
from .lit_models import LiteratureRecord, S4dInput
from .mt_engine import run_4a
from .mt_models import S4aInput
from .validity import S4cInput, ValidityStore, run_4c

HEADER = "SYNTHETIC, not a real person"


def run_document(document: Dict[str, Any]) -> Dict[str, Any]:
    """Run sections 4a, 4c and 4d of one example document and return the three outputs as plain dictionaries (a section that is absent is skipped)."""
    if document.get("_header") != HEADER:
        raise ValueError("the example must carry the header " + HEADER)
    case_id = document["case_id"]
    result: Dict[str, Any] = {"_header": HEADER}
    if "4a" in document:
        result["4a"] = dump(run_4a(S4aInput(case_id=case_id, **document["4a"])))
    if "4c" in document:
        section = document["4c"]
        result["4c"] = dump(run_4c(S4cInput(**section["input"]), ValidityStore(**section["store"])))
    if "4d" in document:
        section = document["4d"]
        by_gene = {gene: [LiteratureRecord(**r) for r in rows] for gene, rows in section["records_by_gene"].items()}
        source = FunctionSource("synthetic_replay", lambda q: by_gene.get(q.gene, []))
        result["4d"] = dump(run_4d(S4dInput(case_id=case_id, **section["input"]), source))
    return result


def render(result: Dict[str, Any]) -> str:
    """The text of a result: sorted keys, two-space indent, one final newline. The golden file holds exactly this."""
    return json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point; returns 0 on success and 2 on a usage or input error."""
    args: List[str] = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        sys.stderr.write("usage: python -m genoarch_mito_validity <example.json>\n")
        return 2
    try:
        document = json.loads(Path(args[0]).read_text(encoding="utf-8"))
        sys.stdout.write(render(run_document(document)))
    except (OSError, ValueError, KeyError) as exc:
        sys.stderr.write(f"error: {type(exc).__name__}\n")
        return 2
    return 0
