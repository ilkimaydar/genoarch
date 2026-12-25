"""SX1-09: the deletion sweep behind the 7-day purge window (flag counsel)."""

import pytest
from genoarch_entry import ConsentCase
from genoarch_entry_ext.purge import INCLUDE_BACKUPS, POLICY, PurgeBook, StoreResult
from genoarch_entry_ext.registry import UnifiedAuditLog

from ._data import entry_example

SCEN = entry_example("consent_run.input.synthetic.json")
NOW = "2026-12-23T12:00:00Z"


class Store:
    """A fake store: ``stuck`` ids never finish their backups; ``broken`` ids raise."""

    def __init__(self, stuck=(), broken=()):
        self.stuck, self.broken, self.calls = set(stuck), set(broken), []

    def purge(self, artefact_id, *, include_backups):
        self.calls.append((artefact_id, include_backups))
        if artefact_id in self.broken:
            raise RuntimeError("store down")
        return StoreResult(True, artefact_id not in self.stuck)


def withdrawn_case():
    case = ConsentCase(SCEN["chain"], SCEN["artefacts"])
    result = case.apply(SCEN["events"]["withdrawn"], SCEN["actors"]["human_admin"], now=NOW)
    assert result.ok
    return case


def test_the_label_and_the_default():
    assert INCLUDE_BACKUPS is True and POLICY == "consent_7d"
    book = PurgeBook(withdrawn_case(), Store(), UnifiedAuditLog())
    assert book.sweep("2026-12-24T00:00:00Z").labels == ("DEFAULT_ASSUMED SX1-09/counsel",)


def test_a_sweep_deletes_what_is_queued_writes_receipts_and_leaves_the_status():
    case, log, store = withdrawn_case(), UnifiedAuditLog(), Store()
    queued = [a.id for a in case.artefacts if a.state == "purge_queued"]
    assert queued  # the withdrawal queued some artefacts
    book = PurgeBook(case, store, log)
    report = book.sweep("2026-12-24T00:00:00Z")
    assert sorted(report.purged) == sorted(queued) and report.pending == () and report.overdue == ()
    assert all(r.action == "purged" and r.outcome == "done" for r in report.receipts)
    assert {r.audit_seq for r in report.receipts} <= {row["seq"] for row in log.rows}
    assert report.status == "revoked" and case.head.status == "revoked"
    assert [r["action"] for r in log.rows].count("case.purge") == len(queued) and log.rows[-1]["action"] == "retention.sweep"
    assert log.rows[-1]["detail"]["purged"] == str(len(queued)) and log.verify() == []
    assert all(call[1] is True for call in store.calls)  # backups included


def test_a_second_sweep_does_nothing_for_done_artefacts():
    case, log, store = withdrawn_case(), UnifiedAuditLog(), Store()
    book = PurgeBook(case, store, log)
    book.sweep("2026-12-24T00:00:00Z")
    calls, rows = len(store.calls), len(log.rows)
    again = book.sweep("2026-12-25T00:00:00Z")
    assert again.purged == () and len(store.calls) == calls and len(log.rows) == rows + 1  # only the closing retention.sweep row
    assert book.queued() == []


def test_an_artefact_with_backups_left_stays_pending_inside_the_window_and_errors_after_it():
    case, log = withdrawn_case(), UnifiedAuditLog()
    stuck = next(a.id for a in case.artefacts if a.state == "purge_queued")
    book = PurgeBook(case, Store(stuck={stuck}), log)
    inside = book.sweep("2026-12-30T11:59:59Z")  # due is 2026-12-30T12:00:00Z (7 days after the event)
    assert inside.pending == (stuck,) and inside.overdue == () and inside.alerts == ()
    after = book.sweep("2026-12-30T12:00:01Z")
    assert after.overdue == (stuck,) and after.alerts == ("purge_overdue:" + stuck,)
    assert [r.outcome for r in after.receipts] == ["error"] and after.status == "revoked"
    error_rows = [r for r in log.rows if r["outcome"] == "error"]
    assert len(error_rows) == 1 and error_rows[0]["detail"]["result"] == "purge_overdue"


def test_a_store_that_raises_is_treated_as_not_deleted():
    case, log = withdrawn_case(), UnifiedAuditLog()
    broken = next(a.id for a in case.artefacts if a.state == "purge_queued")
    report = PurgeBook(case, Store(broken={broken}), log).sweep("2026-12-31T00:00:00Z")
    assert report.overdue == (broken,) and broken not in report.purged


def test_the_backup_setting_changes_the_output():
    case = withdrawn_case()
    stuck = next(a.id for a in case.artefacts if a.state == "purge_queued")
    with_backups = PurgeBook(case, Store(stuck={stuck}), UnifiedAuditLog()).sweep("2026-12-24T00:00:00Z")
    without = PurgeBook(case, Store(stuck={stuck}), UnifiedAuditLog(), include_backups=False).sweep("2026-12-24T00:00:00Z")
    assert stuck in with_backups.pending and stuck in without.purged


def test_a_bad_time_is_refused():
    with pytest.raises(ValueError):
        PurgeBook(withdrawn_case(), Store(), UnifiedAuditLog()).sweep("tomorrow")


def test_event_kinds_are_used_for_the_overdue_row():
    case, log = withdrawn_case(), UnifiedAuditLog()
    art = next(a for a in case.artefacts if a.state == "purge_queued")
    PurgeBook(case, Store(stuck={art.id}), log, event_kinds={art.purge_event_id: "withdrawn"}).sweep("2026-12-31T00:00:00Z")
    assert [r["detail"]["kind"] for r in log.rows if r["outcome"] == "error"] == ["withdrawn"]
