"""Static checks for the limits and unknowns view (IMP78, SX3 row 17f): no network, nothing stored, no credential, contrast, wording, examples, build,
Node and jsdom.

The page is a release-R2 preview that joins one SYNTHETIC example and connects to nothing. Most tests read files only. The last section starts Node
for the pure checks and for the jsdom checks (skipped with a message when jsdom is not installed; see tests/js/conftest.py for how to install it
outside the repo). One opt-in test (GENOARCH_BROWSER_TESTS=1) prints the page to PDF in headless Chrome and checks that every printed page carries the
research-use-only line. One test reads the specification folder when GENOARCH_SPEC_DIR names it and is skipped otherwise.
"""
from __future__ import annotations

import functools
import hashlib
import http.server
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
PAGE = WEB / "limits.html"
JS = WEB / "js" / "limits.js"
CSS = WEB / "css" / "limits.css"
DOCS = ROOT / "docs" / "impl" / "IMP78"
EXAMPLES = DOCS / "examples"
GENERATOR = DOCS / "make_examples.py"
NODE_PURE = ROOT / "tests" / "js" / "limits_check.mjs"
NODE_DOM = ROOT / "tests" / "js" / "limits_dom_check.mjs"
THIS_FILE = Path(__file__).resolve()
CONSTANTS = ROOT / "packages" / "genoarch_dossier" / "genoarch_dossier" / "constants.py"
DOC_SUFFIXES = {".md", ".py", ".mjs", ".json", ".tsv", ".txt", ".patch"}
OWN_FILES = [PAGE, JS, CSS, NODE_PURE, NODE_DOM, THIS_FILE,
             *sorted(p for p in DOCS.rglob("*") if p.is_file() and p.suffix in DOC_SUFFIXES and "__pycache__" not in p.parts)]
PRINT_LINE = "RESEARCH USE ONLY. Limits and unknowns page for research staff. Not for clinical use. Not a medical device. Not for diagnosis."
FOOTER_LINE = "Research use only. Not a medical device. Not for diagnosis."
SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"
JSON_EXAMPLES = ["17f_input.synthetic.json", "17f_view.synthetic.json", "17f_view_nocard.synthetic.json", "17f_view_refused.synthetic.json"]


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


static = _load(ROOT / "tests" / "core" / "test_web_static.py", "_imp78_limits_web_static_helpers")
hub = _load(ROOT / "tests" / "core" / "test_modelhub_static.py", "_imp78_limits_modelhub_static_helpers")
generator = _load(GENERATOR, "_imp78_limits_make_examples")
constants = _load(CONSTANTS, "_imp78_limits_dossier_constants")


