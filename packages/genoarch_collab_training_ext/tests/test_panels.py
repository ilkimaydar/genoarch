"""Panels and reference sets (SL08 task 13; D-SL08-7; LICENCE flag: read from a fixture only)."""

import pytest
from genoarch_collab_training_ext import (
    ExtSettings,
    PanelFileError,
    PanelStore,
    PanelVersion,
    content_hash,
    curated_input_stamp,
    panel_leaks,
    parse_panel_text,
)
from genoarch_review import Session

from ._helpers import FIXTURES, HUMAN, OWNER, T, new_audit

TEXT = (FIXTURES / "panel_import.synthetic.txt").read_text(encoding="utf-8")


def store(settings=ExtSettings()):
    audit = new_audit()
    return PanelStore(audit=audit, scope_id="ws_synth1", settings=settings), audit


def imported(panels, panel_id="panel_a"):
    out = panels.publish(panel_id=panel_id, kind="prior_hits", source_type="imported", actor=OWNER, role="owner", at=T, text=TEXT)
    assert out.ok, out
    return out.record


def test_parse_reads_the_fixture_sorts_and_counts_duplicates():
    symbols, duplicates = parse_panel_text(TEXT)
    assert symbols == ("SYNTHG1", "SYNTHG2", "SYNTHG3") and duplicates == 1


@pytest.mark.parametrize(
    ("text", "code"),
    [("", "PANEL_FILE_EMPTY"), ("# only a comment\n", "PANEL_FILE_EMPTY"), ("SYNTHG1\nnot a symbol!\n", "PANEL_FILE_BAD_LINE"), (None, "PANEL_FILE_NOT_TEXT")],
)
def test_parse_refuses_with_a_closed_code_and_never_repeats_the_line(text, code):
    with pytest.raises(PanelFileError) as caught:
        parse_panel_text(text)  # type: ignore[arg-type]
    assert caught.value.code == code
    assert "not a symbol" not in str(caught.value)


def test_content_hash_ignores_order_and_duplicates_and_depends_on_kind():
    assert content_hash("gene_panel", ["B", "A", "A"]) == content_hash("gene_panel", ["A", "B"])
    assert content_hash("gene_panel", ["A"]) != content_hash("exclude_list", ["A"])


def test_publish_stores_versions_append_only_with_an_audit_row_of_ids_and_hashes():
    panels, audit = store()
    first = imported(panels)
    second = panels.publish(panel_id="panel_a", kind="prior_hits", source_type="imported", actor=OWNER, role="owner", at=T, text=TEXT + "SYNTHG4\n").record
    assert (first.n, second.n) == (1, 2) and first.content_sha256 != second.content_sha256
    assert panels.versions("panel_a") == (first, second) and panels.latest("panel_a") == second
    rows = [r for r in audit.rows if r["action"] == "panel.publish"]
    assert len(rows) == 2 and "SYNTHG1" not in str(rows)
    with pytest.raises(Exception):
        first.n = 5  # type: ignore[misc]


def test_a_record_whose_hash_does_not_match_its_entries_is_refused():
    version = imported(store()[0])
    with pytest.raises(ValueError):
        PanelVersion.model_validate({**version.model_dump(), "content_sha256": "0" * 64})


def test_roles_and_shapes_are_checked():
    panels, _ = store()
    assert panels.publish(panel_id="p", kind="prior_hits", source_type="imported", actor="a", role="reader", at=T, text=TEXT).code == "ROLE_NOT_ALLOWED"
    assert panels.publish(panel_id="p", kind="nope", source_type="imported", actor="a", role="owner", at=T, text=TEXT).code == "BAD_PANEL"
    assert panels.publish(panel_id="p", kind="gene_panel", source_type="lab", actor="a", role="owner", at=T, text=TEXT).code == "BAD_PANEL"
    assert panels.publish(panel_id="p", kind="gene_panel", source_type="lab", actor="a", role="owner", at="not a time", symbols=["SYNTHG1"]).code == "BAD_PANEL"
    assert (
        panels.publish(panel_id="p", kind="gene_panel", source_type="lab", actor="a", role="owner", at=T, symbols=["bad symbol"]).code == "PANEL_FILE_BAD_LINE"
    )


