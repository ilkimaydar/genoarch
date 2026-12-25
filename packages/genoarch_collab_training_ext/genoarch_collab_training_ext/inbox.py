"""Inbox, prepared mail drafts, digests and the no-egress guard (SL08 backlog task 17; section 4.8 rules N1 to N7; owner decision D-SL08-3).

Built under the recommended default of D-SL08-3 (label `DEFAULT_ASSUMED`): in-app only, no digest. This module sends nothing. A message is a row in an in-app
inbox that the person reads when they open the app (N2). Its body is the whole of a fixed sentence and a sign-in reference: no gene, phenotype, label or note
text (N3). A recipient must already hold access (N4). An invitation or a nudge is a `mailto:` draft built from fixed neutral wording for the person's own mail
program, and the log says "draft prepared", never "sent" (N5). Stuck reviews are shown on the owner's board and nobody is messaged (N6: this module has no
function that messages anyone). A self-addressed digest (N7) exists only when `ExtSettings.digests_enabled` is on, is addressed to the account holder alone,
needs
a verified address, is labelled automated and holds counts only.

`egress_findings` is the no-egress guard: it reads Python source and names any import of a module that can open a connection, send mail, start a process or
open a browser, and any call that imports by a string, runs a string as code or starts a process (`FORBIDDEN_CALLS`). It is a lint over source text: a name
built at run time or an object handed in from elsewhere is outside it. The barrier that holds is the connect-refusing fixture of `conftest.py`. A test runs the
guard over every source file of this package.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Collection, Mapping
from typing import Literal, Optional
from urllib.parse import quote

from genoarch_review import Outcome

from ._base import Id, StrictModel
from .panels import UtcTime
from .settings import DefaultLabel, ExtSettings
from .text import INBOX_LABELS, WORDING, render

__all__ = [
    "DRAFT_KINDS",
    "FORBIDDEN_CALLS",
    "FORBIDDEN_IMPORTS",
    "DraftLog",
    "DraftLogEntry",
    "Inbox",
    "InboxMessage",
    "build_digest",
    "egress_findings",
    "prepare_mailto",
]

DRAFT_KINDS = ("invitation", "nudge")  # SL08 4.8 N5: "invitations and nudges"
# Modules that can open a connection, send mail, start a process, open a browser or run foreign code. The list is this package's pick (UNVERIFIED as complete).
FORBIDDEN_IMPORTS = frozenset(
    {
        "socket", "ssl", "http", "urllib.request", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "imaplib", "poplib",
        "xmlrpc", "subprocess", "multiprocessing", "webbrowser", "socketserver", "asyncio", "ctypes", "os.system", "pty",
    }
)  # fmt: skip
# Calls (and bare references) that import by a string, run a string as code or start a process, whatever the argument. A name ending in `*` stands for every
# name that starts with the text before it. The names are read after the file's own `import ... as ...` aliases are resolved (VER24-IMP81-005).
FORBIDDEN_CALLS = frozenset(
    {"__import__", "eval", "exec", "importlib.import_module", "importlib.__import__", "os.system", "os.popen", "os.exec*", "os.spawn*", "os.posix_spawn*"}
)
_ADDRESS = re.compile(r"^[^\s@,;?&=<>\"'\\\x00-\x1f]{1,64}@[^\s@,;?&=<>\"'\\\x00-\x1f]{1,255}$")  # a shape check for a typed address, not a deliverability test


class InboxMessage(StrictModel):
    """One in-app message. `body` is the fixed sentence for the kind plus the reference: `Inbox.post` builds it and nothing else can."""

    message_id: Id
    recipient: Id
    kind: str
    ref: Id
    at: UtcTime
    body: str
    channel: Literal["in_app"] = "in_app"
    read_at: Optional[str] = None


class Inbox:
    """The in-app inbox of one workspace. No channel but `in_app` exists."""

    def __init__(self) -> None:
        self._messages: dict[str, InboxMessage] = {}

    def post(self, kind: str, *, recipient: str, ref: str, at: str, holders: Collection[str]) -> Outcome:
        """Add a message. `holders` is the set of accounts that already hold access to the item (N4); a recipient outside it is refused."""
        if kind not in INBOX_LABELS:
            return Outcome(False, "UNKNOWN_KIND", "This event kind has no inbox sentence.")
        if recipient not in holders:
            return Outcome(False, "RECIPIENT_HAS_NO_ACCESS", "A message goes only to someone who already holds access.")
        try:
            message = InboxMessage(
                message_id="msg_%04d" % (len(self._messages) + 1),
                recipient=recipient,
                kind=kind,
                ref=ref,
                at=at,
                body=render("inbox.body", label=INBOX_LABELS[kind], ref=ref),
            )
        except ValueError:
            return Outcome(False, "BAD_MESSAGE", "A reference, an id or a time is not in the allowed form.")
        self._messages[message.message_id] = message
        return Outcome(True, "OK", "Message added to the in-app inbox. Nothing was sent anywhere else.", record=message)

    def for_recipient(self, recipient: str) -> tuple[InboxMessage, ...]:
        return tuple(m for m in self._messages.values() if m.recipient == recipient)

    def unread(self, recipient: str) -> tuple[InboxMessage, ...]:
        return tuple(m for m in self.for_recipient(recipient) if m.read_at is None)

    def mark_read(self, message_id: str, *, recipient: str, at: str) -> Outcome:
        """Mark a message read. Only its own recipient can."""
        message = self._messages.get(message_id)
        if message is None or message.recipient != recipient:
            return Outcome(False, "UNKNOWN_MESSAGE", "No such message for this account.")
        updated = message.model_copy(update={"read_at": at})
        self._messages[message_id] = updated
        return Outcome(True, "OK", "Marked read.", record=updated)


class DraftLogEntry(StrictModel):
    """One line of the draft log: "draft prepared" and nothing stronger. The address is never kept."""

    draft_id: Id
    kind: Literal["invitation", "nudge"]
    ref: Id
    at: UtcTime
    state: Literal["draft_prepared"] = "draft_prepared"


class DraftLog:
    """Append-only log of prepared drafts. It has no state for "sent": the platform cannot know."""

    def __init__(self, settings: ExtSettings = ExtSettings()) -> None:
        self._entries: list[DraftLogEntry] = []
        self._settings = settings

    @property
    def labels(self) -> tuple[DefaultLabel, ...]:
        return self._settings.labels("D-SL08-3")

    def entries(self) -> tuple[DraftLogEntry, ...]:
        return tuple(self._entries)

    def add(self, kind: str, ref: str, at: str) -> DraftLogEntry:
        entry = DraftLogEntry(draft_id="draft_%04d" % (len(self._entries) + 1), kind=kind, ref=ref, at=at)  # type: ignore[arg-type]
        self._entries.append(entry)
        return entry


def prepare_mailto(kind: str, *, to: str, ref: str, at: str, log: DraftLog) -> Outcome:
    """A `mailto:` link for the person's own mail program, with the fixed neutral subject and body. `to` is typed by the person and is not kept anywhere.

    The `record` of the Outcome is the link. The log gets one "draft prepared" line with the kind and the reference. Nothing is sent.
    """
    if kind not in DRAFT_KINDS:
        return Outcome(False, "UNKNOWN_KIND", "Only an invitation or a nudge can be prepared as a draft.")
    if not isinstance(to, str) or not _ADDRESS.match(to):
        return Outcome(False, "BAD_ADDRESS", "The address you typed is not in a form a mail program accepts.")
    try:
        log.add(kind, ref, at)
    except ValueError:
        return Outcome(False, "BAD_MESSAGE", "A reference or a time is not in the allowed form.")
    link = "mailto:" + quote(to, safe="@") + "?subject=" + quote(WORDING["invite.subject"].text) + "&body=" + quote(WORDING["invite.body"].text)
    return Outcome(True, "OK", WORDING["draft.prepared"].text, record=link)


def build_digest(
    counts: Mapping[str, int], *, account_id: str, recipient_account_id: str, address_verified: bool, settings: ExtSettings = ExtSettings()
) -> Outcome:
    """The body of a self-addressed digest (N7): the automated-message header and one line per event kind with its count. Off by default (D-SL08-3)."""
    if not settings.digests_enabled:
        return Outcome(False, "DIGEST_OFF", "Digests are off: messages stay in the in-app inbox (D-SL08-3).")
    if account_id != recipient_account_id:
        return Outcome(False, "DIGEST_NOT_SELF", "A digest goes to the account holder and to no one else.")
    if not address_verified:
        return Outcome(False, "ADDRESS_NOT_VERIFIED", "A digest needs a verified address.")
    unknown = sorted(k for k in counts if k not in INBOX_LABELS)
    if unknown or any(isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in counts.values()):
        return Outcome(False, "BAD_COUNTS", "A count is not a whole number or an event kind is unknown.")
    lines = [WORDING["digest.header"].text, ""] + [f"{INBOX_LABELS[k]}: {counts[k]}" for k in sorted(counts) if counts[k] > 0]
    return Outcome(True, "OK", "Digest body prepared. Nothing was sent.", record="\n".join(lines) + "\n")


def _dotted(node: ast.AST) -> Optional[str]:
    """`a.b.c` for a chain of attribute reads that starts at a plain name, else None."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def _forbidden(name: str) -> bool:
    if any(name == bad or name.startswith(bad + ".") for bad in FORBIDDEN_IMPORTS):
        return True
    return any(name == bad or (bad.endswith("*") and name.startswith(bad[:-1])) for bad in FORBIDDEN_CALLS)


