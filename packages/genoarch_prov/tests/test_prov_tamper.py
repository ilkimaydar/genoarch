"""Tamper tests: what the hash chain detects (edit, insert, delete, reorder, duplicate), what only an anchor detects, and what nothing detects."""
import json
import random

import pytest
from genoarch_prov import (
    GENESIS_HASH,
    Anchor,
    ChainCorruptError,
    EventRejected,
    ProvenanceLog,
    canonical_json,
    event_hash,
    verify_chain,
)
from prov_helpers import fill, lines_of


@pytest.fixture
def base(tmp_path):
    """A log of eight events: (lines, anchor, events)."""
    log = ProvenanceLog(tmp_path / "p.jsonl")
    events = fill(log, 8)
    return lines_of(log.path), log.anchor(), events


def lines_with(lines, index, **changes):
    """The lines with event ``index`` changed (stored hash left alone, so the edit is not hidden)."""
    event = json.loads(lines[index])
    event.update(changes)
    return lines[:index] + [canonical_json(event)] + lines[index + 1:]


def rehash(event):
    body = {k: v for k, v in event.items() if k != "hash"}
    return {**body, "hash": event_hash(body)}


def rechain(events_without_hash):
    """Rebuild a whole chain with correct hashes and links: what an attacker with write access could do."""
    out, prev = [], GENESIS_HASH
    for seq, event in enumerate(events_without_hash, start=1):
        event = rehash({**{k: v for k, v in event.items() if k != "hash"}, "seq": seq, "prev_hash": prev})
        out.append(event)
        prev = event["hash"]
    return [canonical_json(e) for e in out]


def codes(lines, anchor=None):
    return verify_chain(lines, anchor=anchor).codes()


def test_an_untouched_log_verifies_with_and_without_the_anchor(base):
    lines, anchor, _ = base
    assert verify_chain(lines).ok and verify_chain(lines, anchor=anchor).ok and verify_chain(lines, anchor=anchor).anchor_checked


@pytest.mark.parametrize("index", range(8))
def test_editing_any_event_is_caught_at_that_line(base, index):
    lines, _, _ = base
    report = verify_chain(lines_with(lines, index, detail={"i": 999}))
    assert [p.line_no for p in report.problems] == [index + 1] and report.codes() == ["HASH_MISMATCH"]


@pytest.mark.parametrize("field,value", [("run_id", "run_other"), ("at", "2026-12-24T00:00:00.000Z"), ("kind", "run_finished"), ("stage", "other_stage"),
                                         ("agent", {"software": "x"}), ("used", [1]), ("generated", [1]), ("params_hash", "a" * 64), ("output_hash", "b" * 64),
                                         ("duration_ms", 7), ("activity", "x"), ("detail", {"i": -1})])
def test_editing_any_field_is_caught(base, field, value):
    lines, _, events = base
    assert events[2][field] != value
    assert "HASH_MISMATCH" in codes(lines_with(lines, 2, **{field: value}))


def test_editing_an_event_and_recomputing_only_its_hash_breaks_the_link_after_it(base):
    lines, _, events = base
    edited = rehash({**events[2], "detail": {"i": 999}})
    changed = lines[:2] + [canonical_json(edited)] + lines[3:]
    report = verify_chain(changed)
    assert report.codes() == ["PREV_HASH_MISMATCH"] and [p.line_no for p in report.problems] == [4]


def test_flipping_a_stored_hash_or_prev_hash_is_caught(base):
    lines, _, events = base
    flipped = ("0" if events[3]["hash"][0] != "0" else "1") + events[3]["hash"][1:]
    assert set(codes(lines_with(lines, 3, hash=flipped))) == {"HASH_MISMATCH", "PREV_HASH_MISMATCH"}
    assert set(codes(lines_with(lines, 3, prev_hash=flipped))) == {"HASH_MISMATCH", "PREV_HASH_MISMATCH"}


@pytest.mark.parametrize("index", [0, 3, 7])
def test_deleting_an_event_is_caught(base, index):
    lines, _, _ = base
    changed = lines[:index] + lines[index + 1:]
    result = codes(changed)
    if index == 7:
        assert result == []  # a deleted last event leaves a valid shorter chain
    else:
        assert "PREV_HASH_MISMATCH" in result and "BAD_SEQ" in result


def test_deleting_the_tail_is_caught_only_with_the_anchor(base):
    lines, anchor, _ = base
    for keep in (7, 4, 1, 0):
        assert verify_chain(lines[:keep]).ok
        report = verify_chain(lines[:keep], anchor=anchor)
        assert report.codes() == ["ANCHOR_MISMATCH"] and report.problems[0].line_no == 0