def example(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def strip_html(html: str) -> str:
    html = re.sub(r"<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


# ------------------------------------------------------------------ the examples and the embedded data
def test_every_json_example_carries_the_synthetic_notice_first_and_keeps_its_label():
    for name in JSON_EXAMPLES:
        data = example(name)
        assert next(iter(data)) == "synthetic_notice" and data["synthetic_notice"] == SYNTHETIC_NOTICE, name
        assert data["_label"].startswith("SYNTHETIC EXAMPLE"), name
        assert (EXAMPLES / name).read_text(encoding="utf-8").isascii(), name


def test_the_example_input_has_no_lint_block_and_is_the_only_input_the_page_embeds():
    data = example("17f_input.synthetic.json")
    assert "lint" not in data, "the seeded wording positives belong to another task (SX3-12) and are not copied"
    assert {"asof", "catalogue_release", "ruo_notice", "s17_fixed", "strings", "cards", "dossier", "dossier_nocard"} <= set(data)


def test_the_embedded_data_in_the_script_is_what_the_generator_writes_and_equals_the_example_file():
    text = JS.read_text(encoding="utf-8")
    assert generator.embedded(JS) == text, "run: python docs/impl/IMP78/make_examples.py --embed"
    body = text.split("/* EXAMPLE_DATA_BEGIN", 1)[1].split("/* EXAMPLE_DATA_END */", 1)[0]
    start, end = body.index("const EXAMPLE_INPUT = ") + len("const EXAMPLE_INPUT = "), body.rindex(";")
    assert "</" not in body[start:end], "a closing tag inside a script would end it"
    assert json.loads(body[start:end].replace("<\\/", "</")) == example("17f_input.synthetic.json")
    assert text.isascii()


def test_the_notice_in_the_example_is_the_exact_notice_of_the_dossier_constants():
    data = example("17f_input.synthetic.json")
    assert data["ruo_notice"] == constants.RUO_NOTICE
    assert hashlib.sha256(data["ruo_notice"].encode("utf-8")).hexdigest().startswith(constants.RUO_NOTICE_SHA256_PREFIX)
    assert constants.RUO_NOTICE_SHA256_PREFIX == "0379e00fc64c"
    stored = example("17f_view.synthetic.json")["view"]["footer"]
    assert stored["text"] == constants.RUO_NOTICE and stored["ruo_notice_sha256"] == "sha256:" + hashlib.sha256(constants.RUO_NOTICE.encode()).hexdigest()


def test_the_example_files_equal_a_fresh_copy_of_the_specification_examples_when_the_folder_is_given(tmp_path, monkeypatch):
    spec = os.environ.get("GENOARCH_SPEC_DIR")
    if not spec or not (Path(spec) / "SX3_examples").is_dir():
        pytest.skip("set GENOARCH_SPEC_DIR to the folder that holds SX3_examples and SB4_examples")
    monkeypatch.setattr(generator, "EXAMPLES", tmp_path)
    generator.copy_from_spec(Path(spec))
    for name in JSON_EXAMPLES:
        assert (tmp_path / name).read_bytes() == (EXAMPLES / name).read_bytes(), name


# ------------------------------------------------------------------ the page: policy, structure, the research-use-only lines
def test_page_loads_nothing_from_other_hosts_and_has_a_strict_policy():
    page = static.parse(PAGE)
    assert static.remote_resources(page) == []
    assert sorted(src for tag, attr, src in page.resources if tag == "script") == ["js/limits.js"]
    assert sorted(src for tag, attr, src in page.resources if tag == "link" and src.endswith(".css")) == ["css/app.css", "css/limits.css"]
    html = PAGE.read_text(encoding="utf-8")
    csp = re.search(r'http-equiv="Content-Security-Policy"\s+content="([^"]+)"', html)
    assert csp, "the page declares a policy"
    rules = {r.split()[0]: r.split()[1:] for r in csp.group(1).split(";") if r.strip()}
    assert rules["default-src"] == ["'none'"]
    assert rules["connect-src"] == ["'none'"]
    assert rules["script-src"] == ["'self'"]
    assert rules["style-src"] == ["'self'"]
    assert rules["form-action"] == ["'none'"]
    assert rules["base-uri"] == ["'none'"]
    assert rules["img-src"] == ["data:"]
    assert 'name="referrer" content="no-referrer"' in html and 'name="robots" content="noindex"' in html
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html, re.IGNORECASE), "no inline script"
    assert " style=" not in html and "<style" not in html, "no inline style"
    assert not re.search(r"\son[a-z]+\s*=", html), "no inline event handler"
    assert not re.search(r"""(?i)=\s*["']\s*javascript:|<iframe|<form|<object|<embed""", html)


def test_page_structure_has_landmarks_one_h1_unique_ids_and_resolving_references():
    html = PAGE.read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>") and '<html lang="en">' in html
    assert len(re.findall(r"<h1[\s>]", html)) == 1
    assert re.search(r"<title>[^<]{12,}</title>", html)
    for tag in ("header", "nav", "main", "footer"):
        assert len(re.findall(rf"<{tag}[\s>]", html)) == 1, tag
    assert 'class="skip" href="#lv-main"' in html and 'id="lv-main" tabindex="-1"' in html
    assert '<label for="lv-file">' in html and 'id="lv-file"' in html and 'type="file"' in html
    assert html.count('aria-current="page"') == 1
    assert 'id="lv-live"' in html and 'role="status"' in html and 'aria-live="polite"' in html
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids)), "an id is used twice"
    for target in re.findall(r'href="#([^"]+)"', html):
        assert target in ids, target
    for value in re.findall(r'aria-(?:labelledby|describedby|controls)="([^"]+)"', html):
        for one in value.split():
            assert one in ids, one
    for needed in ("lv-body", "lv-checks", "lv-live", "lv-source", "lv-file", "lv-open-status", "lv-printhead", "lv-page-start", "lv-ex-complete",
                   "lv-ex-nocard", "lv-ex-refused"):
        assert f'id="{needed}"' in html, needed  # the script wires these ids: a rename in one place must show up here
    assert len(re.findall(r"<button\b", html)) == 3 and all('type="button"' in b for b in re.findall(r"<button\b[^>]*>", html))
    titles = [re.search(r"<title>(.*?)</title>", p.read_text(encoding="utf-8"), re.S).group(1).strip() for p in sorted(WEB.glob("*.html")) if p != PAGE]
    assert re.search(r"<title>(.*?)</title>", html, re.S).group(1).strip() not in titles, "a title that another page has"


