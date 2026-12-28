"""SF5 4.4 liftover router and report (task T-09; OWNER D-SF5-1 and the UCSC LICENCE flag, built under the default, label DEFAULT_ASSUMED).

* `parse_chain` reads chain text (the UCSC chain layout as this package understands it: a header line, then `size dt dq` lines and a last `size`;
  UNVERIFIED against the format's own description, which was not read this session). Only SYNTHETIC chain text is read here: the UCSC terms are
  UNVERIFIED and the real chain is a download.
* `choose_route` picks the first permitted route for (source, target) under the licence gate and the operator profile; a closed route gives the
  S02 code `LIFT_FAILURE` with the reason `route_closed` (SF5 section 5), never a silent fallback to a lift that is not allowed.
* `ChainLifter.lift` maps one variant through the chain, checks REF on the target slice (an injected reference reader), recovers a swapped REF/ALT
  and puts every variant in exactly one of seven outcomes, so the outcomes sum to `n_in` and nothing is dropped silently.
* `build_report` makes the `LiftReport` of section 2: failure rate, strand flips and the abstain flag (failure above 2 percent abstains).
* `round_trip` lifts there and back and counts the discordant variants (SF5 4.4: Moon 2026 is cited in the spec for why the route is recorded).
* `classify_ensembl_response` classifies one Ensembl `map` answer from a fixture (an empty `mappings` array is `unmapped`); live behaviour is UNVERIFIED.

Coordinates in the input and output are 1-based (VCF style); chain blocks are 0-based half-open.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping, Optional, Sequence

from .decisions import Settings
from .licence import evaluate
from .models import LIFT_FAILURES, LIFT_OUTCOMES, Registry

Variant = tuple[str, int, str, str]
ReferenceReader = Callable[[str, int, int], str]  # (contig, start, end) 1-based inclusive -> the reference bases
_COMPLEMENT = str.maketrans("ACGTacgtNn", "TGCAtgcaNn")
TOOL_VERSION = "genoarch_refdata_runtime_ext-0.1.0"
LIFT_FAILURE = "LIFT_FAILURE"
ROUTE_CLOSED = "route_closed"

# (source, target) -> ordered candidate routes with the registry resource that supplies each (SF5 4.4 router and the SF5 seed). Reverse GRCh38 to GRCh37 has
# no chain in the seed; only the Ensembl map (single variants, panels) is listed for it. UNVERIFIED beyond the spec text.
ROUTE_TABLE: dict[tuple[str, str], tuple[tuple[str, str], ...]] = {
    ("GRCh37", "GRCh38"): (("ucsc_chain", "ucsc.chain.hg19ToHg38"), ("ensembl_map", "ensembl.rest.map")),
    ("GRCh38", "GRCh37"): (("ensembl_map", "ensembl.rest.map"),),
    ("GRCh38", "CHM13v2.0"): (("t2t_chain", "t2t.chain.grch38_to_chm13v2"),),
}
SINGLE_VARIANT_ONLY = frozenset({"ensembl_map"})


@dataclass(frozen=True)
class Chain:
    """One chain: reference (`t`) and query (`q`) names, sizes, strand of the query and the aligned blocks (t_start, q_start, size), 0-based."""

    chain_id: str
    t_name: str
    t_size: int
    q_name: str
    q_size: int
    q_strand: str
    blocks: tuple[tuple[int, int, int], ...]


def parse_chain(text: str) -> list[Chain]:
    """Read chain text. Raises ValueError for a malformed header, a data line before a header or a chain whose blocks do not end with a lone size."""
    chains: list[Chain] = []
    header: Optional[list[str]] = None
    rows: list[list[int]] = []

    def close() -> None:
        nonlocal header, rows
        if header is None:
            return
        t_pos, q_pos = int(header[5]), int(header[10])
        blocks: list[tuple[int, int, int]] = []
        for index, row in enumerate(rows):
            size = row[0]
            blocks.append((t_pos, q_pos, size))
            if len(row) == 3:
                t_pos += size + row[1]
                q_pos += size + row[2]
            elif index != len(rows) - 1 or len(row) != 1:
                raise ValueError("a chain ends with a line holding only a size")
        if not rows or len(rows[-1]) != 1:
            raise ValueError("a chain ends with a line holding only a size")
        chains.append(Chain(header[12], header[2], int(header[3]), header[7], int(header[8]), header[9], tuple(blocks)))
        header, rows = None, []

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if fields[0] == "chain":
            close()
            if len(fields) != 13 or fields[4] != "+" or fields[9] not in ("+", "-"):
                raise ValueError("a chain header has 12 fields after the word chain, a + reference strand and a + or - query strand")
            header = fields
        else:
            if header is None:
                raise ValueError("a chain data line before any header")
            rows.append([int(x) for x in fields])
    close()
    return chains


def chain_digest(chain_bytes: bytes) -> str:
    """SHA-256 of the chain file's bytes: the pin that goes in the manifest (M04 `chain_sha256`)."""
    return hashlib.sha256(chain_bytes).hexdigest()


