"""Scope guard: the research-use-only wording line, held by scans (R13 brief item 11; skill udp-scope-guard-audit).

Forbidden wording (brief): diagnosis, treatment, dose, patient-ready, clinical result, safe, cure (with their inflections). The scans cover

* every string literal the package code can emit (parsed from the source, docstrings included),
* every line of the README,
* every emitted card, golden output file and example input.

The only exceptions are written out below and each has a reason: quoted registry titles (SB12 section 4.1 item 3: registry text lives only in
``Quoted`` and may hold such words as the registry wrote them) and the seeded positives and registry titles of the lint corpus (detector inputs).
"Absence of evidence is never reported as safety" is held by the same scan: the word "safe" cannot be emitted.
"""

import ast
import json
import re
from pathlib import Path

import pytest
from genoarch_dossier_blocks_ext import cards

PACKAGE_DIR = Path(__file__).resolve().parents[1]
SOURCE_DIR = PACKAGE_DIR / "genoarch_dossier_blocks_ext"
EXAMPLES = PACKAGE_DIR / "examples"

# The seven words of the brief with their inflections. "diagnostic" (a class name written in SB12 section 2) is a different word and is not matched.
FORBIDDEN = re.compile(r"\b(diagnos(?:is|es|e|ed)|treatments?|dos(?:e|es|ing)|patient[- ]ready|clinical results?|safe|safely|cure[sd]?)\b", re.IGNORECASE)
# Words that SB12 forbids as keys or enum values (V04-11, section 4.1 item 5, section 4.3 item 5): no ranking, no eligibility, no contact, no procedure
FORBIDDEN_KEYS = {
    "rank",
    "score",
    "recommended",
    "eligible",
    "eligibility",
    "contact",
    "investigator",
    "dose",
    "route",
    "sequence",
    "protocol",
    "email",
    "phone",
}
ELIGIBLE = re.compile(r"\beligible\b", re.IGNORECASE)

# Registry titles as a registry might write them (invented here): allowed only as quoted source text
QUOTED_TITLES = (
    "Number of participants with dose-limiting toxicities",
    "Incidence of treatment-emergent adverse events",
    "Dose escalation cohort completion rate",
    "Recommended phase 2 dose",
)
# Arrays of the lint corpus that hold detector inputs or quoted titles by design
CORPUS_EXEMPT_ARRAYS = ("positives", "registry_titles")


def hits(text):
    return sorted({m.group(0).lower() for m in FORBIDDEN.finditer(text)})


def without_quoted_titles(text):
    for title in QUOTED_TITLES:
        text = text.replace(title, "")
    return text


def code_strings():
    for path in sorted(SOURCE_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield path.name, node.lineno, node.value


def json_strings(node, skip=()):
    if isinstance(node, dict):
        for key, value in node.items():
            if key not in skip:
                yield from json_strings(value, skip)
    elif isinstance(node, list):
        for item in node:
            yield from json_strings(item, skip)
    elif isinstance(node, str):
        yield node


def json_keys(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from json_keys(value)
    elif isinstance(node, list):
        for item in node:
            yield from json_keys(item)


def test_the_scan_finds_each_forbidden_word_so_it_cannot_pass_by_being_blind():
    samples = {
        "diagnosis": "a diagnosis",
        "treatment": "the treatment plan",
        "dose": "a dose",
        "patient-ready": "this is patient-ready",
        "clinical result": "a clinical result",
        "safe": "it is safe",
        "cure": "a cure",
    }
    for word, sample in samples.items():
        assert word.replace("-", " ") in " ".join(hits(sample)).replace("-", " "), word
    assert hits("a diagnostic class and a secure record") == []


def test_no_string_the_code_can_emit_holds_forbidden_wording():
    found = [(name, line, hits(value)) for name, line, value in code_strings() if hits(value)]
    assert found == []


def test_no_readme_line_holds_forbidden_wording():
    lines = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8").splitlines()
    assert [(number, hits(line)) for number, line in enumerate(lines, 1) if hits(line)] == []


def test_no_string_the_code_can_emit_says_eligible():
    assert [(name, line) for name, line, value in code_strings() if ELIGIBLE.search(value)] == []


def test_every_card_text_is_free_of_forbidden_wording_and_of_eligible():
    for card in cards.all_cards():
        assert hits(card.text) == [] and not ELIGIBLE.search(card.text), card.code


def test_example_inputs_hold_forbidden_words_only_as_quoted_titles_or_seeded_detector_inputs():
    files = sorted((EXAMPLES / "data").glob("*.json")) + [EXAMPLES / "ext_example_input.synthetic.json"]
    assert len(files) == 9
    for path in files:
        document = json.loads(path.read_text(encoding="utf-8"))
        skip = CORPUS_EXEMPT_ARRAYS if path.name.startswith("lint_corpus") else ()
        for value in json_strings(document, skip):
            assert hits(without_quoted_titles(value)) == [], (path.name, value)


def test_the_seeded_positives_are_the_only_place_the_corpus_keeps_such_words_outside_titles():
    corpus = json.loads((EXAMPLES / "data" / "lint_corpus_ext.synthetic.json").read_text(encoding="utf-8"))
    assert any(hits(item["text"]) for item in corpus["positives"])
    assert not any(hits(item["text"]) for item in corpus["neutral_prose"])
    for item in corpus["registry_titles"]:
        assert hits(without_quoted_titles(item["text"])) == [], item["id"]


def test_golden_outputs_hold_forbidden_words_only_inside_quoted_titles():
    for path in sorted((EXAMPLES / "golden").iterdir()):
        text = without_quoted_titles(path.read_text(encoding="utf-8"))
        assert hits(text) == [], path.name
        assert not ELIGIBLE.search(text), path.name


def test_the_report_has_no_ranking_eligibility_contact_or_procedure_key_anywhere():
    report = json.loads((EXAMPLES / "golden" / "ext_report.synthetic.json").read_text(encoding="utf-8"))
    assert FORBIDDEN_KEYS.isdisjoint({key.lower() for key in json_keys(report)})


@pytest.mark.parametrize("name", ["acceptance_checks.txt", "ext_report.synthetic.json"])
def test_outputs_never_state_that_an_absence_of_findings_is_safety(name):
    text = (EXAMPLES / "golden" / name).read_text(encoding="utf-8").lower()
    for phrase in ("no risk", "risk-free", "no harm", "harmless", "no safety concern"):
        assert phrase not in text, (name, phrase)


def test_the_synthetic_and_research_use_wording_is_present_in_the_readme():
    text = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    assert "Research use only" in text and "SYNTHETIC, not a real person" in text and "What it does not do" in text
