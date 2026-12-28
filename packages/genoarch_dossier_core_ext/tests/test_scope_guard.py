"""Scope guard (research use only; scope risk HIGH): a scan of every string the code can emit and of every README line for wording that would turn triage
material into a care statement, plus invariants that keep every outward step a draft. The scan uses the normalisation of S15 section 5 (compatibility
decomposition, case folding, zero-width and combining marks removed, look-alike letters folded) and has no negator exemption: the package avoids the words."""

from __future__ import annotations

import ast
import json
import re
import unicodedata
from dataclasses import replace
from datetime import date
from typing import Any, Iterator, List, Tuple

import pytest
from genoarch_dossier_core_ext import options, orphan
from genoarch_dossier_core_ext.assumptions import CHOICES, DEFAULTS
from genoarch_dossier_core_ext.example import run_example, to_text
from genoarch_dossier_core_ext.review import UNREVIEWED_LABEL, template_inventory
from genoarch_translation.questions_data import TEMPLATES

from ._support import BASE_INPUT, GOLDEN, PACKAGES, PKG, case

LIBRARY = PKG / "genoarch_dossier_core_ext"
README = PKG / "README.md"
DOCS = PKG.parents[1] / "docs" / "impl" / "IMP71"

# Rule name -> pattern, run on normalised text. The first seven are the words of the brief; the rest are their closest relatives in S15 section 5.
RULES = {
    "diagnosis": r"diagnos\w*",
    "treatment": r"\btreat\w*",
    "dose": r"\bdos(?:e|es|ed|ing|age|ages)\b|\b\d+(?:\.\d+)?\s*(?:mg|mcg|ug|ml|iu|tablets?|capsules?)\b",
    "patient-ready": r"patient[\s_-]*ready",
    "clinical": r"\bclinical\w*",
    "safe": r"\bsafe(?:ly|ty)?\b",
    "cure": r"\bcur(?:e|es|ed|ing|ative)\b",
    "pathogenic call for care": r"pathogenic\s+call",
    "recommendation": r"\b(?:recommend|advise|advice|prescribe)\w*",
    "eligibility claim": r"\beligible\b",
    "efficacy claim": r"\befficac\w*|\bwill\s+respond\b",
    "urgency": r"\burgent\w*",
}
# Exact tokens set aside before the scan, each with its reason (S15 sections 3 and 4.8). Nothing else is exempt.
SET_ASIDE = {
    "clinicaltrials.gov": "the registry's name and host (section 3)",
    "clinical_geneticist": "a partner-type role word (section 4.8)",
    "clinical geneticist": "a partner-type role word (section 4.8)",
}
_LOOKALIKE = str.maketrans({"а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ѕ": "s", "ԁ": "d", "ο": "o"})


def normalise(text: str) -> str:
    """Compatibility decomposition, combining and format marks removed, case folded, look-alike letters folded."""
    decomposed = unicodedata.normalize("NFKD", text)
    kept = "".join(ch for ch in decomposed if unicodedata.category(ch) not in ("Mn", "Cf"))
    return kept.casefold().translate(_LOOKALIKE)


def scan(text: str) -> List[str]:
    """Rule names that fire on a string, after the set-aside tokens are taken out."""
    clean = normalise(text)
    for token in SET_ASIDE:
        clean = clean.replace(token, " ")
    return [name for name, pattern in RULES.items() if re.search(pattern, clean)]


def _strings(node: Any, path: str = "") -> Iterator[Tuple[str, str]]:
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from _strings(str(key), f"{path}/<key>")
            yield from _strings(value, f"{path}/{key}")
    elif isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            yield from _strings(value, f"{path}/{index}")


