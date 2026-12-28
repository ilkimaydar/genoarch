"""SB7-04: the gates in front of the 8d deposit draft (SB7 section 4 8d, 7 and 8; checks D4, D5, D7; V04 gates). Built under DEFAULT_ASSUMED SB7-D1 and SB7-D2.

`genoarch_routing.build_deposit_package` builds the draft and checks a live `repository_deposit` attestation. This module puts the rest of the row around it:

1. the target is one that exists under the SB7-D1 default (ClinVar only);
2. the attestation has the scope the SB7-D2 setting names (default: the new scope `repository_deposit`) and is live on the day;
3. `genoarch_gov.check(export)` allows it (through `genoarch_routing.gov_export_decision`);
4. the SF3 privacy check (`genoarch_privacy.assess`, payload `export`) returns `pass`; a `generalise` or `abstain` verdict stops the build and the
SF3 code passes through;
5. every released item has an active human sign-off (the real S17 `SignOff` model is accepted through `from_s17_signoff`);
6. the build runs under a no-egress guard that counts connection attempts and makes them fail;
7. a refusal gives one refusal event for `genoarch_prov`; an expired or revoked attestation or a withdrawn sign-off invalidates a built package and
blocks its download.

Nothing is submitted. No function reads a clock: the day and the time are arguments.
"""

from __future__ import annotations

import socket
from datetime import date, datetime
from typing import Any, Dict, List, Mapping, Optional, Sequence

from genoarch_privacy import assess, load_fixture_corpus, make_context, synthetic_label_table
from genoarch_report.model import SignOff
from genoarch_routing.common import RoutingError, make_abstention
from genoarch_routing.consent import attestation_is_live, gate_allows, gov_export_decision
from genoarch_routing.deposit import PLACEHOLDER_TEMPLATE, TARGETS, build_deposit_package, package_state
from genoarch_routing.provenance import refusal_event

from .attestation_store import audit_flags
from .common_ext import ext_abstention, ext_output, opaque_id
from .settings import DEFAULT_SCOPE, DEFAULT_TARGETS, ScopePolicy, TargetPolicy

GATE_ORDER = ("target", "attestation", "governance", "privacy", "signoffs", "build")
SF3_PAYLOAD = "export"  # SB7 section 4 8d: "SF3 `assess` (payload "export")"


class NoEgress:
    """A context manager that makes every outgoing connection and name lookup fail and counts the attempts (SB7
    section 8, runtime check: 8d makes zero calls)."""

    def __init__(self) -> None:
        self.attempts = 0
        self._saved: List[Any] = []

    def __enter__(self) -> "NoEgress":
        def refuse(*args: Any, **kwargs: Any) -> Any:
            self.attempts += 1
            raise RoutingError("a network call was attempted during a deposit build")

        targets = ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection"), (socket, "getaddrinfo"))
        for owner, name in targets:
            self._saved.append((owner, name, getattr(owner, name)))
            setattr(owner, name, refuse)
        return self

    def __exit__(self, *exc: Any) -> None:
        for owner, name, original in reversed(self._saved):
            setattr(owner, name, original)
        self._saved = []


def from_s17_signoff(signoff: SignOff, gene_symbol: str) -> Dict[str, Any]:
    """Adapt the real S17 `SignOff` to the sign-off dict that `genoarch_routing` reads. The S17 model has no gene, so the caller names it.

    `subject` becomes `"<gene> <variant id>"` (the form `genoarch_routing` compares with an item); the class string is copied byte for byte.
    """
    return {
        "signoff_id": signoff.signoff_id,
        "subject": gene_symbol + " " + signoff.subject.id,
        "decision": signoff.decision,
        "acmg_class": signoff.acmg_class,
        "actor_type": signoff.actor_type,
        "status": signoff.status,
    }