class ChainPinMismatch(RuntimeError):
    """The chain bytes do not match the pinned digest: stop, keep both digests, never overwrite (SF5 section 7)."""

    def __init__(self, expected: str, got: str) -> None:
        self.expected, self.got = expected, got
        super().__init__(f"chain digest {got[:12]} differs from the pinned {expected[:12]}")


def _revcomp(seq: str) -> str:
    return seq.translate(_COMPLEMENT)[::-1]


@dataclass(frozen=True)
class LiftRecord:
    """One variant's outcome (kept locally; the report carries counts only)."""

    outcome: str
    strand_flipped: bool
    lifted: Optional[Variant]


class ChainLifter:
    """Lifts variants through parsed chains. `target_reference` reads bases on the target build; without it the REF check is skipped and said so in the
    report."""

    def __init__(self, chains: Sequence[Chain], *, target_reference: Optional[ReferenceReader] = None, target_contigs: Optional[Iterable[str]] = None) -> None:
        self._by_t: dict[str, list[Chain]] = {}
        for chain in chains:
            self._by_t.setdefault(chain.t_name, []).append(chain)
        self._reference = target_reference
        self._contigs = frozenset(target_contigs) if target_contigs is not None else None

    @property
    def ref_checked(self) -> bool:
        return self._reference is not None

    def _hits(self, contig: str, start0: int, length: int) -> tuple[list[tuple[Chain, int]], bool]:
        """Chains whose one block holds the whole span (with the query start), and whether some block held only the span's first base."""
        full: list[tuple[Chain, int]] = []
        partial = False
        for chain in self._by_t.get(contig, []):
            for t_start, q_start, size in chain.blocks:
                if t_start <= start0 < t_start + size:
                    if start0 + length <= t_start + size:
                        full.append((chain, q_start + (start0 - t_start)))
                    else:
                        partial = True
        return full, partial

    def lift(self, variant: Variant) -> LiftRecord:
        contig, pos, ref, alt = variant
        start0, length = pos - 1, max(len(ref), 1)
        hits, partial = self._hits(contig, start0, length)
        if len(hits) > 1:
            return LiftRecord("multi_hit", False, None)
        if not hits:
            return LiftRecord("partial" if partial else "unmapped", False, None)
        chain, q0 = hits[0]
        if chain.q_strand == "-":
            new_start0 = chain.q_size - (q0 + length)
            new_ref, new_alt, flipped = _revcomp(ref), _revcomp(alt), True
        else:
            new_start0, new_ref, new_alt, flipped = q0, ref, alt, False
        if self._contigs is not None and chain.q_name not in self._contigs:
            return LiftRecord("contig_not_in_target", flipped, None)
        new_pos = new_start0 + 1
        if self._reference is None:
            return LiftRecord("mapped", flipped, (chain.q_name, new_pos, new_ref, new_alt))
        target = self._reference(chain.q_name, new_pos, new_pos + len(new_ref) - 1).upper()
        if target == new_ref.upper():
            return LiftRecord("mapped", flipped, (chain.q_name, new_pos, new_ref, new_alt))
        if len(new_ref) == len(new_alt) == 1 and target == new_alt.upper():
            return LiftRecord("mapped_ref_swapped", flipped, (chain.q_name, new_pos, new_alt, new_ref))
        return LiftRecord("ref_mismatch_unrecovered", flipped, None)


