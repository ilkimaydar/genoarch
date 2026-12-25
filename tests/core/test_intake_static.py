"""Static audit of the case intake page that is already in the repository (web/intake.html, IMP06), for S19 tasks 12 and 16 (IMP77). Nothing here changes
a page file.

The brief of IMP77 asked for web/intake.html, web/js/intake.js and web/css/intake.css as new files. They exist on the base branch and are not rebuilt.
These tests read them, record what they still lack (the hint under the Pedigree list, and a link to the pedigree form editor), and check that the one
change proposed in docs/impl/IMP77/PATCH_NOTES.md applies to the page and passes the same wording scan. They pass before and after that change; the
test named `..._is_recorded` prints which of the two states the page is in. The Node runner starts tests/js/intake_s19_form_check.mjs (pure checks,
the join with the intake package's samples and with the pedigree editor, and the page in jsdom; the jsdom part is skipped when jsdom is missing).
"""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
PAGE = WEB / "intake.html"
RULES = WEB / "js" / "intake_rules.js"
DOCS = ROOT / "docs" / "impl" / "IMP77"
NODE_AUDIT = ROOT / "tests" / "js" / "intake_s19_form_check.mjs"
THIS_FILE = Path(__file__).resolve()
SYNTHETIC = "SYNTHETIC, not a real person"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


hub = _load(ROOT / "tests" / "core" / "test_modelhub_static.py", "_imp77_intake_modelhub_helpers")

# The change proposed in docs/impl/IMP77/PATCH_NOTES.md for the Pedigree list. If the owner words it differently, change both places.
OLD_LINE = '<select id="f-pedigree" data-key="pedigree" data-enum="pedigree"></select>'
HINT_ID = "h-f-pedigree"
HINT_TEXT = "Whether a family tree exists, and in what form."
LINK_TEXT = "Build or check one in the pedigree form editor"


def page() -> str:
    return PAGE.read_text(encoding="utf-8")


def state_of_the_page() -> str:
    text = page()
    if f'id="{HINT_ID}"' in text:
        return "APPLIED"
    assert text.count(OLD_LINE) == 1, "neither the old line nor the proposed hint is in the page: update PATCH_NOTES.md and this test"
    return "NOT_APPLIED"


def test_the_intake_files_the_brief_named_exist_already_and_are_not_second_copies():
    for rel in ("web/intake.html", "web/js/intake.js", "web/css/intake.css", "web/js/intake_rules.js", "web/data/case_intake.schema.json"):
        assert (ROOT / rel).is_file(), rel
    assert page().count("<h1") == 1
    assert [m for m in re.findall(r'<script src="(js/[a-z_]+\.js)"', page())] == ["js/engine.js", "js/intake_rules.js", "js/intake.js"]


def test_every_list_the_page_fills_names_an_enumeration_of_the_rules_module():
    html = page()
    names = set(re.findall(r'data-enum="([a-z_]+)"', html))
    assert {"parents_available", "affected_relatives", "pedigree", "prior_tests_status", "prior_variants_status", "ancestry_status"} <= names
    rules = RULES.read_text(encoding="utf-8")
    block = rules.split("const ENUMS = {", 1)[1].split("const VALUES", 1)[0]
    keys = set(re.findall(r"^    ([a-z_0-9]+):", block, re.M))
    assert names <= keys, sorted(names - keys)


def test_the_family_section_has_the_four_questions_of_the_contract_and_a_hint_for_the_parents_question():
    html = page()
    section = html.split('id="s-family"', 1)[1].split("</section>", 1)[0]
    for key in ("parents_available", "affected_relatives", "parental_consanguinity", "pedigree"):
        assert f'data-key="{key}"' in section, key
    assert 'id="h-f-parents-available"' in section


