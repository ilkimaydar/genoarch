"""B4: designation export snapshot, hash, review queue, reviewed mappings, acquisition under D-S21-4 (SYNTHETIC; the columns are UNVERIFIED stand-ins)."""

from datetime import date

import pytest
from genoarch_landscape.engine import run_landscape
from genoarch_landscape.sources import ReplaySources, SourceError
from genoarch_landscape_ext import oopd
from genoarch_landscape_ext.defaults import Settings
from genoarch_landscape_ext.files import sha256_hex
from genoarch_landscape_ext.oopd import ExportError, ReviewDecision, acquire, apply_reviews, parse_export, queue_tsv, review_queue, select_snapshot

from .helpers import base, r12_fixture, raw

BODY = raw("oopd_export.synthetic.tsv")
TABLE = {k: tuple(v) for k, v in r12_fixture()["oopd"]["synonyms"].items()}


def test_the_example_export_parses_hashes_and_equals_the_r12_block_except_the_digest():
    snapshot = parse_export(BODY, "2026-12-20")
    assert snapshot.digest == sha256_hex(BODY) and len(snapshot.digest) == 64
    replay = snapshot.to_replay(TABLE)
    expected = r12_fixture()["oopd"]
    assert {k: v for k, v in replay.items() if k != "sha256"} == {k: v for k, v in expected.items() if k != "sha256"}


def test_the_digest_changes_with_one_byte():
    other = BODY.replace(b"2019-03-01", b"2019-03-02")
    assert parse_export(other, "2026-12-20").digest != parse_export(BODY, "2026-12-20").digest


EXPORT_BAD = {
    "columns_changed": lambda b: b.replace(b"designation_text", b"text"),
    "bad_row_width": lambda b: b + b"X\tonly two\n",
    "bad_date": lambda b: b.replace(b"2019-03-01", b"2019-02-31"),
    "bad_row": lambda b: b + b"SYNTH:OOPD_1\tduplicate id\t2020-01-01\t\n",
    "control_character": lambda b: b.replace(b"channelopathy B", b"channelo\x07pathy B"),
    "not_utf8": lambda b: b + b"\xff\xfe",
    "no_rows": lambda b: b.split(b"\n")[0] + b"\n",
}


@pytest.mark.parametrize("code", sorted(EXPORT_BAD))
def test_a_drifted_export_is_refused_with_a_closed_code(code):
    with pytest.raises(ExportError) as err:
        parse_export(EXPORT_BAD[code](BODY), "2026-12-20")
    assert err.value.code == code


def test_an_empty_text_and_a_missing_designation_date_are_refused():
    with pytest.raises(ExportError, match="bad_row"):
        parse_export(BODY + b"X1\t \t2020-01-01\t\n", "2026-12-20")
    with pytest.raises(ExportError, match="bad_date"):
        parse_export(BODY + b"X2\tsome text\t\t\n", "2026-12-20")


def test_a_bad_export_date_and_an_oversized_file_are_refused(monkeypatch):
    with pytest.raises(ValueError):
        parse_export(BODY, "20 December")
    monkeypatch.setattr(oopd, "MAX_EXPORT_BYTES", 10)
    with pytest.raises(ExportError, match="too_large"):
        parse_export(BODY, "2026-12-20")


def test_the_review_queue_lists_only_texts_that_map_to_no_single_identifier():
    assert review_queue(parse_export(BODY, "2026-12-20"), TABLE) == ()
    extra = BODY + b"SYNTH:OOPD_5\tSynthetic channelopathy B (alternative wording)\t2022-02-02\t\n" + b"SYNTH:OOPD_6\tTwin text\t2022-02-02\t\n"
    table = dict(TABLE, **{"twin text": ("SYNTH:ORPHA_1001", "SYNTH:ORPHA_2001")})
    queue = review_queue(parse_export(extra, "2026-12-20"), table)
    assert [(q.row_id, q.reason) for q in queue] == [("SYNTH:OOPD_5", "unmapped_text"), ("SYNTH:OOPD_6", "ambiguous_synonym")]
    assert queue_tsv(queue) == (
        "row_id\tnormalised_text\treason\nSYNTH:OOPD_5\tsynthetic channelopathy b alternative wording\tunmapped_text\n"
        "SYNTH:OOPD_6\ttwin text\tambiguous_synonym\n"
    )


def _decision(text="synthetic channelopathy b alternative wording", disease="SYNTH:ORPHA_2001", role="reviewer", on="2026-12-24"):
    return ReviewDecision(text, disease, role, on)


