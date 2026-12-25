"""SEC01-029: the served method card carries a labelled strict leave-publication-out block, and every headline key names its strict partner.

The values come from web/data/strict_evaluation.json, which scripts/build_strict_evaluation.py copies from the E0b file (outside this repository, so
the opt-in test at the end recomputes it when GENOARCH_E0B_RESULTS names that file). calibration_strict.json holds the strict temperatures only: its
evaluation block is a copy of the full-index figures, so it cannot be the source of strict accuracy values. Added by INT06.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import build_strict_evaluation as B  # noqa: E402

CARD = ROOT / "web" / "data" / "method_card.json"
STRICT = ROOT / "web" / "data" / "strict_evaluation.json"
APP = ROOT / "web" / "js" / "app.js"
OWN = "Case's own paper in the index (inflated by source-publication overlap)"
# key of the typed text block LPO in web/js/app.js -> key of the card
LPO_TO_CARD = {"gene_top1": "gene_top1", "gene_top3": "gene_top3", "gene_top10": "gene_top10", "gene_mrr": "gene_mrr", "disease_top1": "disease_top1",
               "disease_top10": "disease_top10", "disease_mrr": "disease_mrr", "ece_15": "ece_15", "auroc": "auroc_conf_vs_correct",
               "coverage": "coverage_conf_ge_0.5", "accuracy_answered": "accuracy_conf_ge_0.5", "mean_confidence": "mean_top1_confidence"}


def card() -> dict:
    return json.loads(CARD.read_text(encoding="utf-8"))


def three(x: float) -> str:
    return str(Decimal(str(x)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def test_the_card_carries_the_labelled_strict_block() -> None:
    block = card()["strict_leave_publication_out"]
    assert "case's own source paper is withheld" in block["label"] and "E0b" in block["label"]
    assert "not peer reviewed" in block["status"] and "not in this repository" in block["status"]
    assert "inflated by source-publication overlap" in block["pairs_with"]
    src = block["source"]
    assert src["configuration"] == "strict|all|T_original|blended/all" and src["n_cases"] == 6726 and src["n_diseases"] == 537
    assert "95%" in src["interval"] and src["documented_in"] == "docs/EVALUATION.md"
    assert len(block["default_config"]) == 13
    for key, v in block["default_config"].items():
        lo, hi = v["ci95"]
        assert lo <= v["estimate"] <= hi, key


def test_the_block_is_the_committed_data_file_and_names_the_checksum_of_the_evaluation_document() -> None:
    data = json.loads(STRICT.read_text(encoding="utf-8"))
    assert {k: v for k, v in data.items() if k not in ("format", "version")} == card()["strict_leave_publication_out"]
    assert data["source"]["sha256"] == B.recorded_checksum((ROOT / "docs" / "EVALUATION.md").read_text(encoding="utf-8"))


def test_every_headline_key_is_labelled_and_names_its_strict_partner_when_there_is_one() -> None:
    c = card()
    dc = c["evaluation"]["default_config"]
    labels = c["evaluation_labels"]["default_config"]
    strict_keys = set(c["strict_leave_publication_out"]["default_config"])
    assert strict_keys <= set(dc), strict_keys - set(dc)  # a partner exists for a key only if the headline key exists
    metric_keys = {k for k in dc if not k.startswith("n_")}
    assert set(labels) == metric_keys  # no unlabelled headline key
    for key, text in labels.items():
        assert text.startswith(OWN), key
        if key in strict_keys:
            assert text.endswith(f"strict partner: strict_leave_publication_out.default_config.{key}"), key
        else:
            assert text.endswith("no strict value is stored for this key"), key
    for block in ("all_configs", "open_world", "next_phenotype_simulation"):
        assert c["evaluation_labels"][block].startswith(OWN), block


def test_the_strict_values_equal_the_figures_typed_on_the_method_page() -> None:
    """app.js keeps the second column as plain text (LPO); the data file must say the same thing, rounded to three places."""
    src = APP.read_text(encoding="utf-8")
    lpo = dict(re.findall(r'(\w+): "([^"]+)"', re.search(r"const LPO = \{(.*?)\n  \};", src, re.S).group(1)))
    strict = card()["strict_leave_publication_out"]["default_config"]
    assert set(lpo) == set(LPO_TO_CARD)
    for lpo_key, card_key in LPO_TO_CARD.items():
        v = strict[card_key]
        text = three(v["estimate"]) + ("" if lpo_key == "mean_confidence" else f" ({three(v['ci95'][0])}-{three(v['ci95'][1])})")
        assert lpo[lpo_key] == text, (lpo_key, lpo[lpo_key], text)


def test_a_card_without_the_strict_file_has_no_block_but_every_key_still_says_no_strict_value_is_stored() -> None:
    sys.path.insert(0, str(ROOT / "core"))
    from genoarch_core.method_card import evaluation_labels  # noqa: E402
    ev = {"default_config": {"n_cases": 3, "disease_top1": 0.6, "nll": 2.7}, "open_world": {"alpha": 0.05}}
    none = evaluation_labels(ev, None)
    assert none["default_config"] == {"disease_top1": OWN + "; no strict value is stored for this key", "nll": OWN + "; no strict value is stored for this key"}
    assert none["open_world"].endswith("no strict value is stored in this card")
    partner = evaluation_labels(ev, {"default_config": {"disease_top1": {}}})
    assert partner["default_config"]["disease_top1"].endswith("strict_leave_publication_out.default_config.disease_top1")
    assert evaluation_labels(None, None) is None


# ---------------------------------------------------------------- the builder, on a small file of its own
HEADER = "\t".join(["configuration", "index_variant", "stratum", "temperature", "engine_config", "metric", "estimate", "ci95_low", "ci95_high",
                    "n_cases", "n_gene_cases", "n_diseases", "interval_type"]) + "\n"


def small_e0b(tmp_path: Path) -> tuple[Path, str]:
    rows = {"disease_top1": (0.25, 0.2, 0.3), "gene_top1": (0.3, 0.25, 0.35), "disease_top3": (0.3, 0.2, 0.4), "disease_top10": (0.4, 0.3, 0.5),
            "disease_mrr": (0.3, 0.2, 0.4), "gene_top3": (0.3, 0.2, 0.4), "gene_top10": (0.4, 0.3, 0.5), "gene_mrr": (0.3, 0.2, 0.4),
            "ece_15": (0.09, 0.06, 0.12), "mean_top1_confidence": (0.3, 0.28, 0.35), "auroc_conf_vs_correct": (0.8, 0.78, 0.86),
            "abstain_rate_conf_lt_0.5": (0.75, 0.7, 0.8), "selective_accuracy_conf_ge_0.5": (0.57, 0.45, 0.65)}
    lines = [HEADER] + [f"{B.CONFIGURATION}\tstrict\tall\tT_original\tblended/all\t{m}\t{e}\t{lo}\t{hi}\t100\t90\t10\tcluster bootstrap\n"
                       for m, (e, lo, hi) in rows.items()]
    # the same metrics with the case's own paper in the index (the first column of the Method table), at higher values
    lines += [
        f"{B.FULL_CONFIGURATION}\tfull\tall\tT_original\tblended/all\t{m}\t{e + 0.3:.2f}\t{lo + 0.3:.2f}\t{hi + 0.3:.2f}\t100\t90\t10\tcluster bootstrap\n"
        for m, (e, lo, hi) in rows.items()
    ]
    path = tmp_path / "E0b_results.tsv"
    path.write_text("".join(lines), encoding="utf-8")
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return path, f"| `E0b_results.tsv` (one row per variant) | {path.stat().st_size} | `{sha}` |\n"


def test_the_builder_derives_the_answered_share_and_swaps_the_interval_ends(tmp_path) -> None:
    path, evaluation = small_e0b(tmp_path)
    out = B.build(path, evaluation)
    assert out["default_config"]["coverage_conf_ge_0.5"] == {"estimate": 0.25, "ci95": [0.2, 0.3]}  # 1 - (0.75, 0.7-0.8)
    assert out["default_config"]["accuracy_conf_ge_0.5"] == {"estimate": 0.57, "ci95": [0.45, 0.65]}
    assert out["source"]["n_cases"] == 100 and out["source"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_builder_also_copies_the_first_column_with_its_interval_from_the_same_file(tmp_path) -> None:
    # UX03-04: the configuration with the case's own paper in the index, same keys, same derivation (answered share = 1 - abstain, ends swapped)
    path, evaluation = small_e0b(tmp_path)
    block = B.build(path, evaluation)["with_own_paper"]
    assert block["configuration"] == B.FULL_CONFIGURATION and set(block["default_config"]) == set(B.CARD_KEYS)
    assert block["default_config"]["disease_top1"] == {"estimate": 0.55, "ci95": [0.5, 0.6]}
    assert block["default_config"]["coverage_conf_ge_0.5"]["ci95"] == [pytest.approx(1 - 1.1), pytest.approx(1 - 1.0)]  # 1 - (1.05, 1.0-1.1)


def test_the_builder_refuses_a_file_whose_checksum_is_not_the_recorded_one(tmp_path) -> None:
    path, evaluation = small_e0b(tmp_path)
    with pytest.raises(SystemExit, match="no rows for configuration"):
        B.build(path, evaluation, configuration="strict|all|T_original|nothing")
    path.write_text(path.read_text(encoding="utf-8") + "extra\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="differs from the checksum"):
        B.build(path, evaluation)


E0B = os.environ.get("GENOARCH_E0B_RESULTS", "")


@pytest.mark.skipif(not E0B or not Path(E0B).is_file(), reason="GENOARCH_E0B_RESULTS is not set: the E0b files are not in this repository")
def test_the_committed_file_is_what_the_e0b_file_produces() -> None:
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_strict_evaluation.py"), "--e0b", E0B, "--check"], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
