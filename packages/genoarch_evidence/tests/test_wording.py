"""Scope guard (R12 brief, skill udp-scope-guard-audit): every string the package can emit is scanned for the words the research-use-only line forbids.

Four views of "every string": the sentence registry, every string literal in the package source, every string in the outputs of all example inputs and of a
sweep of constructed inputs, and the error messages of the models. The lexicon in the lint is a stand-in for the production forbidden-content module.
"""

from __future__ import annotations

import ast
import itertools
import json

import pytest
from genoarch_evidence import assess, wording

from ._helpers import ADDRESS_LIKE, EXAMPLES, PACKAGE_DIR, load_example, make_input, person_item, variant

LIBRARY = PACKAGE_DIR / "genoarch_evidence"


def _w(*parts: str) -> str:
    return "".join(parts)


# Constructed positives, built from pieces so that this file is not itself a hit.
POSITIVES = [
    _w("diag", "nosis"),
    _w("Diag", "nostic"),
    _w("a ", "DIAG", "NOSIS", " was made"),
    _w("diag", "\u200b", "nosis"),
    _w("\uff44\uff49\uff41\uff47", "\uff4e\uff4f\uff53\uff49\uff53"),
    _w("diag", "nosed"),
    _w("patient", "-ready"),
    _w("patient ", "ready"),
    _w("Patient_", "Ready"),
    _w("pathogenic ", "call for ", "care"),
    _w("a pathogenic-", "call-for-", "care"),
    _w("clinical-", "grade"),
    _w("clinically ", "action", "able"),
    _w("action", "able finding"),
    _w("tre", "atment"),
    _w("tre", "ating"),
    _w("the", "rapy"),
    _w("the", "rapeutic"),
    _w("do", "se"),
    _w("do", "sage"),
    _w("pre", "scribe"),
    _w("pre", "scription"),
    _w("clinical ", "advice"),
    _w("clinical ", "decision"),
    _w("report to the ", "patient"),
]
NEGATIVES = [
    "Variant of Uncertain Significance",
    "VUS",
    "Research triage only (not a clinical classification).",
    "the LP range",
    "pathogenicity",
    "individual variants",
    "classification",
    "decisions about any person",
    "evidence tier P",
    "supporting",
    "points on the published points scale",
    "indosed",
    "predose",
]


@pytest.mark.parametrize("text", POSITIVES)
def test_the_lint_catches_constructed_positives(text):
    assert wording.find_forbidden(text), text
    with pytest.raises(wording.WordingError):
        wording.ensure_clean(text)


@pytest.mark.parametrize("text", NEGATIVES)
def test_the_lint_leaves_ordinary_words_alone(text):
    assert wording.find_forbidden(text) == []


def test_the_registry_of_sentences_is_clean_and_complete():
    strings = wording.emittable_strings()
    assert len(strings) >= 45
    for text in strings:
        assert wording.find_forbidden(text) == [], text
    registry = {k: v for k, v in vars(wording).items() if k.isupper() and isinstance(v, (str, dict))}
    flat = []
    for value in registry.values():
        flat += [value] if isinstance(value, str) else [v for v in value.values() if isinstance(v, str)]
    for text in flat:
        if "{" not in text and text not in strings:
            assert wording.find_forbidden(text) == [], text  # a constant that emittable_strings forgot is still clean


def test_every_template_hole_has_a_sample_value():
    for template in list(wording.ABSTENTION_MESSAGES.values()) + [wording.TIER_MESSAGE, wording.MOVE_VUS, wording.BANNER_MECHANISM_CAP]:
        for name in wording._HOLE.findall(template):
            assert name in wording.SAMPLE_VALUES


def _docstring_nodes(tree: ast.AST) -> set:
    nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body and isinstance(node.body[0], ast.Expr):
            value = node.body[0].value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                nodes.add(id(value))
    return nodes


