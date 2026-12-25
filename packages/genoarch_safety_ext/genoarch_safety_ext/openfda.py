"""openFDA read policy (task B4, decision S14:O2): the request budget, the as-of window text, and the raw-search second read of a label.

What is built, and what is not:

* The limits are the ones S14 3 gives (240 requests a minute; 1,000 a day per IP without a key; 120,000 a day per key). Whether a key exists is the
  owner's step O2. None exists here and none is created, so the assumed default is the unkeyed cap; `Settings.openfda_platform_key` switches it, and
  the plan below changes with it. The key itself never appears in this package.
* `RawSearchReader` implements the order of S14 7: a label whose answer lacks the harmonised block, or a name-only join that returned no rows, is
  read a second time by raw text search; if that also yields nothing usable the source is `NOT_ASSESSABLE`, never "no label".
* `window_query` writes the as-of window in the notation S14 6 uses (`receivedate:[* TO D]`). The wire format of the date is UNVERIFIED.
* No live client exists: the request parameters of the raw-search read are this package's own (UNVERIFIED), and the tests replay SYNTHETIC fixtures.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable, Optional

from genoarch_safety import DailyQuota, SourceOutcome, SourceReader, SourceSpec, Subject, rules
from genoarch_safety.sources import SourceReading

from .defaults import ASSUMED_LABEL, SET_LABEL, Settings
from .sources_ext import FDA_LABEL_RAW

HARMONISED_KEYS = ("boxed_warning_heading", "contraindication_headings")
REASON_HARMONISED_ABSENT = "The label has no harmonised block and the raw text search found no usable record, which is not the same as no label"


@dataclass(frozen=True)
class OpenFdaLimits:
    """S14 3 (and the register row L02A-43, which gives the same figures)."""

    per_minute: int = 240
    per_day_unkeyed: int = 1000
    per_day_keyed: int = 120000


LIMITS = OpenFdaLimits()


def daily_cap(settings: Settings, limits: OpenFdaLimits = LIMITS) -> int:
    """The daily request cap under the assumed key state."""
    return limits.per_day_keyed if settings.openfda_platform_key else limits.per_day_unkeyed


def make_quota(settings: Settings, today: Callable[[], date], limits: OpenFdaLimits = LIMITS) -> DailyQuota:
    """A `genoarch_safety.DailyQuota` set to the cap that the settings imply; the date is injected and the counter reads no clock."""
    return DailyQuota(daily_cap(settings, limits), today)


@dataclass(frozen=True)
class QuotaPlan:
    """How many compounds a day the cap allows at a given number of requests per compound. A planning figure, not a measurement."""

    n_compounds: int
    requests_per_compound: int
    requests_needed: int
    cap: int
    fits: bool
    compounds_per_day: int
    decision_id: str
    label: str

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def plan_quota(n_compounds: int, requests_per_compound: int, settings: Settings, limits: OpenFdaLimits = LIMITS) -> QuotaPlan:
    """Requests needed against the daily cap. S14 9 estimates 10 to 15 requests per compound and about 70 compounds a day without a key."""
    for value, what in ((n_compounds, "n_compounds"), (requests_per_compound, "requests_per_compound")):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{what} must be a non-negative integer")
    if requests_per_compound < 1:
        raise ValueError("requests_per_compound must be at least 1")
    cap = daily_cap(settings, limits)
    needed = n_compounds * requests_per_compound
    return QuotaPlan(
        n_compounds,
        requests_per_compound,
        needed,
        cap,
        needed <= cap,
        cap // requests_per_compound,
        "S14:O2",
        SET_LABEL if settings.openfda_platform_key else ASSUMED_LABEL,
    )


def window_query(as_of: Optional[str]) -> Optional[str]:
    """The as-of window of S14 6 for the event source: reports received up to the date. None for a run without an as-of date."""
    if as_of is None:
        return None
    rules.latest_day(as_of)  # raises ValueError for anything that is not a real date
    return f"receivedate:[* TO {as_of}]"


def harmonised_present(reading: SourceReading) -> bool:
    """True when the label answer has rows and every row carries the harmonised block (S14 3: about two in three labels lack it)."""
    rows = reading.blocks.get("labels")
    return isinstance(rows, list) and bool(rows) and all(isinstance(r, dict) and all(k in r for k in HARMONISED_KEYS) for r in rows)


def needs_raw_search(outcome: SourceOutcome) -> bool:
    """True for the three cases of S14 7: the answer lacks the harmonised block, a name-only join returned no rows, or the source gave no usable answer."""
    if outcome.status == "NOT_ASSESSABLE":
        return True
    if outcome.status != "ASSESSED" or outcome.reading is None:
        return False
    reading = outcome.reading
    if reading.join == "name_only" and reading.total_rows == 0:
        return True
    rows = reading.blocks.get("labels")
    return isinstance(rows, list) and any(isinstance(r, dict) and not all(k in r for k in HARMONISED_KEYS) for r in rows)


class RawSearchReader:
    """Wraps a reader: for the label source, a first read that needs it is followed by one raw-search read. Other sources pass through unchanged."""

    def __init__(self, inner: SourceReader) -> None:
        self._inner = inner
        self.log: list[dict[str, str]] = []  # codes only: no subject, no name

    def read(self, spec: SourceSpec, subject: Subject, *, as_of: Optional[str]) -> SourceOutcome:
        outcome = self._inner.read(spec, subject, as_of=as_of)
        if spec.key != "fda_label" or not needs_raw_search(outcome):
            return outcome
        retry = self._inner.read(FDA_LABEL_RAW, subject, as_of=as_of)
        usable = retry.status == "ASSESSED" and retry.reading is not None and harmonised_present(retry.reading)
        self.log.append({"first_read": outcome.status, "raw_read": retry.status, "result": "used" if usable else "not_usable"})
        if usable:
            assert retry.reading is not None
            return SourceOutcome("fda_label", "ASSESSED", "", dataclasses.replace(retry.reading, source_key="fda_label"))
        return SourceOutcome("fda_label", "NOT_ASSESSABLE", REASON_HARMONISED_ABSENT, outcome.reading)