def test_the_research_use_only_lines_are_exact_and_stand_before_the_page():
    html = PAGE.read_text(encoding="utf-8")
    assert FOOTER_LINE in html
    assert PRINT_LINE in html, "the first printed page carries the line in every browser"
    assert PRINT_LINE in CSS.read_text(encoding="utf-8"), "the page margin box repeats it on every page where the browser supports margin boxes"
    assert html.index('id="lv-ruo"') < html.index('id="lv-body"') and html.index('id="lv-printhead"') < html.index('id="lv-body"')
    assert "No diagnosis is asserted." in html
    assert "SYNTHETIC" in html, "the page says that what it joins is a synthetic example"
    assert "not a return of results" in html and "research staff and advocates" in html, "the audience and the scope of the page (SX3 section 1)"


# ------------------------------------------------------------------ the script: no network, no storage, no console, no markup building
BANNED_IN_SCRIPT = [
    r"\bfetch\s*\(", r"\bXMLHttpRequest\b", r"\bWebSocket\b", r"\bEventSource\b", r"\.setItem\s*\(", r"\.getItem\s*\(", r"\blocalStorage\b",
    r"\bsessionStorage\b", r"\bindexedDB\b", r"document\s*\.\s*cookie", r"\bhistory\s*\.", r"\bconsole\s*\.", r"\bpostMessage\s*\(", r"\binnerHTML\b",
    r"\bouterHTML\b", r"\binsertAdjacentHTML\b", r"document\s*\.\s*write", r"\beval\s*\(", r"new\s+Function\b", r"setAttribute\(\s*[\"']style[\"']",
    r"\.style\b", r"location\s*\.\s*(?:hash|search|href|assign|replace)\b", r"\bwindow\.open\b", r"\.submit\s*\(\s*\)", r"\bnavigator\s*\.\s*sendBeacon\b",
    r"\bnew\s+Image\b", r"\bnew\s+Worker\b", r"\bserviceWorker\b", r"\bimportScripts\b", r"\.readText\s*\(", r"\bclipboard\b", r"\bFormData\b",
    r"\bURL\.createObjectURL\b", r"\bsetTimeout\s*\(", r"\bsetInterval\s*\(", r"\brequestAnimationFrame\b", r"\bimport\s*\(", r"\brequire\s*\(",
    r"\bcrypto\.subtle\b",
]


def test_script_has_no_network_api_no_storage_no_console_and_no_markup_building():
    js = JS.read_text(encoding="utf-8")
    assert static.script_problems(js) == []
    assert [rx for rx in BANNED_IN_SCRIPT if re.search(rx, js)] == []


def test_every_string_that_looks_like_markup_is_absent_and_text_is_set_as_text():
    js = JS.read_text(encoding="utf-8")
    assert not re.search(r"""["'`]\s*<\s*[a-zA-Z/!]""", js.replace('"</"', "")), "no string that looks like markup"
    assert js.count("textContent") >= 3 and "createElement" in js and "createTextNode" in js
    assert not re.search(r"""setAttribute\(\s*["']href["']""", js), "no address from data becomes a link"
    assert "FileReader" in js and "MAX_FILE_BYTES" in js and "2000000" in js


