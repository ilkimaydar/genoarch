"""Inbox, mail drafts, digests and the no-egress guard (SL08 task 17; D-SL08-3; rules N1 to N7)."""

import subprocess
import sys
import textwrap

import pytest
from genoarch_collab_training_ext import (
    DRAFT_KINDS,
    INBOX_LABELS,
    DraftLog,
    ExtSettings,
    Inbox,
    build_digest,
    egress_findings,
    prepare_mailto,
)

from ._helpers import PACKAGE_DIR, T, canary_address, source_files

HOLDERS = {"acct_owner", "acct_analyst"}


def test_a_message_is_the_fixed_sentence_plus_a_reference_and_nothing_else():
    inbox = Inbox()
    for kind in INBOX_LABELS:
        out = inbox.post(kind, recipient="acct_owner", ref="ref_case_1", at=T, holders=HOLDERS)
        assert out.ok and out.record.channel == "in_app"
        assert out.record.body == f"{INBOX_LABELS[kind]}. Sign in to open it: ref_case_1"


def test_a_recipient_without_access_and_an_unknown_kind_are_refused():
    inbox = Inbox()
    assert inbox.post("nudge", recipient="acct_stranger", ref="ref_case_1", at=T, holders=HOLDERS).code == "RECIPIENT_HAS_NO_ACCESS"
    assert inbox.post("something", recipient="acct_owner", ref="ref_case_1", at=T, holders=HOLDERS).code == "UNKNOWN_KIND"
    assert inbox.post("nudge", recipient="acct_owner", ref="a ref with spaces", at=T, holders=HOLDERS).code == "BAD_MESSAGE"
    assert inbox.for_recipient("acct_owner") == ()


def test_read_state_belongs_to_the_recipient():
    inbox = Inbox()
    message = inbox.post("share_available", recipient="acct_owner", ref="ref_1", at=T, holders=HOLDERS).record
    assert len(inbox.unread("acct_owner")) == 1
    assert inbox.mark_read(message.message_id, recipient="acct_analyst", at=T).code == "UNKNOWN_MESSAGE"
    assert inbox.mark_read(message.message_id, recipient="acct_owner", at=T).ok and inbox.unread("acct_owner") == ()


def test_a_draft_is_a_mailto_link_with_neutral_wording_and_the_log_says_draft_prepared():
    log = DraftLog()
    address = canary_address()
    out = prepare_mailto("invitation", to=address, ref="ref_case_1", at=T, log=log)
    assert out.ok and out.record.startswith("mailto:") and "Sign" in out.record
    assert [e.state for e in log.entries()] == ["draft_prepared"]
    assert address not in str(log.entries()) and "sent" not in str(log.entries()).replace("draft_prepared", "") and set(DRAFT_KINDS) == {"invitation", "nudge"}
    assert log.labels[0].decision_id == "D-SL08-3" and log.labels[0].value == "in_app_only"


AT = chr(64)


@pytest.mark.parametrize("bad", ["", "no at sign", f"a{AT}b{AT}c.invalid", f"a b{AT}c.invalid", f"x{AT}y.invalid?bcc=z", f"x{AT}y.invalid,z{AT}w.invalid"])
def test_a_typed_address_must_have_a_plain_shape(bad):
    log = DraftLog()
    assert prepare_mailto("nudge", to=bad, ref="ref_1", at=T, log=log).code == "BAD_ADDRESS" and log.entries() == ()
    assert prepare_mailto("digest", to=canary_address(), ref="ref_1", at=T, log=log).code == "UNKNOWN_KIND"


def test_digest_is_off_by_default_and_a_different_setting_turns_it_on_for_the_holder_only():
    counts = {"nudge": 2, "review_assigned": 1, "invitation": 0}
    args = dict(account_id="acct_owner", recipient_account_id="acct_owner", address_verified=True)
    assert build_digest(counts, **args).code == "DIGEST_OFF"
    on = ExtSettings(digests_enabled=True)
    out = build_digest(counts, settings=on, **args)
    assert (
        out.ok
        and out.record.startswith("Automated message")
        and "A reminder about an open item: 2" in out.record
        and "invitation" not in out.record.lower().replace("you were invited", "")
    )
    assert build_digest(counts, settings=on, **{**args, "recipient_account_id": "acct_analyst"}).code == "DIGEST_NOT_SELF"
    assert build_digest(counts, settings=on, **{**args, "address_verified": False}).code == "ADDRESS_NOT_VERIFIED"
    assert build_digest({"made_up": 1}, settings=on, **args).code == "BAD_COUNTS" and build_digest({"nudge": True}, settings=on, **args).code == "BAD_COUNTS"
    assert on.labels("D-SL08-3")[0].value == "self_digest_on"


def test_the_guard_finds_constructed_imports_and_passes_a_clean_file():
    for line in (
        "import smtplib",
        "import http.client",
        "from urllib.request import urlopen",
        "import subprocess",
        "from socket import socket",
        "import requests as r",
    ):
        assert egress_findings(line), line
    assert egress_findings("import json\nfrom pathlib import Path\n") == []


def test_no_source_file_of_the_package_imports_anything_that_can_reach_outside():
    for path in source_files():
        assert egress_findings(path.read_text(encoding="utf-8")) == [], path.name


def test_importing_the_library_in_a_fresh_interpreter_loads_no_mail_or_http_client_module():
    code = textwrap.dedent(
        f"""
        import sys
        sys.path.insert(0, {str(PACKAGE_DIR)!r})
        import conftest  # noqa: F401  (sets the sibling paths)
        import pydantic, pathlib  # noqa: F401, E401
        before = set(sys.modules)
        import genoarch_collab_training_ext as x
        from genoarch_review import AuditChain
        x.Inbox()
        x.MatchBook(audit=AuditChain(), case_id="case_a")
        new = set(sys.modules) - before
        bad = sorted(m for m in new if m.split(".")[0] in {{"smtplib", "httpx", "requests", "aiohttp", "ftplib", "imaplib", "poplib", "webbrowser",
        "subprocess"}} or m == "http.client")
        print(bad)
        """
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr[-400:]
    assert done.stdout.strip().endswith("[]"), done.stdout
