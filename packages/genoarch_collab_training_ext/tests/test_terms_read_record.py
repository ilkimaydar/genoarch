"""VER24-IMP81-003: the owner's statement that the terms of an imported panel were read is an act that lets the panel leave the workspace, so it leaves an
audit row of ids and a class, and the exported file says what state the licence is in (a statement, not a check)."""

import pytest
from genoarch_collab_training_ext import ExtSettings
from genoarch_review import AuditChain
from genoarch_review.vocab import ACTIONS_AUDIT

from ._helpers import ANALYST, API, HUMAN, OWNER, T
from .test_panels import imported, store


def record(panels, licence_class="OPEN_CC_BY", **over):
    kw = {"panel_id": "panel_a", "n": 1, "licence_class": licence_class, "actor": OWNER, "role": "owner", "session": HUMAN, "at": T}
    return panels.record_terms_read(**{**kw, **over})


def rows(audit):
    return [r for r in audit.rows if r["action"] == "panel.terms_read"]


def open_store():
    """A store whose imported panels may leave without a statement, so the file text can be compared before and after the statement."""
    return store(ExtSettings(imported_panels_private_until_terms_read=False))


def test_the_statement_writes_one_audit_row_of_ids_and_the_licence_class_and_no_text():
    panels, audit = store()
    imported(panels)
    assert rows(audit) == []
    assert record(panels).ok
    (row,) = rows(audit)
    assert row["detail"] == {"panel_id": "panel_a", "n": 1, "licence_class": "OPEN_CC_BY"}
    assert (row["actor"], row["case_id"], row["at"]) == (OWNER, "ws_synth1", T)
    assert "SYNTHG" not in str(row) and "terms of" not in str(row)
    assert AuditChain.from_jsonl(audit.to_jsonl()).rows == audit.rows  # the chain still verifies with the new row in it


def test_the_action_is_one_of_the_audit_actions_of_the_review_package():
    assert "panel.terms_read" in ACTIONS_AUDIT and "panel.publish" in ACTIONS_AUDIT


def test_every_statement_is_a_row_and_the_later_one_decides_the_release():
    panels, audit = store()
    imported(panels)
    record(panels, "OPEN_CC_BY")
    assert panels.release_state("panel_a", 1).ok
    record(panels, "RESTRICTED_DUA")
    assert panels.release_state("panel_a", 1).code == "PANEL_LICENCE_RESTRICTED"
    assert [r["detail"]["licence_class"] for r in rows(audit)] == ["OPEN_CC_BY", "RESTRICTED_DUA"]


@pytest.mark.parametrize(
    ("over", "code"),
    [
        ({"role": "analyst", "actor": ANALYST}, "ROLE_NOT_ALLOWED"),
        ({"session": API}, "SESSION_NOT_INTERACTIVE"),
        ({"panel_id": "panel_zz"}, "UNKNOWN_PANEL"),
        ({"licence_class": "not a class"}, "BAD_LICENCE_CLASS"),
    ],
)
def test_a_refused_statement_leaves_no_row_and_no_state(over, code):
    panels, audit = store()
    imported(panels)
    before = len(audit)
    out = record(panels, **over)
    assert (out.ok, out.code) == (False, code)
    assert len(audit) == before and rows(audit) == []
    assert panels.release_state("panel_a", 1).code == "PANEL_PRIVATE_TERMS_NOT_READ"
    assert panels.licence_status("panel_a", 1) == "unverified"


def test_a_lab_panel_has_no_terms_to_read_and_writes_no_row():
    panels, audit = store()
    panels.publish(panel_id="lab_1", kind="gene_panel", source_type="lab", actor=OWNER, role="owner", at=T, symbols=["SYNTHG1"])
    assert record(panels, panel_id="lab_1").code == "NOT_IMPORTED"
    assert rows(audit) == [] and panels.licence_status("lab_1", 1) == "lab_authored"


def test_the_exported_file_names_the_state_of_the_licence_as_a_statement():
    panels, _ = open_store()
    imported(panels)
    first = panels.export_text("panel_a", 1).record
    assert "# source imported licence_status unverified" in first and "terms_read" not in first
    assert panels.licence_status("panel_a", 1) == "unverified"
    assert record(panels).ok
    second = panels.export_text("panel_a", 1).record
    line = next(x for x in second.splitlines() if x.startswith("# source"))
    assert line.startswith("# source imported licence_status terms_read") and "statement" in line and "not checked" in line
    assert "unverified" not in second
    assert panels.licence_status("panel_a", 1) == "terms_read"
    assert panels.get("panel_a", 1).source.licence_status == "unverified"  # the stored version is immutable and keeps its own value
    assert second.splitlines()[-3:] == first.splitlines()[-3:]  # the symbols and their header are the same text


def test_a_lab_panel_export_keeps_its_own_state_line():
    panels, _ = store()
    panels.publish(panel_id="lab_1", kind="gene_panel", source_type="lab", actor=OWNER, role="owner", at=T, symbols=["SYNTHG1"])
    line = next(x for x in panels.export_text("lab_1", 1).record.splitlines() if x.startswith("# source"))
    assert line == "# source lab licence_status lab_authored"


def test_the_statement_names_nothing_but_ids_so_the_chain_refuses_a_free_text_class():
    panels, audit = store()
    imported(panels)
    out = record(panels, "OPEN_CC_BY because I read the long page")
    assert out.code == "BAD_LICENCE_CLASS" and rows(audit) == []
