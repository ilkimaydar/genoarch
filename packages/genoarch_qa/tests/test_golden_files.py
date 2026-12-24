"""Golden files (byte for byte) and determinism: the same inputs give the same bytes in every process and under every hash seed.

A golden file changes only by an explicit command: `GENOARCH_QA_REGEN=1 python -m pytest tests/test_golden_files.py` rewrites them and skips the comparison.
That is the update command of SL10 D-SL10-3 in miniature: the reviewer reads the diff, and the approver and the reason go in the commit message, apart
from the code change.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from . import _goldens as g

GOLDEN = Path(__file__).resolve().parent / "golden"
PACKAGE = Path(__file__).resolve().parent.parent
REGEN = os.environ.get("GENOARCH_QA_REGEN") == "1"


@pytest.mark.parametrize("name", sorted(g.PRODUCERS))
def test_golden_file_is_byte_identical(name):
    produced = g.PRODUCERS[name]()
    path = GOLDEN / name
    if REGEN:
        GOLDEN.mkdir(exist_ok=True)
        path.write_text(produced, encoding="utf-8", newline="\n")
        pytest.skip("golden file rewritten on request; read the diff and record the approver and the reason in the commit message")
    assert path.exists(), f"{name} is missing; GENOARCH_QA_REGEN=1 writes it"
    assert path.read_bytes() == produced.encode("utf-8")


def test_the_golden_folder_holds_exactly_the_producers_output():
    assert sorted(p.name for p in GOLDEN.iterdir()) == sorted(g.PRODUCERS)


@pytest.mark.parametrize("name", sorted(g.PRODUCERS))
def test_each_producer_is_stable_within_a_process(name):
    assert g.PRODUCERS[name]() == g.PRODUCERS[name]()


@pytest.mark.parametrize("name", sorted(g.PRODUCERS))
def test_golden_files_end_with_one_newline_and_use_no_tabs_or_carriage_returns(name):
    text = (GOLDEN / name).read_text(encoding="utf-8")
    assert text.endswith("\n") and not text.endswith("\n\n") and "\r" not in text and "\t" not in text


def test_golden_files_carry_no_email_address_no_home_path_and_no_emoji():
    email = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}")
    emoji = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]")
    for path in GOLDEN.iterdir():
        text = path.read_text(encoding="utf-8")
        assert not email.search(text) and not emoji.search(text) and "/home/" not in text, path.name


def test_json_goldens_parse_and_have_sorted_keys():
    for path in sorted(GOLDEN.glob("*.json")):
        text = path.read_text(encoding="utf-8")
        assert text == json.dumps(json.loads(text), indent=2, sort_keys=True, ensure_ascii=False) + "\n", path.name


# ---- the stored files agree with the spec, read from independent sources -----------------------------------------------------------------------
def test_stored_abstention_message_is_the_exact_sl10_sentence():
    text = (GOLDEN / "abstention_messages.txt").read_text(encoding="utf-8")
    assert ("  message:     Release not decided: criterion EXAMPLE-ID has no valid measurement on this candidate (PIN_DRIFT). "
            "No release was declared and the previous release stays current. This is not a test failure.\n") in text
    assert [line for line in text.splitlines() if not line.startswith(" ")] == ["LABELS_UNOBTAINABLE", "LEAKAGE_UNSTRATIFIED", "NOT_RUN", "OWNER_INPUT_MISSING",
                                                                               "PIN_DRIFT", "SNAPSHOT_UNAPPROVED"]


def test_stored_registry_summary_matches_a_raw_count_of_the_data_file():
    raw = json.loads((PACKAGE / "genoarch_qa" / "data" / "criteria.json").read_text(encoding="utf-8"))["criteria"]
    stored = json.loads((GOLDEN / "registry_summary.json").read_text(encoding="utf-8"))
    assert stored["criteria"] == len(raw)
    assert stored["r1"] == sum(1 for c in raw if c["target"] == "R1") and stored["r2"] == len(raw)
    assert stored["by_class"] == {k: sum(1 for c in raw if c["class"] == k) for k in sorted({c["class"] for c in raw})}
    assert stored["no_test_yet"] == sorted(c["criterion_id"] for c in raw if not c["test_exists"])


def test_stored_verdict_scenarios_follow_the_three_sl10_rules():
    stored = json.loads((GOLDEN / "verdict_scenarios.json").read_text(encoding="utf-8"))
    assert stored["hold_one_blocker_fails"]["verdict"] == "HOLD" and stored["hold_one_blocker_fails"]["message"] is None
    assert stored["hold_unattributed_golden_change"]["verdict"] == "HOLD"
    for name in ("abstained_nothing_else_measured", "abstained_measured_on_other_pins"):
        assert stored[name]["verdict"] == "ABSTAINED_NO_DECISION"
        assert stored[name]["message"].startswith("Release not decided: criterion S01-A1 has no valid measurement on this candidate (")
        assert stored[name]["message"].endswith("). No release was declared and the previous release stays current. This is not a test failure.")
    assert "(PIN_DRIFT)" in stored["abstained_measured_on_other_pins"]["message"]


def test_stored_release_verdict_is_a_release_with_no_message():
    stored = json.loads((GOLDEN / "release_verdict.json").read_text(encoding="utf-8"))
    assert stored["verdict"] == "RELEASE" and stored.get("message") is None and stored.get("resolved_by") is None


def test_stored_leakage_gates_follow_section_8_2():
    stored = json.loads((GOLDEN / "leakage_gates.json").read_text(encoding="utf-8"))
    assert stored["unstratified_record"]["reason_code"] == "LEAKAGE_UNSTRATIFIED" and stored["unstratified_record"]["status"] == "NOT_RUN"
    assert stored["accuracy_case_with_label_only_record"]["status"] == "FAIL"
    assert stored["label_only_record"]["status"] == "PASS" and stored["no_records"]["status"] == "NOT_RUN"


def test_stored_numbers_moved_has_one_sentence_per_moved_number():
    lines = (GOLDEN / "numbers_moved.md").read_text(encoding="utf-8").splitlines()
    assert lines[:2] == ["## Numbers that moved", ""] and len(lines) == 5 and all(line.startswith("- ") and line.endswith(".") for line in lines[2:])
    assert "A number that did not move" not in "\n".join(lines)


# ---- determinism across processes and hash seeds -----------------------------------------------------------------------------------------------
def _digest_in_subprocess(seed: str) -> str:
    env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": os.pathsep.join([str(PACKAGE), str(PACKAGE.parent / "genoarch_schema")])}
    env.pop("GENOARCH_SPEC_DIR", None)
    command = [sys.executable, "-B", "-m", "tests._goldens"]
    if shutil.which("nice"):
        command = ["nice", "-n", "10", *command]
    done = subprocess.run(command, cwd=PACKAGE, env=env, capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-500:]
    return done.stdout.strip()


def test_the_bytes_do_not_depend_on_the_hash_seed_or_the_process():
    digests = {seed: _digest_in_subprocess(seed) for seed in ("0", "1", "987654")}
    assert len(set(digests.values())) == 1 and len(next(iter(digests.values()))) == 64
    assert next(iter(digests.values())) == g.digest()


def test_the_digest_changes_when_any_one_input_changes(monkeypatch):
    base = g.digest()
    monkeypatch.setitem(g.PRODUCERS, "numbers_moved.md", lambda: g.numbers_moved() + " ")
    assert g.digest() != base
