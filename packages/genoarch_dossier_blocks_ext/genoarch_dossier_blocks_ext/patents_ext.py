"""SB12-18 leftovers: the rights statement and the terms gate of 15e (patent families).

SB12-D4 default (DEFAULT_ASSUMED): 15e moves to ``later`` and release 1 ships the ABSTAINED state. The five candidate sources of SB12 section 3 all
have terms unread. ``build_patents`` lets a source's response through only when a person's terms record says ``read`` on or before the run date;
a response that claims ``read`` without that record is refused (AT-15E, E03). Every output carries a rights statement of one line per candidate
source in alphabetical order (RT01-068). Claims are never read; the counsel questions are the sibling package's templates. The real source readers are
not built: all terms are UNVERIFIED and LICENCE-flagged, so the only input is the invented response of the specification's example folder.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from genoarch_translation import BlockCase, texts
from genoarch_translation.builders import build_s15e
from genoarch_translation.inputs import PatentResponse
from genoarch_translation.models import S15eOutput
from genoarch_translation.vocab import PATENT_CANDIDATES

from .base import Ext, unverified
from .defaults import DEFAULT_SETTINGS, DefaultLabel, DefaultSettings, label, licence_label
from .terms import TermsLedger


class SourceNotEnabled(PermissionError):
    """A patent source was used without a person's record that its terms were read."""


class PatentsReport(Ext):
    release: str
    block_built: bool
    rights_statement: List[str]
    banner: str
    default_assumed: List[DefaultLabel]
    unverified: List[str]


def rights_statement(ledger: TermsLedger, run_date_text: Optional[str] = None) -> List[str]:
    """One line per candidate source, alphabetical (never ranked), with its terms state from the person-entered ledger."""
    from datetime import date

    run_date = date.fromisoformat(run_date_text) if run_date_text else None
    return [f"{source}: terms {ledger.state(source, run_date).replace('_', ' ')}" for source in sorted(PATENT_CANDIDATES)]


def build_patents(
    case: BlockCase, response: Optional[PatentResponse], ledger: TermsLedger, settings: DefaultSettings = DEFAULT_SETTINGS
) -> Tuple[Optional[S15eOutput], PatentsReport]:
    """The 15e block under SB12-D4 and the terms gate. ``drop`` returns no block; ``later`` and ``r2`` differ only in the release label."""
    release = {"later": "Later", "r2": "R2", "drop": "dropped"}[settings.d4_patent_release]
    state_map = ledger.as_map(case.run_date)
    block: Optional[S15eOutput] = None
    if settings.d4_patent_release != "drop":
        if response is not None and response.terms_state == "read" and state_map.get(response.source) != "read":
            raise SourceNotEnabled("the response says its terms were read, but no person's record on or before the run date says so")
        block = build_s15e(case, response if response is not None and state_map.get(response.source) == "read" else None)
    report = PatentsReport(
        release=release,
        block_built=block is not None,
        rights_statement=rights_statement(ledger, case.run_date.isoformat()),
        banner=texts.SB12_FIXED["patent_note"],
        default_assumed=[label("SB12-D4", settings), licence_label("LICENCE:patent_sources")],
        unverified=[unverified("15e", "all_patent_source_terms_unread"), unverified("15e", "uspto_patentsview_state")],
    )
    return block, report
