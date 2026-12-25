"""One refusal has one code: an API-key session that tries a human-only action gets SESSION_NOT_INTERACTIVE, in the terms-read statement as in a match import.

Finding VER24-IMP81-009. The role is checked first, so a role that may not act gets ROLE_NOT_ALLOWED whatever the session is.
"""

import pytest
from genoarch_collab_training_ext import MatchBook

from ._helpers import ANALYST, API, CASE, HUMAN, OWNER, T, new_audit, reply_text
from .test_panels import imported, store


def statement(panels, **over):
    kw = {"panel_id": "panel_a", "n": 1, "licence_class": "OPEN_CC_BY", "actor": OWNER, "role": "owner", "session": HUMAN, "at": T}
    return panels.record_terms_read(**{**kw, **over})


def match_import(**over):
    book = MatchBook(audit=new_audit(), case_id=CASE)
    kw = {"node": "NODE-SYN", "api_version": "1.1", "imported_by": OWNER, "role": "owner", "session": HUMAN, "at": T}
    return book.import_matches(reply_text(), **{**kw, **over})


@pytest.mark.parametrize(
    ("role", "session", "code"),
    [
        ("owner", API, "SESSION_NOT_INTERACTIVE"),
        ("reader", HUMAN, "ROLE_NOT_ALLOWED"),
        ("reader", API, "ROLE_NOT_ALLOWED"),
    ],
)
def test_the_terms_statement_and_the_match_import_refuse_with_the_same_code(role, session, code):
    panels, audit = store()
    imported(panels)
    before = len(audit)
    actor = OWNER if role == "owner" else ANALYST
    refused = statement(panels, role=role, actor=actor, session=session)
    assert (refused.ok, refused.code) == (False, code)
    assert len(audit) == before and panels.licence_status("panel_a", 1) == "unverified"
    other = match_import(role=role, imported_by=actor, session=session)
    assert (other.ok, other.code) == (False, code)


def test_the_two_session_refusals_say_that_a_person_has_to_do_it():
    panels, _ = store()
    imported(panels)
    texts = {statement(panels, session=API).message, match_import(session=API).message}
    assert len(texts) == 2
    for text in texts:
        assert "human" in text and "automation" in text


def test_an_owner_in_an_interactive_session_still_succeeds_in_both():
    panels, _ = store()
    imported(panels)
    assert statement(panels).ok and match_import().ok
