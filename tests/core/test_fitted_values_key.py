"""SCOPE02-008 and -009: the exported flag is `fitted_values`; the old key `calibrated` stays for one documented release with the same value.

Fails on r6, where only `calibrated` existed in the Python engine result, the JavaScript engine result, the API models and the docs.
The JavaScript result file is covered in tests/js/test_export.py, the API replies in tests/api/test_api.py.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TERMS = ["HP:0001166", "HP:0001083"]


def test_python_engine_result_carries_both_keys_with_the_same_value(mini_engine) -> None:
    fitted = mini_engine.analyze(TERMS, [], null_samples=0)["settings"]
    assert isinstance(fitted["fitted_values"], bool) and fitted["calibrated"] is fitted["fitted_values"]
    assert list(fitted).index("fitted_values") + 1 == list(fitted).index("calibrated")  # the new key first, the deprecated copy right after it
    overridden = mini_engine.analyze(TERMS, [], null_samples=0, T=2.0)["settings"]
    assert overridden["fitted_values"] is False and overridden["calibrated"] is False  # a user override clears both


def test_the_docs_name_the_deprecation_and_the_release_it_lasts() -> None:
    card = re.sub(r"\s+", " ", (ROOT / "docs" / "DATA_CARD.md").read_text(encoding="utf-8"))
    assert "#### Deprecated key: `settings.calibrated`" in (ROOT / "docs" / "DATA_CARD.md").read_text(encoding="utf-8")
    for part in ("`settings.fitted_values`", "replaces `settings.calibrated`", "For one release both keys are written and always carry the same value",
                 "After that release `calibrated` is removed", "Read `fitted_values` from now on", "`GET /health`"):
        assert part in card, part
    assert "0.232" in card and "0.305" in card and "0.613" in card  # the strict values stand beside the inflated ones
    change = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "### Deprecated" in change and "`settings.calibrated`" in change and "`fitted_values`" in change


def test_every_place_that_writes_the_flag_writes_both_keys() -> None:
    js = (ROOT / "web" / "js" / "engine.js").read_text(encoding="utf-8")
    assert "s.fitted_values = " in js and "s.calibrated = s.fitted_values;" in js and "fitted_values: s.fitted_values, calibrated: s.calibrated" in js
    py = (ROOT / "core" / "genoarch_core" / "engine.py").read_text(encoding="utf-8")
    assert 's["fitted_values"] = ' in py and 's["calibrated"] = s["fitted_values"]' in py and '"fitted_values", "calibrated")' in py
    models = (ROOT / "api" / "genoarch_api" / "models.py").read_text(encoding="utf-8")
    assert models.count("fitted_values: bool") == 2  # Settings and Health
    assert len(re.findall(r'calibrated: bool = Field\(\s*description="Deprecated', models)) == 2
    main = (ROOT / "api" / "genoarch_api" / "main.py").read_text(encoding="utf-8")
    assert '"fitted_values": s["fitted_values"], "calibrated": s["calibrated"]' in main


def test_the_page_reads_the_new_key_and_still_reads_a_result_made_before_the_rename() -> None:
    app = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")
    assert "s.fitted_values !== undefined ? s.fitted_values : s.calibrated" in app