def test_every_string_literal_in_the_package_source_is_clean():
    checked = 0
    for path in sorted(LIBRARY.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skip = _docstring_nodes(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
                checked += 1
                assert wording.find_forbidden(node.value) == [], (path.name, node.lineno)
    assert checked > 300


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)


def _sweep_inputs():
    scores = [
        {},
        {"alphamissense": 0.99, "esm1b": -30.0},
        {"alphamissense": 0.0, "esm1b": 9.0},
        {"alphamissense": 0.93, "esm1b": 0.0},
        {"revel": 0.9, "spliceai": 0.5},
    ]
    consequences = ["missense_variant", "stop_gained", "inframe_deletion", "synonymous_variant", "5_prime_UTR_variant", "novel_term"]
    freqs = ["rare", None, {"state": "COMMON", "ba1_candidate": True}, {"state": "UNRESOLVED_SPARSE"}]
    for consequence, score, freq, mode, mech, as_of in itertools.product(
        consequences, scores, freqs, ("open_only", "academic_nc"), ("LoF", "GoF", "unknown"), (None, "2024-01-04")
    ):
        yield make_input(
            [variant(consequence=consequence, scores=score, freq=freq, lof="HC", nmd=True)],
            params={"licence_mode": mode, "second_predictor": "esm1b"},
            gene_context={"GENE_B": {"mechanism": mech}},
            as_of=as_of,
            user_evidence=[person_item("PS3"), person_item("BS2", citation="pmid:2"), {"junk": 1}, person_item("PP5")],
        )


def test_every_string_in_every_output_is_clean():
    inputs = [load_example()] + [json.loads(p.read_text(encoding="utf-8")) for p in sorted((EXAMPLES / "cases").glob("*.synthetic.json"))]
    inputs = [{k: v for k, v in d.items() if not k.startswith("_")} for d in inputs] + list(_sweep_inputs())
    assert len(inputs) > 1000
    seen = set()
    for data in inputs:
        for text in _strings(assess(data)):
            if text not in seen:
                seen.add(text)
                assert wording.find_forbidden(text) == [], text
    assert len(seen) > 100


def test_the_refusal_of_a_forbidden_word_cannot_be_switched_off_by_a_template_value():
    with pytest.raises(wording.WordingError):
        wording.render("Research triage {x}", x=_w("diag", "nosis"))
    for unsafe in (ADDRESS_LIKE, "line\nbreak", "{x}", "x" * 500):
        with pytest.raises(wording.WordingError):
            wording.render("Research triage {x}", x=unsafe)
    with pytest.raises(wording.WordingError):
        wording.render("Research triage {x}", y=1)


def test_what_a_person_types_never_reaches_a_message_or_a_refusal():
    canary = "CANARY 9f3a xyz!"
    bad = [
        {"variant": canary, "code": canary, "strength": canary, "citation": canary, "as_of": canary, "origin": canary, "asserted_by_ref": canary},
        person_item("PS2", citation=canary),
        person_item("PS2", asserted_by_ref=ADDRESS_LIKE),
        person_item("PS2", item_id=canary, origin="curated_draft"),
        person_item(canary),
        person_item("PS2", vid=canary),
    ]
    out = assess(make_input(user_evidence=bad))
    assert canary not in json.dumps(out) and ADDRESS_LIKE not in json.dumps(out)
    assert len(out["refused_evidence"]) == len(bad)


def test_the_notice_and_the_short_notice_are_everywhere_they_should_be():
    out = assess(make_input([variant(), variant("12-100000200-G-A", freq=None, scores={})]))
    assert out["notice"] == wording.RUO_NOTICE
    for v in out["variants"]:
        assert v["user_message"].startswith(wording.SHORT_NOTICE)
    for text in (wording.RUO_NOTICE, wording.SHORT_NOTICE):
        assert "classification" in text and "research" in text.lower()


def test_no_key_or_field_name_of_the_output_is_a_forbidden_word():
    keys = {k for d in (assess(load_example()),) for k in _keys(d)}
    assert all(wording.find_forbidden(k) == [] for k in keys)


def _keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from _keys(v)