def test_a_reviewed_mapping_is_applied_and_changes_the_designation_count_in_the_engine():
    extra = BODY + b"SYNTH:OOPD_5\tSynthetic channelopathy B (alternative wording)\t2022-02-02\t\n"
    snapshot = parse_export(extra, "2026-12-20")

    def m1_count(table):
        fixture = r12_fixture()
        fixture["oopd"] = snapshot.to_replay(table)
        run = run_landscape(base.landscape_input(), ReplaySources(fixture))
        return run.outputs[1].designations.us.match_level_counts.M1

    outcome = apply_reviews(TABLE, [_decision()])
    assert outcome.applied == ("synthetic channelopathy b alternative wording",) and outcome.refused == ()
    assert m1_count(outcome.synonyms) == m1_count(TABLE) + 1


@pytest.mark.parametrize(
    "decision,code",
    [
        (_decision(text="Not Normalised!"), "text_not_normalised"),
        (_decision(text=""), "text_not_normalised"),
        (_decision(disease="OMIM:123456"), "bad_decision"),
        (_decision(on="yesterday"), "bad_decision"),
        (_decision(role="Dr. A. Person"), "bad_role"),
        (_decision(text="synthetic channelopathy b", disease="SYNTH:ORPHA_G200"), "already_mapped"),
    ],
)
def test_a_malformed_or_overriding_decision_is_refused_and_changes_nothing(decision, code):
    outcome = apply_reviews(TABLE, [decision])
    assert outcome.refused == ((decision.normalised_text, code),) and outcome.applied == ()
    assert outcome.synonyms == dict(sorted(TABLE.items()))


def test_two_decisions_that_disagree_cancel_each_other():
    outcome = apply_reviews(TABLE, [_decision(), _decision(disease="SYNTH:ORPHA_G200")])
    assert outcome.applied == () and outcome.refused[0][1] == "conflicting_decisions"
    assert "synthetic channelopathy b alternative wording" not in outcome.synonyms


def test_the_same_decision_twice_is_applied_once_and_the_result_is_deterministic():
    twice = apply_reviews(TABLE, [_decision(), _decision()])
    assert twice.applied == ("synthetic channelopathy b alternative wording",) and twice.refused == ()
    assert twice.synonyms == apply_reviews(TABLE, [_decision()]).synonyms


def test_a_third_decision_after_a_conflict_is_refused_too():
    outcome = apply_reviews(TABLE, [_decision(), _decision(disease="SYNTH:ORPHA_G200"), _decision()])
    assert outcome.applied == () and [code for _, code in outcome.refused] == ["conflicting_decisions", "conflicting_decisions"]


def test_acquisition_default_is_manual_and_uses_only_bytes_a_person_supplied():
    got = acquire(Settings(), BODY)
    assert (got.status, got.mode, got.body) == ("ASSESSED", "manual_export", BODY)
    none = acquire(Settings(), None)
    assert (none.status, none.body) == ("NOT_ASSESSED_ERROR", None)


def test_another_acquisition_value_changes_the_outcome():
    scripted = acquire(Settings().with_values(oopd_acquisition="scripted_after_terms_read"), BODY)
    assert (scripted.status, scripted.body) == ("NOT_ASSESSED_LICENCE", None)  # refused even when bytes exist: terms unread, no scripted fetch is built
    asked = acquire(Settings().with_values(oopd_acquisition="ask_fda"), BODY)
    assert (asked.status, asked.mode) == ("ASSESSED", "ask_fda")
    assert acquire(Settings().with_values(oopd_acquisition="ask_fda"), None).status == "NOT_ASSESSED_ERROR"


def test_a_drifted_newest_export_falls_back_to_the_last_good_one_with_its_age():
    drifted = BODY.replace(b"designation_text", b"text")
    choice = select_snapshot([("2026-11-20", BODY), ("2026-12-20", drifted)], date(2026, 12, 25))
    assert choice.fell_back and choice.item.exported == "2026-11-20" and choice.age_days == 35
    ok = select_snapshot([("2026-11-20", BODY), ("2026-12-20", BODY)], date(2026, 12, 25))
    assert not ok.fell_back and ok.age_days == 5
    with pytest.raises(SourceError) as err:
        select_snapshot([("2026-12-20", drifted)], date(2026, 12, 25))
    assert err.value.status == "NOT_ASSESSED_ERROR"
