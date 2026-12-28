"""Shared builders for the tests. Everything here is SYNTHETIC: invented ids, invented items, no real person."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from genoarch_review import (
    AuditChain,
    ReviewPolicy,
    S15Dossier,
    S15Item,
    Session,
    Subject,
    VersionReview,
    VersionStore,
)

PACKAGE_DIR = Path(__file__).resolve().parent.parent
EXAMPLES = PACKAGE_DIR / "examples"
GOV_EXAMPLES = PACKAGE_DIR.parent / "genoarch_gov" / "examples" / "sf1_cgr"
CASE = "case_synth00001"
T0 = "2026-12-06T09:00:00Z"
HUMAN = Session(session_id="sess_human", kind="interactive_human")
OTHER_HUMAN = Session(session_id="sess_other", kind="interactive_human")
API = Session(session_id="sess_api", kind="api_key")
OWNER, ANALYST, REVIEWER = "acct_owner", "acct_analyst", "acct_reviewer"
G1, G2 = Subject(gene="SYNTHG1"), Subject(gene="SYNTHG2")


def gov_record() -> dict[str, Any]:
    return json.loads((EXAMPLES / "cgr_c0_public_case.synthetic.json").read_text(encoding="utf-8"))


def sealed_gov_example(name: str) -> dict[str, Any]:
    """A synthetic governance record of the gate package re-sealed for this package's case id, so the gate judges its policy and not a broken hash."""
    import pytest
    from genoarch_gov.chain import seal

    path = GOV_EXAMPLES / name
    if not path.exists():
        pytest.skip("the gate package's example records are not beside this package")
    return seal({**json.loads(path.read_text(encoding="utf-8")), "case_id": CASE})


def record_without_live_attestation() -> dict[str, Any]:
    """The C0 example with its level-1 attestation revoked, re-sealed with the gate package's own `seal` so that it is a valid record the gate must deny."""
    from genoarch_gov.chain import seal

    body = gov_record()
    body["attestations"] = [{**a, "revoked_at": "2026-12-02T09:00:00Z"} if a["scope"] == "level1_terms" else a for a in body["attestations"]]
    return seal(body)


def item(
    predicate: str = "gate", value: Any = None, *, stage: str = "S05", subject: str = "SYNTHG1", source: str = "synthetic_engine", **extra: Any
) -> S15Item:
    return S15Item.model_validate(
        {
            "stage": stage,
            "subject": subject,
            "predicate": predicate,
            "object": "object",
            "source": source,
            "value": {"n": 1} if value is None else value,
            **extra,
        }
    )


def dossier(
    items: list[S15Item] | None = None,
    *,
    run_id: str = "run_1",
    profile: str = "partner_share",
    asof: str | None = "2026-11-05",
    at: str = T0,
    case_id: str = CASE,
    pins: tuple[dict[str, Any], ...] = (),
) -> S15Dossier:
    chosen = items if items is not None else [item("gate"), item("expression", stage="S06", subject="SYNTHG1"), item("novelty", stage="S08")]
    return S15Dossier(case_id=case_id, run_id=run_id, profile=profile, items=tuple(chosen), pins=pins, knowledge_asof=asof, assembled_at=at)


def drafted(*, policy: ReviewPolicy | None = None, audit: AuditChain | None = None, items: list[S15Item] | None = None):
    """A store with one version and a review in DRAFT for two candidates."""
    store = VersionStore()
    version = store.add(dossier(items))
    review = VersionReview.open(
        version, policy or ReviewPolicy(policy_id="policy_test"), [G1, G2], actor=ANALYST, session=HUMAN, at=T0, request_id="req_open", audit=audit
    )
    return store, version, review


def decide_all(review: VersionReview, *, n: int = 0) -> None:
    kw = {"actor": ANALYST, "role": "analyst", "session": HUMAN, "at": "2026-12-08T09:00:00Z"}
    assert review.record_decision(request_id=f"req_a{n}", subject=G1, decision="retain", **kw).ok
    assert review.record_decision(request_id=f"req_b{n}", subject=G2, decision="reject", reason_code="phenotype_mismatch", **kw).ok


def submitted(*, policy: ReviewPolicy | None = None, audit: AuditChain | None = None, reviewer: str = REVIEWER):
    store, version, review = drafted(policy=policy, audit=audit)
    decide_all(review)
    out = review.submit(actor=ANALYST, role="analyst", session=HUMAN, at="2026-12-08T09:10:00Z", request_id="req_submit", reviewer=reviewer)
    assert out.ok, out
    return store, version, review


def in_second_read(**kwargs):
    store, version, review = submitted(**kwargs)
    out = review.open_second_read(actor=REVIEWER, role="reviewer", session=OTHER_HUMAN, at="2026-12-09T09:00:00Z", request_id="req_sr")
    assert out.ok, out
    return store, version, review


AGREE = {"SYNTHG1": "agree", "SYNTHG2": "agree"}


def endorsed(**kwargs):
    store, version, review = in_second_read(**kwargs)
    out = review.endorse(
        actor=REVIEWER, role="reviewer", session=OTHER_HUMAN, at="2026-12-10T09:00:00Z", request_id="req_end", verdicts=AGREE, statement_sha256="a" * 64
    )
    assert out.ok, out
    return store, version, review


def locked(**kwargs):
    store, version, review = endorsed(**kwargs)
    out = review.lock(actor=OWNER, role="owner", session=HUMAN, at="2026-12-11T09:00:00Z", request_id="req_lock")
    assert out.ok, out
    return store, version, review
