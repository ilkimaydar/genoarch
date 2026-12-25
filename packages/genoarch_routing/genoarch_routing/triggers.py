"""Step 8h: the reanalysis trigger registry (SB7 section 4 8h, tasks SB7-16, SB7-17 (the pure comparator), SB7-19 and the tests of SB7-20).

A log of what could change an answer, what fired, and a ranked list of proposed re-runs. Nothing starts by itself: a proposal is a suggestion with a
state (`open`, `accepted`, `declined`, `expired`) that a person changes. Event ids are a hash of kind, source key and case, so a re-ingested event is
ignored (idempotent). A consent withdrawal or expiry disarms a case: later events are not logged and its open proposals expire.

NOT BUILT: the event sources (phenotype, pedigree, assay, method and report-age feeds, SB7-16, they need S16, S19 and SF6 packages), the Crossref
retraction check (SB7-18, LICENCE; the event model only enforces the DOI-and-flag-only rule of check H8).

The trigger classes and the restart stages for report age, phenotype update and reported variants come from SB7 section 4 8h and the S19 snapshot beside
it. The restart stage for pedigree change, assay result, retraction and user reminder is an IMP29 pick (UNVERIFIED), as SB7 says "the rest are my pick".
"""

from __future__ import annotations

import datetime as _dt
import hashlib
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .common import RoutingError, envelope, make_abstention, seal

KINDS = (
    "release_pin",
    "reclassification",
    "phenotype_update",
    "pedigree_change",
    "assay_result_added",
    "method_version",
    "retraction_or_correction",
    "report_age",
    "user_reminder",
)
SCOPES = ("case", "gene", "variant")
CLASS = {
    "reclassification": 1,
    "retraction_or_correction": 1,
    "release_pin": 2,
    "phenotype_update": 3,
    "pedigree_change": 3,
    "assay_result_added": 3,
    "method_version": 4,
    "report_age": 5,
    "user_reminder": 5,
}  # SB7 section 4 8h: 1 reclassification or retraction, 2 release with a dirty set, 3 new case data, 4 method version, 5 report age or reminder
S19_RESTART = {"ELAPSED_OVER_1Y": "S03", "PHENOTYPE_UPDATED_SINCE_TEST": "S01", "VARIANTS_REPORTED": "S04"}  # S19 snapshot beside SB7 (2026-12-23)
RESTART_MAP = {
    "phenotype_update": S19_RESTART["PHENOTYPE_UPDATED_SINCE_TEST"],
    "report_age": S19_RESTART["ELAPSED_OVER_1Y"],
    "reclassification": S19_RESTART["VARIANTS_REPORTED"],
    "pedigree_change": "S03",  # IMP29 pick
    "assay_result_added": "S03",  # IMP29 pick
    "retraction_or_correction": "S04",  # IMP29 pick
    "user_reminder": "S03",  # IMP29 pick
}
PROPOSAL_STATES = ("open", "accepted", "declined", "expired")
RETRACTION_SOURCE_KEYS = ("doi", "flag", "key")  # check H8: a retraction or correction event keeps the DOI and the flag only
CONSENT_KINDS = ("withdrawn", "expired", "attested")


def event_id(kind: str, key: str, case_id: str) -> str:
    """`ev_` plus the first 16 hex characters of SHA-256 over `kind|key|case_id` (SB7 section 4 8h; check H1)."""
    return "ev_" + hashlib.sha256((kind + "|" + key + "|" + case_id).encode("utf-8")).hexdigest()[:16]


def make_event(kind: str, case_id: str, observed_on: str, scope: str, source: Mapping[str, Any]) -> Dict[str, Any]:
    """Build a validated trigger event with its id computed from kind, source key and case."""
    event = {
        "event_id": event_id(kind, str(source.get("key", "")), case_id),
        "kind": kind,
        "case_id": case_id,
        "observed_on": observed_on,
        "scope": scope,
        "source": dict(source),
    }
    validate_event(event)
    return event


def _day(value: Any) -> _dt.date:
    try:
        return _dt.date.fromisoformat(str(value))
    except ValueError:
        raise RoutingError("a date is not an ISO date") from None