def test_inserting_an_event_is_caught(base):
    lines, _, _ = base
    duplicate = lines[:3] + [lines[2]] + lines[3:]
    assert {"BAD_SEQ", "PREV_HASH_MISMATCH"} <= set(codes(duplicate))
    foreign = lines[:3] + [lines_with(lines, 5)[5]] + lines[3:]
    assert not verify_chain(foreign).ok


def test_reordering_two_events_is_caught(base):
    lines, _, _ = base
    swapped = lines[:2] + [lines[3], lines[2]] + lines[4:]
    assert {"BAD_SEQ", "PREV_HASH_MISMATCH"} <= set(codes(swapped))


def test_appending_a_copy_of_the_last_event_is_caught(base):
    lines, _, _ = base
    assert {"BAD_SEQ", "PREV_HASH_MISMATCH"} <= set(codes(lines + [lines[-1]]))


def test_a_complete_rewrite_with_recomputed_hashes_passes_the_chain_and_fails_the_anchor(base):
    lines, anchor, events = base
    forged = rechain([{**events[0], "detail": {"i": "rewritten"}}] + events[1:])
    assert verify_chain(forged).ok  # the chain alone cannot see this; this is the documented limit
    assert verify_chain(forged, anchor=anchor).codes() == ["ANCHOR_MISMATCH"]
    assert verify_chain(rechain(events), anchor=anchor).ok  # re-chaining the original content reproduces it exactly


def test_a_wrong_anchor_count_or_head_is_a_mismatch(base):
    lines, anchor, _ = base
    assert codes(lines, Anchor(anchor.count + 1, anchor.head_hash)) == ["ANCHOR_MISMATCH"]
    assert codes(lines, Anchor(anchor.count, "f" * 64)) == ["ANCHOR_MISMATCH"]


def test_a_blank_line_is_caught(base):
    lines, _, _ = base
    assert codes(lines[:3] + [""] + lines[3:]) == ["BLANK_LINE"] and codes(lines[:3] + ["   "] + lines[3:]) == ["BLANK_LINE"]


def test_text_that_is_not_json_is_caught(base):
    lines, _, _ = base
    assert codes(lines[:3] + ["{not json"] + lines[3:]) == ["MALFORMED_LINE"]  # an extra garbage line is reported and leaves the chain around it intact
    assert "MALFORMED_LINE" in codes(lines[:3] + ["\ufeff" + lines[3]] + lines[4:])  # a damaged event line also breaks the links after it


@pytest.mark.parametrize("text", ["[1,2]", "5", '"x"', "null"])
def test_json_that_is_not_an_object_is_caught(base, text):
    lines, _, _ = base
    assert codes(lines[:3] + [text] + lines[3:]) == ["NOT_AN_OBJECT"]


def test_bytes_that_are_not_utf8_are_caught(base, tmp_path):
    lines, _, _ = base
    path = tmp_path / "bad.jsonl"
    path.write_bytes(("\n".join(lines[:3]) + "\n").encode("utf-8") + b"\xff\xfe\n" + ("\n".join(lines[3:]) + "\n").encode("utf-8"))
    assert verify_chain(path).codes() == ["MALFORMED_LINE"]


def test_a_line_that_is_not_in_canonical_form_is_caught_even_when_its_content_is_unchanged(base):
    lines, _, _ = base
    spaced = lines[:2] + [json.dumps(json.loads(lines[2]))] + lines[3:]
    reordered = lines[:2] + [json.dumps(json.loads(lines[2]), sort_keys=False, separators=(",", ":"))] + lines[3:]
    assert codes(spaced) == ["NON_CANONICAL_LINE"]
    assert set(codes(reordered)) <= {"NON_CANONICAL_LINE"}


def test_a_missing_field_and_an_unknown_field_are_caught(base):
    lines, _, _ = base
    event = json.loads(lines[2])
    del event["detail"]
    assert "MISSING_FIELD" in codes(lines[:2] + [canonical_json(event)] + lines[3:])
    assert {"UNKNOWN_FIELD", "HASH_MISMATCH"} <= set(codes(lines_with(lines, 2, extra="x")))


def test_an_unknown_kind_is_caught_even_when_the_hash_is_correct(base):
    _, _, events = base
    forged = rehash({k: v for k, v in events[0].items() if k != "hash"} | {"kind": "stage_teleported"})
    assert codes([canonical_json(forged)]) == ["UNKNOWN_KIND"]


def test_a_bad_hash_format_is_caught(base):
    lines, _, events = base
    assert "BAD_HASH_FORMAT" in codes(lines_with(lines, 1, hash=events[1]["hash"].upper()))
    assert "BAD_HASH_FORMAT" in codes(lines_with(lines, 1, prev_hash="short"))


