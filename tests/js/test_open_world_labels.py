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


# ---------------------------------------------------------------------------------------------- UX03-17 (INT08): the strict abstain rate beside the in-index one
STRICT_RATE = "30.0%"  # 0.300, Wilson 95% interval 0.241 to 0.367 on the same 200 cases (docs/EVALUATION.md, E0b)
STRICT_PHRASE = f"(and for {STRICT_RATE} of the same cases with the case’s own paper withheld)"


def test_both_open_world_states_print_the_strict_abstain_rate_beside_the_in_index_rate(dom):
    for terms in (ANSWER, ABSTAIN):
        row = dom("analyze_terms", terms=terms)["open_world_row"]
        assert f"abstained for {RATE} of {N_CASES} test cases whose disease was in the index {STRICT_PHRASE}" in row, row
        assert f"AUROC {AUROC}; 0.5 is chance" in row  # the sentence goes on as before
        assert row.index(RATE) < row.index(STRICT_RATE)  # in-index first, strict beside it, so the sentence never quotes the flattering figure alone


def test_the_strict_rate_is_left_out_with_the_rest_of_the_sentence_when_the_method_card_has_no_open_world_figures(dom):
    card = copy.deepcopy(CARD)
    del card["evaluation"]["open_world"]
    row = dom("analyze_terms", terms=ABSTAIN, methodBody=card)["open_world_row"]
    assert STRICT_RATE not in row and "withheld" not in row


def test_the_strict_rate_typed_in_the_page_equals_the_evaluation_document_and_the_e0b_row():
    app = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")
    block = re.search(r"const LPO_OPEN_WORLD = \{ abstain_rate: ([0-9.]+), ci95: \[([0-9.]+), ([0-9.]+)\] \};", app)
    assert block, "app.js no longer holds LPO_OPEN_WORLD"
    rate, low, high = (float(x) for x in block.groups())
    doc = flat((ROOT / "docs" / "EVALUATION.md").read_text(encoding="utf-8"))
    assert f"{rate * 100:.1f}% under strict removal (Wilson 95% interval {low * 100:.1f}% to {high * 100:.1f}%)" in doc
    import os
    e0b = Path(os.environ.get("GENOARCH_E0B_RESULTS", ""))
    if not e0b.is_file():
        return  # the E0b file lives in the planning folder; a public checkout checks the document only
    rows = [line.split("\t") for line in e0b.read_text(encoding="utf-8").splitlines()[1:]]
    hit = [r for r in rows if r[1] == "strict" and r[2] == "openworld_all" and r[5] == "openworld_abstain_rate_p_gt_0.05"]
    assert len(hit) == 1 and (round(float(hit[0][6]), 3), round(float(hit[0][7]), 3), round(float(hit[0][8]), 3)) == (rate, low, high)
