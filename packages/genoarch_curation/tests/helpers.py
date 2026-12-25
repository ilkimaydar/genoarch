"""Shared builders for the tests: fixture loaders, rows and variants from the reference cases, and the 4g scenario of the reference events."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from genoarch_curation import (
    BridgeInput,
    D4Count,
    Decision,
    Person,
    S02Gate,
    S03Model,
    S03Variant,
    S16Evidence,
    S20Evidence,
    ScoreRow,
    SourceRecord,
    Workspace,
)

TESTS = Path(__file__).resolve().parent
FIXTURES = TESTS / "fixtures"
PACKAGE_DIR = TESTS.parent
EXAMPLES = PACKAGE_DIR / "examples"
REGISTER_SEED = PACKAGE_DIR.parent / "genoarch_resources" / "seed" / "L02B_models_services.tsv"
VARIANT = "1-200000100-C-T"
OTHER = "1-200000900-G-A"
DIGEST = hashlib.sha256(b"synthetic score file").hexdigest()


def load(name: str) -> Dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def variant_of(case: Dict[str, Any], vid: str = VARIANT) -> S03Variant:
    """The S03 variant of a 4b reference case: the expected transcript of its first row is the MANE transcript (SYN-T1 when it has no rows)."""
    rows = case["rows"]
    return S03Variant(
        id=vid, gene="GENE_A", location_class=case["location_class"], mane_transcript=rows[0]["expected_transcript"] if rows else "SYN-T1", build="GRCh38"
    )


def rows_of(case: Dict[str, Any], vid: str = VARIANT) -> List[ScoreRow]:
    return [
        ScoreRow(
            variant=vid,
            source=r["source"],
            release=r["release"],
            sha256=DIGEST,
            transcript=r["transcript"],
            build="GRCh38",
            delta_max=r["delta_max"],
            byo=bool(r.get("byo")),
            tool=r.get("tool"),
            version=r.get("version"),
            annotation=r.get("annotation"),
        )
        for r in case["rows"]
    ]


def records_of(gene: Dict[str, Any], release: str = "SYN-R1") -> List[SourceRecord]:
    return [SourceRecord(release=release, **r) for r in gene["records"]]


def bridge_input(case: Dict[str, Any], *, variant: str = VARIANT) -> BridgeInput:
    s03, s16, d4, person = case.get("s03"), case.get("s16"), case.get("d4"), case.get("person", {})
    return BridgeInput(
        variant=variant,
        gene="GENE_A",
        s02=S02Gate.from_dict(case["s02"]),
        s03=None if s03 is None else S03Model.from_dict(s03),
        s16=None if s16 is None else S16Evidence.from_dict(s16),
        s20=None if "s20" not in case else S20Evidence.from_dict(case["s20"]),
        d4=None if d4 is None else [D4Count.from_dict(c) for c in d4],
        person=Person.from_dict(person),
        as_of=case.get("as_of"),
    )


def payload(code: str, points: Optional[float], evidence_date: str, citation: str, **extra: Any) -> Dict[str, Any]:
    out = {"variant": VARIANT, "code": code, "points": points, "evidence_date": evidence_date, "citation_ref": citation}
    out.update(extra)
    return out


def decide(ws: Workspace, item_id: str, actor: str, at: str, action: str, reason: Optional[str] = "SOURCE_CHECKED", **kw: Any) -> Dict[str, Any]:
    """One decision bound to the item's current payload, written at the workspace's next position."""
    note = kw.pop("note", None)
    return ws.decide(
        Decision(
            item_id=item_id,
            seq=ws.log.next_seq,
            actor=actor,
            at=at,
            action=action,
            reason_code=reason,
            bound_sha256=kw.pop("bound", ws.item(item_id).payload_sha256),
            **kw,
        ),
        note,
    )


SCENARIO_STEPS = 7


def scenario(steps: int = SCENARIO_STEPS, *, policy: str = "single", **kw: Any) -> Workspace:
    """The reference events of SB4_examples/sb4_4g_events.json, played through the public API, stopping after `steps` of the 7 steps (the reference item it4,
    a duplicate of it3, merges into it at ingestion). Step 7 changes the payload of it3 after its acceptance."""
    ws = Workspace(policy=policy, **kw)
    if steps >= 1:
        result = ws.ingest(
            [
                ("it1", "4f", payload("PS2", 2, "2026-10-01", "SYN-CASE-1")),
                ("it2", "6a", payload("PS3", 2, "2026-11-20", "SYN-ASSAY-1")),
                ("it3", "4d", payload("PS4", 1, "2026-09-10", "SYN-COHORT-1")),
                ("it4", "6a", payload("PS4", 1, "2026-09-10", "SYN-COHORT-1")),
                ("it5", "6a", payload("PS3", 1, "2026-12-30", "SYN-ASSAY-2")),
            ],
            at="2026-12-01T09:00:00Z",
        )
        assert result.merged[0]["kept"] == "it3" and result.added == ("it1", "it2", "it3", "it5")
    script = [
        ("it1", "rev_A", "2026-12-03T10:00:00Z", "accept", "PHENOTYPE_STATED"),
        ("it2", "rev_A", "2026-12-04T11:00:00Z", "reject", "NOT_APPLICABLE"),
        ("it3", "rev_A", "2026-12-05T12:00:00Z", "accept", "COUNT_CONFIRMED"),
        ("it5", "rev_A", "2026-12-08T08:00:00Z", "accept", "SOURCE_CHECKED"),
        ("it1", "rev_B", "2026-12-10T08:00:00Z", "endorse", "SOURCE_CHECKED"),
    ]
    for step, (item, actor, at, action, reason) in enumerate(script, start=2):
        if steps >= step:
            decide(ws, item, actor, at, action, reason)
    if steps >= 7:
        ws.change_payload("it3", payload("PS4", 1, "2026-09-11", "SYN-COHORT-1"), at="2026-12-20T00:00:00Z")
    return ws