def sf3_check(items: Sequence[Mapping[str, Any]], gov_projection: Mapping[str, Any], *, case_id: str, as_of: str) -> Dict[str, Any]:
    """Run the SF3 privacy check on the structured view of a deposit (genes and variant strings, no free text) with the corpus that ships with the package.

    Returns `{verdict, label, code}`: `verdict` is pass, generalise or abstain; `label` is `identifiable` or `reduced` (a pass can still be `identifiable`);
    `code` is the SF3 abstain code or None. The case id is replaced by a pseudonym derived from its hash, because SF3 refuses free-text ids.
    """
    variants = [{"gene": str(i.get("gene_symbol", "")), "hgvs": str(i.get("variant", "")), "zygosity": "unknown"} for i in items]
    request = {
        "case_id": opaque_id("case_", {"case": case_id}, 16),
        "texts": [],
        "fields": {"variants": variants},
        "dest": {"step": "E3", "service": "archive-portal", "payload": SF3_PAYLOAD},
        "gov": dict(gov_projection),
        "as_of": as_of,
    }
    report = assess(request, corpus=load_fixture_corpus(), context=make_context(table=synthetic_label_table()))
    return {"verdict": report.verdict, "label": report.label, "code": report.abstain.code if report.abstain else None}


def _stopped(
    status: str, abstention: Mapping[str, Any], notes: Sequence[Mapping[str, Any]], gates: Sequence[Mapping[str, Any]], run_id: str, at: str
) -> Dict[str, Any]:
    out = ext_output(status, notes, cascade_status="ANSWERED", abstention=abstention, package=None, gates=list(gates))
    return {"output": out, "files": {}, "refusal_event": refusal_event(out, run_id=run_id, at=at)}


