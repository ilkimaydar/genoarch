"""The wording pack (SL08 backlog task 19) and every fixed sentence of this package, written once (R13 brief: documentation text is written once and reused).

Every notice, label and message that the other modules show comes from `WORDING`; the README table and `docs/impl/IMP81/WORDING_PACK.md` are generated from
`render_pack_markdown()` and a test compares them with the stored files. The sharing and notes notices are drafts: SL08 flags task 19 OWNER and counsel, so
every
item carries the status `DRAFT_PENDING_COUNSEL_REVIEW` and the decision it was built under. The text is this package's own wording of what the spec says;
where the spec's own source (the matchmaking service text) was not read, the item says so in `unverified`.

Wording rules held by tests: none of the words that would make this research tool sound like a care tool (see `forbidden_hits`), and an accessibility claim
never uses the word for legal conformance (D-SL11-6 default).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_prov import NOTICE as RUO_NOTICE
from genoarch_review.vocab import LINK_GRANT_MAX_DAYS, SHARE_MAX_DAYS

from ._base import md_cell
from .settings import ExtSettings

__all__ = [
    "INBOX_LABELS",
    "KIND_LABELS",
    "STATUS_DRAFT",
    "WORDING",
    "WordingItem",
    "accessibility_claim",
    "forbidden_hits",
    "render",
    "render_pack_markdown",
    "share_notice",
]

STATUS_DRAFT = "DRAFT_PENDING_COUNSEL_REVIEW"


@dataclass(frozen=True)
class WordingItem:
    """One fixed text: its id, the text (with `{name}` slots), the spec section it paraphrases, the decision it was built under and what is unverified."""

    item_id: str
    text: str
    spec_ref: str
    decision_id: Optional[str]
    unverified: str = ""


def _item(item_id: str, text: str, spec_ref: str, decision_id: Optional[str] = None, unverified: str = "") -> tuple[str, WordingItem]:
    return item_id, WordingItem(item_id, text, spec_ref, decision_id, unverified)


WORDING: dict[str, WordingItem] = dict(
    [
        # sharing (SL08 4.1)
        _item(
            "share.created",
            "This share is read-only and pinned to one version. It ends on its expiry date and you can revoke it at any time. "
            "The platform sends no invitation: tell your collaborator yourself.",
            "SL08 4.1",
            "D-SL08-2",
        ),
        _item(
            "share.link_extra",
            "A link share is the same grant held by a link. It lasts at most {link_days} days, every view is logged and revoking it takes effect at once.",
            "SL08 4.1",
            "D-SL08-2",
        ),
        _item(
            "share.expiry",
            "A share always has an expiry date, at most {share_days} days after it is granted.",
            "SL08 4.1",
            "D-SL08-2",
            "the 90 day cap is the spec's own pick",
        ),
        _item("share.excludes", "Notes and panels never appear in a share.", "SL08 4.1 and 12"),
        # notes (SL08 4.2)
        _item("note.private", "A private note is visible to you only. It stays out of every share and every export.", "SL08 2.2 and 12"),
        _item(
            "note.case",
            "A case note is visible to the members of this case who may read notes. It stays out of every share and every export.",
            "SL08 2.2 and 12",
        ),
        _item(
            "note.screened",
            "Your note was checked for personal identifiers before it was saved. The check is a heuristic: it is not de-identification.",
            "SL08 4.2",
        ),
        _item(
            "note.not_evidence",
            "A note or a decision is human judgement. It sits beside the computed evidence and never changes it.",
            "SL08 1 and 4.2",
        ),
        _item("note.followup", "A follow-up tag is passed on as a gap asserted by a person, with no confidence figure.", "SL08 4.2"),
        # sign-off (SL08 5)
        _item(
            "signoff.meaning",
            "Endorsed means a second person agreed with the decisions. It is investigator review for research use. "
            "It carries no probability and no error guarantee.",
            "SL08 5",
            "D-SL08-4",
            "sign-off wording is for counsel (D44)",
        ),
        _item(
            "signoff.limit",
            "An endorsement does not release a result for any use outside research.",
            "SL08 12",
            "D-SL08-4",
            "sign-off wording is for counsel (D44)",
        ),
        # matchmaking (SL08 3, 4.7, 12)
        _item(
            "node.notice",
            "Matchmaking is run by other groups. A query at a node deposits the case there, "
            "the node keeps requests in a log with the name and contact of the submitter, "
            "and re-identification is not allowed. This platform is not a node. The file holds HPO terms and gene symbols only and is marked as a test.",
            "SL08 3, 4.7 and 12",
            "D50",
            "the matchmaking service requirements and end user agreement were not read here; wording follows the spec's reading of them",
        ),
        _item(
            "node.not_sent",
            "Nothing was sent. The file is a draft: you submit it yourself on the node's own website and then record that you did.",
            "SL08 4.7 and 5",
            "D50",
        ),
        _item("node.reply_draft", "A reply is a draft for you to copy. The platform does not answer a match.", "SL08 4.7", "D50"),
        _item("node.contact", "The contact in the file is the submitter's. You type it for each export; the platform keeps no contact.", "SL08 4.7", "D50"),
        # notification (SL08 4.8)
        _item("invite.subject", "A collaboration item is waiting", "SL08 4.8 N5", "D-SL08-3"),
        _item("invite.body", "A collaboration item is waiting for you in the review app. Sign in to open it.", "SL08 4.8 N3 and N5", "D-SL08-3"),
        _item("inbox.body", "{label}. Sign in to open it: {ref}", "SL08 4.8 N2 and N3", "D-SL08-3"),
        _item(
            "digest.header",
            "Automated message from the review app to the account holder only. It holds counts and no case content.",
            "SL08 4.8 N7",
            "D-SL08-3",
        ),
        _item("draft.prepared", "Draft prepared. Nothing was sent; your own mail program opens it and you decide.", "SL08 4.8 N5", "D-SL08-3"),
        # panels (SL08 4.2, 4.5)
        _item(
            "panel.private",
            "This panel was imported from a file. It stays private to your workspace and cannot be exported until a person records that its terms were read.",
            "SL08 4.5",
            "D-SL08-7",
            "no panel terms were read; every imported panel stays unverified",
        ),
        _item(
            "panel.curated_input",
            "This run used a curated panel as a filter or a prior. Its output is labelled curated input and is never shown as calibrated.",
            "SL08 4.2",
        ),
        # accessibility claim (SL11 D-SL11-6)
        _item(
            "a11y.claim",
            "Tested against WCAG 2.2 AA on {date} with {tools}. Scope: {scope}. Automated checks find only part of the issues.",
            "SL11 4.4 and D-SL11-6",
            "D-SL11-6",
            "whether any legal rule applies is UNVERIFIED in the spec",
        ),
        # demo-case kinds (SL11 4.1)
        _item(
            "kind.C.label",
            "SYNTHETIC EXAMPLE (spiked toy genotype). Not a person, not a patient record, not a published case. A made-up variant sits in a made-up background "
            "file. It can show the workflow and nothing more. Research use only.",
            "SL11 4.1 kind C",
            "D-SL11-4",
        ),
        _item(
            "kind.B.stand_in",
            "SYNTHETIC STAND-IN for a published individual (test fixture). Not a person and not a published case. Research use only.",
            "SL11 4.1 kind B",
            "D-SL11-1",
        ),
        _item(
            "kind.B.excluded",
            "Kind B cases are not part of the gallery under the default: the gallery holds kind A only until a person signs each case.",
            "SL11 D-SL11-1",
            "D-SL11-1",
        ),
    ]
)

KIND_LABELS = {"C": "kind.C.label", "B_stand_in": "kind.B.stand_in"}

# Event kinds of the in-app inbox: each label is the whole content of a message body besides the sign-in reference (SL08 4.8 N3). The set is a pick of this
# package, taken from the events SL08 names (review states 2.4, shares and exports 4.6 and 4.7, invitations and nudges N5); UNVERIFIED as a closed list.
INBOX_LABELS: dict[str, str] = {
    "review_assigned": "A review was assigned to you",
    "second_read_returned": "A second read came back",
    "changes_requested": "Changes were requested on a version",
    "share_available": "A read-only share is available to you",
    "match_imported": "A matchmaking reply was imported",
    "export_prepared": "A prepared file is waiting for your confirmation",
    "invitation": "You were invited to a case",
    "nudge": "A reminder about an open item",
}


def render(item_id: str, **slots: object) -> str:
    """Fill the slots of one wording item. A missing or extra slot is an error, so a text never leaves with a hole in it."""
    item = WORDING[item_id]
    wanted = set(re.findall(r"\{([a-z_]+)\}", item.text))
    if wanted != set(slots):
        raise KeyError(f"{item_id} needs the slots {sorted(wanted)}")
    return item.text.format(**{k: str(v) for k, v in slots.items()})


def share_notice(settings: ExtSettings = ExtSettings()) -> str:
    """The notice shown when a share is created: the base sentence, the expiry sentence, the exclusion sentence and, only when link sharing is on, the link
    sentence."""
    parts = [WORDING["share.created"].text, render("share.expiry", share_days=SHARE_MAX_DAYS), WORDING["share.excludes"].text]
    if settings.link_sharing:
        parts.append(render("share.link_extra", link_days=LINK_GRANT_MAX_DAYS))
    return " ".join(parts)


# Words that would make a research tool sound like a care tool, plus the word for legal conformance that D-SL11-6 bans in accessibility claims. The patterns are
# assembled from pieces so that no file of this package holds the words themselves; the shared notice (RUO_NOTICE) is the one place the word "clinical" may
# stand.
_PIECES = (
    ("dia", "gnos", r"\w*"),
    ("tre", "at", r"(?:s|ed|ing|ment|ments)?"),
    ("do", "s", r"(?:e|es|ed|age|ages|ing)"),
    ("pat", "ient", r"[- ]ready"),
    ("clin", "ical", r"\w*"),
    ("sa", "f", r"(?:e|ely|ety)"),
    ("cu", "re", r"[sd]?"),
    ("cu", "rative", ""),
    ("pre", "scri", r"\w*"),
    ("the", "rap", r"\w+"),
    ("pathogenic ", "call for ", "care"),
    ("com", "plian", r"(?:t|ce)"),
)
_HIDDEN_CATEGORIES = ("Cf", "Mn")  # format characters (zero-width, soft hyphen, right-to-left mark) and combining marks: they hide a word from a plain pattern
_FORBIDDEN = [re.compile(r"\b" + "".join(piece) + r"\b", re.I) for piece in _PIECES]


def forbidden_hits(text: str) -> list[str]:
    """The forbidden words found in a text, after the shared notice is taken out (it is the one allowed place). Empty means clean.

    The text is folded to its compatibility form (full-width and styled letters become plain ones) and format characters and combining marks are dropped, so a
    word is found through a zero-width character, a soft hyphen, a right-to-left mark or an accent. A look-alike letter of another script, a hyphen and a space
    inside a word are not seen: the accessibility claim refuses non-ASCII letters for that reason (VER24-IMP81-008).
    """
    decomposed = unicodedata.normalize("NFKD", text.replace(RUO_NOTICE, " "))
    cleaned = "".join(c for c in decomposed if unicodedata.category(c) not in _HIDDEN_CATEGORIES)
    return sorted({m.group(0).lower() for pattern in _FORBIDDEN for m in pattern.finditer(cleaned)})


_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
# VER24-IMP81-004: what a caller may put into the accessibility sentence. One printable line of at most 120 characters, with no control character, markup,
# pipe or backtick, and none of the words of a conformance or certification claim (the sentence says "tested", which is all it may say).
CLAIM_TEXT_MAX = 120
_ONE_LINE = re.compile(r"[^\x00-\x1f\x7f-\x9f<>|`]{1," + str(CLAIM_TEXT_MAX) + "}")
_CLAIM_WORDS = re.compile(r"\b(?:conform\w*|certif\w*|fully\s+accessible)\b", re.I)


def _claim_text(value: Any, what: str) -> str:
    """One caller string for the accessibility sentence, stripped; ValueError (never the value itself) when it is not text, not one printable line, or claims
    conformance or certification."""
    if not isinstance(value, str):
        raise ValueError(f"an accessibility claim states its {what} as text")
    if not value.strip():
        raise ValueError(f"an accessibility claim states its {what}")  # the sentence that a blank scope always had (VER27-014)
    cleaned = value.strip()
    if not _ONE_LINE.fullmatch(cleaned):
        raise ValueError(f"the {what} of an accessibility claim is one printable line of at most {CLAIM_TEXT_MAX} characters, without markup or a pipe")
    if any(unicodedata.category(c) in _HIDDEN_CATEGORIES or (c.isalpha() and not c.isascii()) for c in cleaned):
        raise ValueError(f"the {what} of an accessibility claim uses plain letters A to Z; other scripts and hidden or combining characters are refused")
    if _CLAIM_WORDS.search(unicodedata.normalize("NFKC", cleaned)):
        raise ValueError(f"the {what} of an accessibility claim says it was tested; it does not claim conformance or certification")
    return cleaned


def accessibility_claim(*, date: str, tools: Sequence[str], scope: str) -> str:
    """The accessibility sentence of D-SL11-6: tested against WCAG 2.2 AA on a date with named tools, for a stated scope. Refuses an empty tool list (and a bare
    string or any non-list for the tools), a date that is not YYYY-MM-DD, an empty scope, text that is not one printable line, the words of a conformance or
    certification claim in the tools or the scope, letters that are not A to Z and hidden or combining characters, and any value that brings a forbidden word
    (the word for legal conformance included) into the sentence.
    Every refusal is a ValueError that does not repeat the value."""
    if isinstance(tools, str) or not isinstance(tools, (list, tuple)):
        raise ValueError("an accessibility claim names the tools it used as a list")
    names = [_claim_text(t, "tool name") for t in tools]
    if not names:
        raise ValueError("an accessibility claim names the tools it used")
    if not isinstance(date, str) or not _DATE.match(date):
        raise ValueError("an accessibility claim names the date of the test as YYYY-MM-DD")
    text = _claim_text(scope, "scope")
    sentence = render("a11y.claim", date=date, tools=", ".join(names), scope=text)
    if forbidden_hits(sentence):
        raise ValueError("an accessibility claim does not use the word for legal conformance or any other forbidden word")
    return sentence


def render_pack_markdown() -> str:
    """The wording pack as one Markdown table, in item order: the single source of the README block and of `docs/impl/IMP81/WORDING_PACK.md`."""
    lines = [
        "| id | text | spec | decision | status | unverified |",
        "|---|---|---|---|---|---|",
    ]
    for item in WORDING.values():
        lines.append(
            f"| {md_cell(item.item_id)} | {md_cell(item.text)} | {md_cell(item.spec_ref)} | {md_cell(item.decision_id or '-')} "
            f"| {STATUS_DRAFT} | {md_cell(item.unverified or '-')} |"
        )
    return "\n".join(lines)