@dataclass(frozen=True)
class LiftReport:
    """SF5 section 2 `LiftReport`: counts only, never a locus."""

    route: str
    src_build: str
    dst_build: str
    chain_sha256: Optional[str]
    tool_version: str
    n_in: int
    outcome: Mapping[str, int]
    strand_flipped: int
    failure_rate: float
    abstain: bool
    oracle: Optional[Mapping[str, Any]] = None
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "route": self.route,
            "src_build": self.src_build,
            "dst_build": self.dst_build,
            "chain_sha256": self.chain_sha256,
            "tool_version": self.tool_version,
            "n_in": self.n_in,
            "outcome": {k: int(self.outcome[k]) for k in LIFT_OUTCOMES},
            "strand_flipped": self.strand_flipped,
            "failure_rate": self.failure_rate,
            "abstain": self.abstain,
            "note": self.note,
        }
        if self.oracle is not None:
            out["oracle"] = dict(self.oracle)
        return out


def build_report(
    records: Iterable[LiftRecord],
    *,
    route: str,
    src_build: str,
    dst_build: str,
    chain_sha256: Optional[str],
    settings: Settings = Settings(),
    oracle: Optional[Mapping[str, Any]] = None,
    ref_checked: bool = True,
) -> LiftReport:
    """Count the records into the seven outcomes. Failure above `settings.lift_failure_max` (2 percent) sets abstain; an empty input does not."""
    outcome = {k: 0 for k in LIFT_OUTCOMES}
    flipped = 0
    n_in = 0
    for record in records:
        outcome[record.outcome] += 1
        flipped += 1 if record.strand_flipped and record.outcome in ("mapped", "mapped_ref_swapped") else 0
        n_in += 1
    failures = sum(outcome[k] for k in LIFT_FAILURES)
    rate = round(failures / n_in, 4) if n_in else 0.0
    # VER20-58-1: the reported rate is rounded for display; the abstain flag compares the unrounded ratio (2.005 percent used to round to 0.02 and pass).
    abstain = bool(n_in) and failures / n_in > settings.lift_failure_max
    note = "per-locus outcomes stay in the local variant-level report; this aggregate carries counts only"
    if not ref_checked:
        note += "; the REF check on the target slice was skipped (no target reference was given)"
    return LiftReport(route, src_build, dst_build, chain_sha256, TOOL_VERSION, n_in, outcome, flipped, rate, abstain, oracle, note)


@dataclass(frozen=True)
class RouteChoice:
    """The router's answer: the route and its resource, or `none` with the closed routes and why each was closed."""

    route: str
    resource_id: Optional[str]
    closed: tuple[tuple[str, str], ...]
    code: Optional[str] = None
    reason: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {"route": self.route, "resource_id": self.resource_id, "closed": [list(c) for c in self.closed], "code": self.code, "reason": self.reason}


def failure_detail(report: LiftReport, settings: Settings = Settings()) -> str:
    """The text of the failure-rate abstention. The share is the unrounded ratio of failed records to six places: the report's own `failure_rate` is rounded
    to four, so in the 2.00 to 2.005 percent band it would read 'failure rate 0.02 is above 0.02' (VER20-09)."""
    failed = sum(report.outcome[k] for k in LIFT_FAILURES)
    share = failed / report.n_in if report.n_in else 0.0
    return f"failure rate {share:.6f} is above {settings.lift_failure_max}"


def choose_route(registry: Registry, src_build: str, dst_build: str, settings: Settings = Settings(), *, single_variant: bool = False) -> RouteChoice:
    """First permitted route for (source, target) under the licence gate and the operator profile; a bulk request skips single-variant routes."""
    candidates = ROUTE_TABLE.get((src_build, dst_build), ())
    closed: list[tuple[str, str]] = []
    for route, resource_id in candidates:
        if route in SINGLE_VARIANT_ONLY and not single_variant:
            closed.append((route, "single_variant_only"))
            continue
        entry = registry.get(resource_id)
        if entry is None:
            closed.append((route, "unregistered_resource"))
            continue
        gate = evaluate(entry, None, settings)
        if gate.route_open:
            return RouteChoice(route, resource_id, tuple(closed))
        closed.append((route, gate.reason or "route_closed"))
    return RouteChoice("none", None, tuple(closed), LIFT_FAILURE, ROUTE_CLOSED if candidates else "no_route_listed")


