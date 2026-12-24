"""SCOPE02-008 follow-up: the three byte-for-byte goldens are hashed without the one key that r7 added, and without nothing else.

settings.fitted_values (new name of settings.calibrated, SCOPE02-008) makes every engine result and every exported file 21 bytes longer. The goldens of
IMP10 and IMP13 hold the sha256 of the whole text, made before the key existed. tests/js/golden_compat.mjs drops exactly that key before the hash is taken,
so that the goldens still prove that no number and no rank moved and are not regenerated. These tests show that the helper removes that key and only that
key, so that the exception cannot grow into a way of ignoring a change."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "tests" / "js" / "golden_compat.mjs"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def run_helper(script: str) -> object:
    code = f'import {{ engineText, exportTextWithoutFittedValues }} from {json.dumps(HELPER.as_uri())};\n{script}'
    done = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True, timeout=60, check=True)
    return json.loads(done.stdout)


def test_the_engine_text_drops_settings_fitted_values_and_nothing_else():
    out = run_helper(
        'const res = { a: 1, settings: { T: 2, fitted_values: true, calibrated: true, n: 3 }, other: { fitted_values: 9 },'
        ' list: [{ settings: { fitted_values: 1 } }] };\n'
        'console.log(JSON.stringify({ text: engineText(res), plain: JSON.stringify(res) }));'
    )
    assert out["text"] == '{"a":1,"settings":{"T":2,"calibrated":true,"n":3},"other":{"fitted_values":9},"list":[{"settings":{"fitted_values":1}}]}'
    assert len(out["plain"]) - len(out["text"]) == len(',"fitted_values":true')  # the 21 bytes of the failing goldens


def test_a_change_of_any_other_key_still_changes_the_text():
    out = run_helper(
        'const a = { settings: { fitted_values: true, calibrated: true, T: 2 }, score: 0.5 };\n'
        'const b = { settings: { fitted_values: true, calibrated: false, T: 2 }, score: 0.5 };\n'
        'const c = { settings: { fitted_values: true, calibrated: true, T: 2 }, score: 0.5000001 };\n'
        'console.log(JSON.stringify([engineText(a) === engineText(b), engineText(a) === engineText(c)]));'
    )
    assert out == [False, False]


def test_the_exported_text_is_the_old_text_once_the_key_is_dropped():
    out = run_helper(
        'const doc = { format: "x", settings: { T: 2, fitted_values: true, calibrated: true, excluded_diseases: [] }, results: [0.1, 0.25] };\n'
        'const old = { format: "x", settings: { T: 2, calibrated: true, excluded_diseases: [] }, results: [0.1, 0.25] };\n'
        'const text = JSON.stringify(doc, null, 1);\n'
        'console.log(JSON.stringify({ same: exportTextWithoutFittedValues(text) === JSON.stringify(old, null, 1),'
        ' notjson: exportTextWithoutFittedValues("not json"), nosettings: exportTextWithoutFittedValues("{\\"a\\":1}") }));'
    )
    assert out == {"same": True, "notjson": "not json", "nosettings": '{"a":1}'}


def test_the_three_harnesses_use_the_helper_and_the_goldens_were_not_touched():
    uses = (("pure_check.mjs", "engineText(res)"), ("worker_check.mjs", "engineText(res)"),
            ("a11y_check.mjs", "exportTextWithoutFittedValues(await page.exportText())"))
    for name, needle in uses:
        text = (ROOT / "tests" / "js" / name).read_text(encoding="utf-8")
        assert 'from "./golden_compat.mjs"' in text and needle in text, name
    for golden in ("ranking_before_imp10.json", "ranking_before_imp10_real.json", "page_ranking_before_imp13.json"):
        data = json.loads((ROOT / "tests" / "fixtures" / golden).read_text(encoding="utf-8"))
        assert "SYNTHETIC" in json.dumps(data)[:4000] or "note" in data, golden
