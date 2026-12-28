"""DailyMed label history (task B12; the response shape and the terms are unread, so fixtures only) and the as-of completeness field (IFC04:TH07).

`genoarch_safety` resolves as-of dates per source and keeps one row for the label history that it cannot read ("Response shape unverified"). This
module reads that history through an injected transport: `GET .../spls/{SETID}/history.json` (S14 3). The SYNTHETIC fixtures use an envelope of this
package's own (UNVERIFIED): `pin`, `released` and a `history` block of `{version, effective_time}` rows.

What a history can and cannot say. It dates label versions; it does not give the older text, so the headings of an older version stay unknown and the
flag below says only that versions exist and when the latest of them (at or before the as-of date) is dated: a `label_change` flag of evidence level
EV1, class D (request-scoped), with the sentence "the content of the changes is not read from that record". A history with no row is a gap, never "no change".

SrLC (the FDA's manual list of safety-related label changes) is not built: no machine-readable shape is given in S14 3 and its terms are unread.
Decisions: IFC04:TH07 (the enum travels beside the case date), IFC04:TH09 (the class of this source is resolved by the licence wiring).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence

from genoarch_connectors import ConnectorError, Transport, fetch
from genoarch_connectors.adapters.base import Adapter, require_mapping
from genoarch_connectors.errors import EgressRefusedError, FixtureMissingError, NotFoundError, ParseError, UpstreamUnavailableError
from genoarch_connectors.fixtures_io import SYNTHETIC
from genoarch_connectors.policy import E1, AdapterPolicy
from genoarch_connectors.results import format_timestamp
from genoarch_connectors.wire import Request, Response, make_request
from genoarch_safety import Coverage, Flag, S14Output, rules
from genoarch_safety.models import Resource, SourceRef
from genoarch_safety.sources import DAILYMED_NAME, ShapeError
from genoarch_schema import identifier_shape

from .rebuild import rebuild_output
from .sources_ext import DAILYMED

_SET_ID = re.compile(r"^[A-Za-z0-9:_.-]{1,80}$")
REASON_NOT_ALL_READ = "The label history was not read for every label set id of this compound"
REASON_NO_ROWS = "The history answer holds no version rows, which is a gap and not a sign that nothing changed"


@dataclass(frozen=True)
class LabelVersion:
    version: int
    effective_time: str


@dataclass(frozen=True)
class LabelHistory:
    set_id: str
    pin: str
    released: str
    versions: tuple[LabelVersion, ...]
    request_key: str
    content_hash: str

    def known_by(self, as_of: Optional[str]) -> tuple[LabelVersion, ...]:
        """The versions that existed on `as_of` (all of them without a date). A partial date counts at its latest possible day."""
        if as_of is None:
            return self.versions
        return tuple(v for v in self.versions if rules.known_by(v.effective_time, as_of))


@dataclass(frozen=True)
class HistoryOutcome:
    set_id: str
    status: str  # ASSESSED, NOT_ASSESSABLE or NOT_ASSESSED_ERROR
    reason: str = ""
    history: Optional[LabelHistory] = None


class DailyMedHistoryAdapter(Adapter):
    """Builds the history request from a set id (a public identifier) and parses the SYNTHETIC envelope into a `LabelHistory`."""

    name = "s14.dailymed"
    fixture_kind = SYNTHETIC
    policy = AdapterPolicy(
        source=DAILYMED.coverage_name,
        host="dailymed.nlm.nih.gov",
        base_url=DAILYMED.url,
        min_interval_s=0.5,
        rate_limit_note="Replay only: no live request is built. The limits of this source were not read.",
        terms_note="Terms are not accepted or evaluated here; S14 3 gives class D, optional.",
        licence_note="Class D (S14 3); the licence register has no row for this source, so the wiring decides.",
        licence_class="D",
        egress_level=E1,
        egress_note="A label set id is public (E1). The case id is never sent.",
        auth_note="None.",
        plan_sections=DAILYMED.plan_sections,
        unverified=DAILYMED.unverified,
        licence_taint=None,
    )

    def build_request(self, *, set_id: str) -> Request:
        if not _SET_ID.match(set_id) or identifier_shape(set_id, digit_runs=False, phone=False) is not None:
            raise EgressRefusedError("S14 egress: a set id has an unexpected shape")
        return make_request("GET", f"{DAILYMED.url}/{set_id}/history.json", headers={"accept": "application/json"})

    def parse_response(self, request: Request, response: Response, *, retrieved_at: str) -> LabelHistory:
        body = require_mapping(self._json(response, request), "DailyMed history response")
        pin, released, blocks = body.get("pin"), body.get("released"), body.get("blocks")
        if not isinstance(pin, str) or not pin.strip() or not isinstance(released, str) or not rules.is_record_date(released) or not isinstance(blocks, dict):
            raise ShapeError("the history envelope lacks pin, released or blocks")
        rows = blocks.get("history")
        if not isinstance(rows, list):
            raise ShapeError("the history block is missing")
        versions: list[LabelVersion] = []
        for row in rows:
            if not isinstance(row, dict) or isinstance(row.get("version"), bool) or not isinstance(row.get("version"), int) or row["version"] < 1:
                raise ShapeError("a history row has no positive version number")
            when = row.get("effective_time")
            if not isinstance(when, str) or not rules.is_record_date(when):
                raise ShapeError("a history row has no effective_time date")
            versions.append(LabelVersion(row["version"], when))
        envelope = self._envelope(request, response, retrieved_at, returned_count=len(versions), total_count=len(versions))
        set_id = request.url.rsplit("/", 2)[-2]
        return LabelHistory(
            set_id,
            pin.strip(),
            released,
            tuple(sorted(versions, key=lambda v: (v.version, v.effective_time))),
            envelope["request_key"],
            envelope["content_hash"],
        )


class HistoryReader:
    """Reads one label history per set id through an injected transport; every failure is a typed gap with a reason (the mapping of the base reader)."""

    def __init__(self, transport: Transport, clock: Callable[[], Any]) -> None:
        self._transport = transport
        self._clock = clock
        self._adapter = DailyMedHistoryAdapter()

    def read(self, set_id: str) -> HistoryOutcome:
        try:
            history = fetch(self._adapter, self._transport, clock=self._clock, set_id=set_id)
        except EgressRefusedError:
            return HistoryOutcome(set_id, "NOT_ASSESSED_ERROR", "Request refused by the identifier guard")
        except NotFoundError:
            return HistoryOutcome(set_id, "NOT_ASSESSABLE", "The source holds no record for this set id")
        except UpstreamUnavailableError as exc:
            return HistoryOutcome(set_id, "NOT_ASSESSED_ERROR", f"HTTP {exc.status}")
        except FixtureMissingError:
            return HistoryOutcome(set_id, "NOT_ASSESSED_ERROR", "No stored response for this request (replay)")
        except ShapeError:
            return HistoryOutcome(set_id, "NOT_ASSESSABLE", "The response lacks fields the screen reads")
        except ParseError:
            return HistoryOutcome(set_id, "NOT_ASSESSED_ERROR", "The response body could not be read")
        except ConnectorError as exc:
            status = getattr(exc, "status", None)
            return HistoryOutcome(set_id, "NOT_ASSESSED_ERROR", f"HTTP {status}" if status else "The request failed")
        if not history.versions:
            return HistoryOutcome(set_id, "NOT_ASSESSABLE", REASON_NO_ROWS)
        return HistoryOutcome(set_id, "ASSESSED", "", history)


def label_set_ids(label_readings: Sequence[Any]) -> list[str]:
    """The distinct label set ids named in label readings (a reading of the openFDA label source), in sorted order."""
    ids: set[str] = set()
    for reading in label_readings:
        for row in reading.blocks.get("labels", []):
            if isinstance(row, dict) and isinstance(row.get("set_id"), str) and row["set_id"].strip():
                ids.add(row["set_id"].strip())
    return sorted(ids)


def _next_flag_id(output: S14Output, added: int) -> str:
    """The next free id: after every id in the output (kept or not applicable) and after the `added` flags already made in this call."""
    numbers = [int(f.id[1:]) for f in output.flags] + [int(n.id[1:]) for n in output.not_applicable_flags]
    return f"F{(max(numbers) if numbers else 0) + 1 + added:02d}"


def apply_label_history(
    output: S14Output,
    outcomes: Sequence[HistoryOutcome],
    *,
    as_of: Optional[str],
    licence_class: str,
    retrieved_at: str,
) -> S14Output:
    """Replace the fixed gap row for the label history by what was read, and add one `label_change` flag per set id that has versions at or before `as_of`.

    `licence_class` is the effective class from the licence wiring (A, B or D); class D flags are not persisted. With no outcome, the output is unchanged.
    """
    if not outcomes or output.subject.kind != "compound" or licence_class not in ("A", "B", "D"):
        return output
    read = [o for o in outcomes if o.status == "ASSESSED" and o.history is not None]
    failed = [o for o in outcomes if o not in read]
    flags = list(output.flags)
    for outcome in read:
        assert outcome.history is not None
        known = outcome.history.known_by(as_of)
        if not known:
            continue
        last = max(known, key=lambda v: v.effective_time)
        n = len(known)
        statement = (
            f"DailyMed lists {n} label version{'' if n == 1 else 's'} for this set id, the latest dated {last.effective_time}; "
            "the content of the changes is not read from that record."
        )
        flags.append(
            Flag(
                id=_next_flag_id(output, len(flags) - len(output.flags)),
                scope="compound",
                kind="label_change",
                evidence_level="EV1",
                applies_to="both",
                statement=statement,
                source=SourceRef(name=DAILYMED_NAME, record_id=outcome.set_id),
                pin=outcome.history.pin,
                as_of_date=last.effective_time,
                licence_class=licence_class,  # type: ignore[arg-type]
                persist=licence_class != "D",
                severity={"basis": "not_graded"},  # type: ignore[arg-type]
                counts={"label_versions": n},
                join="exact_id",
            )
        )
    n_rows = sum(len(o.history.versions) for o in read if o.history is not None)
    pins = sorted({o.history.pin for o in read if o.history is not None})
    if failed:
        first = failed[0]
        reason = first.reason if len(outcomes) == 1 else REASON_NOT_ALL_READ
        row = Coverage(source=DAILYMED_NAME, status=first.status, reason=reason, message=rules.gap_message(DAILYMED_NAME, reason))  # type: ignore[arg-type]
    else:
        row = Coverage(source=DAILYMED_NAME, status="ASSESSED", n_rows=n_rows, pin="; ".join(pins)[:200])
    coverage = [row if c.source == DAILYMED_NAME else c for c in output.coverage]
    resources = list(output.resources)
    if read and not any(r.name == DAILYMED.resource_name for r in resources):
        newest = max(read, key=lambda o: o.history.released if o.history else "")
        assert newest.history is not None
        resources.append(
            Resource(
                name=DAILYMED.resource_name,
                version=newest.history.pin[:64],
                released=newest.history.released,
                retrieved_utc=retrieved_at,
                licence_class=licence_class,
            )  # type: ignore[arg-type]
        )
    return rebuild_output(output, flags=flags, coverage=coverage, resources=resources)


def case_asof_fields(output: S14Output) -> dict[str, Optional[str]]:
    """IFC04:TH07: the case date under the case model's name, and S14's own full, partial or not_reproducible value in a separate completeness field."""
    return {"knowledge_asof": output.as_of, "knowledge_completeness": output.knowledge_asof}


def stamp(clock: Callable[[], Any]) -> str:
    return format_timestamp(clock())
