"""Shared helpers for the tests: the invented example document, a replay transport, a clock and a few builders. Everything here is synthetic."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from genoarch_curation import Decision, make_item
from genoarch_evidence_ext import DEFAULT_SETTINGS, ExtSettings, ExtWorkspace, worked_example
from genoarch_resources import Pin
from genoarch_review import AuditChain

PACKAGE = Path(__file__).resolve().parents[1]
SYNTHETIC = "SYNTHETIC, not a real person"
VARIANT = "1-200000100-C-T"
AS_OF = "2026-12-11"


def example_doc() -> dict[str, Any]:
    return json.loads((PACKAGE / "examples" / "example_input.synthetic.json").read_text(encoding="utf-8"))


def clock() -> datetime:
    return datetime(2026, 12, 11, 9, 0, 0, tzinfo=timezone.utc)


def splice_transport(deltas: dict[str, float] | None = None):
    doc = example_doc()
    if deltas is not None:
        doc["splice"]["deltas"][VARIANT] = deltas
    return worked_example._splice_transport(doc)


def settings_with(decision_id: str, value: str) -> ExtSettings:
    return DEFAULT_SETTINGS.with_value(decision_id, value)


def g2p_input(extra: str = "") -> tuple[bytes, Pin]:
    text = example_doc()["g2p"]["archives"][0]["csv"] + extra
    data = text.encode("utf-8")
    return data, Pin(path="fixtures/g2p_synthetic.csv", sha256=hashlib.sha256(data).hexdigest(), size=len(data))


def accepted_workspace(settings: ExtSettings = DEFAULT_SETTINGS, policy: str | None = None, points: int = 2, accept: bool = True):
    chain = AuditChain()
    ws = ExtWorkspace(chain=chain, case_id="SYN-0620", settings=settings, policy=policy)
    payload = {"variant": VARIANT, "code": "PS2", "points": points, "evidence_date": "2026-10-01", "citation_ref": "SYN-CASE-1"}
    ws.ingest([("item_1", "4f", make_item("item_1", "4f", payload).payload)], at="2026-12-01T09:00:00Z")
    if accept:
        ws.decide(
            Decision(
                item_id="item_1",
                seq=ws.log.next_seq,
                actor="rev_A",
                at="2026-12-03T10:00:00Z",
                action="accept",
                reason_code="PHENOTYPE_STATED",
                bound_sha256=ws.item("item_1").payload_sha256,
            )
        )
    return ws, chain
