"""Wording: nothing this package can emit says that a record is de-identified, anonymised or compliant, except to say that it is not.

Emittable text is every string constant in the code, every string in the shipped schemas and data files, the README and the documents of the package,
and every string in the reports that `assess` returns for a spread of requests. A claim word may appear only inside a negation ("does not make a
record de-identified"); in the reports themselves it may not appear at all. The label of a report is `identifiable` or `reduced`, nothing else.
"""
import ast
import json
import re
from pathlib import Path

import pytest
from genoarch_privacy import assess
from genoarch_privacy import messages as message_module
from genoarch_privacy.models import PrivacyReport

from ._helpers import AT, EXAMPLE_NAMES, load_example, phenopacket_fields, request

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
CODE = PACKAGE_ROOT / "genoarch_privacy"
REPO_ROOT = PACKAGE_ROOT.parent.parent

CLAIM = re.compile(
    r"\bde[\s-]?identified\b|\banonymi[sz]ed\b|\b(?:hipaa|gdpr)[\s-]*(?:compliant|certified|approved)\b|\bcompliant with (?:hipaa|gdpr)\b"
    r"|\bexpert[- ]determined\b|\bsafe[- ]harbou?r[- ](?:compliant|certified)\b|\bprivacy[- ]safe\b|\brisk[- ]free\b",
    re.IGNORECASE,
)
NEGATION = re.compile(r"\b(?:not|never|no|nothing|none|cannot|can't|isn't|doesn't|don't|without|neither|nor|instead of|rather than|n't)\b", re.IGNORECASE)
SENTENCE_BREAK = re.compile(r"(?<=[.!?;])\s+|\n\s*\n|\n[-*|]\s*|\n#+\s*")


def claims_without_negation(text):
    """The claim words in `text` that are not preceded by a negation in their sentence."""
    found = []
    for sentence in SENTENCE_BREAK.split(text):
        for match in CLAIM.finditer(sentence):
            if NEGATION.search(sentence[:match.start()]) is None:
                found.append(sentence.strip()[:120])
    return found


def string_constants(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]


def json_strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from json_strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from json_strings(value)


def code_files():
    return sorted(p for p in CODE.rglob("*.py") if "__pycache__" not in p.parts)


def document_files():
    found = [PACKAGE_ROOT / "README.md", *sorted((PACKAGE_ROOT / "docs").rglob("*.md")), *sorted((REPO_ROOT / "docs" / "impl" / "IMP15").glob("*.md"))]
    return [p for p in found if p.exists()]


# --- the checker itself ------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "The record is de-identified.", "This makes the payload deidentified", "Data were anonymised before sending", "It is HIPAA compliant",
        "GDPR-compliant output", "an expert determined result", "De identified data are shown", "ANONYMIZED", "A risk-free export", "compliant with HIPAA",
    ],
)
def test_the_checker_catches_a_claim(text):
    assert claims_without_negation(text)


@pytest.mark.parametrize(
    "text",
    [
        "This does not make a record de-identified.", "Nothing here says a payload is de-identified.", "It is never anonymised by this tool.",
        "The result cannot be called HIPAA compliant.", "No label such as de-identified is used.", "Reports are not anonymized.",
        "A de-identification check", "The word identifiable is used", "identifying text is replaced",
    ],
)
def test_the_checker_lets_a_negated_mention_and_the_plain_task_name_through(text):
    assert claims_without_negation(text) == []


def test_a_negation_after_the_claim_does_not_excuse_it():
    assert claims_without_negation("The record is de-identified, not identifiable.")
    assert claims_without_negation("Data are anonymised. It is not an expert determination.")


# --- emittable text ----------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("path", code_files(), ids=lambda p: p.name)
def test_no_string_constant_in_the_code_makes_a_claim(path):
    for value in string_constants(path):
        assert claims_without_negation(value) == [], (path.name, value[:100])


@pytest.mark.parametrize("path", sorted((PACKAGE_ROOT / "schemas").glob("*.json")) + sorted((CODE / "data").glob("*.json")), ids=lambda p: p.name)
def test_no_string_in_a_schema_or_data_file_makes_a_claim(path):
    for value in json_strings(json.loads(path.read_text(encoding="utf-8"))):
        assert claims_without_negation(value) == [], (path.name, value[:100])


