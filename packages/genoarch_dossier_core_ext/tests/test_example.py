"""The worked example of the README: golden file, byte stability, command line, and the label on every output built under a default."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import fields, replace

import pytest
from genoarch_dossier_core_ext import __main__ as cli
from genoarch_dossier_core_ext.assumptions import DEFAULTS, LABEL, OWNER_LABEL, Assumptions
from genoarch_dossier_core_ext.example import NOTICE, RESEARCH_USE_NOTICE, run_example, to_text

from ._support import BASE_INPUT, EXAMPLE, GOLDEN, PACKAGES, PKG, case

pytestmark = pytest.mark.skipif(not BASE_INPUT.exists(), reason="the dossier input example of genoarch_translation is not in this checkout")
SIBLINGS = (
    "genoarch_translation",
    "genoarch_schema",
    "genoarch_prov",
    "genoarch_resources",
    "genoarch_connectors",
    "genoarch_routing",
    "genoarch_gov",
    "genoarch_interop",
)


def _golden():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def _blocks_with_assumed(node, found):
    if isinstance(node, dict):
        if "assumed" in node:
            found.append(node["assumed"])
        for value in node.values():
            _blocks_with_assumed(value, found)
    elif isinstance(node, list):
        for value in node:
            _blocks_with_assumed(value, found)
    return found


def test_the_golden_file_is_a_fresh_run_byte_for_byte():
    assert to_text(run_example(case(), PACKAGES)).encode("utf-8") == GOLDEN.read_bytes()


def test_the_input_and_the_golden_carry_the_synthetic_notice_and_the_research_use_notice():
    assert case()["synthetic_notice"] == NOTICE == "SYNTHETIC, not a real person"
    golden = _golden()
    assert golden["synthetic_notice"] == NOTICE and golden["research_use_notice"] == RESEARCH_USE_NOTICE
    assert RESEARCH_USE_NOTICE.startswith("Research use only")
    assert GOLDEN.read_bytes().endswith(b"}\n")


@pytest.mark.parametrize("seed", ["4242"])
def test_the_run_is_byte_stable_across_hash_seeds(seed, tmp_path):
    paths = [str(PACKAGES / name) for name in SIBLINGS] + [str(PKG)]
    code = (
        "import sys, json\n"
        f"sys.path[:0] = json.loads({json.dumps(json.dumps(paths))})\n"
        "from genoarch_dossier_core_ext.__main__ import main\n"
        f"raise SystemExit(main(['run', {str(EXAMPLE)!r}, '--packages', {str(PACKAGES)!r}]))\n"
    )
    done = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=dict(os.environ, PYTHONHASHSEED=seed), capture_output=True, timeout=120)
    assert done.returncode == 0, done.stderr[-600:]
    assert done.stdout == GOLDEN.read_bytes()


def test_the_command_line_writes_the_golden_and_prints_when_no_file_is_named(tmp_path, capsys):
    target = tmp_path / "summary.json"
    assert cli.main(["run", str(EXAMPLE), "--packages", str(PACKAGES), "--out", str(target)]) == 0
    assert target.read_bytes() == GOLDEN.read_bytes()
    assert cli.main(["run", str(EXAMPLE), "--packages", str(PACKAGES)]) == 0
    assert capsys.readouterr().out.encode("utf-8") == GOLDEN.read_bytes()


def test_the_command_line_prints_the_table_of_assumed_choices(capsys):
    assert cli.main(["assumptions"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [row["choice"] for row in rows] == [f.name for f in fields(Assumptions)] or sorted(row["choice"] for row in rows) == sorted(
        f.name for f in fields(Assumptions)
    )
    assert all(row["decision_id"] and row["basis"] and row["default"] in row["allowed"] for row in rows)
    assert rows == _golden()["assumptions"]


def test_every_block_built_under_a_default_carries_the_label_and_a_decision_id():
    blocks = _blocks_with_assumed(_golden(), [])
    assert len(blocks) >= 2
    for block in blocks:
        assert block["label"] == LABEL
        assert block["choices"] and all(choice["decision_id"] and choice["label"] == LABEL for choice in block["choices"])


def test_another_choice_changes_the_summary_and_the_label():
    stub = run_example(case(), PACKAGES, replace(DEFAULTS, stub_status="ABSTAINED"))
    default = _golden()["part_a_adapters"]
    rows = {row["stage"]: row["status"] for row in stub["part_a_adapters"]["stages"]}
    assert rows["S12"] == "ABSTAINED" and {r["stage"]: r["status"] for r in default["stages"]}["S12"] == "SKIPPED"
    assert stub["part_a_adapters"]["assumed"]["label"] == OWNER_LABEL and default["assumed"]["label"] == LABEL
    dropped = run_example(case(), PACKAGES, replace(DEFAULTS, class_d="drop_rows"))
    before = {d["name"]: d["n_evidence_rows"] for d in _golden()["part_b_assembly"]["dossiers"]}
    after = {d["name"]: d["n_evidence_rows"] for d in dropped["part_b_assembly"]["dossiers"]}
    assert all(after[name] == before[name] - 1 for name in before)


def test_the_outward_steps_stay_drafts_in_the_example():
    part_b = _golden()["part_b_assembly"]
    assert {row["status"] for row in part_b["matchmaking"]} <= {"prepared_not_sent", "not_prepared"}
    assert part_b["ctgov"]["mode"] == "snapshot" and part_b["ctgov"]["api_docs_verified"] is False
    assert part_b["questions"]["by_state"]["signed_off"] == 0 and part_b["questions"]["template_set_checks"] == []
    assert part_b["orphan"]["row_text_kept"] is False
    internal, plain, live = part_b["dossiers"]
    assert plain["variant_text_left"] is False and plain["level2_live"] is False and live["level2_live"] is True and internal["profile"] == "internal"


def test_the_readme_lists_every_choice_with_its_default():
    from genoarch_dossier_core_ext.assumptions import table

    lines = (PKG / "README.md").read_text(encoding="utf-8").splitlines()
    for row in table():
        line = next((x for x in lines if x.startswith(f"| `{row['choice']}` |")), None)
        assert line is not None, row["choice"]
        assert f"`{row['default']}`" in line and all(f"`{other}`" in line for other in row["allowed"] if other != row["default"])