def egress_findings(source: str) -> list[str]:
    """Imports and calls that can reach outside the process, found in Python source: a sorted list of `name (line n)`. Empty means none found.

    It reads imports (`FORBIDDEN_IMPORTS`) and every name or attribute chain that the file reads, after the file's own `import x as y` and
    `from m import n as k` aliases are resolved, against both lists (`FORBIDDEN_CALLS`). Source that does not parse gives `unparsable source (line n)` and input
    that is not text gives `source is not text`: neither raises. It is a lint, not a sandbox: a name built at run time or an object passed in from elsewhere is
    not seen.
    """
    if not isinstance(source, str):
        return ["source is not text"]
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError) as exc:
        return ["unparsable source (line %d)" % (getattr(exc, "lineno", None) or 1)]
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            aliases.update({a.asname: a.name for a in node.names if a.asname})
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            aliases.update({a.asname or a.name: f"{node.module}.{a.name}" for a in node.names})
    inner = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}  # only the whole chain is read: `u.request.urlopen`, not `u.request`
    found: set[str] = set()
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
        elif isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Load) and id(node) not in inner:
            chain = _dotted(node)
            if chain:
                head, _, rest = chain.partition(".")
                full = aliases.get(head, head) + ("." + rest if rest else "")
                names = [full[len("builtins.") :] if full.startswith("builtins.") else full]
        for name in names:
            if _forbidden(name):
                found.add(f"{name} (line {node.lineno})")
    return sorted(found)
