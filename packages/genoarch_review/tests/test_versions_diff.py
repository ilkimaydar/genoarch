"""Version store, the diff between two runs of one case, and carry-over (backlog tasks 4 and 5; SL08 2.5, 4.2, 4.3, AT-4)."""

import random

import pytest
from genoarch_review import (
    Decision,
    NoteBook,
    ScreenResult,
    Subject,
    VersionStore,
    apply_diff,
    carry_decisions,
    carry_notes,
    describe_diff,
    diff_versions,
    verify_diff,
)
from genoarch_review.versions import NOTE_EVIDENCE_CHANGED
from pydantic import ValidationError

from ._helpers import ANALYST, CASE, HUMAN, T0, dossier, item


def two_runs():
    """The shape of SL08 2.5: four items, then one added, two changed, one removed and one unchanged."""
    gate1, gate2 = item("gate", {"score": 0.384}), item("gate", {"score": 0.512})
    expr = item("expression", stage="S06")
    assertion1, assertion2 = item("clinvar_assertion", {"a": "none"}, stage="S04"), item("clinvar_assertion", {"a": "recorded"}, stage="S04")
    record = item("clinvar_record", stage="S04")
    novelty = item("novelty_check", stage="S08")
    store = VersionStore()
    v1 = store.add(dossier([gate1, expr, assertion1, novelty], run_id="run_1", at="2026-12-02T09:00:00Z"))
    v2 = store.add(dossier([gate2, expr, assertion2, record], run_id="run_2", at="2026-12-06T09:00:00Z"), origin="reanalysis", parent_id=v1.version_id)
    return store, v1, v2


def test_the_diff_of_the_spec_example_has_the_spec_counts():
    _, v1, v2 = two_runs()
    diff = diff_versions(v1, v2)
    kinds = sorted(e.change for e in diff.entries)
    assert kinds == ["added", "changed", "changed", "removed"] and diff.unchanged == 1 and verify_diff(diff)


def test_applying_the_diff_to_the_first_manifest_gives_the_second():
    _, v1, v2 = two_runs()
    assert apply_diff(v1.manifest, diff_versions(v1, v2)) == v2.manifest


def test_the_diff_hash_is_identical_over_100_shuffles_of_the_input_order():
    first = [item(f"p{i}", {"n": i}) for i in range(8)]
    second = [item(f"p{i}", {"n": i + (i % 3 == 0)}) for i in range(2, 10)]
    reference = None
    rng = random.Random(7)
    for _ in range(100):
        a, b = first[:], second[:]
        rng.shuffle(a)
        rng.shuffle(b)
        store = VersionStore()
        v1, v2 = store.add(dossier(a)), store.add(dossier(b, run_id="run_2"), origin="reanalysis", parent_id=f"{CASE}.v1")
        digest = diff_versions(v1, v2).diff_sha256
        reference = reference or digest
        assert digest == reference


def test_the_cause_is_displayed_as_given_and_is_outside_the_hash():
    _, v1, v2 = two_runs()
    cause = {"source": "S08 delta, shown as given"}
    with_cause, without = diff_versions(v1, v2, cause=cause), diff_versions(v1, v2)
    assert with_cause.cause == cause and with_cause.diff_sha256 == without.diff_sha256 and without.cause is None


def test_a_tampered_diff_or_a_diff_for_another_manifest_is_refused():
    _, v1, v2 = two_runs()
    diff = diff_versions(v1, v2)
    forged = diff.model_copy(update={"unchanged": diff.unchanged + 1})
    assert not verify_diff(forged)
    with pytest.raises(ValueError, match="DF-04"):
        apply_diff(v1.manifest, forged)
    with pytest.raises(ValueError, match="DF-06|DF-05"):
        apply_diff(v2.manifest, diff)


def test_diff_entries_obey_the_added_removed_changed_shape():
    from genoarch_review import VersionDiff  # noqa: F401
    from genoarch_review.versions import DiffEntry

    with pytest.raises(ValidationError):
        DiffEntry(item_key="0" * 64, change="added", from_hash="1" * 64, to_hash="2" * 64)
    with pytest.raises(ValidationError):
        DiffEntry(item_key="0" * 64, change="changed", from_hash="1" * 64, to_hash="1" * 64)


def test_a_diff_compares_versions_of_one_case_only():
    store = VersionStore()
    a = store.add(dossier())
    b = store.add(dossier(case_id="case_synth00002"))
    with pytest.raises(ValueError, match="DF-03"):
        diff_versions(a, b)