def validate_event(event: Mapping[str, Any]) -> None:
    """Raise `RoutingError` when an event breaks a rule: closed kind and scope, an ISO date, an id that equals the hash, and the source rules."""
    if event.get("kind") not in KINDS or event.get("scope") not in SCOPES:
        raise RoutingError("an event has a kind or scope outside the closed lists")
    _day(event.get("observed_on"))
    source = event.get("source")
    if not isinstance(source, Mapping) or not isinstance(source.get("key"), str) or not source["key"]:
        raise RoutingError("an event source needs a key")
    if event.get("event_id") != event_id(event["kind"], source["key"], str(event.get("case_id", ""))):
        raise RoutingError("an event id is not the hash of its kind, source key and case")
    if event["kind"] == "retraction_or_correction" and not set(source) <= set(RETRACTION_SOURCE_KEYS):
        raise RoutingError("a retraction or correction event keeps the DOI and the flag only")
    if event["kind"] == "release_pin" and not (source.get("dirty_stages") and isinstance(source["dirty_stages"], list)):
        raise RoutingError("a release event names the stages it makes dirty")
    if event["kind"] == "method_version" and not source.get("stage"):
        raise RoutingError("a method version event names its stage")


def _disarmed(case_id: str, on: _dt.date, consent_events: Sequence[Mapping[str, Any]]) -> bool:
    """True when the last consent event strictly before day `on` is a withdrawal or expiry (an event on the withdrawal day is still accepted)."""
    state = False
    for item in sorted((c for c in consent_events if c["case_id"] == case_id), key=lambda c: c["on"]):
        if item["kind"] not in CONSENT_KINDS:
            raise RoutingError("a consent event kind is not in the closed list")
        if _day(item["on"]) < on:
            state = item["kind"] in ("withdrawn", "expired")
    return state


def ingest(events: Sequence[Mapping[str, Any]], consent_events: Sequence[Mapping[str, Any]] = ()) -> Tuple[List[Mapping[str, Any]], int, int]:
    """Log events in arrival order. Returns `(logged, duplicates_ignored, ignored_after_disarm)`. A consent event beats a queued event (SB7 section 7)."""
    seen = set()
    logged: List[Mapping[str, Any]] = []
    duplicates = ignored = 0
    for event in events:
        validate_event(event)
        if _disarmed(event["case_id"], _day(event["observed_on"]), consent_events):
            ignored += 1
        elif event["event_id"] in seen:
            duplicates += 1
        else:
            seen.add(event["event_id"])
            logged.append(event)
    return logged, duplicates, ignored


def restart_stage(event: Mapping[str, Any]) -> str:
    """The earliest stage to restart at: a release names its dirty stages (the smallest), a method version names its stage, the rest follow `RESTART_MAP`."""
    if event["kind"] == "release_pin":
        return min(event["source"]["dirty_stages"])
    if event["kind"] == "method_version":
        return event["source"]["stage"]
    return RESTART_MAP[event["kind"]]


def rank_proposals(events: Sequence[Mapping[str, Any]], as_of: str) -> List[Dict[str, Any]]:
    """One proposal per case with events observed on or before `as_of`, ranked by trigger class, then the oldest event of that class, then case id.

    The restart stage is the earliest of the case's events. Every proposal is `open`; nothing runs.
    """
    limit = _day(as_of)
    by_case: Dict[str, List[Mapping[str, Any]]] = {}
    for event in events:
        if _day(event["observed_on"]) <= limit:
            by_case.setdefault(event["case_id"], []).append(event)
    rows = []
    for case_id, items in by_case.items():
        best = min(CLASS[e["kind"]] for e in items)
        oldest = min(e["observed_on"] for e in items if CLASS[e["kind"]] == best)
        rows.append((best, oldest, case_id, min(restart_stage(e) for e in items)))
    rows.sort()
    return [
        {"proposal_id": "pr_" + str(i + 1), "case_id": case, "rank": i + 1, "restart_stage": stage, "class": cls, "state": "open"}
        for i, (cls, _oldest, case, stage) in enumerate(rows)
    ]


