"""Call QC (S20 §4.1, §5; backlog S20-05): build from header contigs, sex copy state, counts, burden, and the chrM hand-off record.

S02's change for SV-only files (S20 §2) is that the build comes from header contigs only: `verified` is false and the tier is capped at B. The content-based
build test of
S02 §4.3 needs reference sites and is not part of this step. A header that names no contig lengths leaves the declared build as the only source (S20 ex).
CHM13 and a
header that contradicts the declared build give BUILD_UNDETERMINED (S02 §7): no event is passed on. S02 has no package yet: `S02Sex` in `inputs.py` is the
integration shim.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Optional

from genoarch_interop import build_from_lengths, normalise_build

from .constants import SEXCHROMS
from .models import Event, ParseResult


def determine_build(declared: str, header_lengths: Sequence[dict[str, int]]) -> dict[str, Any]:
    """The `qc.build` block: `determined` (None when undetermined), `declared`, `source`, `verified` (always False for an SV-only file), `tier_cap` ("B")
    and `reason`.

    `header_lengths` holds one contig-length mapping per input file. Lengths that name a supported build must agree with each other and with the declared
    build; lengths of
    an unsupported build (CHM13) or a conflict make the build undetermined, with the reason that S02 §7 words.
    """
    base: dict[str, Any] = {"declared": declared, "verified": False, "tier_cap": "B"}
    if normalise_build(declared) is None:
        return {**base, "determined": None, "source": "declared", "reason": f"build {declared} is not supported"}
    found: set[str] = set()
    for lengths in header_lengths:
        build, evidence = build_from_lengths(lengths)
        if evidence == "unsupported":
            return {**base, "determined": None, "source": "header contig lengths", "reason": "build CHM13 is not supported"}
        if evidence == "conflict":
            return {**base, "determined": None, "source": "header contig lengths", "reason": "the header contig lengths match more than one build"}
        if build is not None:
            found.add(build)
    if len(found) > 1 or (found and declared not in found):
        return {**base, "determined": None, "source": "header contig lengths", "reason": "the header contig lengths disagree with the declared build"}
    if found:
        return {**base, "determined": declared, "source": "header contig lengths agree with the declared build"}
    return {**base, "determined": declared, "source": "declared; header has no contig lengths"}


def sex_check(events: Sequence[Event], sex: Optional[str]) -> dict[str, Any]:
    """The `sex_copy_state` check: `ok` when sex is resolved or no event is on X or Y, `unresolved` when an X or Y event exists and sex is not resolved."""
    on_sex_chrom = sum(1 for e in events if e.chrom in SEXCHROMS)
    state = "unresolved" if on_sex_chrom and sex is None else "ok"
    return {"metric": "sex_copy_state", "value": on_sex_chrom, "state": state}


def burden_check(events: Sequence[Event]) -> dict[str, Any]:
    """The `sv_burden` check: the event count with state `unreferenced`, because no reference burden distribution exists in this step (S20 ex)."""
    return {"metric": "sv_burden", "value": len(events), "state": "unreferenced"}


def counts(parsed: Sequence[ParseResult], sv_calls: int, cnv_calls: int) -> dict[str, int]:
    """`{records, sv, cnv, dropped}` of S20 §2: file records read, SV-file calls kept, table calls kept, records dropped."""
    return {"records": sum(p.records for p in parsed), "sv": sv_calls, "cnv": cnv_calls, "dropped": sum(len(p.drops) for p in parsed)}


def file_checks(parsed: dict[str, ParseResult], unbuilt: Sequence[tuple[str, str]]) -> list[dict[str, Any]]:
    """Per-file checks: drop counts by code, truncation, breakend pairs, and every file kind this package does not parse (reported, never skipped silently)."""
    checks: list[dict[str, Any]] = []
    for name in sorted(parsed):
        result = parsed[name]
        for code, n in result.drop_counts().items():
            checks.append({"metric": f"dropped:{code}", "file": name, "value": n, "state": "records_dropped"})
        if result.truncated:
            checks.append({"metric": "file_truncated", "file": name, "value": result.records, "state": "record_cap_reached"})
        if result.mates_merged:
            checks.append({"metric": "breakend_pairs", "file": name, "value": result.mates_merged, "state": "ok"})
    for kind, name in unbuilt:
        checks.append({"metric": f"file_kind:{kind}", "file": name, "value": None, "state": "not_built"})
    return checks


def mt_handoff(events: Sequence[Event]) -> list[str]:
    """Ids of the chrM events: S20 parses them and hands them to Step 4's mtDNA module (S20 §4.6); they get no class here."""
    return [e.id for e in events if e.chrom == "MT"]
