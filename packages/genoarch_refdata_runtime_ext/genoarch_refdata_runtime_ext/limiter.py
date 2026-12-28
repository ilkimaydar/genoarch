"""SF6 4.3 shared limiter (task F6-04): one token bucket per public API, set below published figures, protecting the APIs from the platform.

* Rates come from an editable limits table (`DEFAULT_LIMITS`). Every figure is a placeholder until measured (SF6 4.3 says so): Ensembl 8 per second (A10),
  NCBI 3 per
  second (10 per second with one platform key, which a person must register: the default here is no key), openFDA 240 per minute (1,000 a day per IP without a
  key),
  gnomAD about 10 queries a minute (second-hand, UNVERIFIED), and gnomAD stays browser-direct, so a server call to it is refused.
* A 429 halves the rate (never below a floor); recovery is additive on each good response; `Retry-After` overrides the computed wait.
* Repeated 429s raise block alerts and, with `Settings.kill_switch_on_block`, engage the per-resource kill switch (SF6 section 7: "IP blocked").
* No user id, variant or case text enters the limiter: `acquire` takes a resource name and nothing else, and the table and the alerts hold resource names only
  (AT-4).
* Time comes from an injected clock object with `now()` and `sleep()` (`genoarch_dag.FakeClock` fits); the module reads no clock itself and opens no connection.

Owner item F6-04, "NCBI role address": the NCBI `tool` and contact rules are UNVERIFIED (the policy page gave a CAPTCHA) and a contact address is something a
person
registers; none is written or sent here.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional

from .decisions import Settings

BLOCK_AFTER_429 = 3  # consecutive 429 answers before a block alert and the kill switch: this package's pick, UNVERIFIED
RECOVERY_FRACTION = 0.1  # additive recovery per good response, as a fraction of the configured rate: this package's pick, UNVERIFIED
FLOOR_FRACTION = 1 / 64  # the halving never goes below this fraction of the configured rate: this package's pick, UNVERIFIED


@dataclass(frozen=True)
class Limit:
    """One row of the limits table."""

    resource: str
    rate_per_s: float
    burst: float
    source: str
    placeholder: bool = True
    server_allowed: bool = True
    daily_cap: Optional[int] = None


DEFAULT_LIMITS: dict[str, Limit] = {
    "ensembl_rest": Limit(
        "ensembl_rest",
        8.0,
        8.0,
        "A10 runs Ensembl at 8 per second (SF6 4.3); the published wiki example is 55,000 per 3,600 s, dated 2014; the live limit is UNVERIFIED",
    ),
    "ncbi_eutils": Limit(
        "ncbi_eutils", 3.0, 3.0, "3 per second per IP (SF6 3, a 2017 post); 10 per second with a key needs a registered platform key, none assumed"
    ),
    "openfda": Limit("openfda", 4.0, 4.0, "240 per minute (SF6 4.3); 1,000 a day per IP without a key", True, True, 1000),
    "gnomad": Limit("gnomad", 10 / 60, 1.0, "about 10 queries a minute, second-hand through S03, UNVERIFIED; variant calls stay browser-direct", True, False),
}


class LimiterError(RuntimeError):
    """Base class for limiter refusals."""


class ServerCallRefused(LimiterError):
    """The resource is browser-direct only (gnomAD in the default table), or its kill switch is engaged."""


@dataclass(frozen=True)
class Alert:
    """A block alert. It names the resource and the event, never a user or a variant."""

    code: str
    resource: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "resource": self.resource, "message": self.message}


@dataclass(frozen=True)
class Decision:
    """The answer to one `acquire`: allowed now, or the seconds to wait (a `Retry-After` overrides the bucket's own wait)."""

    allowed: bool
    wait_s: float
    reason: Optional[str] = None


@dataclass
class _State:
    limit: Limit
    rate: float
    tokens: float
    last: float
    blocked_until: float = 0.0
    consecutive_429: int = 0
    killed: Optional[str] = None
    day_count: int = 0
    day_start: float = 0.0
    rejected_429: int = 0
    granted: int = 0


@dataclass
class SharedLimiter:
    """The shared limiter. Thread-safe: one lock guards the table."""

    clock: Any
    limits: Mapping[str, Limit] = field(default_factory=lambda: dict(DEFAULT_LIMITS))
    settings: Settings = field(default_factory=Settings)
    alert_sink: Optional[Callable[[Alert], None]] = None

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        now = float(self.clock.now())
        self._state = {name: _State(lim, lim.rate_per_s, lim.burst, now, 0.0, 0, None, 0, now) for name, lim in self.limits.items()}
        self.alerts: list[Alert] = []

    def _alert(self, code: str, resource: str, message: str) -> None:
        alert = Alert(code, resource, message)
        self.alerts.append(alert)
        if self.alert_sink is not None:
            self.alert_sink(alert)

    def _refill(self, st: _State, now: float) -> None:
        st.tokens = min(st.limit.burst, st.tokens + max(0.0, now - st.last) * st.rate)
        st.last = now

    def acquire(self, resource: str, n: float = 1.0) -> Decision:
        """Take `n` tokens for one upstream call. Refuses (raises) a browser-direct resource and a resource under its kill switch; otherwise allowed or a
        wait."""
        with self._lock:
            st = self._state.get(resource)
            if st is None:
                raise KeyError(f"no limit row for {resource}")
            if not st.limit.server_allowed:
                raise ServerCallRefused(f"{resource} is browser-direct only")
            if st.killed:
                raise ServerCallRefused(f"{resource} kill switch engaged: {st.killed}")
            now = float(self.clock.now())
            if st.limit.daily_cap is not None:
                if now - st.day_start >= 86400.0:
                    st.day_start, st.day_count = now, 0
                if st.day_count + n > st.limit.daily_cap:
                    return Decision(False, st.day_start + 86400.0 - now, "daily_cap")
            if now < st.blocked_until:
                return Decision(False, st.blocked_until - now, "retry_after")
            self._refill(st, now)
            if st.tokens >= n:
                st.tokens -= n
                st.day_count += int(n)
                st.granted += 1
                return Decision(True, 0.0)
            return Decision(False, (n - st.tokens) / st.rate, "bucket")

    def wait_acquire(self, resource: str, *, max_loops: int = 100000) -> float:
        """Acquire, sleeping on the injected clock while told to wait. Returns the seconds waited in total."""
        waited = 0.0
        for _ in range(max_loops):
            decision = self.acquire(resource)
            if decision.allowed:
                return waited
            self.clock.sleep(decision.wait_s)
            waited += decision.wait_s
        raise LimiterError("the limiter did not grant a token within the loop bound")

    def report_response(self, resource: str, status: int, retry_after_s: Optional[float] = None) -> None:
        """Feed an upstream answer back. A 429 halves the rate and honours Retry-After; a 5xx counts as an upstream fault without halving; a good answer
        recovers additively."""
        with self._lock:
            st = self._state[resource]
            now = float(self.clock.now())
            if status == 429:
                st.consecutive_429 += 1
                st.rejected_429 += 1
                st.rate = max(st.limit.rate_per_s * FLOOR_FRACTION, st.rate / 2.0)
                if retry_after_s is not None:
                    st.blocked_until = max(st.blocked_until, now + max(0.0, retry_after_s))
                self._alert("LIMITER_RATE_HALVED", resource, "an upstream 429 halved the rate")
                if st.consecutive_429 >= BLOCK_AFTER_429:
                    self._alert("LIMITER_BLOCKED", resource, f"{st.consecutive_429} upstream 429 answers in a row")
                    if self.settings.kill_switch_on_block and not st.killed:
                        st.killed = "repeated_429"
                        self._alert("LIMITER_KILLED", resource, "kill switch engaged after repeated 429 answers")
            elif 200 <= status < 400:
                st.consecutive_429 = 0
                st.rate = min(st.limit.rate_per_s, st.rate + st.limit.rate_per_s * RECOVERY_FRACTION)

    def kill(self, resource: str, reason: str) -> None:
        """Engage the in-platform kill switch for one resource (emailed alerts lag and stop nothing, SF6 4.4)."""
        with self._lock:
            self._state[resource].killed = reason
        self._alert("LIMITER_KILLED", resource, f"kill switch engaged: {reason}")

    def revive(self, resource: str) -> None:
        with self._lock:
            st = self._state[resource]
            st.killed = None
            st.consecutive_429 = 0

    def rate(self, resource: str) -> float:
        return self._state[resource].rate

    def table(self) -> list[dict[str, Any]]:
        """A snapshot of the limiter table for logs and for the AT-4 scan: resource names, rates and counters only."""
        with self._lock:
            return [
                {
                    "resource": name,
                    "configured_per_s": st.limit.rate_per_s,
                    "current_per_s": round(st.rate, 6),
                    "burst": st.limit.burst,
                    "placeholder": st.limit.placeholder,
                    "server_allowed": st.limit.server_allowed,
                    "killed": st.killed,
                    "granted": st.granted,
                    "rejected_429": st.rejected_429,
                }
                for name, st in sorted(self._state.items())
            ]
