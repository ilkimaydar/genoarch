"""F03 in the browser engine: the seed uses the present terms only, and the p-value band is computed from the sample count.

Node tests need no DOM. The page tests need jsdom (see tests/js/conftest.py).
"""
from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PRESENT = ["HP:0001166", "HP:0001083"]  # synthetic mini fixture
ABSENT_SETS = [[], ["HP:0001250"], ["HP:0001250", "HP:0000545"], ["HP:0002373"]]
SYN4 = ["HP:0000717", "HP:0000750", "HP:0007018"]  # UX01 probe SYN-4 (real index)
SYN4_ABSENT = ["HP:0001250", "HP:0000252"]


def run_engine(node, index: Path, calibration: Path, patients: list, tmp_path: Path) -> list[dict]:
    spec, out = tmp_path / "spec.json", tmp_path / "out.json"
    spec.write_text(json.dumps({"patients": patients}))
    proc = subprocess.run([node, str(ROOT / "scripts" / "parity_check.mjs"), str(index), str(calibration), str(spec), str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return [r["result"] for r in json.loads(out.read_text())["results"]]


def js(node, expression: str):
    script = "const E = require(process.argv[1]); process.stdout.write(JSON.stringify(" + expression + "));"
    proc = subprocess.run([node, "-e", script, str(ROOT / "web" / "js" / "engine.js")], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


# ---------------------------------------------------------------- the seed
# The mini fixture has very few terms per information-content bin, so its random patients hardly depend on the seed: the first test below passes with
# the old seed too. The tests on the real index are the ones that fail when absent terms are part of the seed.
def test_js_same_present_terms_and_different_absent_terms_give_the_same_open_world_block(node, mini_index, tmp_path):
    patients = [{"name": f"absent-{i}", "present": PRESENT, "absent": a, "options": {"beta": 0.0, "null_samples": 100}} for i, a in enumerate(ABSENT_SETS)]
    results = run_engine(node, mini_index, mini_index.parent / "calibration.json", patients, tmp_path)
    assert all(r["query"]["absent_used"] for r in results[1:])
    blocks = [r["uncertainty"]["open_world"] for r in results]
    assert all(b == blocks[0] for b in blocks[1:])


def test_js_syn4_with_and_without_absent_terms_gives_the_same_p_on_the_real_index(node, tmp_path):
    index, calibration = ROOT / "web" / "data" / "index.json.gz", ROOT / "web" / "data" / "calibration.json"
    if not index.exists():
        pytest.skip("real index not built")
    patients = [{"name": "plain", "present": SYN4, "absent": [], "options": {"null_samples": 100}},
                {"name": "absent", "present": SYN4, "absent": SYN4_ABSENT, "options": {"null_samples": 100}}]
    plain, absent = run_engine(node, index, calibration, patients, tmp_path)
    assert absent["settings"]["beta"] == 0.0 and absent["query"]["absent_used"]
    assert absent["uncertainty"]["open_world"] == plain["uncertainty"]["open_world"]
    assert plain["uncertainty"]["open_world"]["p_value"] == 3 / 101


# ---------------------------------------------------------------- the sampling error and the borderline band
@pytest.mark.parametrize("samples", [20, 50, 100, 200, 1000])
def test_the_band_is_computed_from_the_sample_count(node, samples):
    alpha = 0.05
    assert js(node, f"E.borderlineHalfWidth({alpha}, {samples})") == pytest.approx(math.sqrt(alpha * (1 - alpha) / samples), rel=1e-12)
    # every p the test can produce at this size: borderline exactly when within one sampling error of alpha
    grid = [k / (samples + 1) for k in range(1, samples + 2)]
    flags = js(node, f"{json.dumps(grid)}.map((p) => E.isBorderline(p, {alpha}, {samples}))")
    expected = [abs(p - alpha) <= math.sqrt(alpha * (1 - alpha) / samples) for p in grid]
    assert flags == expected and any(flags) and not all(flags)


def test_the_band_follows_alpha_and_shrinks_as_the_sample_count_grows(node):
    widths = js(node, "[20, 50, 100, 200, 500].map((r) => E.borderlineHalfWidth(0.05, r))")
    assert widths == sorted(widths, reverse=True)
    assert js(node, "E.borderlineHalfWidth(0.01, 100)") == pytest.approx(math.sqrt(0.01 * 0.99 / 100), rel=1e-12)
    assert js(node, "E.isBorderline(null, 0.05, 100)") is False and js(node, "E.isBorderline(0.05, 0.05, 0)") is False  # no test, no band


def test_the_binomial_sampling_error_of_a_p_value(node):
    assert js(node, "E.pValueSamplingError(0.0297, 100)") == pytest.approx(math.sqrt(0.0297 * (1 - 0.0297) / 100), rel=1e-12)
    assert js(node, "E.pValueSamplingError(null, 100)") is None and js(node, "E.pValueSamplingError(0.5, 0)") is None


def test_the_band_width_is_never_written_into_the_code_as_a_number():
    for name in ("engine.js", "app.js"):
        text = (ROOT / "web" / "js" / name).read_text()
        assert not re.search(r"0\.022\b", text), name  # UX01 quotes 0.022 for 100 samples; the code must derive it


# ---------------------------------------------------------------- the page
def band(alpha: float, samples: int) -> str:
    return f"{math.sqrt(alpha * (1 - alpha) / samples):.3f}"


# (p, random patients, abstain, expected "borderline"); the last entry has the test off
PATCHES = [(3 / 101, 100, False, True), (6 / 101, 100, True, True), (1 / 101, 100, False, False), (0.5, 100, True, False),
           (14 / 201, 200, True, False), (7 / 201, 200, False, True), (None, 0, False, False)]


def patched(dom) -> list[dict]:
    patches = [{"p_value": p, "samples": n, "abstain": a, "alpha": 0.05} for p, n, a, _ in PATCHES]
    return dom("open_world_patched", terms=["HP:0001166", "HP:0001083"], patches=patches)["rows"]


@pytest.mark.parametrize("index", range(len(PATCHES) - 1))
def test_the_page_marks_a_p_value_near_the_cutoff_as_borderline(dom, index):
    p_value, samples, _, borderline = PATCHES[index]
    out = patched(dom)[index]
    row = out["open_world_row"]
    assert f"{samples} random patients" in row and f"p = {p_value:.3f}" in row
    if borderline:
        assert "borderline" in row and f"within {band(0.05, samples)} of the 0.05 cutoff" in row and f"sampling error at {samples} random patients" in row
        assert "borderline" in out["announce"]
    else:
        assert "borderline" not in row and "borderline" not in out["announce"]


def test_the_page_names_no_band_when_the_test_is_off(dom):
    assert patched(dom)[-1]["open_world_row"] == "Open-world test off"


def test_the_absent_control_says_what_it_does_and_the_page_gives_the_same_p(dom):
    out = dom("absent_toggle", present=PRESENT, extra=["HP:0001250", "HP:0001249"])
    before, after, with_beta = out["before"], out["after"], out["with_beta"]
    # beside the control: no effect on the ranking at the fitted setting, but recorded in the export
    assert before["note_hidden"] is False
    assert "does not change the ranking at the fitted setting" in before["note"] and "recorded in the export" in before["note"]
    assert set(after["described_by"]) == {"absent-note"} and len(after["described_by"]) == len(PRESENT) + 2  # one Absent button per term row
    assert set(after["next_described_by"]) <= {"absent-note"}
    # same present terms, two absent terms added: same open-world block and same ranking, and the export holds the absent terms
    assert before["export"]["query"]["absent_used"] == [] and len(after["export"]["query"]["absent_used"]) == 2
    assert after["export"]["settings"]["beta"] == 0.0
    assert after["export"]["uncertainty"]["open_world"] == before["export"]["uncertainty"]["open_world"]
    assert after["export"]["diseases"] == before["export"]["diseases"]
    assert after["open_world_row"] == before["open_world_row"]
    # with an absent weight above zero the absent terms do count, and the note says so
    assert with_beta["export"]["settings"]["beta"] == 0.5
    assert "does not change the ranking" not in with_beta["note"] and "absent weight 0.50" in with_beta["note"]
    assert "recorded in the export" in with_beta["note"]
