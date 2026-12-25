"""Versioned templates: a released set is immutable, hashed and named in the report; slots are exact; a changed text needs a new version."""

from __future__ import annotations

import ast
import re

import pytest
from genoarch_report import TEMPLATE_VERSION, build_report, content_hash, get_template_set, scan_text, template_digest, verify_report
from genoarch_report.templates import TEMPLATE_SETS, TemplateError

from ._helpers import PACKAGE_DIR, assemble, built, codes, dump, load_input

LIBRARY = PACKAGE_DIR / "genoarch_report"
TEMPLATE_ID = re.compile(r"^(?:verdict|coverage|limit|evidence|review|unverified|render)\.[a-z0-9_.]+$")

# The digest of the released set, version 1. A wording change must give a new version and a new pinned digest; editing the texts without a bump fails here.
V1_DIGEST = "sha256:a0da6e85d90bdf8d68458dad32a38a97fc9abc3382081d6d4628e44f31b4bbfb"


def test_the_digest_of_version_one_is_pinned():
    assert TEMPLATE_VERSION == "1" and template_digest("1") == V1_DIGEST


def test_the_set_is_immutable_at_run_time():
    with pytest.raises(TypeError):
        TEMPLATE_SETS["1"].texts["verdict.answered"] = "changed"  # type: ignore[index]
    with pytest.raises(TypeError):
        TEMPLATE_SETS["2"] = TEMPLATE_SETS["1"]  # type: ignore[index]


def test_an_unknown_version_is_an_error_never_a_fallback():
    with pytest.raises(TemplateError):
        get_template_set("99")
    report, refusals = assemble(template_version="99")
    assert report is None and codes(refusals) == ["TEMPLATE"]


def test_slots_must_match_exactly_and_unknown_ids_are_errors():
    templates = get_template_set()
    assert templates.slots("verdict.nota") == {"next_evidence"}
    assert templates.render("verdict.nota", next_evidence="x").endswith("x.")
    with pytest.raises(TemplateError):
        templates.render("verdict.nota")
    with pytest.raises(TemplateError):
        templates.render("verdict.nota", next_evidence="x", extra="y")
    with pytest.raises(TemplateError):
        templates.get("verdict.nota")  # has a slot
    with pytest.raises(TemplateError):
        templates.get("no.such.template")
    assert templates.get("limit.answer_withheld")


def test_every_template_id_the_library_uses_exists_and_every_template_is_used():
    used: set[str] = set()
    for path in sorted(LIBRARY.glob("*.py")):
        if path.name == "templates.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and TEMPLATE_ID.match(node.value):
                used.add(node.value)
    texts = set(get_template_set().texts)
    assert used <= texts, sorted(used - texts)
    dynamic = {t for t in texts if t.startswith("coverage.")}  # chosen by coverage state: `templates.render(f"coverage.{state}", ...)`
    assert 'f"coverage.{' in (LIBRARY / "coverage.py").read_text(encoding="utf-8") and dynamic == {
        f"coverage.{s}" for s in ("assessed_adequately", "assessed_with_gaps", "not_assessed", "coverage_unknown")
    }
    assert texts - dynamic <= used, sorted(texts - dynamic - used)


def test_every_template_text_passes_the_report_lint():
    for template_id, text in get_template_set().texts.items():
        assert scan_text(text) == [], template_id


def test_the_report_names_the_set_it_was_built_with():
    record = dump(built())["methods"]["template_set"]
    assert record == {"id": "genoarch.report.templates", "version": "1", "digest": V1_DIGEST}


def test_a_stored_report_with_an_altered_template_record_is_refused():
    raw = load_input()
    stored = dump(build_report(raw))
    for field, value in (("digest", "sha256:" + "0" * 64), ("version", "99"), ("id", "other.set")):
        changed = dump(build_report(raw))
        changed["methods"]["template_set"][field] = value
        changed["header"]["content_sha256"] = content_hash(changed)
        assert "S17-REFUSE-TEMPLATE" in {r.code for r in verify_report(changed, raw)}, field
    assert verify_report(stored, raw) == []


def test_a_wording_change_in_a_stored_report_that_keeps_the_record_is_caught_by_the_rebuild():
    raw = load_input()
    stored = dump(build_report(raw))
    stored["coverage"]["genes"][2]["statement"] = stored["coverage"]["genes"][2]["statement"] + " Extra words."
    stored["header"]["content_sha256"] = content_hash(stored)
    assert {r.code for r in verify_report(stored, raw)} >= {"S17-REFUSE-NEGATIVE"} or "S17-REFUSE-HASH" in {r.code for r in verify_report(stored, raw)}


def test_the_exact_messages_of_the_spec_are_in_the_set():
    templates = get_template_set()
    assert templates.render("verdict.downgrade", gene="G", disease="D", stage="S07", label="contradicted").startswith(
        "The reconciliation stage answered for G (D), but S07 reports contradicted."
    )
    assert templates.render("verdict.withheld", gene="G", disease="D", p1="0.6", tau="0.78", alpha="0.1", next_evidence="n").startswith(
        "No single diagnosis can be named at your error budget."
    )
    assert templates.get("render.print_banner") == "Research use only. Not for clinical use."