def test_there_is_a_readme_and_it_is_among_the_documents_scanned():
    assert (PACKAGE_ROOT / "README.md").exists() and PACKAGE_ROOT / "README.md" in document_files()


@pytest.mark.parametrize("path", document_files(), ids=lambda p: p.name)
def test_no_document_makes_a_claim_except_to_deny_it(path):
    assert claims_without_negation(path.read_text(encoding="utf-8")) == [], path.name


def test_the_readme_names_what_the_package_does_not_do():
    text = (PACKAGE_ROOT / "README.md").read_text(encoding="utf-8").lower()
    for phrase in ("not an expert determination", "not hipaa", "gdpr", "no list of real people", "browser worker", "not been built"):
        assert phrase in text, phrase


# --- the reports -------------------------------------------------------------------------------------------------------------------------------------


def scenario_reports(ctx, corpus):
    reports = []
    for name in EXAMPLE_NAMES:
        example = load_example(name)
        reports.append(assess(example["request"], corpus=corpus, context=ctx))
    plain = "the child was seen with the mother and the notes say that global delay and seizures began in infancy."
    reports.append(assess(request(plain, step="E3", payload="text"), context=ctx))
    reports.append(assess(request(plain, step="E0"), context=ctx))
    reports.append(assess(request("pat.testcase" + AT + "example.org " + plain, step="E1", payload="text"), context=ctx))
    reports.append(assess(request(plain, step="E2", payload="hpo", fields=phenopacket_fields(sex=None)), corpus=corpus, context=ctx))
    reports.append(assess(request(plain, step="E2", payload="hpo", fields=phenopacket_fields(sex=None)), context=ctx))
    reports.append(assess(request(plain, step="E3", payload="variants", fields={"variants": [{"hgvs": "c.1A>G"}]}), context=ctx))
    reports.append(assess(request(None, texts=[{"id": "scan_1", "lang": "fr", "text": plain}], step="E3", payload="text"), context=ctx))
    reports.append(assess({"nonsense": 1}, context=ctx))
    return reports


def test_a_spread_of_reports_has_no_claim_word_at_all(syn_ctx, corpus):
    reports = scenario_reports(syn_ctx, corpus)
    assert len(reports) >= 12 and {r.verdict for r in reports} >= {"pass", "abstain"}
    for report in reports:
        for value in json_strings(json.loads(report.model_dump_json())):
            assert CLAIM.search(value) is None, value


def test_the_label_is_identifiable_or_reduced_in_every_report_and_in_the_schema(syn_ctx, corpus):
    labels = {r.label for r in scenario_reports(syn_ctx, corpus)}
    assert labels == {"identifiable", "reduced"}
    schema = json.loads((PACKAGE_ROOT / "schemas" / "PrivacyReport.schema.json").read_text(encoding="utf-8"))
    assert schema["properties"]["label"]["enum"] == ["identifiable", "reduced"]
    assert set(PrivacyReport.model_json_schema()["properties"]["label"]["enum"]) == {"identifiable", "reduced"}


def test_the_message_templates_make_no_claim_and_each_abstention_ends_with_the_assurance():
    for name in dir(message_module):
        value = getattr(message_module, name)
        if isinstance(value, str):
            assert CLAIM.search(value) is None, name
    for code, text in (
        ("blocked", message_module.blocked("reason")),
        ("remain", message_module.identifiers_remain(2, ["UNRESOLVED"])),
        ("contradiction", message_module.class_contradiction("C1", 1)),
        ("public", message_module.public_match("R000001")),
        ("uncovered", message_module.profile_uncovered("SYNTH-CORPUS-0001")),
        ("tau", message_module.risk_above_tau(7, 0.1429, 0.05)),
    ):
        assert text.endswith(" Nothing was sent off your device."), code


def test_the_genome_warning_does_not_promise_that_removing_identifiers_is_enough():
    from genoarch_privacy.constants import GENOME_WARNING

    assert "cannot fully prevent" in GENOME_WARNING and CLAIM.search(GENOME_WARNING) is None