def round_trip(variants: Sequence[Variant], forward: Callable[[Variant], LiftRecord], back: Callable[[Variant], LiftRecord]) -> dict[str, int]:
    """Lift each variant there and back. Counts: n, lifted (outcome mapped or swapped), back_failed (could not lift back) and discordant (came back
    different)."""
    counts = {"n": 0, "lifted": 0, "back_failed": 0, "discordant": 0}
    for variant in variants:
        counts["n"] += 1
        first = forward(variant)
        if first.lifted is None:
            continue
        counts["lifted"] += 1
        second = back(first.lifted)
        if second.lifted is None:
            counts["back_failed"] += 1
        elif second.lifted != variant:
            counts["discordant"] += 1
    return counts


def classify_ensembl_response(response: Mapping[str, Any]) -> tuple[str, bool]:
    """Classify one Ensembl `map` answer (from a fixture): (outcome, strand_flipped). An empty `mappings` array is `unmapped`, never a silent drop;
    two or more mappings are `multi_hit`; a changed span length is `partial` (this package's definition, as in the SF5 reference)."""
    mappings = response.get("mappings", [])
    if not mappings:
        return "unmapped", False
    if len(mappings) > 1:
        return "multi_hit", False
    original, mapped = mappings[0]["original"], mappings[0]["mapped"]
    if original["end"] - original["start"] != mapped["end"] - mapped["start"]:
        return "partial", False
    return "mapped", original["strand"] != mapped["strand"]


@dataclass(frozen=True)
class LiftAbstention:
    """A closed route or a failure above the limit, as the S02 code `LIFT_FAILURE` with a reason (SF5 section 5)."""

    code: str
    reason: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "reason": self.reason, "detail": self.detail}


def lift_all(
    registry: Registry,
    variants: Sequence[Variant],
    src_build: str,
    dst_build: str,
    *,
    chain_bytes: Optional[bytes],
    pinned_sha256: Optional[str],
    target_reference: Optional[ReferenceReader] = None,
    target_contigs: Optional[Iterable[str]] = None,
    settings: Settings = Settings(),
) -> tuple[Optional[LiftReport], Optional[LiftAbstention], list[LiftRecord]]:
    """Route, check the chain against its pin, lift every variant and report. A closed route returns an abstention; so does a failure rate above the limit
    (the report is still returned, with `abstain` true). The chain digest must equal `pinned_sha256`."""
    choice = choose_route(registry, src_build, dst_build, settings, single_variant=len(variants) == 1)
    if choice.route == "none":
        return None, LiftAbstention(LIFT_FAILURE, choice.reason or ROUTE_CLOSED, "no permitted route between these builds under the declared profile"), []
    if choice.route not in ("ucsc_chain", "t2t_chain"):
        return None, LiftAbstention(LIFT_FAILURE, "route_not_offline", "this route needs a live service; only a recorded answer can be classified here"), []
    if chain_bytes is None or pinned_sha256 is None:
        return None, LiftAbstention(LIFT_FAILURE, "chain_not_held", "the pinned chain bytes are not held, so nothing was substituted"), []
    got = chain_digest(chain_bytes)
    if got != pinned_sha256:
        raise ChainPinMismatch(pinned_sha256, got)
    lifter = ChainLifter(parse_chain(chain_bytes.decode("utf-8")), target_reference=target_reference, target_contigs=target_contigs)
    records = [lifter.lift(v) for v in variants]
    report = build_report(
        records, route=choice.route, src_build=src_build, dst_build=dst_build, chain_sha256=got, settings=settings, ref_checked=lifter.ref_checked
    )
    if report.abstain:
        return (
            report,
            LiftAbstention(LIFT_FAILURE, "failure_rate_above_limit", failure_detail(report, settings)),
            records,
        )
    return report, None, records
