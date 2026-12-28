"""VCF header policy: which header lines may be kept, and what happens to the sample columns (SF3 task F3-06; S02 section 4.1).

SF3 section 4.3 says VCF headers follow S02's list. S02 section 4.1 names the free-text header keys that stay in the sandbox and are never stored
(`##commandline`, `##source`, `##SAMPLE`, `##PEDIGREE`, `##reference`) and says that headers "pass an allow-list", but S02 gives no list (UNVERIFIED: it was
searched for in the specification and its two example files). So this module holds the mechanism and no invented list:

* the five named keys are always dropped;
* every other meta-information line is dropped unless its key is in the allow-list the caller passes (the default allow-list is empty, the strictest reading);
* a kept line is dropped anyway when a pattern rule of `genoarch_privacy` finds an identifier in it;
* a kept line is copied whole into `HeaderPlan.kept`: the pattern rules find identifier shapes, not a name or other free text, so an allow-list entry for a key
  that can carry free text (a note, the description of an INFO line) puts that text into the plan. The default allow-list is empty and the choice of keys is the
  caller's (VER19-017);
* the column line keeps its fixed columns, and each sample column becomes `sample_1`, `sample_2`, ... by position, so no sample name survives;
* a report row never holds a header value, only the key when it is a short plain token.

Nothing here reads a file or the network: it takes the header lines as strings.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from genoarch_privacy.rules import find_rule_hits

S02_FREE_TEXT_HEADERS = ("commandline", "source", "SAMPLE", "PEDIGREE", "reference")  # S02 section 4.1, level D0
DEFAULT_HEADER_ALLOW: frozenset[str] = frozenset()  # S02 gives no allow-list (UNVERIFIED); the caller passes one
FIXED_COLUMNS = ("#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT")
MAX_HEADER_LINES = 50_000
_KEY = re.compile(r"^##([A-Za-z0-9_]{1,40})=")
_PLAIN_KEY = re.compile(r"^[A-Za-z0-9_]{1,40}$")
_DROPPED_FREE_TEXT = frozenset(k.casefold() for k in S02_FREE_TEXT_HEADERS)


@dataclass(frozen=True)
class HeaderRow:
    line: int  # 1-based position among the header lines
    key: str  # the meta-information key when it is a short plain token, else `<header>`; `#CHROM` for the column line
    action: str  # keep | drop | replace
    rule: str


@dataclass(frozen=True)
class HeaderPlan:
    rows: tuple[HeaderRow, ...]
    kept: tuple[str, ...]  # the cleaned header lines, in order
    n_samples: int


def plan_vcf_headers(lines: Iterable[str], allow: Iterable[str] = DEFAULT_HEADER_ALLOW) -> HeaderPlan:
    """Apply the policy to the header lines (the lines that start with `#`; reading stops at the first line that does not).

    `allow` holds the meta-information keys (without the `##`) that may be kept; matching ignores case. Pure: the same input gives the same plan.
    """
    allowed = frozenset(str(k).casefold() for k in allow)
    rows: list[HeaderRow] = []
    kept: list[str] = []
    n_samples = 0
    for number, line in enumerate(lines, start=1):
        if number > MAX_HEADER_LINES:
            raise ValueError(f"more than {MAX_HEADER_LINES} header lines")
        text = line.rstrip("\r\n")
        if not text.startswith("#"):
            break
        if text.startswith("##"):
            match = _KEY.match(text)
            key = match.group(1) if match else None
            shown = key if key and _PLAIN_KEY.match(key) else "<header>"
            if key is None:
                rows.append(HeaderRow(number, shown, "drop", "a meta line without a key=value form is not on the allow-list"))
            elif key.casefold() in _DROPPED_FREE_TEXT:
                rows.append(HeaderRow(number, shown, "drop", "S02 section 4.1: free-text header, sandbox only"))
            elif key.casefold() not in allowed:
                rows.append(HeaderRow(number, shown, "drop", "key is not on the allow-list"))
            elif find_rule_hits(text):
                rows.append(HeaderRow(number, shown, "drop", "key is allowed, but the line holds an identifier-like pattern"))
            else:
                rows.append(HeaderRow(number, shown, "keep", "key is on the allow-list"))
                kept.append(text)
            continue
        columns = text.split("\t")
        fixed = [c for c in columns[: len(FIXED_COLUMNS)] if c in FIXED_COLUMNS]
        n_samples = max(0, len(columns) - len(FIXED_COLUMNS))
        if columns[0] != "#CHROM":
            rows.append(HeaderRow(number, "<header>", "drop", "a column line must start with #CHROM"))
            continue
        replaced = fixed + [f"sample_{i}" for i in range(1, n_samples + 1)]
        kept.append("\t".join(replaced))
        rows.append(HeaderRow(number, "#CHROM", "replace", "sample columns renamed by position"))
    return HeaderPlan(tuple(rows), tuple(kept), n_samples)
