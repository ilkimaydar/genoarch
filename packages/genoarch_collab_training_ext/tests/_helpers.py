"""Shared builders for the tests. Everything here is SYNTHETIC: invented ids, invented symbols, no real person."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import genoarch_review
from genoarch_review import AuditChain, S15Dossier, S15Item, Session

PACKAGE_DIR = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXAMPLES = PACKAGE_DIR / "examples"
LIBRARY = PACKAGE_DIR / "genoarch_collab_training_ext"
CASE = "case_synth00001"
T = "2026-12-25T09:00:00Z"
HUMAN = Session(session_id="sess_human", kind="interactive_human")
API = Session(session_id="sess_api", kind="api_key")
OWNER, ANALYST = "acct_owner", "acct_analyst"


def fixture_json(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def example_input() -> dict[str, Any]:
    return json.loads((EXAMPLES / "session.synthetic.json").read_text(encoding="utf-8"))


def reply_text(data: dict[str, Any] | None = None) -> str:
    return json.dumps((data or example_input())["reply"])


def gov_record() -> dict[str, Any]:
    """The review package's synthetic C0 governance record (read from its examples, never copied)."""
    path = Path(genoarch_review.__file__).resolve().parent.parent / "examples" / "cgr_c0_public_case.synthetic.json"
    return json.loads(path.read_text(encoding="utf-8"))


def new_audit() -> AuditChain:
    return AuditChain()


def canary_address() -> str:
    """An address-shaped string built from pieces at run time, so that no file holds one."""
    return "canary" + "-user" + "@" + "example" + ".invalid"


def source_files() -> list[Path]:
    return sorted(LIBRARY.glob("*.py"))


def dossier(case_id: str = CASE) -> S15Dossier:
    """A one-item synthetic dossier for the tests that need a version."""
    item = S15Item.model_validate(
        {"stage": "S05", "subject": "SYNTHG1", "predicate": "gate", "object": "object", "source": "synthetic_engine", "value": {"n": 1}}
    )
    return S15Dossier(
        case_id=case_id, run_id="run_1", profile="partner_share", items=(item,), pins=(), knowledge_asof="2026-11-05", assembled_at="2026-12-06T09:00:00Z"
    )
