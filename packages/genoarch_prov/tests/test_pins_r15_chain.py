"""R15 pins for the event field rules of the hash-chained log (IMP102): rules that a mutation flip showed the existing suite does not hold.

Each test says what the value decides and where a source states it. The README of this package states the run_id and stage shapes in its event-format
table; a change of such a value is a README and spec change, not only a code change. Every event here is SYNTHETIC (invented ids, no real data, no
network).
"""
import pytest
from genoarch_prov import ChainCorruptError, EventRejected, ProvenanceLog, verify_chain, verify_events

AT = "2026-12-23T10:00:00.000Z"


@pytest.fixture
def log(tmp_path):
    return ProvenanceLog(tmp_path / "pins.jsonl")


# ---- run_id ------------------------------------------------------------------------------------------------------------------------------------
def test_a_run_id_may_have_128_characters_and_not_129(log):
    """run_id matches [A-Za-z0-9][A-Za-z0-9_.:-]{0,127}, so 128 characters is the longest run id. Source: the README event-format table and chain.py.
    The old suite refused 129 characters but wrote no run id of 128 (a longest run id of 127 characters stayed green)."""
    longest = "r" * 128
    event = log.append("run_started", run_id=longest, at=AT)
    assert event["run_id"] == longest and verify_chain(log.path).ok
    with pytest.raises(EventRejected):
        log.append("run_finished", run_id=longest + "r", at=AT)
    assert log.count == 1


@pytest.mark.parametrize("run_id,what", [
    ("run.v2", "a dot"), ("run:v2", "a colon"), ("run-v2", "a dash"), ("9lives", "a digit as the first character"),
    ("Zed", "an upper-case letter as the first character"),
])
def test_a_run_id_may_carry_dot_colon_and_dash_and_start_with_a_digit_or_a_capital(log, run_id, what):
    """The run_id class is [A-Za-z0-9] for the first character and [A-Za-z0-9_.:-] after it, so ids such as run.v2, run:v2, run-v2, 9lives and Zed are
    valid (the parameter names the case). Source: the README event-format table and chain.py. The old suite wrote only run ids of lower-case letters,
    digits and underscores that start with a lower-case letter (removing the dot, the colon, the dash, the digits or the capitals stayed green)."""
    event = log.append("run_started", run_id=run_id, at=AT)
    assert event["run_id"] == run_id and verify_chain(log.path).ok, what


# ---- stage -------------------------------------------------------------------------------------------------------------------------------------
def test_a_stage_may_have_63_characters_and_not_64(log):
    """stage matches [a-z][a-z0-9_]{0,62}, so 63 characters is the longest stage name. Source: the README event-format table and chain.py. The old suite
    refused 64 characters but wrote no stage of 63 (a longest stage of 62 characters stayed green)."""
    longest = "s" * 63
    event = log.append("stage_started", run_id="run_t0", at=AT, stage=longest)
    assert event["stage"] == longest and verify_chain(log.path).ok
    with pytest.raises(EventRejected):
        log.append("stage_succeeded", run_id="run_t0", at=AT, stage=longest + "s")
    assert log.count == 1


@pytest.mark.parametrize("stage", ["stage_2", "s2", "a1b2_c3"])
def test_a_stage_may_contain_digits_after_its_first_letter(log, stage):
    """The stage class is [a-z] for the first character and [a-z0-9_] after it, so names such as stage_2 are valid. Source: the README event-format
    table and chain.py. The old suite wrote only stage names without digits (a class without digits stayed green)."""
    assert log.append("stage_started", run_id="run_t0", at=AT, stage=stage)["stage"] == stage


# ---- verification --------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("index", [0, 1])
def test_verify_events_names_a_finding_by_the_one_based_position_of_the_event(log, index):
    """verify_events reports each finding at line_no, the 1-based position of the event in the list it was given (verify_chain uses the line number of the
    file). Source: ChainProblem.line_no and chain.py; the README does not say how a parsed list is numbered, so this pins the current behaviour. The old
    suite checked line numbers for files only (numbering a list from 2 stayed green)."""
    events = [log.append("run_started", run_id="run_t0", at=AT), log.append("run_finished", run_id="run_t0", at=AT)]
    edited = [dict(e) for e in events]
    edited[index]["detail"] = {"edited": True}
    report = verify_events(edited)
    assert [(p.code, p.line_no) for p in report.problems] == [("HASH_MISMATCH", index + 1)]


@pytest.mark.parametrize("stray", [b"\n", b"x", b"{"])
def test_a_log_file_of_one_stray_byte_is_corrupt_not_empty(tmp_path, stray):
    """Opening an existing log verifies it whatever its size, so a file that holds a single byte is refused with ChainCorruptError and left as it was,
    not treated as an empty log that the next append would write after the stray byte. Source: the README (an existing file is verified on opening and a
    corrupt log cannot be appended to) and chain.py. The old suite opened empty, valid and larger corrupt files, never one of one byte (a test of
    size > 1 stayed green)."""
    path = tmp_path / "stray.jsonl"
    path.write_bytes(stray)
    with pytest.raises(ChainCorruptError):
        ProvenanceLog(path)
    assert path.read_bytes() == stray
