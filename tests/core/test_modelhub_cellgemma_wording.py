"""FIX04 item 1 (N11A-01): the Models page data states what the CellGemma adapter takes now, not what it admitted before SCOPE02-002.

The adapter takes a ChEMBL identifier or a gene symbol and nothing else (packages/genoarch_models/README.md; adapters/cellgemma.py). The page's
known-gaps list used to say that the adapter admits a dose, a concentration and clinical-treatment wording. These tests read files only.
"""
# ruff: noqa: E501  (long literal strings and docstring lines; one statement per line reads better here, as in tests/core/test_modelhub_static.py)
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HUB_JSON = ROOT / "web" / "data" / "model_hub.json"
HUB_DATA_JS = ROOT / "web" / "js" / "modelhub_data.js"
GENERATOR = ROOT / "tests" / "js" / "make_modelhub_data.py"
ADAPTER = ROOT / "packages" / "genoarch_models" / "genoarch_models" / "adapters" / "cellgemma.py"
README = ROOT / "packages" / "genoarch_models" / "README.md"

# the claim the old line made: the adapter itself admits a dose, a concentration or clinical-treatment wording
OLD_CLAIM = re.compile(r"(?i)adapter\s+admits\s+a\s+dose|admits\s+a\s+dose,\s+a\s+concentration|admits\s+(?:a\s+)?(?:dose|concentration)")


def _gap_texts() -> list[str]:
    data = json.loads(HUB_JSON.read_text(encoding="utf-8"))
    return [g["text"] for g in data["page"]["known_gaps"]]


def _cellgemma_gap() -> str:
    found = [t for t in _gap_texts() if "CellGemma" in t]
    assert len(found) == 1, found
    return found[0]


def test_the_models_page_data_is_valid_json_with_the_same_gap_in_the_embedded_copy():
    data = json.loads(HUB_JSON.read_text(encoding="utf-8"))
    assert data["schema"] == "genoarch-model-hub"
    js = HUB_DATA_JS.read_text(encoding="utf-8")
    embedded = json.dumps(_cellgemma_gap(), ensure_ascii=False)[1:-1]
    assert embedded in js, "web/js/modelhub_data.js must carry the same CellGemma line as web/data/model_hub.json"


def test_no_models_page_file_says_the_cellgemma_adapter_admits_a_dose_or_clinical_wording():
    for path in (HUB_JSON, HUB_DATA_JS, GENERATOR):
        assert OLD_CLAIM.search(path.read_text(encoding="utf-8")) is None, path.name


def test_the_cellgemma_line_names_identifiers_only_and_refuses_dose_structure_string_and_clinical_treatment():
    text = _cellgemma_gap()
    for needle in ("ChEMBL identifier", "gene symbol", "nothing else", "no structure string", "no concentration or other dose", "no clinical-treatment kind", "an unknown key is refused"):
        assert needle in text, needle
    assert "SCOPE02-002" in text


def test_the_line_agrees_with_the_adapter_and_with_the_package_readme():
    adapter = ADAPTER.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8")
    assert re.search(r'PERTURBATION_TYPES.*=\s*\("drug", "gene_knockdown", "cytokine"\)', adapter), "the adapter admits three kinds and no clinical-treatment kind"
    assert "smiles" not in adapter.split("class CellGemmaInput", 1)[1].lower().split("class CellGemmaAdapter", 1)[0]
    assert "no concentration or other dose and no" in readme and "clinical-treatment kind" in readme


def test_no_document_says_the_cellgemma_adapter_admits_a_dose_or_clinical_wording_and_the_patch_note_states_the_closed_gap() -> None:
    """FIX05 item 2 (CLOSE17 N17-01): docs/impl/IMP21/PATCH_NOTES.md line 30 still listed the old gap after FIX04 item 1 corrected the page."""
    documents = [ROOT / "README.md", ROOT / "CHANGELOG.md", *sorted((ROOT / "docs").rglob("*.md")), *sorted((ROOT / "packages").glob("*/README.md"))]
    found = [(p.relative_to(ROOT).as_posix(), n) for p in documents for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if OLD_CLAIM.search(line)]
    assert found == [], found
    note = (ROOT / "docs" / "impl" / "IMP21" / "PATCH_NOTES.md").read_text(encoding="utf-8")
    line = next(ln for ln in note.splitlines() if ln.startswith("* **CellGemma wording"))
    for needle in ("ChEMBL identifier", "gene symbol", "nothing else", "no structure string", "no concentration or other dose", "no clinical-treatment kind", "SCOPE02-002"):
        assert needle in line, needle