def test_an_imported_panel_is_private_until_the_terms_are_recorded_as_read():
    panels, _ = store()
    imported(panels)
    assert panels.get("panel_a", 1).source.licence_status == "unverified"
    assert panels.release_state("panel_a", 1).code == "PANEL_PRIVATE_TERMS_NOT_READ"
    assert panels.export_text("panel_a", 1).code == "PANEL_PRIVATE_TERMS_NOT_READ"
    done = panels.record_terms_read(panel_id="panel_a", n=1, licence_class="OPEN_CC_BY", actor=OWNER, role="owner", session=HUMAN, at=T)
    assert done.ok and "cannot check" in done.message
    out = panels.export_text("panel_a", 1)
    assert out.ok and out.record.startswith("Research use only") and "SYNTHG2" in out.record


def test_another_setting_changes_the_release_of_an_imported_panel():
    panels, _ = store(ExtSettings(imported_panels_private_until_terms_read=False))
    imported(panels)
    assert panels.release_state("panel_a", 1).ok
    assert panels.labels[0].value == "no_hold"


def test_terms_read_needs_the_owner_in_an_interactive_session_and_a_register_class():
    panels, _ = store()
    imported(panels)
    ask = dict(panel_id="panel_a", n=1, licence_class="OPEN_CC_BY", actor=OWNER, at=T)
    assert panels.record_terms_read(role="analyst", session=HUMAN, **ask).code == "ROLE_NOT_ALLOWED"
    assert panels.record_terms_read(role="owner", session=Session(session_id="sess_api", kind="api_key"), **ask).code == "SESSION_NOT_INTERACTIVE"
    assert panels.record_terms_read(role="owner", session=HUMAN, **{**ask, "licence_class": "made up"}).code == "BAD_LICENCE_CLASS"
    assert panels.record_terms_read(role="owner", session=HUMAN, **{**ask, "n": 9}).code == "UNKNOWN_PANEL"


def test_a_restricted_licence_class_keeps_the_panel_in_the_workspace():
    panels, _ = store()
    imported(panels)
    panels.record_terms_read(panel_id="panel_a", n=1, licence_class="RESTRICTED_DUA", actor=OWNER, role="owner", session=HUMAN, at=T)
    assert panels.release_state("panel_a", 1).code == "PANEL_LICENCE_RESTRICTED"


def test_a_lab_panel_may_leave_and_is_lab_authored():
    panels, _ = store()
    out = panels.publish(panel_id="lab1", kind="gene_panel", source_type="lab", actor=OWNER, role="owner", at=T, symbols=["SYNTHG2", "SYNTHG1"])
    assert out.ok and out.record.source.licence_status == "lab_authored" and panels.release_state("lab1", 1).ok


def test_curated_input_stamp_is_never_calibrated_and_needs_a_use_and_a_panel():
    version = imported(store()[0])
    stamp = curated_input_stamp([version], "prior")
    assert stamp.input_class == "curated_input" and stamp.calibration_label_allowed is False
    assert stamp.as_dict()["notice"].startswith("This run used a curated panel")
    for args in (([version], "other"), ([], "filter")):
        with pytest.raises(ValueError):
            curated_input_stamp(*args)  # type: ignore[arg-type]


def test_panels_never_appear_in_a_share_payload():
    version = imported(store()[0])
    assert panel_leaks({"genes": ["SYNTHG1"]}, [version]) == []
    assert panel_leaks({"x": version.content_sha256}, [version]) == ["panel_a: hash"]
    assert panel_leaks("see panel_a", [version]) == ["panel_a: id"]


def test_an_unknown_role_is_not_allowed_and_is_not_echoed():
    panels, _ = store()
    out = panels.publish(panel_id="p", kind="gene_panel", source_type="lab", actor="a", role="super" + "admin", at=T, symbols=["SYNTHG1"])
    assert out.code == "ROLE_NOT_ALLOWED" and "superadmin" not in out.message
