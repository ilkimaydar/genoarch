"""Checks in the style of the SB3 example checks (A3 on a pinned table, A4 over many as-of dates), run on any table a caller supplies (backlog SB3-08, SB3-10).

A3 asks of a table: does every row use a term the vocabulary maps (zero UNMAPPED), is every gene an HGNC curie, and do the conflict levels match the
expected levels
when a caller gives them. A4 asks of the as-of rule: over a spread of dates, `exact` appears only with an archive pin on or before the date,
`approximate` only when
the row-date filter was admitted, and everything else is refused. One finding of the second-agent review (VER12-018, an as-of date later than the newest archive
is still labelled `exact`) is not fixed here: the harness reports it as OPEN_FINDING whenever a date later than the newest archive gets `exact`.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Dict, List, Literal, Mapping, Optional, Sequence, Tuple

from genoarch_mito_validity import ArchivedTable, GenCCRow, PinInfo, ValidityStore, select_view

from ._base import NOTICE, Strict
from .assumed import DEFAULT_SETTINGS, Settings
from .gencc import PairStore, resolve_validity

_HGNC = re.compile(r"^HGNC:[0-9]{1,8}$")
_FIRST_DATE = date(2020, 12, 1)  # the day the GenCC beta started in the 4c rules, itself UNVERIFIED there


class CheckRow(Strict):
    """One line of a check run: a name, PASS, FAIL or OPEN_FINDING, and a short detail."""

    name: str
    status: Literal["PASS", "FAIL", "OPEN_FINDING"]
    detail: str = ""


def _row(name: str, ok: bool, detail: str = "") -> CheckRow:
    return CheckRow(name=name, status="PASS" if ok else "FAIL", detail=detail)


def check_gencc_rows(rows: Sequence[GenCCRow], *, require_hgnc: bool = True) -> Tuple[CheckRow, ...]:
    """A3 on a table: no unmapped term, every gene an HGNC curie (when required), no empty table."""
    store = PairStore(rows)
    unmapped = store.unmapped_terms()
    bad_genes = sorted({r.gene for r in rows if not _HGNC.match(r.gene)}) if require_hgnc else []
    return (
        _row("table_not_empty", len(rows) > 0, f"{len(rows)} rows"),
        _row("zero_unmapped_terms", not unmapped, f"unmapped: {', '.join(unmapped)}" if unmapped else "every term maps"),
        _row("gene_ids_are_hgnc", not bad_genes, f"not HGNC: {', '.join(bad_genes[:5])}" if bad_genes else "all genes are HGNC curies"),
    )


def check_levels(rows: Sequence[GenCCRow], expected: Mapping[str, Sequence[bool]]) -> Tuple[CheckRow, ...]:
    """The gene-wide conflict levels for each gene in `expected`, from the base package's own function."""
    from genoarch_mito_validity import conflict_levels

    out: List[CheckRow] = []
    for gene, want in sorted(expected.items()):
        got = conflict_levels([r for r in rows if r.gene == gene])
        out.append(_row(f"levels_{gene}", tuple(got) == tuple(want), f"got {list(got)}, expected {list(want)}"))
    return tuple(out)


def spread_dates(first: str, last: str, n: int = 20) -> Tuple[str, ...]:
    """`n` dates from `first` to `last`, evenly spaced and always including both ends."""
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    if n < 2 or b < a:
        raise ValueError("n is at least 2 and last is not before first")
    step = (b - a).days / (n - 1)
    return tuple((a + timedelta(days=round(step * i))).isoformat() for i in range(n))


def asof_harness(
    rows: Sequence[GenCCRow],
    pin: PinInfo,
    *,
    archives: Sequence[ArchivedTable] = (),
    dates: Sequence[str],
    row_filter_admitted: bool = False,
) -> Tuple[CheckRow, ...]:
    """A4 over a list of dates. The base package's own `select_view` gives the label; the harness checks the label against the rule."""
    store = ValidityStore(rows=tuple(rows), pin=pin, archives=tuple(archives), row_filter_admitted=row_filter_admitted)
    newest = max((a.pin_date for a in archives), default=None)
    problems: List[str] = []
    seen: Dict[str, int] = {"exact": 0, "approximate": 0, "refused": 0}
    later_than_newest_is_exact: List[str] = []
    for text in dates:
        day = date.fromisoformat(text)
        quality, _, _ = select_view(store, day)
        seen[quality] = seen.get(quality, 0) + 1
        usable = [a for a in archives if date.fromisoformat(a.pin_date) <= day]
        if quality == "exact" and not usable:
            problems.append(f"{text}: exact without an archive pin")
        if quality == "approximate" and (not row_filter_admitted or usable):
            problems.append(f"{text}: approximate without an admitted row filter, or with an archive available")
        if quality == "refused" and day >= _FIRST_DATE and (usable or row_filter_admitted):
            problems.append(f"{text}: refused although an archive or an admitted filter could answer")
        if day < _FIRST_DATE and quality != "refused":
            problems.append(f"{text}: answered before the GenCC beta")
        if quality == "exact" and newest is not None and day > date.fromisoformat(newest):
            later_than_newest_is_exact.append(text)
    out = [
        _row("asof_labels_follow_the_rule", not problems, "; ".join(problems[:3]) if problems else f"{len(list(dates))} dates, labels {dict(seen)}"),
        _row("no_exact_without_archive", seen["exact"] == 0 or bool(archives), f"{seen['exact']} exact answers, {len(archives)} archive pins"),
    ]
    if later_than_newest_is_exact:
        out.append(
            CheckRow(
                name="VER12-018_exact_after_newest_archive",
                status="OPEN_FINDING",
                detail=f"{len(later_than_newest_is_exact)} dates later than the newest archive pin are labelled exact; the base package is not changed here",
            )
        )
    return tuple(out)


def run_checks(
    rows: Sequence[GenCCRow],
    pin: PinInfo,
    genes: Sequence[str],
    *,
    expected_levels: Optional[Mapping[str, Sequence[bool]]] = None,
    archives: Sequence[ArchivedTable] = (),
    dates: Sequence[str] = (),
    row_filter_admitted: bool = False,
    settings: Settings = DEFAULT_SETTINGS,
    require_hgnc: bool = True,
) -> Tuple[CheckRow, ...]:
    """A3, the levels, A4 and one run of the resolver (which must not abstain on a non-empty table and gene list)."""
    result = resolve_validity(genes, rows, pin, settings=settings, archives=archives, row_filter_admitted=row_filter_admitted)
    checks: List[CheckRow] = list(check_gencc_rows(rows, require_hgnc=require_hgnc))
    checks.append(_row("resolver_completes", result.verdict == "complete", f"verdict {result.verdict}"))
    checks.append(_row("notice_present", result.notice == NOTICE, "research-use notice on the output"))
    if expected_levels:
        checks.extend(check_levels(rows, expected_levels))
    if dates:
        checks.extend(asof_harness(rows, pin, archives=archives, dates=dates, row_filter_admitted=row_filter_admitted))
    return tuple(checks)


def render_checks(rows: Sequence[CheckRow]) -> str:
    """The check lines as text, one per check, with a final count line. The same input always gives the same bytes."""
    lines = [f"{row.status:<12} {row.name}  {row.detail}".rstrip() for row in rows]
    failed = sum(1 for r in rows if r.status == "FAIL")
    opened = sum(1 for r in rows if r.status == "OPEN_FINDING")
    lines.append(f"{len(rows)} checks, {failed} failed, {opened} open findings")
    return "\n".join(lines) + "\n"