# ------------------------------------------------------------------ credentials, addresses, proxy hosts and the owner's handle
OWNER = re.match(r"https://([a-z0-9-]+)\.github\.io/", static.SITE_URL).group(1)


def owner_mentions(text: str) -> list[str]:
    return re.findall(re.escape(OWNER), text, re.I)


def test_the_owner_check_finds_the_handle_in_constructed_text_only():
    assert owner_mentions("see " + OWNER.upper() + "/repo")
    assert not owner_mentions("a neutral sentence about a page")


def test_no_new_file_holds_a_credential_an_email_address_a_proxy_host_or_the_owners_handle():
    problems = {}
    for path in OWN_FILES:
        text = path.read_text(encoding="utf-8", errors="replace")
        found = hub.scan_text(text) + (["owner handle"] if owner_mentions(text) else [])
        if found:
            problems[str(path.relative_to(ROOT))] = found
    assert problems == {}
    assert {"README.md", "PATCH_NOTES.md", "make_examples.py"} <= {p.name for p in OWN_FILES}


# built from pieces so that this file does not match itself
LOCAL_PARTS = [("/ho", "me/claude"), ("/Us", "ers/"), ("/sess", "ions/"), ("/ro", "ot/"), ("C:" + chr(92), "Users")]
LOCAL_PATH = re.compile("|".join(re.escape(a + b) for a, b in LOCAL_PARTS))


def test_the_new_files_name_no_session_id_and_no_path_of_a_working_machine():
    assert LOCAL_PATH.search("see " + "/ho" + "me/claude/x") and not LOCAL_PATH.search("web/js/limits.js")
    for path in OWN_FILES:
        assert not LOCAL_PATH.search(path.read_text(encoding="utf-8", errors="replace")), path.name


# ------------------------------------------------------------------ contrast (WCAG 2.x), read from the tokens of limits.css
def tokens() -> dict[str, str]:
    block = re.search(r"\.lv-page\s*\{(.*?)\}", CSS.read_text(encoding="utf-8"), re.S).group(1)
    return dict(re.findall(r"--lv-([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;", block))


def luminance(hex_colour: str) -> float:
    rgb = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


TEXT_TOKENS = ["ink", "ink-2", "ink-3", "accent", "warn"]  # every token that carries text; each is measured on every background below
BACKGROUND_TOKENS = ["bg", "surface", "accent-tint", "warn-tint"]
EDGE_TOKENS = ["rule-strong", "accent", "warn", "ink"]  # borders of controls and tags, the focus ring: need 3:1 (WCAG 1.4.11, 2.4.11)
TEXT_PAIRS = [(fg, bg) for fg in TEXT_TOKENS for bg in BACKGROUND_TOKENS]
EDGE_PAIRS = [(fg, bg) for fg in EDGE_TOKENS for bg in BACKGROUND_TOKENS]


def test_the_colour_tokens_are_the_ones_this_test_measures():
    assert set(tokens()) == {"bg", "surface", "ink", "ink-2", "ink-3", "rule", "rule-strong", "accent", "accent-tint", "warn", "warn-tint"}


@pytest.mark.parametrize("fg,bg", TEXT_PAIRS)
def test_text_contrast_is_at_least_4_5_to_1_on_every_background(fg, bg):
    t = tokens()
    assert ratio(t[fg], t[bg]) >= 4.5, f"{fg} on {bg} is {ratio(t[fg], t[bg]):.2f}"


@pytest.mark.parametrize("fg,bg", EDGE_PAIRS)
def test_borders_and_the_focus_ring_are_at_least_3_to_1_on_every_background(fg, bg):
    t = tokens()
    assert ratio(t[fg], t[bg]) >= 3.0, f"{fg} on {bg} is {ratio(t[fg], t[bg]):.2f}"


def test_the_contrast_function_is_correct_on_known_pairs():
    assert round(ratio("#000000", "#ffffff"), 2) == 21.0
    assert round(ratio("#777777", "#ffffff"), 2) == 4.48
    assert ratio("#ffffff", "#ffffff") == 1.0


def css_text() -> str:
    return re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)


