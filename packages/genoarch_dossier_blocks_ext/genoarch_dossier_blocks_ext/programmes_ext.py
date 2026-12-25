"""SB12-16 and SB12-17 leftovers: the criteria gap list for a reviewer, the criteria-file check, SB12-D7 and the reader-study stimulus sheet.

Criteria for a regulatory row come from its official page, read and signed off by a person (SB12-15, SB12-16: OWNER, LICENCE). This module writes
none: ``criteria_gaps`` lists the table rows that have no criteria yet and ``reviewer_worksheet_tsv`` turns the list into a blank draft. A criterion
text is in the reviewer's own words with no digits; ``check_criteria_file`` finds the breaches. SB12-D7 default (DEFAULT_ASSUMED): a collaborator signs
rows; the internal profile shows unsigned rows under a banner and the partner-share profile refuses them (the sibling builder does that); the other
two options are built here so that a different setting changes the output. The reader study of S15 task 18 needs an ethics review (OWNER): only its
stimulus sheet is prepared, with no participant field.
"""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from genoarch_translation import texts
from genoarch_translation.inputs import ProgrammeCriteria, RegulatoryTable
from genoarch_translation.models import S15dOutput
from genoarch_translation.vocab import CRITERION_KINDS

from .base import Ext, unverified
from .defaults import DEFAULT_SETTINGS, DefaultLabel, DefaultSettings, label

GAP_COLUMNS = ("reg_id", "jurisdiction", "instrument", "source_urls", "criterion_text_own_words", "criterion_kind", "reviewer_signs_off", "read_on")
STUDY_COLUMNS = ("item_id", "source_code", "text", "reader_comment")
STUDY_CODES = ("S15D-CANNOT_COMPARE", "S15D-NO_ROWS_AT_ASOF", "S15D-PROGRAMME_STATUS_UNVERIFIED")
STUDY_FIXED = ("programme_note", "person_note")
_STUDY_SLOTS = {"instrument": "SYNTH instrument", "reason": "no_population_figure", "date": "2026-12-23", "age": 120}


class D7Result(Ext):
    option: str
    profile: str
    n_rows: int
    n_unsigned: int
    banner: bool
    refused: bool
    block_kept: bool
    default_assumed: List[DefaultLabel]
    unverified: List[str]


def criteria_gaps(table: RegulatoryTable, criteria: ProgrammeCriteria) -> List[str]:
    """Ids of the table rows with no entry in the criteria file, sorted (the rows SB12-16 still needs criteria for)."""
    return sorted(row.id for row in table.rows if row.id not in criteria.programmes)


def _cell(value: str) -> str:
    value = value.replace("\t", " ").replace("\n", " ").replace("\r", " ")
    return "'" + value if value.startswith(("=", "+", "-", "@")) else value


def reviewer_worksheet_tsv(table: RegulatoryTable, gap_ids: Sequence[str], header_lines: Sequence[str] = ()) -> str:
    """A blank draft for a qualified reviewer: the table facts in the first four columns, the rest empty. The reviewer reads the official page."""
    rows = {r.id: r for r in table.rows}
    lines = list(header_lines)
    lines.append(
        "# DRAFT for a qualified reviewer. Criteria come from the official page, in the reviewer's own words, no digits. Nothing is sent. Research use only."
    )
    lines.append("\t".join(GAP_COLUMNS))
    for rid in sorted(gap_ids):
        row = rows[rid]
        lines.append("\t".join(_cell(c) for c in (row.id, row.jurisdiction, row.instrument, " ".join(row.source_urls), "", "", "", "")))
    return "\n".join(lines) + "\n"


def check_criteria_file(criteria: ProgrammeCriteria, table: RegulatoryTable) -> List[str]:
    """Findings (``<reg_id>: <rule>``, sorted) for a criteria file against its table: unknown ids, digits in a text, a kind outside the list, a
    machine-comparable criterion without a threshold, an unreviewed file."""
    known = {r.id for r in table.rows}
    out: List[str] = []
    if not criteria.criteria_reviewed:
        out.append("file: criteria_not_reviewed")
    if criteria.table_version != table.table_version:
        out.append("file: table_version_differs")
    for rid, spec in criteria.programmes.items():
        if rid not in known:
            out.append(f"{rid}: reg_id_not_in_table")
        if not spec.modalities_reviewed:
            out.append(f"{rid}: modalities_not_reviewed")
        for c in spec.criteria:
            if any(ch.isdigit() for ch in c.text):
                out.append(f"{rid}: criterion_text_has_digits")
            if len(c.text) > 300:
                out.append(f"{rid}: criterion_text_too_long")
            if c.kind not in CRITERION_KINDS:
                out.append(f"{rid}: criterion_kind_not_in_list")
            if c.machine_comparable and c.threshold is None:
                out.append(f"{rid}: comparable_without_threshold")
    return sorted(set(out))


PROFILES = ("internal", "partner_share")  # the two redaction profiles of S15; there is no public profile


class UnknownProfile(ValueError):
    """The profile is not one of the two the package knows. The message is a closed code and never holds the value."""


def apply_d7(block: S15dOutput, profile: str, settings: DefaultSettings = DEFAULT_SETTINGS) -> Tuple[Optional[S15dOutput], D7Result]:
    """Apply SB12-D7 to a built 15d block for a profile. Default: internal shows unsigned rows under a banner, partner-share refuses them.

    A profile that is not ``internal`` or ``partner_share`` (a different case, a hyphen, ``public``, an empty word, None) is refused with ``UnknownProfile``: it
    must never keep the unsigned rows without the banner."""
    if not isinstance(profile, str) or profile not in PROFILES:
        raise UnknownProfile("unknown_profile")
    unsigned = sum(1 for r in block.programmes if not r.signed_off)
    option = settings.d7_unsigned_rows
    refused = False
    kept: Optional[S15dOutput] = block
    if option == "drop_15d":
        kept = None
    elif profile == "partner_share" and (unsigned or option == "partner_share_disabled"):
        kept, refused = None, True
    result = D7Result(
        option=option,
        profile=profile,
        n_rows=len(block.programmes),
        n_unsigned=unsigned,
        banner=bool(unsigned) and profile == "internal" and kept is not None,
        refused=refused,
        block_kept=kept is not None,
        default_assumed=[label("SB12-D7", settings)],
        unverified=[unverified("15d", "reviewer_not_named"), unverified("15d", "official_pages_not_read")],
    )
    return kept, result


def reader_study_items() -> List[dict]:
    """The 15d notices as a stimulus list for the reader study of S15 task 18 (RT01-074): the two fixed statements and three abstention texts."""
    items = [(c, texts.SB12_FIXED[c]) for c in STUDY_FIXED] + [(c, texts.abstention_message(c, **_STUDY_SLOTS)) for c in STUDY_CODES]
    return [{"item_id": f"RS-{i:02d}", "source_code": code, "text": text} for i, (code, text) in enumerate(items, start=1)]


def reader_study_tsv(header_lines: Sequence[str] = ()) -> str:
    """The stimulus sheet as a draft. The study is not run and has no participant field: it needs an ethics review first (OWNER)."""
    lines = list(header_lines)
    lines.append("# DRAFT stimulus list for a reader study that is not run. An ethics review comes first. Research use only.")
    lines.append("\t".join(STUDY_COLUMNS))
    for item in reader_study_items():
        lines.append("\t".join((item["item_id"], item["source_code"], _cell(item["text"]), "")))
    return "\n".join(lines) + "\n"
