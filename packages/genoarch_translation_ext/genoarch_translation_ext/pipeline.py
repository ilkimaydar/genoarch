"""One call that builds every SB13 block for a case, and the loaders for the reviewer-owned input files.

The runner step of S15 (built elsewhere) calls the builders in this order: 15i, 15h, 15j, 15k, then 15l after the renderer has written its claim records
(`S15Input.sub_blocks`); 15m works on the finished dossier and 15n on an uploaded file. This module is the reference order for the worked example.
Everything is offline and deterministic. Research use only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from .claims import AuditEnv, build_15l, make_claim_record
from .extract import ExtractSchema, intake_extract
from .pathways import build_15h, build_15i
from .shims import CaseView, DocRegister, RegTable, TrialSnapshot, Upstream
from .trials import DEFAULT_LEXICONS, Lexicons, build_15j, build_15k

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def load_json(path: Path) -> Any:
    """Read one UTF-8 JSON file."""
    return json.loads(path.read_text(encoding="utf-8"))


def load_case(path: Path) -> tuple[CaseView, Upstream]:
    """Read a case-and-upstream bundle (the SYNTHETIC example has the two keys `case` and `upstream`)."""
    bundle = load_json(path)
    return CaseView.model_validate(bundle["case"]), Upstream.model_validate(bundle["upstream"])


def load_claims(path: Path) -> tuple[list[dict], AuditEnv]:
    """Read the SYNTHETIC claims file: claim records are built from the entries with `make_claim_record`, the environment is the audit environment."""
    raw = load_json(path)
    claims = [make_claim_record(c["key"], c["origin"], f"text of {c['key']}", c["numbers"], c["refs"]) for c in raw["claims"]]
    return claims, AuditEnv.model_validate(raw["env"])


def build_all(
    case: CaseView,
    up: Upstream,
    *,
    register: DocRegister,
    table: RegTable,
    snapshot: Optional[TrialSnapshot],
    claims: Optional[list[dict]] = None,
    env: Optional[AuditEnv] = None,
    claims_pin: Optional[int] = None,
    extract_text: Optional[str] = None,
    extract_schema: Optional[ExtractSchema] = None,
    lexicons: Lexicons = DEFAULT_LEXICONS,
    lookup_mode: str = "snapshot",
    person_labels: Optional[dict[str, list[str]]] = None,
) -> dict[str, dict]:
    """The blocks of 15h to 15l (and 15n when an extract is given), keyed `s15h` to `s15n`, in build order. 15m is separate: it needs a request."""
    s15i = build_15i(case, up)
    s15h = build_15h(case, up, register, table, s15i)
    s15j = build_15j(case, up, snapshot, lexicons, lookup_mode=lookup_mode)
    s15k = build_15k(case, snapshot, s15j, lexicons, person_labels=person_labels, lookup_mode=lookup_mode)
    blocks = {"s15h": s15h, "s15i": s15i, "s15j": s15j, "s15k": s15k}
    blocks["s15l"] = build_15l(case, claims or [], env or AuditEnv(), blocks, claims_pin=claims_pin)
    if extract_text is not None and extract_schema is not None:
        blocks["s15n"] = intake_extract(extract_text, extract_schema, pin_id=case.pins["extract"], run_date=case.run_at.date(), case=case)
    return blocks