def test_a_sequence_gap_or_a_non_integer_sequence_is_caught_even_when_hashes_are_right(base):
    _, _, events = base
    gap = rehash({**events[0], "seq": 3})
    assert codes([canonical_json(gap)]) == ["BAD_SEQ"]
    text = rehash({**events[0], "seq": "1"})
    assert codes([canonical_json(text)]) == ["BAD_SEQ"]
    boolean = rehash({**events[0], "seq": True})
    assert codes([canonical_json(boolean)]) == ["BAD_SEQ"]


def test_line_endings_and_a_missing_final_newline_are_tolerated(base, tmp_path):
    lines, anchor, _ = base
    crlf = tmp_path / "crlf.jsonl"
    crlf.write_bytes("\r\n".join(lines).encode("utf-8"))
    assert verify_chain(crlf, anchor=anchor).ok  # documented: the chain covers content, not the line terminator


def test_a_corrupted_file_is_refused_when_reopened_for_appending(base, tmp_path):
    lines, _, _ = base
    path = tmp_path / "p2.jsonl"
    path.write_text("\n".join(lines_with(lines, 4, detail={"i": 0})) + "\n", encoding="utf-8")
    with pytest.raises(ChainCorruptError):
        ProvenanceLog(path)


def mutate(rng, lines):
    """One random mutation of a log; returns (lines, whether the chain alone can see it)."""
    kind = rng.choice(["char", "delete", "duplicate", "swap", "insert_foreign", "truncate"])
    n = len(lines)
    if kind == "char":
        i = rng.randrange(n)
        j = rng.randrange(len(lines[i]))
        old = lines[i][j]
        new = rng.choice([c for c in "0123456789abcdefghijklmnopqrstuvwxyz" if c != old])
        return lines[:i] + [lines[i][:j] + new + lines[i][j + 1:]] + lines[i + 1:], True
    if kind == "delete":
        i = rng.randrange(n - 1)  # not the last line: a missing tail needs the anchor
        return lines[:i] + lines[i + 1:], True
    if kind == "duplicate":
        i = rng.randrange(n)
        return lines[:i + 1] + [lines[i]] + lines[i + 1:], True
    if kind == "swap":
        i = rng.randrange(n - 1)
        return lines[:i] + [lines[i + 1], lines[i]] + lines[i + 2:], True
    if kind == "insert_foreign":
        i = rng.randrange(n)
        return lines[:i] + [lines[rng.randrange(n)].replace("run_t0", "run_t1")] + lines[i:], True
    return lines[: rng.randrange(0, n)], False


@pytest.mark.parametrize("seed", range(80))
def test_every_random_single_mutation_is_caught(tmp_path, seed):
    rng = random.Random(seed)
    log = ProvenanceLog(tmp_path / "p.jsonl")
    fill(log, rng.randint(3, 14))
    lines, anchor = lines_of(log.path), log.anchor()
    changed, chain_alone = mutate(rng, lines)
    assert changed != lines
    assert not verify_chain(changed, anchor=anchor).ok
    if chain_alone:
        assert not verify_chain(changed).ok


def test_hypothesis_finds_no_single_mutation_that_the_chain_and_anchor_miss():
    hypothesis = pytest.importorskip("hypothesis")
    strategies = pytest.importorskip("hypothesis.strategies")
    import tempfile
    from pathlib import Path

    @hypothesis.given(seed=strategies.integers(min_value=0, max_value=2**32 - 1), size=strategies.integers(min_value=2, max_value=12))
    def check(seed, size):
        with tempfile.TemporaryDirectory() as tmp:
            log = ProvenanceLog(Path(tmp) / "p.jsonl")
            fill(log, size)
            lines, anchor = lines_of(log.path), log.anchor()
        changed, _ = mutate(random.Random(seed), lines)
        assert changed != lines and not verify_chain(changed, anchor=anchor).ok

    check()


def test_a_line_nested_far_too_deeply_is_reported_not_fatal(base):
    lines, anchor, _ = base
    report = verify_chain(lines[:3] + ["[" * 200_000] + lines[3:], anchor=anchor)
    assert "MALFORMED_LINE" in report.codes() and not report.ok


def test_an_event_nested_just_beyond_the_limit_cannot_be_re_hashed_and_is_reported(base):
    lines, _, _ = base
    deep: dict = {}
    for _ in range(70):
        deep = {"a": deep}
    event = {**json.loads(lines[3]), "detail": deep}
    found = codes(lines[:3] + [json.dumps(event)] + lines[4:])
    assert "HASH_MISMATCH" in found and "NON_CANONICAL_LINE" in found


def test_an_absurdly_deep_detail_is_refused_on_append_and_nothing_is_written(tmp_path):
    log = ProvenanceLog(tmp_path / "p.jsonl")
    deep: dict = {}
    for _ in range(5000):
        deep = {"a": deep}
    with pytest.raises(EventRejected, match="nested deeper"):
        log.append("run_started", run_id="run_t0", at="2026-12-23T10:00:00.000Z", detail=deep)
    assert log.count == 0 and not log.path.exists()