def test_describe_diff_names_each_change_and_the_unchanged_count():
    store, v1, v2 = two_runs()
    lines = describe_diff(diff_versions(v1, v2), store.items(v1.version_id), store.items(v2.version_id))
    assert (
        lines[-1] == "unchanged 1"
        and sum(line.startswith("added") for line in lines) == 1
        and any("S08" in line and line.startswith("removed") for line in lines)
    )


def test_blobs_are_stored_once_however_many_versions_list_them():
    store, v1, v2 = two_runs()
    assert store.blob_count() == 7 and len(store.versions(CASE)) == 2  # 4 + 4 items, one shared
    assert store.items(v2.version_id)[0].stage in ("S04", "S05", "S06", "S08")


def test_store_refuses_a_repeated_id_and_a_parent_from_another_case():
    store = VersionStore()
    store.add(dossier(), version_id="v1")
    with pytest.raises(ValueError, match="ST-01"):
        store.add(dossier(), version_id="v1")
    other = store.add(dossier(case_id="case_synth00002"))
    with pytest.raises(ValueError, match="ST-02"):
        store.add(dossier(), origin="reanalysis", parent_id=other.version_id)


def test_record_as_of_returns_the_versions_assembled_up_to_the_time():
    store, v1, v2 = two_runs()
    assert [v.version_id for v in store.record_as_of(CASE, "2026-12-03T00:00:00Z")] == [v1.version_id]
    assert [v.version_id for v in store.record_as_of(CASE, "2026-12-06T09:00:00Z")] == [v1.version_id, v2.version_id]
    assert store.record_as_of(CASE, "2026-01-01T00:00:00Z") == ()
    with pytest.raises(ValueError):
        store.record_as_of(CASE, "yesterday")


def test_versions_known_by_a_date_is_a_filter_over_stored_versions():
    store = VersionStore()
    store.add(dossier(asof="2026-10-01"))
    store.add(dossier(asof="2026-11-05", run_id="run_2"), origin="reanalysis", parent_id=f"{CASE}.v1")
    store.add(dossier(asof=None, run_id="run_3"))
    assert [v.knowledge_asof for v in store.versions_known_by(CASE, "2026-10-15")] == ["2026-10-01"]


def _note_on(store, version, target_item):
    book = NoteBook(screen=lambda text: ScreenResult(True, text, "OK"))
    out = book.add(
        note_id="n1",
        version=version,
        item_key=target_item.key(),
        motivation="commenting",
        scope="case",
        author=ANALYST,
        role="analyst",
        at=T0,
        body="synthetic comment",
    )
    assert out.ok
    return out.record


def test_notes_carry_flagged_when_evidence_changed_and_orphaned_when_the_anchor_is_gone():
    store, v1, v2 = two_runs()
    by_pred = {i.predicate: i for i in store.items(v1.version_id)}
    note_gate, note_expr, note_novelty = (_note_on(store, v1, by_pred[p]) for p in ("gate", "expression", "novelty_check"))
    states = {c.item_key: c for c in carry_notes([note_gate, note_expr, note_novelty], v2)}
    assert states[note_gate.item_key].state == "evidence_changed" and states[note_gate.item_key].display == NOTE_EVIDENCE_CHANGED
    assert states[note_expr.item_key].state == "current"
    assert states[note_novelty.item_key].state == "orphaned"
    assert len(states) == 3  # never dropped


def test_decisions_carry_stale_when_their_items_changed_and_never_keep_a_second_read():
    store, v1, v2 = two_runs()
    g1, g2 = Subject(gene="SYNTHG1"), Subject(gene="SYNTHG2")
    read = {"by": "acct_b", "verdict": "agree", "at": T0}
    decisions = [
        Decision(version_id=v1.version_id, subject=g1, decision="retain", decided_by=ANALYST, second_read=read),
        Decision(version_id=v1.version_id, subject=g2, decision="reject", reason_code="phenotype_mismatch", decided_by=ANALYST, second_read=read),
    ]
    carried = {
        c.decision.subject.gene: c for c in carry_decisions(decisions, store.items(v1.version_id), store.items(v2.version_id), new_version_id=v2.version_id)
    }
    assert carried["SYNTHG1"].stale is True and carried["SYNTHG2"].stale is False  # SYNTHG2 has no items on either side
    assert all(c.decision.second_read is None and c.decision.version_id == v2.version_id and c.from_version == v1.version_id for c in carried.values())
    assert HUMAN.interactive
