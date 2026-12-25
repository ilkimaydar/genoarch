"""15j (trial-record normalisation) and 15k (prior-trial outcome and stop-reason mining), SB13 sections 4.4 and 4.5, plus the shared per-trial fetch cache.

15j finds registry records that name the gene but list a generic condition; 15k lists the stopped ones with the sponsor's stated reason and a class, where
`unknown` is a class. Both read the one pinned S15 snapshot and send nothing. Only allow-listed fields of a record are kept (`shims.SnapshotRecord`), so an
investigator name, contact, site, arm, eligibility or outcome text can never reach a block. The match rules and the stop lexicon are the spec author's
picks (SB13 sections 4.4 and 4.5): they illustrate the method and are untested on real records until the reviewer gold sets exist. A stop class is the
sponsor's stated reason sorted into a list; it is never a verdict on a drug. Research use only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Optional

from . import vocab as V
from .contract import S15jOutput, S15kOutput, finish
from .messages import abstention
from .shared import base, build_outbound, item_key, measured, mentions_variant, norm_text, quoted
from .shims import CaseView, SnapshotRecord, TrialSnapshot, Upstream, computable

STATUS_MAP = {
    "NOT_YET_RECRUITING": "not_yet_recruiting", "RECRUITING": "recruiting", "ENROLLING_BY_INVITATION": "enrolling_by_invitation",
    "ACTIVE_NOT_RECRUITING": "active_not_recruiting", "COMPLETED": "completed", "SUSPENDED": "suspended", "TERMINATED": "terminated",
    "WITHDRAWN": "withdrawn", "UNKNOWN": "unknown",
}  # fmt: skip
TYPE_MAP = {"INTERVENTIONAL": "interventional", "OBSERVATIONAL": "observational", "EXPANDED_ACCESS": "expanded_access"}
INTERVENTION_MAP = {"DRUG": "drug", "BIOLOGICAL": "biological", "GENETIC": "genetic", "DEVICE": "device", "PROCEDURE": "procedure", "BEHAVIORAL": "behavioral"}
_DATE = re.compile(r"^\d{4}-\d{2}(?:-\d{2})?$")
HIDDEN_TITLE = "Title withheld because it contains a variant string"


@dataclass(frozen=True)
class StopRule:
    rule_id: str
    stop_class: str
    pattern: str


@dataclass(frozen=True)
class Lexicons:
    """Reviewer-owned lexicons for 15j and 15k. The values are the spec author's picks (SB13 sections 4.4 and 4.5), not published lists; a second-author
    gold set must test them before any release (SB13-12). Inject a different instance to change them."""

    generic_conditions: tuple[str, ...] = (
        "genetic disease", "genetic diseases", "genetic disorder", "genetic disorders", "rare disease", "rare diseases", "inherited disease",
    )  # fmt: skip
    n_of_1_terms: tuple[str, ...] = (
        "n-of-1", "n=1", "n of 1", "single patient", "single-patient", "individualized", "individualised", "personalized", "personalised", "patient-specific",
    )  # fmt: skip
    stop_rules: tuple[StopRule, ...] = field(default_factory=lambda: (
        StopRule("SR-A1", "safety", r"\b(?:safety|adverse event|adverse events|toxicit\w*|side effects?)\b"),
        StopRule("SR-B1", "efficacy", r"\b(?:futility|lack of efficacy|no efficacy|insufficient efficacy|ineffective|lack of benefit)\b"),
        StopRule("SR-C1", "enrollment",
            r"\b(?:low enrol\w*|slow enrol\w*|slow accrual|poor accrual|low accrual|slow recruitment|poor recruitment|recruitment|no participants)\b"),
        StopRule("SR-D1", "business", r"\b(?:sponsor decision|business|strategic|funding|financial|portfolio|commercial|company decision)\b"),
    ))  # fmt: skip
    short_symbol_max_len: int = 2
    stale_active_statuses: tuple[str, ...] = ("not_yet_recruiting", "recruiting", "enrolling_by_invitation", "active_not_recruiting")


DEFAULT_LEXICONS = Lexicons()
_UNVERIFIED_J = [
    "UNVERIFIED:ctgov_endpoint:first_posted_field_name_and_rate_limit",
    "UNVERIFIED:match_rules:no gold set yet",
    "UNVERIFIED:open_targets_precedence:not used",
]
_UNVERIFIED_K = ["UNVERIFIED:ctgov_endpoint:stop reason field name seen in the wrapper record on 2026-12-23", "UNVERIFIED:stop_rules:no gold set yet"]


def _generic_norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.casefold()).strip()


def has_symbol(text: str, symbol: str) -> bool:
    """Whole-token, case-sensitive match, so GENE_A does not match GENE_AX."""
    return re.search(r"(?<![A-Za-z0-9_])" + re.escape(symbol) + r"(?![A-Za-z0-9_])", text) is not None


def _title(record: SnapshotRecord) -> str:
    return record.brief_title or record.title or ""


def match_record(record: SnapshotRecord, case: CaseView, lex: Lexicons, s21_ids: set[str]) -> Optional[dict]:
    """The match basis, class and rule id for one record, or None when it does not match. The gene is a whole case-sensitive token; in the title of an
    interventional record the match is `high`; in another study type's title, or only in the summary, `medium`; a disease term or an S21 listing alone is
    `low`; symbols of `short_symbol_max_len` characters or fewer match the title only (SB13 section 4.4, item 2)."""
    title = _title(record)
    summary = (record.brief_summary or "") + " " + (record.detailed_description or "")
    basis: list[str] = []
    for symbol in [g.hgnc for g in case.genes] + list(case.gene_synonyms):
        short = len(symbol) <= lex.short_symbol_max_len
        if has_symbol(title, symbol):
            basis.append("gene_in_title")
        elif not short and has_symbol(summary, symbol):
            basis.append("gene_in_summary")
    terms = {_generic_norm(t) for t in [case.disease.label, *case.disease_synonyms]}
    if any(_generic_norm(c) in terms for c in record.conditions):
        basis.append("condition_term")
    if record.nct_id in s21_ids:
        basis.append("listed_by_s21")
    ordered = sorted(set(basis), key=V.MATCH_BASIS.index)
    if not ordered:
        return None
    study_type = TYPE_MAP.get(record.study_type or "", "other")
    if "gene_in_title" in ordered and study_type == "interventional":
        return {"basis": ordered, "confidence": "high", "rule_id": "M-HIGH-1"}
    if "gene_in_title" in ordered or "gene_in_summary" in ordered:
        return {"basis": ordered, "confidence": "medium", "rule_id": "M-MED-1"}
    return {"basis": ordered, "confidence": "low", "rule_id": "M-LOW-1"}


def n_of_1_flag(record: SnapshotRecord, lex: Lexicons) -> str:
    """Individualised-trial flag: enrollment of one, a title term, or both."""
    one = record.enrollment == 1
    title = _generic_norm(_title(record))
    term = any(t in title for t in lex.n_of_1_terms)
    return "both" if one and term else "enrollment_one" if one else "title_term" if term else "none"


def _trial_row(record: SnapshotRecord, match: dict, case: CaseView, lex: Lexicons, snapshot: TrialSnapshot, hide_variant: bool) -> dict:
    nct = record.nct_id
    retrieved = snapshot.retrieved_at.isoformat().replace("+00:00", "Z")
    title = _title(record)
    full_text = title + " " + (record.brief_summary or "")
    stated = bool(case.variant_normalised and case.variant_normalised in full_text)
    variant = "withheld" if hide_variant else ("stated" if stated else "not_stated")
    if hide_variant and mentions_variant(title):
        title_q = quoted(HIDDEN_TITLE, "udp:redaction", retrieved)
    else:
        title_q = quoted(title, f"clinicaltrials.gov:{nct}#title", retrieved)
    status = STATUS_MAP.get(record.status or "", "other")
    conditions = [_generic_norm(c) for c in record.conditions]
    generic = bool(conditions) and all(c in lex.generic_conditions for c in conditions)
    done = record.completion_date or record.primary_completion_date
    flags = ["status_may_be_stale"] if status in lex.stale_active_statuses and done and done[:7] < case.knowledge_asof.isoformat()[:7] else []
    interventions = []
    if record.intervention_details:
        for d in record.intervention_details:
            interventions.append(
                {"type": INTERVENTION_MAP.get((d.type or "").upper(), "other"), "name": quoted(d.name, f"clinicaltrials.gov:{nct}#intervention", retrieved)}
            )
    else:
        for name in record.interventions:
            interventions.append({"type": "other", "name": quoted(name, f"clinicaltrials.gov:{nct}#intervention", retrieved)})
    pick = lambda value: value if value and _DATE.match(value) else None  # noqa: E731
    return {
        "item_key": item_key("S15j", nct, "trial_record", ",".join(match["basis"]), "ctgov"), "nct_id": nct, "title": title_q,
        "study_type": TYPE_MAP.get(record.study_type or "", "other"), "phases": [p for p in record.phase if p in V.PHASES], "status": status,
        "status_verified": record.status_verified_date,
        "enrollment": measured(record.enrollment, "participants", [f"pin:{snapshot.pin_id}"], "reported_by_source") if record.enrollment is not None else None,
        "enrollment_type": (record.enrollment_type or "").lower() or None, "start_date": pick(record.start_date),
        "primary_completion": pick(record.primary_completion_date), "completion": pick(record.completion_date),
        "first_posted": record.first_posted.isoformat() if record.first_posted else None,
        "conditions": [quoted(c, f"clinicaltrials.gov:{nct}#condition", retrieved) for c in record.conditions],
        "interventions": interventions, "match": match, "generic_condition": generic, "n_of_1": n_of_1_flag(record, lex), "variant_mention": variant,
        "flags": flags, "has_results": record.has_results, "pin_id": snapshot.pin_id,
    }  # fmt: skip


def _empty_counts(pin: int) -> dict:
    zero = measured(0, "trials", [f"pin:{pin}"], "derived")
    return {"n_returned": zero, "n_generic_condition": zero, "n_n_of_1": zero, "excluded_by_asof": zero}


def _coverage(snapshot: Optional[TrialSnapshot], case: CaseView) -> dict:
    searched = snapshot.retrieved_at.date() if snapshot else case.run_at.date()
    return {"registry": "ClinicalTrials.gov", "scope": "us_registry_only", "other_registries": "not_searched", "searched_on": searched.isoformat()}


def build_15j(case: CaseView, up: Upstream, snapshot: Optional[TrialSnapshot], lex: Lexicons = DEFAULT_LEXICONS, *, lookup_mode: str = "snapshot") -> dict:
    """The trial table. Rows are allow-listed projections of the one per-trial record fetched for the run; this block sends nothing. Lookup off gives an
    abstention; no snapshot with the lookup on gives a FAILED block (SB13 section 7); a record first posted after the as-of date is dropped and counted."""
    pin = snapshot.pin_id if snapshot else case.pins.get("ctgov", 0)
    empty = {"stage": "S15j", "coverage": _coverage(snapshot, case), "as_of_exactness": "current", "rows": [], **_empty_counts(pin)}
    if lookup_mode == "off":
        out = base(case, [], ["trial_coverage_note"], _UNVERIFIED_J, "ABSTAINED", [abstention("SB13-LOOKUP_OFF", block="the trial table")])
        out.update(empty)
        return finish(S15jOutput, out)
    if snapshot is None:
        out = base(case, [], ["trial_coverage_note"], _UNVERIFIED_J, "FAILED", [])
        out.update(empty)
        return finish(S15jOutput, out)
    hide = case.profile == "partner_share" and not case.share_attestation
    s21_ids = set(up.s21.nct_ids) if up.s21 is not None and computable(up.s21) else set()
    rows: list[dict] = []
    excluded = 0
    for record in sorted(snapshot.records, key=lambda r: r.nct_id):
        match = match_record(record, case, lex, s21_ids)
        if match is None:
            continue
        if record.first_posted and record.first_posted > case.knowledge_asof:
            excluded += 1
            continue
        rows.append(_trial_row(record, match, case, lex, snapshot, hide))
    prov = [f"pin:{pin}"]
    out = base(case, [pin], ["trial_coverage_note"], _UNVERIFIED_J, "SUCCEEDED", [])
    out.update({
        "stage": "S15j", "coverage": _coverage(snapshot, case),
        "as_of_exactness": "existence_only" if case.knowledge_asof < case.run_at.date() else "current", "rows": rows,
        "n_returned": measured(len(rows), "trials", prov, "derived"),
        "n_generic_condition": measured(sum(r["generic_condition"] for r in rows), "trials", prov, "derived"),
        "n_n_of_1": measured(sum(r["n_of_1"] != "none" for r in rows), "trials", prov, "derived"),
        "excluded_by_asof": measured(excluded, "trials", prov, "derived"),
    })  # fmt: skip
    return finish(S15jOutput, out)


# ------------------------------------------------------------------ 15k
_CLAUSE_END = re.compile(r"[,;:.]|\bbut\b")
_NEGATORS = {"no", "not", "never", "without", "neither", "nor", "cannot"}


def _clause_negated(text: str, start: int, window: int = 3) -> bool:
    """Negation look-back of `window` words kept inside one clause: a comma, semicolon, colon, full stop or 'but' ends it."""
    prefix = _CLAUSE_END.split(text[:start])[-1]
    tokens = re.findall(r"[a-z']+", prefix.lower())[-window:]
    return any(t in _NEGATORS or t.endswith("n't") for t in tokens)


def classify_reason(reason: Optional[str], lex: Lexicons = DEFAULT_LEXICONS) -> tuple[list[str], list[str], str]:
    """`(classes, rule ids, classified_by)` for a stated stop reason. `unknown` is a class, never a default for a matched text; a negated mention does
    not count; a missing reason is `unknown` with classifier `none`."""
    if not reason:
        return ["unknown"], [], "none"
    text = norm_text(reason)
    classes: set[str] = set()
    rules: set[str] = set()
    for rule in lex.stop_rules:
        for match in re.finditer(rule.pattern, text, re.I):
            if not _clause_negated(text, match.start()):
                classes.add(rule.stop_class)
                rules.add(rule.rule_id)
                break
    if not classes:
        return ["unknown"], [], "rule"
    return sorted(classes), sorted(rules), "rule"


def build_15k(
    case: CaseView,
    snapshot: Optional[TrialSnapshot],
    j_block: dict,
    lex: Lexicons = DEFAULT_LEXICONS,
    *,
    person_labels: Optional[dict[str, list[str]]] = None,
    lookup_mode: str = "snapshot",
) -> dict:
    """The prior-attempt table: the 15j records with status terminated, withdrawn or suspended and match `high` or `medium`, with the sponsor's reason as
    quoted, classes from the closed lexicon, and a person's label overriding the rule (SB13-D2, default b). Only `has_results` is copied from results."""
    pin = snapshot.pin_id if snapshot else case.pins.get("ctgov", 0)
    zero = measured(0, "trials", [f"pin:{pin}"], "derived")
    head = {
        "stage": "S15k",
        "coverage": j_block["coverage"],
        "as_of_exactness": j_block["as_of_exactness"],
        "rows": [],
        "n_stopped": zero,
        "n_unknown_reason": zero,
    }
    if lookup_mode == "off":
        out = base(
            case, [], ["trial_coverage_note", "stop_reason_note"], _UNVERIFIED_K, "ABSTAINED", [abstention("SB13-LOOKUP_OFF", block="the prior-attempt table")]
        )
        out.update({**head, "as_of_exactness": "current"})
        return finish(S15kOutput, out)
    if snapshot is None or j_block["status"] == "FAILED":
        out = base(case, [], ["trial_coverage_note", "stop_reason_note"], _UNVERIFIED_K, "FAILED", [])
        out.update(head)
        return finish(S15kOutput, out)
    by_id = {r.nct_id: r for r in snapshot.records}
    retrieved = snapshot.retrieved_at.isoformat().replace("+00:00", "Z")
    rows: list[dict] = []
    for jr in j_block["rows"]:
        if jr["status"] not in V.STOPPED_STATUSES or jr["match"]["confidence"] == "low":
            continue
        reason = by_id[jr["nct_id"]].why_stopped
        classes, rules, by = classify_reason(reason, lex)
        if person_labels and jr["nct_id"] in person_labels:
            classes, rules, by = sorted(set(person_labels[jr["nct_id"]])), [], "person"
        rows.append({
            "item_key": item_key("S15k", jr["nct_id"], "stopped_trial", jr["status"], "ctgov"), "nct_id": jr["nct_id"], "phases": jr["phases"],
            "status": jr["status"], "status_verified": jr["status_verified"], "enrollment": jr["enrollment"],
            "stop_reason": quoted(reason, f"clinicaltrials.gov:{jr['nct_id']}#why_stopped", retrieved) if reason else None,
            "stop_classes": classes, "classified_by": by, "rule_ids": rules, "match_confidence": jr["match"]["confidence"],
            "has_results": jr["has_results"], "pin_id": pin,
        })  # fmt: skip
    prov = [f"pin:{pin}"]
    out = base(case, [pin], ["trial_coverage_note", "stop_reason_note"], _UNVERIFIED_K, "SUCCEEDED", [])
    out.update({
        "stage": "S15k", "coverage": j_block["coverage"], "as_of_exactness": j_block["as_of_exactness"], "rows": rows,
        "n_stopped": measured(len(rows), "trials", prov, "derived"),
        "n_unknown_reason": measured(sum(r["stop_classes"] == ["unknown"] for r in rows), "trials", prov, "derived"),
    })  # fmt: skip
    return finish(S15kOutput, out)


