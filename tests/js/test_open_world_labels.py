"""F02: the two open-world states are named for what the test shows, with the p-value and the in-index abstain rate at the point of use.

Labels: "Better than random phenotype sets" and "Not better than random sets". One sentence under each states that the test does not show the top
disease is correct (or that no disease fits), with the in-index abstain rate and the AUROC of the p-value, and links to the Method page.
The figures are read from the method card; the model card must say the same. The DOM tests need jsdom (see tests/js/conftest.py).
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CARD = json.loads((ROOT / "web" / "data" / "method_card.json").read_text())
OPEN_WORLD = CARD["evaluation"]["open_world"]
ABSTAIN = ["HP:0001083", "HP:0000545"]  # synthetic mini fixture: p = 1.000
ANSWER = ["HP:0001166", "HP:0001083"]  # p = 0.010
RATE = f"{OPEN_WORLD['abstain_rate_in_kb'] * 100:.1f}%"  # 24.5%
AUROC = f"{OPEN_WORLD['auroc_p_gene_removed_vs_in_kb']:.3f}"  # 0.538
N_CASES = str(OPEN_WORLD["n_cases"])


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def test_the_model_card_and_the_method_card_agree_on_the_figures_in_the_sentence():
    model_card = flat((ROOT / "docs" / "MODEL_CARD.md").read_text())
    assert f"abstain rate {OPEN_WORLD['abstain_rate_in_kb']:.3f} when the true disease is in the index" in model_card
    assert f'AUROC of the p-value for "gene removed" vs "in index": {AUROC}' in model_card
    assert f"Open-world test ({OPEN_WORLD['n_cases']} test cases, {OPEN_WORLD['null_samples']} null patients each)" in model_card
    assert (RATE, AUROC, N_CASES) == ("24.5%", "0.538", "200")


def test_answered_state_is_named_with_the_p_value_and_carries_the_sentence(dom):
    out = dom("analyze_terms", terms=ANSWER)
    row = out["open_world_row"]
    assert row.startswith("Better than random phenotype sets (p = 0.010, 100 random patients).")
    assert "This does not show that the top disease is correct" in row
    assert f"abstained for {RATE} of {N_CASES} test cases whose disease was in the index" in row
    assert f"AUROC {AUROC}; 0.5 is chance" in row
    assert out["open_world_links"] == ["#method"]


def test_abstained_state_is_named_with_the_p_value_and_carries_the_sentence(dom):
    out = dom("analyze_terms", terms=ABSTAIN)
    row = out["open_world_row"]
    assert row.startswith("Not better than random sets (p = 1.000, 100 random patients).")
    assert "This does not show that no disease fits" in row
    assert f"abstained for {RATE} of {N_CASES} test cases whose disease was in the index" in row
    assert f"AUROC {AUROC}; 0.5 is chance" in row
    assert out["open_world_links"] == ["#method"]
    assert "Abstain:" not in row


def test_the_sentence_is_left_out_when_the_method_card_has_no_open_world_figures(dom):
    card = copy.deepcopy(CARD)
    del card["evaluation"]["open_world"]
    out = dom("analyze_terms", terms=ABSTAIN, methodBody=card)
    assert out["open_world_row"] == "Not better than random sets (p = 1.000, 100 random patients)."
    assert out["open_world_links"] == [] and "NaN" not in out["open_world_row"] and "undefined" not in out["open_world_row"]


def test_the_old_labels_are_gone_from_the_page_and_the_docs():
    old = ["Known-disease match", "Abstain: not better", "Abstain: no known disease", "no known disease fits better than chance"]
    for path in [ROOT / "web" / "index.html", ROOT / "web" / "js" / "app.js", ROOT / "docs" / "MODEL_CARD.md", ROOT / "web" / "data" / "method_card.json"]:
        text = path.read_text()
        assert [label for label in old if label in text] == [], path.name
