"""The worked example and the README: the example prints the golden file, the README shows the same text, and the README tables agree with the code."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

import genoarch_curation
import pytest
from genoarch_curation import PICKS, worked_example
from genoarch_curation.vocab import RUO_NOTICE
from genoarch_resources import Pin

from .helpers import EXAMPLES, PACKAGE_DIR

README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
GOLDEN = (EXAMPLES / "case_syn0420.golden.txt").read_text(encoding="utf-8")
INPUT = EXAMPLES / "case_syn0420.synthetic.json"


def _doc():
    return json.loads(INPUT.read_text(encoding="utf-8"))


def test_the_example_prints_the_golden_file_exactly_and_the_same_on_every_run():
    assert worked_example.run(_doc()) == GOLDEN == worked_example.run(_doc())


def test_the_readme_shows_the_golden_text_in_one_fenced_block():
    blocks = re.findall(r"```text\n(.*?)```", README, flags=re.S)
    assert blocks == [GOLDEN]


def test_the_command_line_entry_prints_the_golden_text_and_refuses_a_wrong_call(capsys):
    assert worked_example.main([str(INPUT)]) == 0
    assert capsys.readouterr().out == GOLDEN
    assert worked_example.main([]) == 2 or worked_example.main(["a", "b"]) == 2
    assert "usage" in capsys.readouterr().err


def test_the_documented_command_runs_in_a_fresh_interpreter_and_prints_the_golden_text():
    paths = [PACKAGE_DIR] + [PACKAGE_DIR.parent / n for n in ("genoarch_schema", "genoarch_interop", "genoarch_prov", "genoarch_resources")]
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TMPDIR")}
    env["PYTHONPATH"] = os.pathsep.join(str(p) for p in paths)
    run = subprocess.run(
        [sys.executable, "-m", "genoarch_curation.worked_example", str(INPUT)],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        cwd=str(PACKAGE_DIR.parent.parent),
    )
    assert run.returncode == 0, run.stderr[-1500:]
    assert run.stdout == GOLDEN


def test_the_example_input_is_synthetic_and_its_pinned_file_matches_its_pin():
    doc = _doc()
    assert doc["_header"] == "SYNTHETIC, not a real person" and doc["case_id"].startswith("SYN-")
    sf = doc["score_file"]
    data = sf["text"].encode("utf-8")
    import hashlib

    from genoarch_schema import sha256_hex  # noqa: F401  (the schema package's hash helper is for JSON; the file hash is a plain SHA-256 of the bytes)

    assert hashlib.sha256(data).hexdigest() == sf["pin"]["sha256"] and len(data) == sf["pin"]["size"]
    assert Pin(path=sf["pin"]["path"], sha256=sf["pin"]["sha256"], size=sf["pin"]["size"]).sha256 == sf["pin"]["sha256"]


def test_a_changed_pinned_file_changes_the_example_in_the_expected_way():
    doc = _doc()
    doc["score_file"]["text"] = doc["score_file"]["text"].replace("0.31", "0.32", 1)
    changed = worked_example.run(doc)
    assert "score file pin HASH_MISMATCH" in changed and "NO_ROW" in changed and changed != GOLDEN


def test_the_golden_text_carries_the_notice_and_claims_nothing_clinical():
    assert GOLDEN.splitlines()[1] == RUO_NOTICE and "not a clinical result" in GOLDEN
    for word in ("diagnosis", "patient-ready", "pathogenic call for care"):
        assert word not in GOLDEN.lower()


def test_every_public_name_is_in_the_readme_interface_table_and_every_table_name_is_public():
    section = README.split("## Public interface")[1].split("## Composition")[0]
    rows = [line.split("|")[2] for line in section.splitlines() if line.startswith("| `") or line.startswith("| package")]  # the second cell holds the names
    names = set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", "\n".join(rows)))
    assert set(genoarch_curation.__all__) <= names | {"__version__"}, sorted(set(genoarch_curation.__all__) - names)
    assert names - set(genoarch_curation.__all__) == set(), sorted(names - set(genoarch_curation.__all__))
    assert len(genoarch_curation.__all__) == len(set(genoarch_curation.__all__))
    for name in genoarch_curation.__all__:
        assert hasattr(genoarch_curation, name), name


def test_the_readme_lists_every_backlog_task_once_with_a_status_and_every_pick_and_the_shims():
    rows = re.findall(r"^\| (SB4-\d\d) \| (BUILT|PARTIAL|NOT BUILT) \| ", README, flags=re.M)
    assert [r[0] for r in rows] == [f"SB4-{i:02d}" for i in range(1, 21)]
    assert {s for _, s in rows} == {"BUILT", "PARTIAL", "NOT BUILT"}
    for key in PICKS:
        assert f"| {key} |" in README, key
    for shim in ("S02Gate", "S03Variant", "S16Evidence", "S20Evidence", "D4Count", "MemoryAuditSink", "s04_shim", "lint"):
        assert README.count(shim) >= 2, shim
    assert "UNVERIFIED" in README and "PLACEHOLDER" in README and "SYNTHETIC" in README and "Research use only" in README


def test_the_readme_commands_name_files_that_exist():
    for path in re.findall(r"(packages/genoarch_curation/[A-Za-z0-9_./-]+\.(?:json|txt|py))", README):
        assert (PACKAGE_DIR.parent.parent / path).exists(), path
    assert genoarch_curation.__version__ == "0.1.0"


@pytest.mark.parametrize("claim", ["never marks a person-entered item as asserted", "append-only", "abstention"])
def test_the_package_note_is_in_the_readme(claim):
    assert claim in README