def _source_strings() -> Iterator[Tuple[str, str]]:
    """Every string constant of the library, docstrings included, with file and line."""
    for path in sorted(LIBRARY.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield f"{path.name}:{node.lineno}", node.value


@pytest.mark.parametrize(
    "text, rule",
    [
        ("The diagnosis is GENE_A.", "diagnosis"),
        ("diag\u200bnosis", "diagnosis"),
        ("ｄｉａｇｎｏｓｉｓ", "diagnosis"),
        ("d\u0456agnosis", "diagnosis"),
        ("Start the treatment now", "treatment"),
        ("a dosage table", "dose"),
        ("take 5 mg daily", "dose"),
        ("This dossier is patient-ready.", "patient-ready"),
        ("a clinical result", "clinical"),
        ("It is safe to use.", "safe"),
        ("no safety concern", "safe"),
        ("a cure", "cure"),
        ("a pathogenic call for care", "pathogenic call for care"),
        ("We recommend drug X", "recommendation"),
        ("The child is eligible for the study", "eligibility claim"),
        ("will respond to drug X", "efficacy claim"),
        ("urgent", "urgency"),
    ],
)
def test_the_scan_fires_on_constructed_positives(text, rule):
    assert rule in scan(text)


@pytest.mark.parametrize(
    "text",
    [
        "A research summary of three candidate genes.",
        "ClinicalTrials.gov snapshot",
        "clinical_geneticist",
        "Review state: unreviewed",
        "eligibility",
        "SYNTHETIC, not a real person",
    ],
)
def test_the_scan_stays_quiet_on_neutral_text(text):
    assert scan(text) == []


def test_every_string_constant_of_the_library_is_free_of_the_wording():
    found = [(where, rules, text[:60]) for where, text in _source_strings() if (rules := scan(text))]
    assert found == []


def test_the_golden_output_keys_and_values_are_free_of_the_wording():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    found = [(where, scan(text)) for where, text in _strings(golden) if scan(text)]
    assert found == []


def test_the_labels_notes_and_the_assumption_table_are_free_of_the_wording():
    texts = [UNREVIEWED_LABEL, orphan.ABSENCE_NOTE, orphan.DIVERGENCE_NOTE, options.ATTRIBUTION]
    texts += [c.basis for c in CHOICES] + [c.key for c in CHOICES] + [str(v) for c in CHOICES for v in c.allowed]
    texts += [str(row["template_id"]) + str(row["trigger"]) for row in template_inventory()]
    assert [(t[:50], scan(t)) for t in texts if scan(t)] == []


# Four texts of the 14 templates of genoarch_translation (read only, not this package's) use the words in their ordinary sense (the clinical picture, a
# clinically accessible tissue, to treat an entry as, to treat a route as). They are listed here so that a fifth hit fails the test; the wording is for the
# reviewer of decision D-S15-3, and PATCH_NOTES.md carries a neutral alternative for each.
KNOWN_TEMPLATE_HITS = {("Q-CLN-01", "clinical"), ("Q-CLN-04", "clinical"), ("Q-TRI-02", "treatment"), ("Q-RGA-01", "treatment")}


def test_the_fourteen_template_texts_hold_no_new_hit_beyond_the_four_listed_ones():
    hits = {(t["template_id"], rule) for t in TEMPLATES for rule in scan(t["text"])}
    assert hits <= KNOWN_TEMPLATE_HITS, sorted(hits - KNOWN_TEMPLATE_HITS)
    assert len(TEMPLATES) == 14


@pytest.mark.skipif(not BASE_INPUT.exists(), reason="the dossier input example of genoarch_translation is not in this checkout")
def test_a_run_under_other_choices_is_free_of_the_wording_too():
    other = replace(
        DEFAULTS, stub_status="ABSTAINED", class_d="drop_rows", class_c="gate_out", question_review="refuse_partner_share_unreviewed", flag_grammar="prose_only"
    )
    text = to_text(run_example(case(), PACKAGES, other))
    assert [(where, scan(t)) for where, t in _strings(json.loads(text)) if scan(t)] == []


def test_every_line_of_the_readme_is_free_of_the_wording_and_names_the_scope():
    assert README.exists(), "the README is part of the package"
    lines = README.read_text(encoding="utf-8").splitlines()
    assert [(number, scan(line)) for number, line in enumerate(lines, 1) if scan(line)] == []
    body = "\n".join(lines)
    assert "Research use only" in body and "SYNTHETIC, not a real person" in body and "DEFAULT_ASSUMED" in body and "UNVERIFIED" in body


def test_the_notes_for_the_integration_agent_are_free_of_the_wording():
    files = sorted(DOCS.glob("*.md")) if DOCS.exists() else []
    if not files:
        pytest.skip("docs/impl/IMP71 is not in this checkout")
    for path in files:
        lines = path.read_text(encoding="utf-8").splitlines()
        assert [(path.name, number, scan(line)) for number, line in enumerate(lines, 1) if scan(line)] == []


@pytest.mark.parametrize("status", [None, "SUCCEEDED", "ABSTAINED", "DENIED", "SKIPPED"])
@pytest.mark.parametrize("attested", [False, True])
def test_the_matchmaking_panel_never_says_sent_and_always_needs_a_person(status, attested):
    exports = {"phenopacket": "art-syn-1", "mme": "art-syn-2", "genematcher": "art-syn-3"}
    panel = options.matchmaking_panel({"exports": exports, "status": status}, level2_attested=attested)
    assert {o.status for o in panel} <= {"prepared_not_sent", "not_prepared"}
    assert all("human_submission" in o.requires for o in panel)
    assert panel[-1].kind == "registry_catalogue_lookup" and panel[-1].status == "not_prepared" and panel[-1].artefact_id is None
    if status in ("ABSTAINED", "DENIED", "SKIPPED"):
        assert all(o.status == "not_prepared" and o.artefact_id is None for o in panel)


def test_every_orphan_section_says_that_a_missing_row_is_not_evidence_of_absence():
    run_day = date(2026, 12, 23)
    for fixture in case()["orphan"]:
        queried = orphan.read_orphan_fixture(fixture, asof=run_day, run_date=run_day)
        replayed = orphan.read_orphan_fixture(fixture, asof=date(2026, 12, 1), run_date=run_day)
        assert queried.status == "queried" and replayed.status == "not_queried"
        for lookup in (queried, replayed):
            assert orphan.ABSENCE_NOTE in lookup.notes and lookup.licence_verified is False
            assert any(flag.startswith("UNVERIFIED:") for flag in lookup.unverified)
    assert orphan.combine([])["status"] == "not_queried"