def test_css_uses_only_the_measured_tokens_and_the_colour_pairs_it_sets_are_all_covered():
    css = css_text()
    body = css.split("}", 1)[1]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba|hsl|hsla)\(", body), "a colour outside the token block"
    used = set(re.findall(r"var\(--lv-([a-z0-9-]+)\)", body))
    assert used <= set(tokens()), used - set(tokens())
    fg_used = {m for decl in re.findall(r"(?<![-\w])color\s*:\s*([^;}]+)", body) for m in re.findall(r"var\(--lv-([a-z0-9-]+)\)", decl)}
    bg_used = {m for decl in re.findall(r"(?<![-\w])background(?:-color)?\s*:\s*([^;}]+)", body) for m in re.findall(r"var\(--lv-([a-z0-9-]+)\)", decl)}
    assert fg_used and fg_used <= set(TEXT_TOKENS), fg_used
    assert bg_used and bg_used <= set(BACKGROUND_TOKENS), bg_used
    for prop in re.findall(r"([a-z-]+)\s*:[^;{}]*var\(--lv-rule\)", body):  # the light rule colour is for decorative separators only
        assert prop in ("border-bottom", "border-top"), prop


def test_css_declares_focus_reduced_motion_forced_colours_target_size_reflow_and_print_blocks():
    css = css_text()
    assert ":focus-visible" in css and re.search(r"outline:\s*2px solid var\(--lv-accent\)", css)
    assert "prefers-reduced-motion: reduce" in css and "forced-colors: active" in css and "@media print" in css
    assert all(re.match(r"\s*:\s*none", css[m.end():]) for m in re.finditer(r"\b(?:animation|transition)\b(?!-)", css)), "no motion other than none"
    assert "@keyframes" not in css and "url(" not in css and "@import" not in css
    assert re.search(r"min-height:\s*28px", css) and re.search(r"min-height:\s*44px", css) and re.search(r"min-height:\s*24px", css)
    assert "@top-center" in css and "break-inside: avoid" in css and "display: none !important" in css
    for state in ("pass", "note", "fail"):
        assert f'data-state="{state}"' in css, state
    assert "1px dashed" in css and "3px double" in css, "every state is told by its border style as well as its colour (WCAG 1.4.1)"
    assert not re.search(r"(?<![-\w])(?:width|height)\s*:\s*\d+px", css), "no fixed pixel box: the page reflows (WCAG 1.4.10) and survives larger text (1.4.4)"
    assert not re.search(r"(?<![-\w])(?:line-height|letter-spacing|word-spacing)\s*:\s*\d+(?:\.\d+)?px", css), "no pixel text spacing (WCAG 1.4.12)"
    assert "max-width: 52rem" in css and "max-width: 46rem" in css, "a line length of about 70 characters"


def test_the_print_rules_keep_the_draft_banner_and_leave_out_the_controls_and_the_staff_table():
    css = css_text()
    printed = css.split("@media print", 1)[1]
    assert "display: none !important" in printed
    hidden = printed.split("display: none !important", 1)[0].rsplit("{", 1)[0]
    for sel in (".lv-controls", ".lv-checksbox", ".lv-groups", ".lv-btn"):
        assert sel in hidden, sel
    assert ".lv-draft" not in hidden, "a draft page is printed as a draft"
    assert ".lv-draft" in printed and ".lv-printhead { display: block" in printed


# ------------------------------------------------------------------ wording: every string the page can emit
FORBIDDEN_WORDS = re.compile(r"(?i)\b(?:diagnos\w*|treat\w*|therap\w*|dose\w*|dosing|dosage|patient-ready|clinical\w*|safe\w*|cure\w*|pathogenic\w*|"
                             r"prescri\w*|recommend\w*|eligible|eligibility|efficacy|effective|healthy|ruled out|rule out)\b")
NEGATORS = hub.NEGATORS


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?;])\s+|\n", text) if s.strip()]


def hits(text: str) -> list[str]:
    """Sentences that hold a forbidden word and no negator (a denial). A sentence like 'No diagnosis is asserted.' is a denial; 'The diagnosis is X.' is not."""
    return [s.strip() for s in sentences(text) if FORBIDDEN_WORDS.search(s) and not NEGATORS.search(s)]


