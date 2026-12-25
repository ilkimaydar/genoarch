"""Shared helpers for the tests. Every fixture and every value here is SYNTHETIC (no real person, protocol, approval or archive)."""

from __future__ import annotations

import copy
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from genoarch_report.model import Reviewer, SignOff, Subject
from genoarch_routing_ext import AttestationStore, HumanSession
from genoarch_schema import sha256_hex

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SPEC_SB7 = FIXTURES / "spec_sb7"
SPEC_S08 = FIXTURES / "spec_s08"
GOV_EXAMPLES = Path(__file__).resolve().parents[2] / "genoarch_gov" / "examples" / "sf1_cgr"
ON = date(2026, 12, 23)
NOW = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)
AT = "2026-12-23T12:00:00Z"
WORDING = "Synthetic wording shown to the person in the test. Not a legal text."
INVESTIGATOR = HumanSession("interactive_human", "usr_synth00001", "investigator")
CLINICIAN = HumanSession("interactive_human", "usr_synth00002", "clinician")
API_KEY = HumanSession("api_key", "usr_synth00001", "investigator")


def load(directory: Path, name: str) -> Dict[str, Any]:
    return json.loads((directory / name).read_text(encoding="utf-8"))


def load_clean(directory: Path, name: str) -> Dict[str, Any]:
    data = load(directory, name)
    data.pop("_label", None)
    data.pop("synthetic_notice", None)
    return data


def write_attestation(
    store: AttestationStore,
    *,
    scope: str = "repository_deposit",
    session: HumanSession = INVESTIGATOR,
    expires: date = date(2027, 6, 30),
    hour: int = 10,
) -> str:
    result = store.write(
        session,
        scope=scope,
        consent_basis="explicit_consent",
        jurisdiction="US",
        ethics_ref="SYN-ETHICS-001",
        attested_at=datetime(2026, 12, 1, hour, 0, 0, tzinfo=timezone.utc),
        expires_at=expires,
        wording_text=WORDING,
    )
    assert result["accepted"], result
    return result["attestation_id"]


def public_record() -> Dict[str, Any]:
    return json.loads((GOV_EXAMPLES / "cgr_c0_public_case.synthetic.json").read_text(encoding="utf-8"))


def level2_record(*, sharing_level: int = 2) -> Dict[str, Any]:
    """The public example governance record with a live level-2 attestation and the case sharing level raised, re-sealed (the audit hash is recomputed)."""
    record = copy.deepcopy(public_record())
    record["platform_uses"]["sharing_level"] = sharing_level
    record["attestations"].append(
        {
            "attestation_id": "att_synth00003",
            "attested_at": "2026-12-01T09:00:00Z",
            "attested_by": "usr_synth00001",
            "consent_basis": "other_documented",
            "ethics_ref": None,
            "expires_at": None,
            "jurisdiction": "US",
            "revoked_at": None,
            "scope": "level2_phenotype_variant",
            "session_kind": "interactive_human",
            "statement_sha256": "2ce81b1080378ce352bb5fffacae2fd7532e1faf46377c8cb773073627151f04",
            "wording_version": 1,
        }
    )
    body = copy.deepcopy(record)
    body["audit"].pop("entry_hash", None)
    record["audit"]["entry_hash"] = sha256_hex(body)
    return record


def gov_projection() -> Dict[str, Any]:
    """The governance projection the SF3 check reads (the shape of the privacy package model). Invented values."""
    return {
        "governance_id": "gov_synth00201",
        "record_version": 1,
        "data_class": "C2",
        "deid_method": "limited_data_set",
        "governance_hash": "6099c482dca0341ea442cd68ce0a256734a5781ade727fe8c587bbdf3ec7b207",
        "deployment_kind": "institution_hosted",
        "egress_ceiling": "E3",
        "processors_allowed": [],
        "generative_model_use": "none",
        "contains": {
            "genotype_data": True,
            "phenotype_terms": False,
            "free_text": False,
            "dates": False,
            "images": False,
            "family_members": False,
            "includes_minors": False,
        },
        "reid_tau": 0.05,
    }


def s17_signoff(
    signoff_id: str, variant: str, *, acmg_class: str = "likely_pathogenic", status: str = "active", actor: str = "human_session", decision: str = "candidate"
) -> SignOff:
    return SignOff(
        signoff_id=signoff_id,
        case_id="case_synth00001",
        subject=Subject(kind="variant", id=variant),
        decision=decision,
        acmg_class=acmg_class,
        reason_code="evidence_reviewed",
        reviewer=Reviewer(account_id="usr_synth00001", kind="person"),
        actor_type=actor,
        decided_at="2026-12-01T10:00:00Z",
        evidence_sha256="sha256:" + "a" * 64,
        wording_sha256="sha256:" + "b" * 64,
        status=status,
    )


def deposit_input() -> Dict[str, Any]:
    """The 8d input of the specification example (three items), with the consent and sign-offs left out: tests pass them separately."""
    data = load_clean(SPEC_SB7, "8d_input.synthetic.json")
    data.pop("consent", None)
    data.pop("signoffs", None)
    return data


def signoffs_for(items: List[Dict[str, Any]]) -> List[SignOff]:
    return [s17_signoff(item["signoff_id"], item["variant"]) for item in items if item.get("signoff_id")]


HPO_MAP = {"HP:0001250": "HP:9990011", "HP:0001263": "HP:9990012", "HP:0000252": "HP:9990021", "HP:0001252": "HP:9990022"}  # spec terms -> the invented tree


def ontology() -> Dict[str, Any]:
    return load_clean(FIXTURES, "ontology.synthetic.json")


def eight_g() -> Dict[str, Any]:
    """The 8g input of the specification example with its HPO terms mapped to the invented terms of the ontology fixture and the `percentile` fields removed."""
    text = json.dumps(load_clean(SPEC_SB7, "8g_input.synthetic.json"))
    for old, new in HPO_MAP.items():
        text = text.replace(old, new)
    data = json.loads(text)
    for match in data["matches"]:
        match.pop("percentile", None)
    return data
