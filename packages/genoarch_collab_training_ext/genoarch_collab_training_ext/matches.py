"""Matching leftovers of SL08 backlog task 15 (section 2.2 `MatchRecord`, section 4.7 inbound matches and the file for a node; owner decision D50).

What `genoarch_review` already holds (IMP48): the export ledger with its single-use action token and the `prepared_not_sent` to `user_says_sent` states. What
this
module adds: the file a person takes to a matchmaking node (`build_node_payload`), the import of a reply that the person pastes in (`MatchBook.import_matches`),
the triage states, and the reply draft. Built under D50's recommended default: the platform is not a node. It holds no token, calls no node, polls none and
answers no match; every outward step is a draft that a person carries out by hand (`ExtSettings.node_mode` has one value, `prepare_files_only`).

Only the names that SL08 section 3 gives for the matching service's message are used: `patient` with `id`, `contact` (`name`, `href`), `features`,
`genomicFeatures` and `test`, and a reply `results` with `score.patient` and `patient`. The shape of one element inside `features` and `genomicFeatures` is
UNVERIFIED (the matching service's text was not read): this module writes `{"id": "HP:..."}` and `{"gene": {"id": "SYMBOL"}}` and says so in the README. The
accepted service version is `VALIDATED_API_VERSIONS`; any other version is refused with a version message (SL08 section 7).

An import keeps a digest of the matched record's id, the counts of its features, the node's own score (with the note that it is not a probability) and the
`test` flag. It never keeps the contact name or link, a feature or a gene (SL08 4.8 N3: no gene, phenotype, label or note text outside the person's own screen).
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any, Literal, Optional

from genoarch_review import AuditChain, Outcome, Session, release_message
from genoarch_review.audit import AuditRejected
from genoarch_routing.matches import NODE_SCORE_NOTE
from genoarch_schema import sha256_hex
from pydantic import Field

from ._base import Hex64, Id, StrictModel, role_allowed
from .settings import DefaultLabel, ExtSettings
from .text import WORDING

__all__ = [
    "MATCH_CODES",
    "TRIAGE_MOVES",
    "TRIAGE_STATES",
    "VALIDATED_API_VERSIONS",
    "MatchBook",
    "MatchRecord",
    "build_node_payload",
    "parse_reply",
]

TRIAGE_STATES = ("new", "reviewing", "not_a_match", "follow_up", "closed")  # SL08 2.2 MatchRecord.triage
# SL08 2.2 lists the five states and no moves between them. These moves are this package's pick (UNVERIFIED as a requirement): a new match is looked at first,
# a decision can be reopened for a second look, and `closed` ends the record.
TRIAGE_MOVES: dict[str, tuple[str, ...]] = {
    "new": ("reviewing", "not_a_match"),
    "reviewing": ("not_a_match", "follow_up", "closed"),
    "follow_up": ("reviewing", "closed"),
    "not_a_match": ("reviewing", "closed"),
    "closed": (),
}
VALIDATED_API_VERSIONS = ("1.1",)  # SL08 section 3: "v1.1 marked latest". The v1.2 text (backlog 15) was not read, so 1.2 is refused.
MATCH_CODES = (
    "OK",
    "ROLE_NOT_ALLOWED",
    "SESSION_NOT_INTERACTIVE",
    "API_VERSION_NOT_VALIDATED",
    "REPLY_NOT_JSON",
    "REPLY_NO_RESULTS",
    "REPLY_BAD_RESULT",
    "BAD_NODE",
    "BAD_PAYLOAD",
    "UNKNOWN_MATCH",
    "ILLEGAL_TRIAGE_MOVE",
    "AUDIT_REFUSED",
)
_HPO = re.compile(r"^HP:\d{7}$")
_SYMBOL = re.compile(r"^[A-Za-z][A-Za-z0-9-]{0,24}$")  # the shape of a gene symbol, not a lookup (same pick as the panel module)
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
CONTACT_NAME_MAX = 120
# VER24-IMP81-011: the contact link is a `mailto:` or `https://` link with no space, quote, markup or backslash; the name is one line without markup.
_LINK = re.compile(r"(?:mailto:|https://)[^\s<>\"'`\\]{1,500}", re.I)


def _plain(value: str) -> bool:
    """True when no character is a control, format (zero-width, direction override) or unassigned character: nothing that hides text or breaks a line."""
    return not any(unicodedata.category(c).startswith("C") for c in value)


def _contact_ok(contact: object) -> bool:
    if not isinstance(contact, Mapping) or set(contact) != {"name", "href"} or not all(isinstance(v, str) and v.strip() for v in contact.values()):
        return False
    name, href = contact["name"].strip(), contact["href"].strip()
    return len(name) <= CONTACT_NAME_MAX and "<" not in name and ">" not in name and _plain(name) and _LINK.fullmatch(href) is not None and _plain(href)
_MAX_RESULTS = 200  # a pasted reply larger than this is refused (this package's pick, UNVERIFIED)


class MatchRecord(StrictModel):
    """One imported match (SL08 2.2 `MatchRecord`: id, export_id?, node, payload_sha256, imported_by, triage).

    Added by this package: `at`, `patient_ref_digest` (a digest of the matched record's id, for duplicate detection; the id itself is not kept), the feature
    counts,
    the node's own `node_score` and the `test` flag. The contact of the other submitter is never stored.
    """

    match_id: Id
    export_id: Optional[Id] = None
    node: Id
    payload_sha256: Hex64
    imported_by: Id
    triage: Literal["new", "reviewing", "not_a_match", "follow_up", "closed"] = "new"
    at: str
    patient_ref_digest: Hex64
    feature_count: int = Field(ge=0)
    genomic_feature_count: int = Field(ge=0)
    node_score: Optional[float] = None
    node_score_note: str = NODE_SCORE_NOTE
    test: Optional[bool] = None


def _refuse(code: str, message: str) -> Outcome:
    return Outcome(False, code, message)


def parse_reply(text: str) -> tuple[list[dict[str, Any]], Optional[Outcome]]:
    """Read a pasted reply: (items, None) or ([], a refusal). An item is `{payload_sha256, patient_ref_digest, feature_count, genomic_feature_count,
    node_score, test}`.

    The refusal names the rule and never the offending text. No contact, feature or gene leaves this function.
    """
    try:
        body = json.loads(text)
    except (TypeError, ValueError, RecursionError):  # RecursionError: a valid but absurdly deep nest of arrays
        return [], _refuse("REPLY_NOT_JSON", "The pasted reply is not JSON, so it was not read.")
    results = body.get("results") if isinstance(body, dict) else None
    if not isinstance(results, list) or not results or len(results) > _MAX_RESULTS:
        return [], _refuse("REPLY_NO_RESULTS", "The pasted reply has no results list of a size this package reads.")
    items: list[dict[str, Any]] = []
    for result in results:
        patient = result.get("patient") if isinstance(result, dict) else None
        pid = patient.get("id") if isinstance(patient, dict) else None
        if not isinstance(pid, str) or not pid:
            return [], _refuse("REPLY_BAD_RESULT", "A result has no patient with an id, so the reply was not read.")
        features = patient.get("features", [])
        genomic = patient.get("genomicFeatures", [])
        score = result.get("score")
        value = score.get("patient") if isinstance(score, dict) else None
        if (
            not isinstance(features, list)
            or not isinstance(genomic, list)
            or (value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))))
        ):
            return [], _refuse("REPLY_BAD_RESULT", "A result has a features list, a genomic feature list or a score of the wrong kind.")
        test = patient.get("test")
        try:
            payload_digest = sha256_hex(result)
        except (ValueError, RecursionError):  # a number that is not finite (NaN, Infinity, 1e999) or nesting deeper than the canonical form allows
            return [], _refuse("REPLY_BAD_RESULT", "A result holds a number that is not finite or is nested too deeply, so the reply was not read.")
        items.append(
            {
                "payload_sha256": payload_digest,
                "patient_ref_digest": sha256_hex({"patient_id": pid}),
                "feature_count": len(features),
                "genomic_feature_count": len(genomic),
                "node_score": None if value is None else float(value),
                "test": test if isinstance(test, bool) else None,
            }
        )
    return items, None


class MatchBook:
    """Imported matches of one workspace, with triage. Append-only audit rows (`match.import`, `match.triage`) carry ids, hashes and counts only."""

    def __init__(self, *, audit: AuditChain, case_id: str, settings: ExtSettings = ExtSettings()) -> None:
        self._audit = audit
        self._case = case_id
        self._settings = settings
        self._records: dict[str, MatchRecord] = {}

    @property
    def labels(self) -> tuple[DefaultLabel, ...]:
        """The `DEFAULT_ASSUMED` label of the choice behind this module: the platform is not a node (D50)."""
        return self._settings.labels("D50")

    def records(self) -> tuple[MatchRecord, ...]:
        return tuple(self._records[k] for k in sorted(self._records))

    def get(self, match_id: str) -> Optional[MatchRecord]:
        return self._records.get(match_id)

    def _gate(self, role: str, session: Session) -> Optional[Outcome]:
        if not role_allowed("match_import_triage_panels", role):
            return _refuse("ROLE_NOT_ALLOWED", "This role may not import or triage matches.")
        if not session.interactive:
            return _refuse("SESSION_NOT_INTERACTIVE", "Importing and triaging are human actions; an API key or automation cannot do them.")
        return None

    def import_matches(
        self, text: str, *, node: str, api_version: str, imported_by: str, role: str, session: Session, at: str, export_id: Optional[str] = None
    ) -> Outcome:
        """Parse a reply that the person pasted in and store one record per new result (a repeat of a result already held is counted, not stored again)."""
        refusal = self._gate(role, session)
        if refusal is not None:
            return refusal
        if api_version not in VALIDATED_API_VERSIONS:
            return _refuse(
                "API_VERSION_NOT_VALIDATED",
                "This service version is newer or different from the one this package was checked against ("
                + ", ".join(VALIDATED_API_VERSIONS)
                + "). It was not read.",
            )
        if not _ID.match(node) or (export_id is not None and not _ID.match(export_id)):
            return _refuse("BAD_NODE", "The node or export id is not in the allowed form.")
        items, bad = parse_reply(text)
        if bad is not None:
            return bad
        fresh: list[MatchRecord] = []
        seen = {r.payload_sha256 for r in self._records.values()}
        for item in items:
            if item["payload_sha256"] in seen:
                continue
            seen.add(item["payload_sha256"])
            fresh.append(MatchRecord(match_id="match_" + item["payload_sha256"][:12], export_id=export_id, node=node, imported_by=imported_by, at=at, **item))
        try:
            self._audit.append(
                "match.import",
                actor=imported_by,
                case_id=self._case,
                at=at,
                detail={
                    "node": node,
                    "n_new": len(fresh),
                    "n_repeat": len(items) - len(fresh),
                    "batch_sha256": sha256_hex([i["payload_sha256"] for i in items]),
                },
            )
        except (AuditRejected, ValueError):
            return _refuse("AUDIT_REFUSED", "The audit row was refused (an id or a time is not in the allowed form), so nothing was stored.")
        for record in fresh:
            self._records[record.match_id] = record
        return Outcome(True, "OK", f"Imported {len(fresh)} new and {len(items) - len(fresh)} repeated. Nothing was sent or answered.", record=tuple(fresh))

    def triage(self, match_id: str, to: str, *, actor: str, role: str, session: Session, at: str) -> Outcome:
        """Move one match to a new triage state along `TRIAGE_MOVES`. Triage is an action, not evidence: it changes no computed field."""
        refusal = self._gate(role, session)
        if refusal is not None:
            return refusal
        record = self._records.get(match_id)
        if record is None:
            return _refuse("UNKNOWN_MATCH", "No such match.")
        if to not in TRIAGE_MOVES.get(record.triage, ()):
            return _refuse("ILLEGAL_TRIAGE_MOVE", f"A match in state {record.triage} cannot move to the requested state.")
        try:
            self._audit.append(
                "match.triage", actor=actor, case_id=self._case, at=at, detail={"match_id": match_id, "from_state": record.triage, "to_state": to}
            )
        except (AuditRejected, ValueError):
            return _refuse("AUDIT_REFUSED", "The audit row was refused, so the state was not changed.")
        updated = record.model_copy(update={"triage": to})
        self._records[match_id] = updated
        return Outcome(True, "OK", "Triage state recorded.", record=updated)

    def reply_draft(self, match_id: str) -> Outcome:
        """A reply draft for the person to copy (SL08 4.7: replies are drafts, never sent by the platform). It names the match and the node and nothing else."""
        record = self._records.get(match_id)
        if record is None:
            return _refuse("UNKNOWN_MATCH", "No such match.")
        text = f"{WORDING['node.reply_draft'].text}\n\nDraft reply to match {record.match_id} from {record.node}:\n\n[your text here]\n"
        return Outcome(True, "OK", "Draft prepared. Nothing was sent.", record=text)


def build_node_payload(
    *, case_ref: str, hpo_ids: Sequence[str], gene_symbols: Sequence[str], contact: Mapping[str, str], node: str, settings: ExtSettings = ExtSettings()
) -> Outcome:
    """The file a person takes to a node: the SL08 section 3 `patient` fields with `test` always true, the notices and the release sentence.

    `contact` is the submitter's own, typed for this one export (SL08 4.7): both `name` (one line, no markup) and `href` (a `mailto:` or `https://`
    link) must be given and nothing here stores them. The payload
    goes to
    `genoarch_review.ExportLedger.prepare` (kind `node_file`, destination `third_party_node`) for the action token and the `prepared_not_sent` record; this
    function only builds and checks it. `record` of the Outcome is `{payload, what_leaves, notices}`.
    """
    if settings.node_mode != "prepare_files_only":
        return _refuse("BAD_PAYLOAD", "Only file preparation exists in this package.")
    if not _ID.match(node) or not _ID.match(case_ref):
        return _refuse("BAD_NODE", "The node id or the case reference is not in the allowed form.")
    if not hpo_ids and not gene_symbols:
        return _refuse("BAD_PAYLOAD", "The file needs at least one HPO term or one gene symbol.")
    if not all(isinstance(h, str) and _HPO.match(h) for h in hpo_ids) or not all(isinstance(g, str) and _SYMBOL.match(g) for g in gene_symbols):
        return _refuse("BAD_PAYLOAD", "A term or a symbol is not in the allowed form (HP: and seven digits; letters, digits, hyphen).")
    if not _contact_ok(contact):
        return _refuse(
            "BAD_PAYLOAD", "The contact is the submitter's own: give a one-line name and a link that starts with https:// or mailto:, typed for this export."
        )
    payload = {
        "patient": {
            "id": case_ref,
            "contact": {"name": contact["name"].strip(), "href": contact["href"].strip()},
            "features": [{"id": h} for h in sorted(set(hpo_ids))],
            "genomicFeatures": [{"gene": {"id": g}} for g in sorted(set(gene_symbols))],
            "test": True,
        }
    }
    what_leaves = {
        "node": node,
        "feature_count": len(payload["patient"]["features"]),
        "genomic_feature_count": len(payload["patient"]["genomicFeatures"]),
        "contact_included": True,
        "test": True,
        "payload_sha256": sha256_hex(payload),
    }
    notices = [WORDING["node.notice"].text, WORDING["node.contact"].text, WORDING["node.not_sent"].text, release_message(node)]
    return Outcome(True, "OK", "The file was prepared. Nothing was sent.", record={"payload": payload, "what_leaves": what_leaves, "notices": notices})
