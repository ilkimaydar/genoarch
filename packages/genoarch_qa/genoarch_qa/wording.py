"""Wording checks: the headline-pair rule for text files and the research-use-only and HPO lint for release notes (SL10 section 4.2).

`check_headline_pair` is written fresh from the rule, not from FIX02's script: the Step 1 headline figures (disease top-1 0.613, gene top-1 0.658, measured with
the case's own paper in the index) may be written only with the strict leave-publication-out figures of the same metric (0.232, 0.305) within a window
of characters, and with a label that says which kind of number each is (decision D-130; SX1 17e: "a headline prints only beside its strict sibling").
The figures are parameters, so a later evaluation can supply its own pairs.
"""
from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .constants import RELEASE_NOTE_HEADINGS
from .engine import Measurement

WINDOW = 400
ROUNDED_CONTEXT_WINDOW = 150
LABEL = re.compile(r"own[- ]paper|own[- ]source|overlap|latest[- ]release|leave[- ]publication[- ]out|\bLPO\b|\bstrict\b|as-of", re.I)


@dataclass(frozen=True)
class MetricPair:
    """One metric: the headline forms, the strict forms, and the words that tell a rounded form belongs to this metric."""

    name: str
    headline: tuple[str, ...]
    headline_rounded: tuple[str, ...]
    strict: tuple[str, ...]
    context: str


DEFAULT_PAIRS = (
    MetricPair("disease top-1", ("0.613", "61.3%"), ("0.61", "61%"), ("0.232", "23.2%", "0.23"), r"disease[^.\n]{0,60}top[- ]?1|top[- ]?1[^.\n]{0,60}disease"),
    MetricPair("gene top-1", ("0.658", "65.8%"), ("0.66", "66%"), ("0.305", "30.5%", "0.31"), r"gene[^.\n]{0,60}top[- ]?1|top[- ]?1[^.\n]{0,60}gene"),
)


@dataclass(frozen=True)
class Finding:
    """One wording problem: a code, the 1-based line, the text matched, and what is wrong."""

    code: str
    line: int
    match: str
    detail: str


def _pattern(form: str) -> re.Pattern[str]:
    if form.endswith("%"):
        number = re.escape(form[:-1].rstrip())
        return re.compile(rf"(?<![0-9.]){number}\s?(?:%|percent)")
    return re.compile(rf"(?<![0-9.]){re.escape(form)}(?![0-9])")


def _spans(text: str, forms: Sequence[str]) -> list[tuple[int, int]]:
    return sorted({m.span() for form in forms for m in _pattern(form).finditer(text)})


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def check_headline_pair(text: str, pairs: Sequence[MetricPair] = DEFAULT_PAIRS, window: int = WINDOW, allow_lines: Collection[int] = ()) -> list[Finding]:
    """Findings for every headline figure that has no strict sibling of its metric within `window` characters (HEADLINE_WITHOUT_STRICT), or no label word
    there (HEADLINE_UNLABELLED). A rounded form counts only with its metric's context words within 150 characters. Findings are in text order."""
    findings: list[Finding] = []
    for pair in pairs:
        strict_spans = _spans(text, pair.strict)
        context = re.compile(pair.context, re.I)
        hits = _spans(text, pair.headline)
        for start, end in _spans(text, pair.headline_rounded):
            around = text[max(0, start - ROUNDED_CONTEXT_WINDOW): end + ROUNDED_CONTEXT_WINDOW]
            if context.search(around) and not any(s <= start < e for s, e in hits):
                hits.append((start, end))
        for start, end in sorted(hits):
            line = _line_of(text, start)
            if line in allow_lines:
                continue
            near = any(s < end + window and e > start - window for s, e in strict_spans)
            shown = text[start:end]
            if not near:
                detail = f"{pair.name}: no strict figure ({', '.join(pair.strict)}) within {window} characters"
                findings.append(Finding("HEADLINE_WITHOUT_STRICT", line, shown, detail))
            elif not LABEL.search(text[max(0, start - window): end + window]):
                detail = f"{pair.name}: no label (own paper, overlap, strict, as-of) within {window} characters"
                findings.append(Finding("HEADLINE_UNLABELLED", line, shown, detail))
    return sorted(findings, key=lambda f: (f.line, f.match, f.code))


def check_headline_pair_files(paths: Sequence[Path], allowlist: Optional[Mapping[str, Collection[int]]] = None,
                              window: int = WINDOW) -> dict[str, list[Finding]]:
    """Run the check over text files. `allowlist` maps a path as given to the line numbers that are exempt (a reviewed quotation of the headline itself)."""
    out: dict[str, list[Finding]] = {}
    for path in paths:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        found = check_headline_pair(text, window=window, allow_lines=(allowlist or {}).get(str(path), ()))
        if found:
            out[str(path)] = found
    return out


