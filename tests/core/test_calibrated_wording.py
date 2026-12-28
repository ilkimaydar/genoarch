"""SEC01-029 and SEC01-028: wording that must not drift back.

* The planned layer L1 is named for what it aims at (confidence calibrated under strict evaluation), not by the bare phrase that Step 1 does not meet.
* The Model card's open-world sentence says the test keeps its level under the null and that this is not about the confidence values.
* The generated Space card says that the data files are outside the code licence and carries no licence line in its front matter.
Added by INT06 (CLOSE03: no test guarded these sentences).
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD_L1 = "Calibrated confidence and composed abstention"


def _build_static():
    spec = importlib.util.spec_from_file_location("build_static_for_wording_test", ROOT / "scripts" / "build_static.py")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / "core"))
    spec.loader.exec_module(mod)
    return mod


def test_layer_l1_carries_the_strict_qualifier_in_the_data_and_the_readme() -> None:
    row = next(r for r in json.loads((ROOT / "web" / "data" / "roadmap.json").read_text(encoding="utf-8"))["rows"] if r["id"] == "L1")
    assert "strict" in row["name"] and "(target)" in row["name"] and OLD_L1 not in row["name"]
    assert "over-confident" in row["note"] and "0.318" in row["note"] and "0.232" in row["note"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = next(ln for ln in readme.splitlines() if ln.startswith("| L1 |"))
    assert row["name"] in line and OLD_L1 not in line
    for rel in ("README.md", "web/data/roadmap.json", "web/roadmap.html", "web/js/roadmap.js"):
        assert OLD_L1 not in (ROOT / rel).read_text(encoding="utf-8"), rel  # the bare name is gone from the roadmap files


def test_the_model_card_open_world_sentence_is_not_a_calibration_claim() -> None:
    flat = re.sub(r"\s+", " ", (ROOT / "docs" / "MODEL_CARD.md").read_text(encoding="utf-8"))
    assert "The test is calibrated under the null" not in flat
    assert "The test keeps its 0.05 level under the null (random phenotype sets abstain 0.960 of the time)" in flat
    assert "not about the confidence values, which run too high without the case's own paper in the index" in flat


def test_the_space_card_keeps_its_data_files_sentence_and_has_no_licence_line() -> None:
    card = _build_static().HF_README.format(hpo="TEST")
    flat = re.sub(r"\s+", " ", card)
    assert "the code is under the MIT licence; the data files are outside it, and the terms of each source are in the NOTICE file there" in flat
    front = card.split("---")[1]
    assert not re.search(r"^license\s*:", front, re.M), front  # SEC01-028: no licence key in the front matter
    assert "Research use only. Not a medical device." in flat


def test_the_space_card_of_a_real_build_is_the_template(tmp_path) -> None:
    import shutil
    import subprocess
    web = tmp_path / "web"
    shutil.copytree(ROOT / "web", web)
    out = tmp_path / "out"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_static.py"), "--web", str(web), "--out", str(out)], check=True, capture_output=True)
    built = (out / "hf-space" / "README.md").read_text(encoding="utf-8")
    assert "the data files are outside it" in built and not re.search(r"^license\s*:", built.split("---")[1], re.M)
