"""Wording and query audit (task B13, spec 8 test T5, spec 12; review findings VER16-06 of IMP46 and the same class in VER16-05 and VER16-19).

Three small tools, none of them the production guard (A9 review pending, as for the R12 texts):

* `QueryAuditTransport` wraps a connectors transport and records every request that passes through it; `audit_requests` then checks the record against the
  closed key list of the spec (a gene symbol term, numeric ids, one allowed host, no body) and against the local values that must never leave (case id,
  variants).
* `lint_strict` is the R12 stand-in lint run after Unicode normalisation and zero-width stripping, with more phrase families. VER16-19 found advice forms that
  the lint of IMP45 misses; the lint of the R12 landscape package was not probed for them in that review, so the gain here is shown on constructed positives
  only. It is a phrase list and not a clinical-claim detector.
* `safe_label` keeps a free-text disease label from being copied into a fixed sentence when the label trips `lint_strict` (VER16-05, VER16-06): the
  identifier is used instead. Whether the owner wants echoed text marked, relaxed or refused is an open decision (the owner-register row OWN05-102 holds
  the question; the review names it); this is the cautious default, labelled DEFAULT_ASSUMED with that note."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable, Optional, Sequence

from genoarch_connectors import Transport
from genoarch_connectors.wire import Request, Response
from genoarch_landscape import templates
from genoarch_landscape.vocab import RUO

from .defaults import DEFAULT_ASSUMED

ALLOWED_HOSTS = ("eutils.ncbi.nlm.nih.gov",)  # spec section 3: ClinVar and PubMed E-utilities (the only hosts this package's fetch reaches)
_TERM = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}\[gene\]$")
_IDS = re.compile(r"^[0-9]+(,[0-9]+)*$")
ECHO_GUARD_LABEL = {
    "label": DEFAULT_ASSUMED,
    "decision_id": "none registered (open question of VER16-05 and VER16-06)",
    "setting": "free-text labels in fixed sentences",
    "value": "use the identifier when the label trips lint_strict",
}


class QueryAuditTransport:
    """Forwards every request to the wrapped transport and keeps the requests (method, host, parameters, body flag) for `audit_requests`."""

    def __init__(self, inner: Transport) -> None:
        self._inner = inner
        self.log: list[dict[str, Any]] = []

    def send(self, request: Request) -> Response:
        host = request.url.split("/")[2]
        self.log.append({"method": request.method, "host": host, "params": [(k, v) for k, v in request.params], "has_body": request.body is not None})
        return self._inner.send(request)


def audit_requests(log: Sequence[dict[str, Any]], local_values: Iterable[str], allowed_hosts: Sequence[str] = ALLOWED_HOSTS) -> list[str]:
    """Closed finding codes for a request log; an empty list means every request stayed inside the closed key list. Findings carry no request text."""
    local = [v.casefold() for v in local_values if v]
    findings: list[str] = []
    for entry in log:
        params = dict(entry["params"])
        if entry["host"] not in allowed_hosts:
            findings.append("host_not_allowed")
        if entry["has_body"] or entry["method"] != "GET":
            findings.append("body_or_method")
        if "term" in params and not _TERM.match(params["term"]):
            findings.append("term_shape")
        if "id" in params and not _IDS.match(params["id"]):
            findings.append("id_shape")
        if any(value in v.casefold() for v in params.values() for value in local):
            findings.append("local_value_in_request")
    return findings


# ----- stricter stand-in lint -------------------------------------------------------------------------------------------------------------------
_EXTRA = {
    "directive_verb": re.compile(r"\b(?:take|takes|start|stop|give|given|administer|inject|apply|prescribe|prescribed|swallow)\b", re.I),
    "treat_word": re.compile(r"\b(?:treat|treats|treated|treating|treatment|treatments|cure|cures|remedy)\b", re.I),
    "schedule_word": re.compile(r"\b(?:daily|twice|weekly|hourly|nightly|per day|a day)\b", re.I),
    "dose_digits": re.compile(r"[0-9]\s?(?:mg|mcg|ug|µg|g|ml|iu|kg|units?|tablets?|capsules?|drops?)\b", re.I),
    "link_or_address": re.compile(r"(?:https?://|www\.|\S@\S)", re.I),
}
MAX_LABEL_CHARS = 160


def normalise_for_lint(text: str) -> str:
    """NFKC, zero-width and other format characters removed, case folded, white space collapsed (a Unicode trick can hide a phrase)."""
    folded = unicodedata.normalize("NFKC", text)
    folded = "".join(ch for ch in folded if unicodedata.category(ch) != "Cf")
    return re.sub(r"\s+", " ", folded.casefold()).strip()


def lint_strict(text: str) -> list[str]:
    """Rule ids found in `text` after normalisation: the eight R12 families plus the extra ones above, without the R12 negation allowance (a label is
    never a negation)."""
    clean = normalise_for_lint(text)
    hits = [rule for rule, pattern in templates._FORBIDDEN.items() if pattern.search(clean)]  # noqa: SLF001 - the R12 phrase list, reused rather than copied
    hits += [rule for rule, pattern in _EXTRA.items() if pattern.search(clean)]
    return sorted(set(hits))


def safe_label(label: Optional[str], disease_id: str) -> tuple[str, bool]:
    """(text to show, replaced). A missing, over-long or flagged label is replaced by the identifier, which has a closed form."""
    if not label or len(label) > MAX_LABEL_CHARS or lint_strict(label):
        return disease_id, True
    return label, False


# ----- scan of the text this package emits ------------------------------------------------------------------------------------------------------
_SCAN = re.compile(r"\b(?:diagnos\w*|treatment|treatments|dose|doses|dosing|dosage|patient-ready|clinical|clinically|safe|safely)\b", re.I)


def scan_emitted(texts: Iterable[str]) -> list[str]:
    """Words of the R13 scope list (diagnosis, treatment, dose, patient-ready, clinical, safe) found in `texts`, after the research-use-only sentence is
    removed."""
    found = []
    for text in texts:
        found += [m.group(0).casefold() for m in _SCAN.finditer(text.replace(RUO, ""))]
    return sorted(set(found))