# ------------------------------------------------------------------ the shared per-trial fetch cache (SB13-09)
class TransientFetchError(Exception):
    """A fetch that may succeed on a later try (the registry was limited or briefly unreachable)."""


class FetchFailed(Exception):
    """The fetch gave up after the allowed number of tries."""


class TrialFetchCache:
    """One fetch per NCT id per run, cached by pin: the snapshot that 15b, 15j and 15k share. The fetcher and the sleeper are injected, so nothing here
    touches a network or a clock; the only value sent is the NCT id, and the outbound guard checks it first. Back-off doubles from `first_delay` and the
    number of tries is `max_tries` (five; the spec's pick)."""

    def __init__(
        self,
        fetch_one: Callable[[dict], dict],
        *,
        pin_id: int,
        sleep: Callable[[float], None],
        max_tries: int = 5,
        first_delay: float = 2.0,
    ):
        self._fetch_one = fetch_one
        self._sleep = sleep
        self._max_tries = max_tries
        self._first_delay = first_delay
        self.pin_id = pin_id
        self._cache: dict[str, dict] = {}
        self.calls = 0

    def get(self, nct_id: str) -> dict:
        """The record for one NCT id, from the cache when it was fetched before in this run."""
        if nct_id in self._cache:
            return self._cache[nct_id]
        payload = {"nct_id": nct_id}
        build_outbound("clinicaltrials.gov", payload)  # raises Refused when the value may not leave; nothing is sent
        delay = self._first_delay
        for attempt in range(1, self._max_tries + 1):
            self.calls += 1
            try:
                record = self._fetch_one(payload)
            except TransientFetchError:
                if attempt == self._max_tries:
                    raise FetchFailed(f"gave up after {self._max_tries} tries") from None
                self._sleep(delay)
                delay *= 2
                continue
            self._cache[nct_id] = record
            return record
        raise FetchFailed("no tries were allowed")  # only when max_tries < 1

    def records(self) -> list[dict]:
        """Every cached record, ordered by NCT id."""
        return [self._cache[key] for key in sorted(self._cache)]


def snapshot_from_cache(cache: TrialFetchCache, retrieved_at: str) -> TrialSnapshot:
    """The pinned snapshot of everything the cache holds, in the form 15j and 15k read."""
    return TrialSnapshot.model_validate({"pin_id": cache.pin_id, "retrieved_at": retrieved_at, "records": cache.records()})


def asof_ok(first_posted: Optional[date], asof: date) -> bool:
    """True when a record may be used in an as-of run: it has no first-posted date (then only existence is claimed) or was first posted on or before D."""
    return first_posted is None or first_posted <= asof