def headline_pair_measurement(findings: Mapping[str, Sequence[Finding]], files_checked: int, pins: Optional[Mapping[str, str]] = None) -> Measurement:
    """The `EVAL-HEADLINE-PAIR` measurement: NOT_RUN when no file was checked, FAIL on any finding, else PASS."""
    pins_out = dict(pins) if pins is not None else None
    if files_checked <= 0:
        return Measurement(criterion_id="EVAL-HEADLINE-PAIR", status="NOT_RUN", reason_code="NOT_RUN", note="no text file was checked", pins=pins_out)
    count = sum(len(v) for v in findings.values())
    if count:
        first = next(iter(sorted(findings)))
        return Measurement(criterion_id="EVAL-HEADLINE-PAIR", status="FAIL", measured=f"{count} finding(s) in {len(findings)} file(s)",
                           note=f"first: {first} line {findings[first][0].line}"[:300], pins=pins_out)
    return Measurement(criterion_id="EVAL-HEADLINE-PAIR", status="PASS", measured=f"{files_checked} file(s) checked, no finding", pins=pins_out)


# ---- release-note lint (SL10 section 4.2) -------------------------------------------------------------------------------------------------------
RUO_VARIANT = re.compile(r"research[\s-]+use[\s-]+only|for[\s-]+research[\s-]+(?:use|purposes)[\s-]+only|research[\s-]+only", re.I)
DATE = re.compile(r"\b[0-9]{4}-[0-9]{2}-[0-9]{2}\b")


def lint_release_notes(text: str, ruo_notice: Optional[str], hpo_version: Optional[str], hpo_date: Optional[str],
                       required_headings: Sequence[str] = RELEASE_NOTE_HEADINGS) -> list[Finding]:
    """Lint release-note text: the approved research-use-only notice appears verbatim and no other research-use-only wording does; the HPO version and date
    are shown and no other date stands in an HPO line; the Keep a Changelog headings and "Numbers that moved" are present.

    `ruo_notice` is the approved A9 text. A9's notice is a draft awaiting legal review, so no text is built in: with None the finding is RUO_NOTICE_UNSET.
    """
    findings: list[Finding] = []
    spans: list[tuple[int, int]] = []
    if not ruo_notice:
        findings.append(Finding("RUO_NOTICE_UNSET", 0, "", "the approved research-use-only notice was not supplied"))
    else:
        start = text.find(ruo_notice)
        while start >= 0:
            spans.append((start, start + len(ruo_notice)))
            start = text.find(ruo_notice, start + len(ruo_notice))
        if not spans:
            findings.append(Finding("RUO_MISSING", 0, "", "the approved research-use-only notice does not appear verbatim"))
    for m in RUO_VARIANT.finditer(text):
        if not any(s <= m.start() and m.end() <= e for s, e in spans):
            findings.append(Finding("RUO_VARIANT", _line_of(text, m.start()), m.group(), "research-use-only wording outside the approved notice"))
    if not hpo_version or not hpo_date:
        findings.append(Finding("HPO_PIN_UNSET", 0, "", "the HPO version or date to compare with was not supplied"))
    else:
        hpo_lines = [(n, line) for n, line in enumerate(text.splitlines(), start=1) if "HPO" in line]
        if not any(hpo_version in line and hpo_date in line for _, line in hpo_lines):
            findings.append(Finding("HPO_MISSING", 0, "", "no line with HPO shows both the version and the date"))
        for n, line in hpo_lines:
            for found in DATE.findall(line):
                if found != hpo_date:
                    findings.append(Finding("HPO_ALTERED", n, found, "a date in an HPO line differs from the pinned HPO date"))
    for heading in required_headings:
        if not re.search(rf"^#{{1,3}}\s+{re.escape(heading)}\s*$", text, re.M):
            findings.append(Finding("HEADING_MISSING", 0, heading, "a required heading is missing"))
    return sorted(findings, key=lambda f: (f.line, f.code, f.match))


def lint_measurement(findings: Sequence[Finding], pins: Optional[Mapping[str, str]] = None) -> Measurement:
    """The `SL10-RUO-LINT` measurement: NOT_RUN with OWNER_INPUT_MISSING while the approved notice is unset, FAIL on any other finding, else PASS."""
    pins_out = dict(pins) if pins is not None else None
    if any(f.code in ("RUO_NOTICE_UNSET", "HPO_PIN_UNSET") for f in findings):
        return Measurement(criterion_id="SL10-RUO-LINT", status="NOT_RUN", reason_code="OWNER_INPUT_MISSING",
                           note="the approved notice or the HPO pin was not supplied", pins=pins_out)
    if findings:
        return Measurement(criterion_id="SL10-RUO-LINT", status="FAIL", measured=f"{len(findings)} finding(s)", note=f"first: {findings[0].code}",
                           pins=pins_out)
    return Measurement(criterion_id="SL10-RUO-LINT", status="PASS", measured="no finding", pins=pins_out)