def script_strings(js: str) -> list[str]:
    code = re.sub(r"/\*.*?\*/", " ", js.split("/* EXAMPLE_DATA_BEGIN", 1)[0] + js.split("/* EXAMPLE_DATA_END */", 1)[1], flags=re.S)
    return [m for m in re.findall(r'"((?:[^"\\\n]|\\.){6,})"', code) if " " in m]


def example_strings(node) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, list):
        return [s for x in node for s in example_strings(x)]
    if isinstance(node, dict):
        return [s for k, v in node.items() if k not in ("_label", "synthetic_notice") for s in example_strings(v)]
    return []


def test_the_wording_scan_finds_constructed_claims_and_passes_denials():
    for claim in ("The variant is pathogenic.", "A diagnosis of the named disease is likely.", "This page is patient-ready.", "The treatment is safe.",
                  "Take a dose daily.", "A clinical result is shown.", "This cures the disease.", "We recommend this."):
        assert hits(claim), claim
    for denial in ("No diagnosis is asserted by this document.", "Research use only; not a treatment recommendation.",
                   "It does not mean that no safety flag exists.", "Not for clinical use.", "This is not a clinical result."):
        assert hits(denial) == [], denial


def test_every_string_the_page_can_emit_holds_a_forbidden_word_only_inside_a_denial():
    texts = [strip_html(PAGE.read_text(encoding="utf-8"))] + script_strings(JS.read_text(encoding="utf-8"))
    texts += re.findall(r'content:\s*"([^"]+)"', CSS.read_text(encoding="utf-8"))
    texts += example_strings(example("17f_input.synthetic.json"))  # the sentences, cards and notice the join can put on the page
    bad = [s for t in texts for s in hits(t.replace(constants.RUO_NOTICE, ""))]
    assert bad == [], bad  # the notice itself is the pinned S15 text: its words are the owner's, and a test above pins it byte for byte
    assert len(texts) > 60