def test_the_proposed_hint_for_the_pedigree_list_applies_to_the_page_or_is_there_already_and_says_nothing_clinical():
    notes = (DOCS / "PATCH_NOTES.md").read_text(encoding="utf-8")
    assert OLD_LINE in notes and f'id="{HINT_ID}"' in notes and HINT_TEXT in notes and LINK_TEXT in notes
    hint = re.search(rf'<p class="hint" id="{HINT_ID}">(.*?)</p>', notes, re.S).group(1)
    assert hint.count('href="pedigree.html"') == 1
    plain = re.sub(r"<[^>]+>", "", hint)
    assert hub.risky_unnegated(plain) == []
    assert not re.search(r"(?i)\b(diagnos|treat|dose|pathogenic|risk|safe|clinical)", plain)
    state_of_the_page()  # fails when the page is in neither state


def test_the_state_of_the_pedigree_hint_on_the_page_is_recorded(capsys):
    state = state_of_the_page()
    html = page()
    if state == "APPLIED":
        assert f'aria-describedby="{HINT_ID}"' in html and html.count('href="pedigree.html"') == 1
        assert HINT_TEXT in html and LINK_TEXT in html
    else:
        assert 'href="pedigree.html"' not in html
    with capsys.disabled():
        print(f"\nintake.html state for the Pedigree list: {state}")


def test_this_task_adds_no_other_free_text_box_to_the_intake_page():
    html = page()
    boxes = re.findall(r'<(?:input|textarea)\b[^>]*\bid="([^"]+)"[^>]*>', html)
    tags = {i: re.search(rf'<(?:input|textarea)\b[^>]*\bid="{re.escape(i)}"[^>]*>', html).group(0) for i in boxes}
    free = sorted(i for i, tag in tags.items() if not re.search(r'type="(?:checkbox|radio|file)"', tag))
    assert free == ["f-absent", "f-absent-paste", "f-case-ref", "f-intake-year", "f-present", "f-present-paste", "f-review-year", "f-variants"]
    assert not re.search(r'type="(?:date|datetime-local|email|tel|url|password|search)"', html)
    assert "<form" not in html


def test_the_new_audit_files_carry_no_address_no_local_path_and_the_synthetic_label_where_they_hold_examples():
    text = NODE_AUDIT.read_text(encoding="utf-8") + THIS_FILE.read_text(encoding="utf-8")
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    parts = [("/ho", "me/claude"), ("/Us", "ers/"), ("/ro", "ot/"), ("/sess", "ions/")]
    for a, b in parts:
        assert (a + b) not in text, a + b
    assert SYNTHETIC in NODE_AUDIT.read_text(encoding="utf-8")


def jsdom_prefix() -> str | None:
    """The folder that holds node_modules/jsdom, found the way tests/js/conftest.py finds it (GENOARCH_JSDOM_PREFIX first, then its defaults)."""
    return _load(ROOT / "tests" / "js" / "conftest.py", "_imp77_js_conftest")._jsdom_prefix()


def test_node_accepts_the_syntax_of_the_audit_script(node):
    proc = subprocess.run([node, "--check", str(NODE_AUDIT)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr


def test_the_audit_runs_in_node_and_jsdom_the_join_with_the_intake_samples_and_with_the_pedigree_editor(node):
    prefix = jsdom_prefix()
    env = dict(os.environ)
    if prefix:
        env["GENOARCH_JSDOM_PREFIX"] = prefix
    proc = subprocess.run([node, "--test", str(NODE_AUDIT)], capture_output=True, text=True, cwd=ROOT, env=env, timeout=300)
    counts = {k: int(v) for k, v in re.findall(r"^# (tests|pass|fail|skipped|cancelled) (\d+)$", proc.stdout, re.M)}
    tail = proc.stdout[-3000:] + proc.stderr[-1000:]
    assert proc.returncode == 0, tail
    assert counts["fail"] == 0 and counts["cancelled"] == 0, tail
    assert counts["tests"] >= 15, tail
    if prefix:
        assert counts["pass"] == counts["tests"] and counts["skipped"] == 0, tail
    else:
        assert counts["pass"] >= 9 and counts["skipped"] >= 6, tail