def gated_deposit(
    inp: Mapping[str, Any],
    *,
    on: date,
    at: str,
    attestation: Any,
    signoffs: Sequence[Mapping[str, Any]],
    gov_record: Mapping[str, Any],
    now: datetime,
    gov_projection: Optional[Mapping[str, Any]] = None,
    template: Mapping[str, Any] = PLACEHOLDER_TEMPLATE,
    targets: TargetPolicy = DEFAULT_TARGETS,
    scope: ScopePolicy = DEFAULT_SCOPE,
    attestation_rows: Sequence[Mapping[str, Any]] = (),
) -> Dict[str, Any]:
    """Run the gates in order, then build the draft. Returns `{"output": sealed envelope, "files": {...}, "refusal_event": event or None}`.

    `inp` is the 8d input of `genoarch_routing` (`case_id`, `run_id`, `target`, `items`, `submitter_label`); `attestation` is the model or mapping
    the store gives;
    `signoffs` are dicts (use `from_s17_signoff`); `gov_record` is the case governance record for `gov.check(export)`; `gov_projection` feeds SF3.
    The output lists
    the gates that ran with their result, the `default_assumed` labels, the review flag (SB7 section 8) and `egress_attempts` (0 or the build fails).
    """
    notes = [targets.note("SB7-04"), scope.note("SB7-04")]
    gates: List[Dict[str, Any]] = []
    run_id = str(inp.get("run_id", ""))
    target = inp.get("target")
    if target not in TARGETS:
        raise RoutingError("target is not one of the four deposit targets")
    gates.append({"gate": "target", "passed": target == "clinvar_table"})
    if not gates[-1]["passed"]:
        # `genoarch_routing` builds a table draft for the ClinVar target only; the other three get a checklist from `build_checklists` (SB7-06),
        # never a data file.
        reason = (
            "not built at R1 under SB7-D1: see the archive checklists (SB7-06)"
            if targets.targets == "clinvar_only"
            else "this archive gets a checklist, never a data file (SB7-06)"
        )
        out = ext_output("SKIPPED", notes, package=None, gates=gates, target_note=reason)
        return {"output": out, "files": {}, "refusal_event": None}
    live = attestation_is_live(attestation, scope=scope.required_scope, on=on)
    gates.append({"gate": "attestation", "passed": live, "required_scope": scope.required_scope})
    if not live:
        return _stopped("DENIED", make_abstention("consent_missing", {"live_attestations": 0}), notes, gates, run_id, at)
    decision = gov_export_decision(gov_record, sharing_level=1 if scope.option == "level1" else 2, now=now)
    gates.append({"gate": "governance", "passed": gate_allows(decision), "verdict": decision["verdict"], "code": decision["code"]})
    if not gates[-1]["passed"]:
        return _stopped("DENIED", make_abstention("consent_missing", {"live_attestations": 1, "gate_stopped": 1}), notes, gates, run_id, at)
    if gov_projection is None:
        gates.append({"gate": "privacy", "passed": False, "verdict": None, "code": None})
        stop = ext_abstention(
            "privacy_input_missing",
            "The privacy check could not run because the governance projection of the case was not supplied.",
            "Supply the governance projection of the case, then build the package again.",
            "governance_projection",
        )
        return _stopped("ABSTAINED", stop, notes, gates, run_id, at)
    verdict = sf3_check(list(inp.get("items", [])), gov_projection, case_id=str(inp.get("case_id", "")), as_of=on.isoformat())
    gates.append({"gate": "privacy", "passed": verdict["verdict"] == "pass", "verdict": verdict["verdict"], "code": verdict["code"], "label": verdict["label"]})
    if verdict["verdict"] != "pass":
        code = verdict["code"] or "sf3_generalise"  # SB7 section 5: SF3 codes pass through; the name for a plain `generalise` is an IMP66 pick (UNVERIFIED)
        stop = ext_abstention(
            code,
            "The privacy check did not pass for this payload (verdict " + verdict["verdict"] + "), so no package was built.",
            "Generalise the payload or keep the case on the device, then build the package again.",
            "privacy_review",
        )
        return _stopped("ABSTAINED", stop, notes, gates, run_id, at)
    # The builder checks the scope name `repository_deposit` only (a proposed change is in PATCH_NOTES); the policy scope was checked above, so it is handed a
    # copy that carries the name it expects. The record in the store is not touched.
    builder_consent = {**dict(attestation if isinstance(attestation, Mapping) else attestation.model_dump(mode="json")), "scope": "repository_deposit"}
    with NoEgress() as guard:
        built = build_deposit_package({**inp, "consent": builder_consent, "signoffs": list(signoffs)}, on=on, template=template, gov_decision=decision)
    inner = built["output"]
    gates.append({"gate": "signoffs", "passed": inner["status"] == "ANSWERED"})
    gates.append({"gate": "build", "passed": inner["status"] == "ANSWERED", "egress_attempts": guard.attempts})
    flagged = bool(audit_flags(attestation_rows)) if attestation_rows else False
    if inner["status"] != "ANSWERED":
        out = ext_output(inner["status"], notes, abstention=inner["abstention"], package=None, held_back=inner.get("held_back", []), gates=gates)
        return {"output": out, "files": {}, "refusal_event": refusal_event(out, run_id=run_id, at=at)}
    out = ext_output("ANSWERED", notes, package=inner["package"], pins=inner["pins"], gates=gates, review_flag=flagged, egress_attempts=guard.attempts)
    return {"output": out, "files": built["files"], "refusal_event": None}


def package_validity(
    package: Mapping[str, Any],
    *,
    attestation: Any,
    signoffs: Sequence[Mapping[str, Any]],
    released_signoff_ids: Sequence[str],
    on: date,
    scope: ScopePolicy = DEFAULT_SCOPE,
) -> Dict[str, Any]:
    """Whether a built package is still valid on day `on` under the scope setting (SB7 section 7). Expiry or revocation of the attestation, or a
    withdrawn sign-off,
    gives `invalidated` and `download_blocked`. A package that says it was submitted is refused."""
    if not attestation_is_live(attestation, scope=scope.required_scope, on=on):
        if package.get("submitted") is not False:
            raise RoutingError("a package that says it was submitted is outside this module")
        return {"state": "invalidated", "reason": "attestation", "download_blocked": True}
    builder_view = {**dict(attestation if isinstance(attestation, Mapping) else attestation.model_dump(mode="json")), "scope": "repository_deposit"}
    return package_state(package, attestation=builder_view, signoffs=signoffs, released_signoff_ids=released_signoff_ids, on=on)


__all__ = ["GATE_ORDER", "NoEgress", "from_s17_signoff", "gated_deposit", "package_validity", "sf3_check"]
