"""The research-use-only line (S16 section 9 and the scope guard of the briefs): no clinical vocabulary in anything the package emits, the notice on every
output, only research-triage labels, synthetic examples only."""
from __future__ import annotations

import re

import pytest
from genoarch_pedigree import CHECK_TABLE, NOTICE, run
from genoarch_pedigree.abstain import MESSAGES, REASONS

from ._helpers import EXAMPLES, PACKAGE_DIR, SYNTHETIC_HEADER, load_json, syn_request

FORBIDDEN = re.compile(r"diagnos|patho" + "genic|patient[- ]ready|clinical[- ]grade|reportable|actionable|treat(?:ment)? recommend", re.IGNORECASE)
EDGE_INPUT = load_json("edge_cases_input.json")


def emitted_texts():
    """Every text the package can put in an output: check messages and hints, abstention messages, the notice."""
    yield NOTICE
    for severity, message, hint in CHECK_TABLE.values():
        yield message
        yield hint
    for text in MESSAGES.values():
        yield text


def test_no_emitted_text_uses_clinical_vocabulary() -> None:
    for text in emitted_texts():
        assert not FORBIDDEN.search(text), text


def test_every_output_carries_the_notice_and_only_triage_labels() -> None:
    outputs = [run(syn_request())] + [run(request) for request in EDGE_INPUT.values()]
    for out in outputs:
        assert out["research_use_only"] is True and out["notice"] == NOTICE and not FORBIDDEN.search(repr(out))
        seg = out.get("segregation")
        if seg:
            assert seg["research_triage"] is True and seg["notice"] == NOTICE
        if seg and seg["status"] == "OK":
            assert seg["criterion"] in {"PP1", "BS4", "none"} and seg["human_confirmation_required"] is True


def test_the_notice_says_what_it_is_not() -> None:
    assert NOTICE.startswith("Research use only.") and "research triage item" in NOTICE and "not a clinical result" in NOTICE


def test_abstention_reasons_come_from_the_platform_vocabulary() -> None:
    assert set(REASONS.values()) <= {"below_threshold", "input_out_of_domain"}
    assert set(MESSAGES) == set(REASONS)


def test_the_readme_and_the_examples_are_free_of_clinical_vocabulary_and_marked_synthetic() -> None:
    readme = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    assert not FORBIDDEN.search(readme) and "Research use only" in readme and "synthetic" in readme.lower()
    for path in sorted(EXAMPLES.glob("*")):
        text = path.read_text(encoding="utf-8")
        assert not FORBIDDEN.search(text), path.name
    for name in ("syn_f1.ped", "worked_request.json"):
        assert SYNTHETIC_HEADER in (EXAMPLES / name).read_text(encoding="utf-8")


def test_the_package_source_is_free_of_clinical_vocabulary() -> None:
    for path in sorted((PACKAGE_DIR / "genoarch_pedigree").glob("*.py")):
        assert not FORBIDDEN.search(path.read_text(encoding="utf-8")), path.name


@pytest.mark.parametrize("name", sorted(EDGE_INPUT))
def test_no_input_name_or_identifier_is_echoed_in_an_output(name) -> None:
    request = EDGE_INPUT[name]
    request["candidate"] = dict(request["candidate"])
    text = repr(run(request))
    assert "@" not in text and "http" not in text.lower()