def test_the_readme_and_notes_name_the_forbidden_words_only_in_lines_that_deny_them():
    bad = []
    for path in sorted(DOCS.glob("*.md")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if FORBIDDEN_WORDS.search(line) and not NEGATORS.search(line):
                bad.append(f"{path.name}:{n}: {line[:100]}")
    assert bad == [], "\n".join(bad)
    assert (DOCS / "README.md").is_file() and (DOCS / "PATCH_NOTES.md").is_file()


def test_no_file_claims_a_real_patient_a_real_case_or_a_real_person():
    flat = strip_html(PAGE.read_text(encoding="utf-8")) + " " + JS.read_text(encoding="utf-8")
    assert not re.search(r"(?i)\bpatient (?:name|id|record)\b|\bmedical record number\b|\bMRN\b|\bdate of birth\b|\bsocial security\b", flat)
    assert all(example(n)["synthetic_notice"] == SYNTHETIC_NOTICE for n in JSON_EXAMPLES)


# ------------------------------------------------------------------ shared files and the build
LINK_LINE = '      <a href="limits.html">Limits view</a>\n'


def test_the_main_page_links_to_the_limits_page_only_through_the_one_line_of_the_patch_notes():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert html.count('href="limits.html"') in (0, 1), "the nav line is a proposed change (docs/impl/IMP78/PATCH_NOTES.md); it may or may not be applied"
    if 'href="limits.html"' in html:
        assert LINK_LINE in html
    notes = (DOCS / "PATCH_NOTES.md").read_text(encoding="utf-8")
    assert LINK_LINE.strip() in notes and "node --check web/js/limits.js" in notes and "build_static.py" in notes


def test_the_page_files_ship_in_both_site_builds_and_the_committed_files_are_unchanged(tmp_path):
    web = tmp_path / "web"
    shutil.copytree(WEB, web)
    out = tmp_path / "out"
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_static.py"), "--web", str(web), "--out", str(out)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    checked = 0
    for target in sorted(p for p in out.iterdir() if p.is_dir()):
        names = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
        if "index.html" not in names:
            continue
        for rel in ("limits.html", "js/limits.js", "css/limits.css"):
            assert rel in names, (target.name, rel)
        assert (target / "limits.html").read_bytes() == PAGE.read_bytes() and (target / "js" / "limits.js").read_bytes() == JS.read_bytes()
        checked += 1
    assert checked == 2, "the site and the Space builds"
    single = out / "genoarch.html"
    if single.is_file():
        assert 'href="limits.html"' not in single.read_text(encoding="utf-8"), "the single file holds no link to a page it does not contain (patch note 4)"


# ------------------------------------------------------------------ Node and jsdom
def jsdom_prefix() -> str | None:
    """The folder that holds node_modules/jsdom: GENOARCH_JSDOM_PREFIX first, then tests/js of the repository (as the pedigree test does; SEC03-014)."""
    for prefix in (os.environ.get("GENOARCH_JSDOM_PREFIX", ""), str(ROOT / "tests" / "js")):
        if prefix and (Path(prefix) / "node_modules" / "jsdom" / "package.json").is_file():
            return prefix
    return None


def run_node_tests(node: str, script: Path, env: dict | None = None) -> dict:
    proc = subprocess.run([node, "--test", str(script)], capture_output=True, text=True, cwd=ROOT, env=env, timeout=300)
    counts = {k: int(v) for k, v in re.findall(r"^# (tests|pass|fail|skipped|cancelled) (\d+)$", proc.stdout, re.M)}
    counts["returncode"] = proc.returncode
    counts["tail"] = proc.stdout[-3000:] + proc.stderr[-1000:]
    return counts


@pytest.mark.parametrize("path", [JS, NODE_PURE, NODE_DOM], ids=lambda p: p.name)
def test_node_accepts_the_syntax_of_every_new_script(node, path):
    proc = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr


def test_join_parity_hashes_lint_validation_and_text_building_in_node(node):
    c = run_node_tests(node, NODE_PURE)
    assert c["returncode"] == 0, c["tail"]
    assert c["fail"] == 0 and c["cancelled"] == 0, c["tail"]
    assert c["tests"] >= 40 and c["pass"] == c["tests"], c["tail"]


def test_the_page_in_jsdom_shows_the_three_states_escapes_markup_and_refuses_bad_files(node):
    prefix = jsdom_prefix()
    if prefix is None:
        pytest.skip("jsdom not found: run `npm ci --prefix tests/js --ignore-scripts` or set GENOARCH_JSDOM_PREFIX (see tests/js/conftest.py)")
    c = run_node_tests(node, NODE_DOM, dict(os.environ, GENOARCH_JSDOM_PREFIX=prefix))
    assert c["returncode"] == 0, c["tail"]
    assert c["fail"] == 0 and c["cancelled"] == 0, c["tail"]
    assert c["tests"] >= 15 and c["pass"] == c["tests"], c["tail"]


def test_the_jsdom_search_has_no_temporary_folder_fallback_only_the_variable_and_the_repository_folder(monkeypatch, tmp_path):
    """SEC03-014: GENOARCH_JSDOM_PREFIX first, then tests/js of the repository (where `npm ci --prefix tests/js` puts jsdom); nothing else is searched."""
    def with_jsdom(folder: Path) -> Path:
        (folder / "node_modules" / "jsdom").mkdir(parents=True)
        (folder / "node_modules" / "jsdom" / "package.json").write_text("{}", encoding="utf-8")
        return folder

    elsewhere = with_jsdom(tmp_path / "elsewhere")
    monkeypatch.setenv("GENOARCH_JSDOM_PREFIX", str(elsewhere))
    assert jsdom_prefix() == str(elsewhere)
    monkeypatch.delenv("GENOARCH_JSDOM_PREFIX")
    bare = tmp_path / "bare"
    bare.mkdir()
    monkeypatch.setitem(globals(), "ROOT", bare)
    assert jsdom_prefix() is None, "a folder that is neither the variable nor tests/js of the repository must not be searched"
    repo = tmp_path / "repo"
    with_jsdom(repo / "tests" / "js")
    monkeypatch.setitem(globals(), "ROOT", repo)
    assert jsdom_prefix() == str(repo / "tests" / "js")


def test_no_page_test_file_names_a_temporary_folder_for_jsdom():
    folder = "/" + "tmp" + "/"
    for path in (THIS_FILE, NODE_PURE, NODE_DOM):
        text = path.read_text(encoding="utf-8")
        assert folder not in text, f"{path.name} still names a temporary folder"
    dom = NODE_DOM.read_text(encoding="utf-8")
    assert 'process.env.GENOARCH_JSDOM_PREFIX, path.join(root, "tests", "js")' in dom, "the jsdom test must search the variable and the repository folder"


def test_the_print_test_starts_chrome_with_every_name_lookup_refused_except_loopback_and_no_proxy():
    """VER24-IMP78-004: the print test serves the page on loopback; the browser itself must not be able to reach any other host
    (in one run it tried a component host)."""
    cmd = chrome_print_command("chrome-binary", Path("profile-dir"), Path("out.pdf"), "http://127.0.0.1:1/limits.html")
    assert cmd[0] == "chrome-binary" and cmd[-1] == "http://127.0.0.1:1/limits.html"
    assert "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1" in cmd
    assert "--no-proxy-server" in cmd and "--proxy-bypass-list=*" in cmd
    assert "--disable-component-update" in cmd and "--disable-background-networking" in cmd
    assert "--user-data-dir=profile-dir" in cmd and "--print-to-pdf=out.pdf" in cmd
    assert not any(arg.startswith("--proxy-server") for arg in cmd), "no proxy may be named"


# ------------------------------------------------------------------ opt-in: print to PDF in headless Chrome
def chrome_print_command(chrome: str, profile: Path, pdf: Path, url: str) -> list[str]:
    """The headless Chrome command of the opt-in print test. Every name lookup is refused except loopback (where the page is served) and the environment proxy
    is ignored, so the browser cannot reach another host on its own (VER24-IMP78-004). The flags are those of tests/browser; no Chrome was available when this
    was written (UNVERIFIED)."""
    return [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-component-update", "--disable-background-networking", "--no-first-run",
            "--no-proxy-server", "--proxy-bypass-list=*", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            f"--user-data-dir={profile}", "--no-pdf-header-footer", f"--print-to-pdf={pdf}", url]


@pytest.mark.skipif(os.environ.get("GENOARCH_BROWSER_TESTS") != "1", reason="set GENOARCH_BROWSER_TESTS=1 to print the page in headless Chrome")
def test_every_printed_page_carries_the_research_use_only_line(tmp_path):
    chrome = os.environ.get("GENOARCH_CHROME") or shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    pdftotext = shutil.which("pdftotext")
    if not chrome or not pdftotext:
        pytest.skip("needs a Chrome or Chromium binary (GENOARCH_CHROME) and pdftotext")

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args, **kwargs):
            return None

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(WEB)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    pages: list[str] = []
    note = ""
    try:
        for attempt in range(2):  # a loaded machine can make the first run miss the end of the page load; one more try is allowed
            pdf = tmp_path / f"limits{attempt}.pdf"
            cmd = chrome_print_command(chrome, tmp_path / f"profile{attempt}", pdf, f"http://127.0.0.1:{server.server_address[1]}/limits.html")
            run = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
            note = f"attempt {attempt + 1}: exit {run.returncode}, pdf written {pdf.is_file()}, stderr tail {run.stderr[-300:]!r}"
            if not pdf.is_file():
                continue
            text = subprocess.run([pdftotext, "-layout", str(pdf), "-"], capture_output=True, text=True, timeout=60, check=True).stdout
            pages = [p for p in text.split("\f") if p.strip()]
            note += f", {len(pages)} pages with text"
            if pages:
                break
    finally:
        server.shutdown()
        server.server_close()
    assert pages, "the example prints on at least one page; " + note
    missing = [i + 1 for i, p in enumerate(pages) if PRINT_LINE not in re.sub(r"\s+", " ", p)]
    assert missing == [], f"pages without the notice line: {missing}"
    assert "Research use only; not a treatment recommendation." in re.sub(r"\s+", " ", " ".join(pages))