def weekly_digest(events: Sequence[Mapping[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """One digest entry per case and ISO week listing the kinds of the events logged that week (SB7: notices batch into one digest per ISO week)."""
    weeks: Dict[str, Dict[str, List[str]]] = {}
    for event in sorted(events, key=lambda e: e["observed_on"]):
        year, week, _ = _day(event["observed_on"]).isocalendar()
        weeks.setdefault(event["case_id"], {}).setdefault(str(year) + "-W" + format(week, "02d"), []).append(event["kind"])
    return {case: [{"iso_week": w, "event_kinds": kinds} for w, kinds in sorted(by_week.items())] for case, by_week in sorted(weeks.items())}


def after_withdrawal(logged: Sequence[Mapping[str, Any]], consent_events: Sequence[Mapping[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """For each withdrawn or expired case: disarmed, and whether an open proposal existed on the withdrawal day (it expires) or none did (check H6)."""
    out: Dict[str, Dict[str, Any]] = {}
    for item in sorted(consent_events, key=lambda c: c["on"]):
        if item["kind"] in ("withdrawn", "expired"):
            had_open = any(p["case_id"] == item["case_id"] for p in rank_proposals(logged, item["on"]))
            out[item["case_id"]] = {"armed": False, "proposal_state": "expired" if had_open else "none", "reason": "consent_withdrawn"}
    return out


def request_log_clean(request_log: Sequence[Mapping[str, Any]], case_ids: Sequence[str]) -> bool:
    """True when no request target holds a genomic variant string or a case id (check H7: the monitor sends neither to any service)."""
    return all(":g." not in str(r.get("target", "")) and not any(c in str(r.get("target", "")) for c in case_ids) for r in request_log)


def arm_check(case_id: str, baseline: Mapping[str, str], consent_events: Sequence[Mapping[str, Any]], on: str) -> Optional[Dict[str, Any]]:
    """The two refusals before triggers can be armed for a case: no earlier run (ABSTAINED `no_baseline_run`) or a withdrawn consent (DENIED).

    Returns the sealed refusal output, or None when the case may be armed. A consent event beats every queued event.
    """
    if _disarmed(case_id, _day(on) + _dt.timedelta(days=1), consent_events):
        return seal(envelope("DENIED", abstention=make_abstention("consent_withdrawn"), proposals=[]))
    if not baseline.get(case_id):
        return seal(envelope("ABSTAINED", abstention=make_abstention("no_baseline_run"), proposals=[]))
    return None


def detect_reclassifications(
    signed: Mapping[str, str], table_from: Mapping[str, str], table_to: Mapping[str, str], *, case_id: str, observed_on: str, from_pin: int, to_pin: int
) -> List[Dict[str, Any]]:
    """The local reclassification monitor (SB7-17, pure part): signed or reported variants whose label differs between two ClinVar pins.

    `signed` holds the variants as the person keyed them (the key stays on the device); `table_from` and `table_to` map a variant to the label in each
    pinned release. A variant missing from either table is not compared. Returns reclassification events, one per changed variant.
    """
    events = []
    for variant in sorted(signed):
        if variant in table_from and variant in table_to and table_from[variant] != table_to[variant]:
            key = variant + ":" + str(from_pin) + ">" + str(to_pin)
            events.append(make_event("reclassification", case_id, observed_on, "variant", {"from_pin": from_pin, "to_pin": to_pin, "key": key}))
    return events


def input_changes(events: Sequence[Mapping[str, Any]]) -> List[str]:
    """The non-release changes for `ReleaseDeltaReport.input_changes` (SB7 section 2): the sorted kinds of logged events that are not releases."""
    return sorted({e["kind"] for e in events if e["kind"] != "release_pin"})


def run_triggers(inp: Mapping[str, Any], *, pins: Sequence[Mapping[str, Any]] = ()) -> Dict[str, Any]:
    """Ingest the events, rank the proposals as of `rank_as_of`, build the weekly digest and the after-withdrawal record. Returns a sealed output.

    A registry without any baseline run abstains with `no_baseline_run`. Cases without a baseline are listed in `cases_without_baseline` and their
    events are not logged.
    """
    baseline = inp.get("baseline") or {}
    if not baseline:
        return seal(envelope("ABSTAINED", abstention=make_abstention("no_baseline_run"), proposals=[]))
    consent = list(inp.get("consent_events", []))
    armed_events = [e for e in inp["events"] if baseline.get(e["case_id"])]
    skipped = sorted({e["case_id"] for e in inp["events"] if not baseline.get(e["case_id"])})
    logged, duplicates, ignored = ingest(armed_events, consent)
    as_of = inp["rank_as_of"]
    out = envelope(
        "ANSWERED",
        pins=pins,
        log_counts={"logged": len(logged), "duplicates_ignored": duplicates, "ignored_after_disarm": ignored},
        proposals_as_of=as_of,
        proposals=rank_proposals(logged, as_of),
        digest=weekly_digest(logged),
        after_withdrawal=after_withdrawal(logged, consent),
        cases_without_baseline=skipped,
    )
    return seal(out)
