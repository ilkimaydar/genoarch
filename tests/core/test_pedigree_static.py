"""Static checks for the pedigree form editor (IMP77, S16-10): no network, nothing stored, no export, no credential, contrast, wording, builds, Node and
jsdom, and parity with the package.

The page is a release-R1 preview that holds one SYNTHETIC family and connects to nothing. Most tests read files only. The last sections start Node for
the pure checks and the jsdom checks (the jsdom ones are skipped with a message when jsdom is not installed; see tests/js/conftest.py) and compare the
page's structural validator and its CaseSpec member builder with packages/genoarch_pedigree on the same families (one child process, the package
directories put on its path; this process imports nothing from the packages). The join section loads the PED files that the producing packages ship
into the page, and the PED text the page writes into the package.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
PAGE = WEB / "pedigree.html"
SCRIPT = WEB / "js" / "pedigree.js"
CSS = WEB / "css" / "pedigree.css"
DOCS = ROOT / "docs" / "impl" / "IMP77"
NODE_PURE = ROOT / "tests" / "js" / "pedigree_check.mjs"
NODE_DOM = ROOT / "tests" / "js" / "pedigree_dom_check.mjs"
NODE_RUN = ROOT / "tests" / "js" / "pedigree_parity_run.mjs"
THIS_FILE = Path(__file__).resolve()
PACKAGES = ROOT / "packages"
DOC_SUFFIXES = {".md", ".py", ".mjs", ".json", ".tsv", ".txt", ".patch"}
NODE_INTAKE = ROOT / "tests" / "js" / "intake_s19_form_check.mjs"
OWN_FILES = [PAGE, SCRIPT, CSS, NODE_PURE, NODE_DOM, NODE_RUN, NODE_INTAKE, THIS_FILE, ROOT / "tests" / "core" / "test_intake_static.py",
             *sorted(p for p in DOCS.rglob("*") if p.is_file() and p.suffix in DOC_SUFFIXES and "__pycache__" not in p.parts)]
FOOTER_LINE = "Research use only. Not a medical device. Not for diagnosis."
SYNTHETIC = "SYNTHETIC, not a real person"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


static = _load(ROOT / "tests" / "core" / "test_web_static.py", "_imp77_web_static_helpers")
hub = _load(ROOT / "tests" / "core" / "test_modelhub_static.py", "_imp77_modelhub_static_helpers")


def strip_html(html: str) -> str:
    html = re.sub(r"<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


# ------------------------------------------------------------------ the page: policy, structure, the research-use-only lines
def test_page_loads_nothing_from_other_hosts_and_has_a_strict_policy():
    page = static.parse(PAGE)
    assert static.remote_resources(page) == []
    assert sorted(src for tag, attr, src in page.resources if tag == "script") == ["js/pedigree.js"]
    assert sorted(src for tag, attr, src in page.resources if tag == "link" and src.endswith(".css")) == ["css/app.css", "css/pedigree.css"]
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
    assert not re.search(r"(?i)<a\b[^>]*(?:\sdownload\b|href=\"(?:blob|data):)", html), "no download link"


def test_page_structure_has_landmarks_one_h1_unique_ids_and_resolving_references():
    html = PAGE.read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>") and '<html lang="en">' in html
    assert len(re.findall(r"<h1[\s>]", html)) == 1
    assert re.search(r"<title>[^<]{12,}</title>", html)
    for tag in ("header", "nav", "main", "footer"):
        assert len(re.findall(rf"<{tag}[\s>]", html)) >= 1, tag
    assert len(re.findall(r"<main[\s>]", html)) == 1 and len(re.findall(r"<footer[\s>]", html)) == 1
    assert 'class="skip" href="#pd-main"' in html and 'id="pd-main" tabindex="-1"' in html
    assert html.count('aria-current="page"') == 1
    assert 'id="pd-live"' in html and 'role="status"' in html and 'aria-live="polite"' in html
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids)), "an id is used twice"
    for target in re.findall(r'href="#([^"]+)"', html):
        assert target in ids, target
    for value in re.findall(r'aria-(?:labelledby|describedby|controls)="([^"]+)"', html):
        for one in value.split():
            assert one in ids, one
    for label_for in re.findall(r'<label for="([^"]+)"', html):
        assert label_for in ids, label_for
    for control in re.findall(r'<(?:select|textarea)\b[^>]*\bid="([^"]+)"', html):
        assert f'for="{control}"' in html, f"{control} has no label"


def test_every_page_part_the_script_requires_is_in_the_page():
    html = PAGE.read_text(encoding="utf-8")
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    js = SCRIPT.read_text(encoding="utf-8")
    needed = set(re.findall(r'"(pd-[a-z0-9-]+)"', re.search(r"const need = \[(.*?)\];", js, re.S).group(1)))
    used = set(re.findall(r'\$\("(pd-[a-z0-9-]+)"\)', js))
    assert used <= needed, used - needed
    assert needed <= ids, needed - ids
    assert len(needed) >= 20
    assert {
        "pd-rows", "pd-checks", "pd-verdict", "pd-diagram", "pd-ped", "pd-casespec", "pd-idmap",
        "pd-intake", "pd-import-text", "pd-attest", "pd-confirm",
    } <= ids


def test_the_research_use_only_lines_are_exact_and_stand_before_everything_else():
    html = PAGE.read_text(encoding="utf-8")
    assert FOOTER_LINE in html
    assert html.index('id="pd-ruo"') < html.index('id="pd-preview"') < html.index('id="pd-rows"')
    assert re.search(r'<h1>[^<]+</h1>\s*<p class="pd-ruo" id="pd-ruo">Research use only\.', html)
    assert "gives no diagnosis, no risk figure for any person and no advice" in html
    assert "SYNTHETIC" in html and "connected to nothing" in html
    assert "no download or copy button" in html


# ------------------------------------------------------------------ the script: no network, no storage, no console, no markup building, no export
BANNED_IN_SCRIPT = [
    r"\bfetch\s*\(", r"\bXMLHttpRequest\b", r"\bWebSocket\b", r"\bEventSource\b", r"\.setItem\s*\(", r"\.getItem\s*\(", r"\blocalStorage\b",
    r"\bsessionStorage\b", r"\bindexedDB\b", r"document\s*\.\s*cookie", r"\bhistory\s*\.", r"\bconsole\s*\.", r"\bpostMessage\s*\(", r"\binnerHTML\b",
    r"\bouterHTML\b", r"\binsertAdjacentHTML\b", r"document\s*\.\s*write", r"\beval\s*\(", r"new\s+Function\b", r"setAttribute\(\s*[\"']style[\"']",
    r"\.style\b", r"location\s*\.\s*(?:hash|search|href|assign|replace)\b", r"\bwindow\.open\b", r"\.submit\s*\(\s*\)", r"\bnavigator\s*\.\s*sendBeacon\b",
    r"\bnew\s+Image\b", r"\bnew\s+Worker\b", r"\bserviceWorker\b", r"\bimportScripts\b", r"\.readText\s*\(", r"\.writeText\s*\(", r"\bclipboard\b",
    r"\bFormData\b",
    r"\bURL\.createObjectURL\b", r"\bBlob\b", r"\bFileReader\b", r"\bexecCommand\b", r"\.download\b", r"\bsetTimeout\s*\(", r"\bsetInterval\s*\(",
    r"\brequestAnimationFrame\b",
    r"\bcreateElement\(\s*[\"'](?:script|link|img|iframe|a|form)[\"']",
]


def test_script_has_no_network_api_no_storage_no_console_no_markup_building_and_no_export():
    js = SCRIPT.read_text(encoding="utf-8")
    assert static.script_problems(js) == []
    assert [rx for rx in BANNED_IN_SCRIPT if re.search(rx, js)] == []
    assert not re.search(r"""["'`]\s*<\s*[a-zA-Z/!]""", js), "no string that looks like markup"
    assert "textContent" in js and "createElement" in js
    assert not re.search(r"\bhref\b", js), "the script builds no link"
    assert not re.search(r"(?i)(?<![A-Za-z])https?://(?!www\.w3\.org/2000/svg)", js), "no web address but the SVG namespace"


def test_the_ban_list_finds_constructed_violations():
    for bad in ("fetch('x')", "localStorage.x", "el.innerHTML = 1", "a.download = 'f'", "new Blob([])", "navigator.clipboard.writeText(1)",
                "setTimeout(f, 1)", "el.style.color = 'red'"):
        assert [rx for rx in BANNED_IN_SCRIPT if re.search(rx, bad)], bad
    assert not [rx for rx in BANNED_IN_SCRIPT if re.search(rx, "node.textContent = 'a';")]


def test_the_ids_the_form_makes_are_coded_member_ids_and_the_script_has_no_slot_for_a_name_a_date_or_free_text():
    js = SCRIPT.read_text(encoding="utf-8")
    assert r"/^(?:P|F|M|S[1-9][0-9]?)$/" in js, "the shipped MemberId pattern of genoarch_schema"
    html = PAGE.read_text(encoding="utf-8")
    inputs = re.findall(r"<input\b[^>]*>", html)
    assert [re.search(r'type="([^"]+)"', i).group(1) for i in inputs] == ["checkbox"], "the only input is the confirmation box"
    assert html.count("<textarea") == 1, "the only free-text area is the PED box, read under the member-id rule"
    assert not re.search(r"(?i)\btype=\"(?:text|date|email|tel|number|search|url)\"", html)
    flat = strip_html(html) + " " + js
    assert not re.search(r"(?i)\bpatient (?:name|id|record)\b|\bmedical record number\b|\bdate of birth\b|\bsocial security\b|\bbirthday\b", flat)


# ------------------------------------------------------------------ credentials, addresses, proxy hosts and the owner's handle
OWNER = re.match(r"https://([a-z0-9-]+)\.github\.io/", static.SITE_URL).group(1)


def owner_mentions(text: str) -> list[str]:
    return re.findall(re.escape(OWNER), text, re.I)


def test_the_owner_check_finds_the_handle_in_constructed_text_only():
    assert owner_mentions("see " + OWNER.upper() + "/repo")
    assert not owner_mentions("a neutral sentence about a pedigree")


def test_no_new_file_holds_a_credential_an_email_address_a_proxy_host_or_the_owners_handle():
    problems = {}
    for path in OWN_FILES:
        text = path.read_text(encoding="utf-8", errors="replace")
        found = hub.scan_text(text) + (["owner handle"] if owner_mentions(text) else [])
        if found:
            problems[str(path.relative_to(ROOT))] = found
    assert problems == {}
    assert {"README.md", "PATCH_NOTES.md", "pedigree_demo.synthetic.json", "pedigree_demo.golden.json"} <= {p.name for p in OWN_FILES}


# built from pieces so that this file does not match itself
LOCAL_PARTS = [("/ho", "me/claude"), ("/Us", "ers/"), ("/sess", "ions/"), ("/ro", "ot/"), ("C:" + chr(92), "Users")]
LOCAL_PATH = re.compile("|".join(re.escape(a + b) for a, b in LOCAL_PARTS))


def test_the_new_files_name_no_session_id_and_no_path_of_a_working_machine():
    assert LOCAL_PATH.search("see " + "/ho" + "me/claude/x") and not LOCAL_PATH.search("web/js/pedigree.js")
    for path in OWN_FILES:
        assert not LOCAL_PATH.search(path.read_text(encoding="utf-8", errors="replace")), path.name


def test_every_text_example_and_json_example_carries_the_synthetic_label():
    demo = json.loads((DOCS / "pedigree_demo.synthetic.json").read_text(encoding="utf-8"))
    golden = json.loads((DOCS / "pedigree_demo.golden.json").read_text(encoding="utf-8"))
    assert demo["synthetic_notice"] == SYNTHETIC and golden["synthetic_notice"] == SYNTHETIC
    assert demo["ped_text"].startswith("# " + SYNTHETIC)
    assert golden["ped_text"].startswith("# " + SYNTHETIC + "\n")
    assert "SYNTHETIC" in PAGE.read_text(encoding="utf-8")


# ------------------------------------------------------------------ contrast (WCAG 2.x), read from the tokens of pedigree.css
def css_text() -> str:
    return re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)


def tokens() -> dict[str, str]:
    block = re.search(r"\.pd-page\s*\{(.*?)\}", css_text(), re.S).group(1)
    return dict(re.findall(r"--pd-([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;", block))


def test_the_selects_of_the_people_table_keep_a_readable_width_even_in_the_small_screen_block():
    """VER24-IMP77-006: at 320 px the chosen values were cut ("Unkno", "Affect", "Fem"). The rule has to out-rank the 44 px minimum of the
    small-screen block, so it names the page and the table (three selectors deep). A real browser was not available here, so the effect on
    screen is UNVERIFIED and this test pins the rule."""
    css = css_text()
    rule = re.search(r"\.pd-page \.pd-table select\s*\{([^}]*)\}", css)
    assert rule, "the table selects have no rule that out-ranks the small-screen minimum width"
    assert re.search(r"(?:^|[;\s])min-width:\s*6rem\s*;", rule.group(1)), rule.group(1)
    assert re.search(r"\.pd-page select\s*\{[^}]*min-width:\s*44px", css), "the small-screen block that the rule has to out-rank is gone: revisit this test"


def luminance(hex_colour: str) -> float:
    rgb = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


TEXT_TOKENS = ["ink", "ink-2", "ink-3", "accent", "warn"]  # every token that carries text; each is measured on every background below
BACKGROUND_TOKENS = ["bg", "surface", "accent-tint", "warn-tint"]
EDGE_TOKENS = ["rule-strong", "accent", "warn", "ink"]  # borders of controls and tags, symbols, lines and the focus ring: need 3:1 (WCAG 1.4.11, 2.4.11)
TEXT_PAIRS = [(fg, bg) for fg in TEXT_TOKENS for bg in BACKGROUND_TOKENS]
EDGE_PAIRS = [(fg, bg) for fg in EDGE_TOKENS for bg in BACKGROUND_TOKENS]


def test_the_colour_tokens_are_the_ones_this_test_measures():
    assert set(tokens()) == {"bg", "surface", "ink", "ink-2", "ink-3", "rule", "rule-strong", "accent", "accent-tint", "warn", "warn-tint"}


@pytest.mark.parametrize("fg,bg", TEXT_PAIRS)
def test_text_contrast_is_at_least_4_5_to_1_on_every_background(fg, bg):
    t = tokens()
    assert ratio(t[fg], t[bg]) >= 4.5, f"{fg} on {bg} is {ratio(t[fg], t[bg]):.2f}"


@pytest.mark.parametrize("fg,bg", EDGE_PAIRS)
def test_borders_symbols_and_the_focus_ring_are_at_least_3_to_1_on_every_background(fg, bg):
    t = tokens()
    assert ratio(t[fg], t[bg]) >= 3.0, f"{fg} on {bg} is {ratio(t[fg], t[bg]):.2f}"


def test_the_contrast_function_is_correct_on_known_pairs():
    assert round(ratio("#000000", "#ffffff"), 2) == 21.0
    assert round(ratio("#777777", "#ffffff"), 2) == 4.48
    assert ratio("#ffffff", "#ffffff") == 1.0


def test_css_uses_only_the_measured_tokens_and_the_colour_pairs_it_sets_are_all_covered():
    css = css_text()
    body = css.split("}", 1)[1]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba|hsl|hsla)\(", body), "a colour outside the token block"
    used = set(re.findall(r"var\(--pd-([a-z0-9-]+)\)", body))
    assert used <= set(tokens()), used - set(tokens())
    fg_used = {m for decl in re.findall(r"(?<![-\w])color\s*:\s*([^;}]+)", body) for m in re.findall(r"var\(--pd-([a-z0-9-]+)\)", decl)}
    bg_used = {m for decl in re.findall(r"(?<![-\w])background(?:-color)?\s*:\s*([^;}]+)", body) for m in re.findall(r"var\(--pd-([a-z0-9-]+)\)", decl)}
    fill_used = {m for decl in re.findall(r"(?<![-\w])fill\s*:\s*([^;}]+)", body) for m in re.findall(r"var\(--pd-([a-z0-9-]+)\)", decl)}
    stroke_used = {m for decl in re.findall(r"(?<![-\w])stroke\s*:\s*([^;}]+)", body) for m in re.findall(r"var\(--pd-([a-z0-9-]+)\)", decl)}
    assert fg_used and fg_used <= set(TEXT_TOKENS), fg_used
    assert bg_used and bg_used <= set(BACKGROUND_TOKENS), bg_used
    assert fill_used <= set(TEXT_TOKENS) | set(BACKGROUND_TOKENS), fill_used  # a fill is a label (text token) or the open symbol (background token)
    assert stroke_used <= set(EDGE_TOKENS), stroke_used
    # the light rule colour is for decorative separators only: never for a control, a tag, an outline, a symbol or the focus ring
    for prop in re.findall(r"([a-z-]+)\s*:[^;{}]*var\(--pd-rule\)", body):
        assert prop in ("border-bottom", "border-top"), prop


def test_symbol_fills_and_strokes_are_measured_on_the_background_they_sit_on():
    t = tokens()
    body = css_text().split("}", 1)[1]
    assert re.search(r"\.pd-sym\s*\{[^}]*fill:\s*var\(--pd-bg\)[^}]*stroke:\s*var\(--pd-ink\)", body)
    assert re.search(r"\.pd-sym-affected\s*\{[^}]*fill:\s*var\(--pd-ink\)", body)
    assert ratio(t["ink"], t["bg"]) >= 7, "the filled symbol against the open one and the page"
    assert re.search(r"\.pd-label\s*\{[^}]*fill:\s*var\(--pd-ink\)", body) and re.search(r"\.pd-proband-label\s*\{[^}]*fill:\s*var\(--pd-accent\)", body)


def test_css_declares_focus_reduced_motion_forced_colours_target_size_and_print_blocks():
    css = css_text()
    assert ":focus-visible" in css and re.search(r"outline:\s*2px solid var\(--pd-accent\)", css)
    assert "prefers-reduced-motion: reduce" in css and "forced-colors: active" in css and "@media print" in css
    assert all(re.match(r"\s*:\s*none", css[m.end():]) for m in re.finditer(r"\b(?:animation|transition)\b(?!-)", css)), "no motion other than none"
    assert "@keyframes" not in css and "url(" not in css and "@import" not in css
    assert re.search(r"min-height:\s*28px", css) and re.search(r"min-height:\s*44px", css) and re.search(r"min-height:\s*24px", css)
    assert "@top-center" in css and "break-inside: avoid" in css and "display: none !important" in css
    # a finding is told by its word and by its border style (WCAG 1.4.1): double, dashed, solid
    assert "3px double" in css and "1px dashed" in css


# ------------------------------------------------------------------ wording
def test_the_page_text_and_the_strings_of_the_script_say_nothing_clinical_without_a_denial():
    texts = [strip_html(PAGE.read_text(encoding="utf-8"))]
    texts += [t for t in re.findall(r'"((?:[^"\\\n]|\\.){12,})"', SCRIPT.read_text(encoding="utf-8")) if " " in t]
    bad = []
    for text in texts:
        bad += [f"{rx}: {s[:120]}" for rx, s in hub.risky_unnegated(text)]
    assert bad == []


def test_no_page_text_gives_a_figure_a_call_or_advice_about_a_person():
    text = strip_html(PAGE.read_text(encoding="utf-8")) + " " + SCRIPT.read_text(encoding="utf-8")
    assert not re.search(
        r"(?i)\bpathogenic\b|\bpatient-ready\b|\brecurrence risk\b|\bcarrier status\b"
        r"|\breproductive\b|\bsafe\b|\bproven\b|\bcure\b|\bdose\b", text)
    assert "no risk figure for any person and no advice" in text


# ------------------------------------------------------------------ the shared files stay untouched; the lines they need are written down
def test_the_shared_files_are_untouched_and_the_lines_they_need_are_in_the_patch_notes():
    notes = (DOCS / "PATCH_NOTES.md").read_text(encoding="utf-8")
    for needle in ("node --check web/js/pedigree.js", 'href="pedigree.html"', "Makefile", ".github/workflows/ci.yml", "infra/drafts/ci.yml",
                   "scripts/build_static.py"):
        assert needle in notes, needle
    index = (WEB / "index.html").read_text(encoding="utf-8")
    assert index.count('href="pedigree.html"') in (0, 1), "the nav link is added by the integration step, at most once"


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
        for rel in ("pedigree.html", "js/pedigree.js", "css/pedigree.css"):
            assert rel in names, (target.name, rel)
            assert (target / rel).read_bytes() == (WEB / rel).read_bytes()
        checked += 1
    assert checked == 2, "the site and the Space builds"
    # VER17 (V17-INT-002): the single file holds no page of its own, so it must hold no link to one. This fails, by design, if the nav line
    # is added to index.html and the one build_static.py line of the patch notes is not.
    # one build_static.py line of the patch notes is not.
    single = (out / "genoarch.html").read_text(encoding="utf-8")
    assert 'href="pedigree.html"' not in single, (
        "scripts/build_static.py must strip the pedigree.html nav line from the single file (see docs/impl/IMP77/PATCH_NOTES.md)")


# ------------------------------------------------------------------ Node and jsdom
def jsdom_prefix() -> str | None:
    """The folder that holds node_modules/jsdom, found the way tests/js/conftest.py finds it (GENOARCH_JSDOM_PREFIX first, then its defaults)."""
    return _load(ROOT / "tests" / "js" / "conftest.py", "_imp77_js_conftest")._jsdom_prefix()


def run_node_tests(node: str, script: Path, env: dict | None = None) -> dict:
    proc = subprocess.run([node, "--test", str(script)], capture_output=True, text=True, cwd=ROOT, env=env, timeout=300)
    counts = {k: int(v) for k, v in re.findall(r"^# (tests|pass|fail|skipped|cancelled) (\d+)$", proc.stdout, re.M)}
    counts["returncode"] = proc.returncode
    counts["tail"] = proc.stdout[-3000:] + proc.stderr[-1000:]
    return counts


@pytest.mark.parametrize("path", [SCRIPT, NODE_PURE, NODE_DOM, NODE_RUN], ids=lambda p: p.name)
def test_node_accepts_the_syntax_of_every_new_script(node, path):
    proc = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr


def test_the_structural_validator_the_form_rules_the_member_builder_and_the_drawing_in_node(node):
    c = run_node_tests(node, NODE_PURE)
    assert c["returncode"] == 0, c["tail"]
    assert c["fail"] == 0 and c["cancelled"] == 0, c["tail"]
    assert c["tests"] >= 45 and c["pass"] == c["tests"], c["tail"]


def test_the_page_in_jsdom_edits_checks_diagram_import_confirmation_focus_and_silence(node):
    prefix = jsdom_prefix()
    if prefix is None:
        pytest.skip("jsdom not found: run `npm ci --prefix tests/js --ignore-scripts` or set GENOARCH_JSDOM_PREFIX (see tests/js/conftest.py)")
    c = run_node_tests(node, NODE_DOM, dict(os.environ, GENOARCH_JSDOM_PREFIX=prefix))
    assert c["returncode"] == 0, c["tail"]
    assert c["fail"] == 0 and c["cancelled"] == 0, c["tail"]
    assert c["tests"] >= 24 and c["pass"] == c["tests"], c["tail"]


def test_the_golden_output_and_the_static_demo_input_are_what_the_script_produces(node):
    proc = subprocess.run([node, str(NODE_RUN), "golden"], capture_output=True, text=True, timeout=60, cwd=ROOT)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.encode("utf-8") == (DOCS / "pedigree_demo.golden.json").read_bytes(), "regenerate with: node tests/js/pedigree_parity_run.mjs golden"
    demo = json.loads((DOCS / "pedigree_demo.synthetic.json").read_text(encoding="utf-8"))
    probe = subprocess.run([node, "-e", "const P = require(process.argv[1]); "
                            "process.stdout.write(JSON.stringify({ped: P.DEMO.ped_text, proband: P.DEMO.proband, family: P.DEMO.family_id}))",
                            str(SCRIPT)], capture_output=True, text=True, timeout=60)
    assert probe.returncode == 0, probe.stderr
    got = json.loads(probe.stdout)
    assert (got["ped"], got["proband"], got["family"]) == (demo["ped_text"], demo["proband"], demo["family_id"])


def data_rows(text: str) -> list[list[str]]:
    return [line.split() for line in text.splitlines() if line.strip() and not line.startswith("#")]


def test_the_demo_rows_are_the_rows_of_the_s16_worked_example_in_the_package():
    package_rows = data_rows((PACKAGES / "genoarch_pedigree" / "examples" / "syn_f1.ped").read_text(encoding="utf-8"))
    demo = json.loads((DOCS / "pedigree_demo.synthetic.json").read_text(encoding="utf-8"))
    assert data_rows(demo["ped_text"]) == package_rows
    assert len(package_rows) == 9


# ------------------------------------------------------------------ parity with packages/genoarch_pedigree
def person(pid, father=None, mother=None, sex="U", status="?", mz=None):
    return {"id": pid, "father": father, "mother": mother, "sex": sex, "status": status, "mz": mz}


def case(name, persons, proband=None, declared=None, family_id="FAM1"):
    return {"name": name, "family_id": family_id, "persons": persons, "proband": proband, "declared": declared}


def trio(**changes):
    persons = [person("S1", sex="M", status="N"), person("S2", sex="F", status="N"), person("S3", "S1", "S2", "F", "A")]
    return persons


def parity_cases() -> list[dict]:
    demo_rows = [("S1", None, None, "M", "?"), ("S2", None, None, "F", "A"), ("S3", "S1", "S2", "F", "A"), ("S4", "S1", "S2", "M", "N"), ("S9", "S1",
    "S2", "F", "N"),
                 ("S5", None, None, "M", "N"), ("S6", "S5", "S3", "F", "A"), ("S7", "S5", "S3", "M", "A"), ("S8", "S5", "S3", "F", "N")]
    demo = [person(*row) for row in demo_rows]
    cases = [case("demo", demo, "S6", family_id="SYN-F1"), case("demo_without_proband", demo, None, family_id="SYN-F1"), case("trio", trio(), "S3")]

    def mutate(name, edit, proband="S3", declared=None, base=trio):
        persons = base()
        edit(persons)
        cases.append(case(name, persons, proband, declared))

    mutate("duplicate_id", lambda p: p.append(person("S1", sex="F", status="N")))
    mutate("self_parent", lambda p: p[2].update(father="S3"))
    mutate("missing_parent", lambda p: p[2].update(father="S7"))
    mutate("same_father_and_mother", lambda p: p[2].update(mother="S1"))
    mutate("father_coded_female", lambda p: p[0].update(sex="F"))
    mutate("mother_coded_male", lambda p: p[1].update(sex="M"))
    mutate("parent_sex_unknown", lambda p: p[1].update(sex="U"))
    mutate("single_parent", lambda p: p[2].update(mother=None))
    mutate("disconnected", lambda p: p.append(person("S4", sex="M", status="N")))
    mutate("no_affected_no_proband", lambda p: p[2].update(status="N"), proband=None)
    mutate("proband_not_affected", lambda p: (p[2].update(status="N"), p[0].update(status="A")))
    mutate("proband_absent", lambda p: None, proband="S9")
    mutate("cycle", lambda p: (p[0].update(father="S3"), p[2].update(father="S1")))
    mutate("name_like_id", lambda p: (p[0].update(id="Anna"), p[2].update(father="Anna")))
    mutate("date_like_id", lambda p: (p[0].update(id="2020-01-02"), p[2].update(father="2020-01-02")))
    mutate("twin_valid", lambda p: (p.append(person("S4", "S1", "S2", "F", "N", mz="S3")), p[2].update(mz="S4")))
    mutate("twin_other_parents", lambda p: (p.append(person("S4", "S1", None, "F", "N")), p[2].update(mz="S4")))
    mutate("twin_different_sex", lambda p: (p.append(person("S4", "S1", "S2", "M", "N")), p[2].update(mz="S4")))
    mutate("twin_of_self", lambda p: p[2].update(mz="S3"))
    mutate("twin_unknown_person", lambda p: p[2].update(mz="S8"))
    mutate("declared_yes_but_unrelated", lambda p: None, declared=True)
    mutate("declared_no", lambda p: None, declared=False)
    cases.append(case("cap_thirteen", [person(f"S{i}", sex="U", status="A" if i == 1 else "N") for i in range(1, 14)], "S1"))
    cousins = [person("S1", sex="M", status="N"), person("S2", sex="F", status="N"), person("S3", "S1", "S2", "M", "N"), person("S4", "S1", "S2", "F", "N"),
               person("S8", sex="F", status="N"), person("S9", sex="M", status="N"), person("S5", "S3", "S8", "M", "N"), person("S6", "S9", "S4", "F", "N"),
               person("S7", "S5", "S6", "F", "A")]
    cases += [case("first_cousins", cousins, "S7"), case("first_cousins_declared_no", cousins, "S7", declared=False),
    case("first_cousins_declared_yes", cousins, "S7", declared=True)]
    # a child of a father and his daughter
    ancestors = [person("S1", sex="M", status="N"), person("S2", "S1", None, "F", "N"), person("S3", "S1", "S2", "F", "A")]
    cases.append(case("father_and_daughter", ancestors, "S3"))
    return cases


CHILD = r'''
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
for name in ("genoarch_prov", "genoarch_interop", "genoarch_schema", "genoarch_pedigree"):
    sys.path.insert(0, str(root / "packages" / name))
from genoarch_pedigree import Pedigree, PedigreeParseError, Person, to_casespec_members, validate
out = []
for c in json.load(open(sys.argv[2], encoding="utf-8")):
    people = tuple(Person(id=p["id"], father=p["father"], mother=p["mother"], sex=p["sex"], status=p["status"], mz_twin_of=p["mz"]) for p in c["persons"])
    ped = Pedigree(c["family_id"], people, proband=c["proband"], declared_consanguinity=c["declared"])
    checks = [{"code": k.code, "severity": k.severity, "ids": list(k.ids), "message": k.message, "hint": k.hint}
              for k in validate(ped, max_persons=12, require_proband=True)]
    try:
        built = to_casespec_members(ped)
        cs = {"ok": True, "members": built.members, "id_map": built.id_map, "lost": list(built.lost_fields)}
    except PedigreeParseError as error:
        cs = {"ok": False, "code": error.code, "detail": error.detail}
    out.append({"name": c["name"], "checks": checks, "casespec": cs})
print(json.dumps(out))
'''


@pytest.fixture(scope="module")
def both_sides(node, tmp_path_factory):
    work = tmp_path_factory.mktemp("parity")
    cases_file = work / "cases.json"
    cases_file.write_text(json.dumps(parity_cases()), encoding="utf-8")
    child_file = work / "child.py"
    child_file.write_text(CHILD, encoding="utf-8")
    js = subprocess.run([node, str(NODE_RUN), "parity", str(cases_file)], capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert js.returncode == 0, js.stderr
    py = subprocess.run([sys.executable, "-I", str(child_file), str(ROOT), str(cases_file)], capture_output=True, text=True, timeout=240)
    if py.returncode != 0 and "ModuleNotFoundError" in py.stderr:
        pytest.skip("the package's own dependencies are not installed here: " + py.stderr.strip().splitlines()[-1])
    assert py.returncode == 0, py.stderr[-2000:]
    return json.loads(js.stdout), json.loads(py.stdout)


def test_the_parity_set_covers_every_structural_code_of_the_page(both_sides, node):
    js, _ = both_sides
    seen = {c["code"] for row in js for c in row["checks"]}
    table = subprocess.run([node, "-e", "process.stdout.write(JSON.stringify(Object.keys(require(process.argv[1]).CHECK_TABLE)))", str(SCRIPT)],
                           capture_output=True, text=True).stdout
    assert seen == set(json.loads(table)), set(json.loads(table)) - seen
    assert len(js) >= 30


def test_the_page_validator_gives_the_package_validator_answers_on_every_family_code_severity_ids_message_hint_and_order(both_sides):
    js, py = both_sides
    assert [r["name"] for r in js] == [r["name"] for r in py]
    for a, b in zip(js, py):
        assert a["checks"] == b["checks"], a["name"]


def test_the_page_member_builder_gives_the_package_members_the_id_map_and_the_refusal_code_on_every_family(both_sides):
    js, py = both_sides
    for a, b in zip(js, py):
        ca, cb = a["casespec"], b["casespec"]
        assert ca["ok"] == cb["ok"], a["name"]
        if ca["ok"]:
            assert ca == cb, a["name"]
        else:
            assert ca["code"] == cb["code"], a["name"]
            if ca["code"] == "E_PEDIGREE":
                assert ca["detail"] == cb["detail"], a["name"]


def test_the_members_the_page_writes_are_accepted_by_the_shipped_schema(both_sides, tmp_path):
    js, _ = both_sides
    members = [r["casespec"]["members"] for r in js if r["casespec"]["ok"]]
    assert len(members) >= 20
    child = tmp_path / "schema_child.py"
    child.write_text(
        "import json, sys\nfrom pathlib import Path\nroot = Path(sys.argv[1])\n"
        "for name in ('genoarch_schema',):\n    sys.path.insert(0, str(root / 'packages' / name))\n"
        "from genoarch_schema.case import Member\n"
        "bad = []\nfor group in json.load(open(sys.argv[2], encoding='utf-8')):\n    for m in group:\n"
        "        try:\n            Member(**m)\n        except Exception as error:\n            bad.append(type(error).__name__)\n"
        "print(json.dumps(bad))\n", encoding="utf-8")
    data = tmp_path / "members.json"
    data.write_text(json.dumps(members), encoding="utf-8")
    run = subprocess.run([sys.executable, "-I", str(child), str(ROOT), str(data)], capture_output=True, text=True, timeout=120)
    if run.returncode != 0 and "ModuleNotFoundError" in run.stderr:
        pytest.skip("pydantic is not installed here")
    assert run.returncode == 0, run.stderr[-1500:]
    assert json.loads(run.stdout) == []


# ---------------------------------------------------------------------------------------------------------------------------------------
# The join (VER17 lesson): the PED files that the producing packages ship are loaded into the page as they are,
# and what the page writes back is read by the package.

SAMPLE_FILES = [
    "packages/genoarch_pedigree/examples/syn_f1.ped",
    "packages/genoarch_pedigree/tests/fixtures/example.ped",
    "packages/genoarch_interop/tests/fixtures/ped/quartet_two_affected.synthetic.ped",
    "packages/genoarch_interop/tests/fixtures/ped/trio.synthetic.ped",
    "packages/genoarch_interop/tests/fixtures/ped/trio_with_genotype_columns.synthetic.ped",
    "packages/genoarch_interop/tests/fixtures/ped/two_families.synthetic.ped",
]
# The page reads only coded member ids (S1 to S99), so it refuses the three interop samples whose ids are made-up words (E_ID_SHAPE). The package accepts them.
# This is a known, fail-closed gap, pinned here so that a change on either side shows. The owner decision is named in docs/impl/IMP77/PATCH_NOTES.md.
KNOWN_JOIN_GAP = {
    "quartet_two_affected.synthetic.ped": ["E_ID_SHAPE"],
    "trio.synthetic.ped": ["E_ID_SHAPE"],
    "trio_with_genotype_columns.synthetic.ped": ["E_ID_SHAPE"],
}
SAMPLES_CHILD = r'''
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
for name in ("genoarch_prov", "genoarch_interop", "genoarch_schema", "genoarch_pedigree"):
    sys.path.insert(0, str(root / "packages" / name))
from genoarch_pedigree import PedigreeParseError, parse_ped, validate
def rows(text):
    ped = parse_ped(text).pedigree
    return [[p.id, p.father, p.mother, p.sex, p.status] for p in ped.persons], ped
out = []
for item in json.load(open(sys.argv[2], encoding="utf-8")):
    row = {"name": Path(item["file"]).name}
    try:
        got, ped = rows(Path(root / item["file"]).read_text(encoding="utf-8"))
        row.update(ok=True, persons=len(got), rows=got, checks=[k.code for k in validate(ped, max_persons=12, require_proband=False)])
        if item.get("written_ped"):
            back, _ = rows(item["written_ped"])
            row["written_rows"] = back
    except PedigreeParseError as error:
        row.update(ok=False, code=error.code)
    out.append(row)
print(json.dumps(out))
'''


def test_the_ped_files_that_the_producing_packages_ship_are_read_by_the_page_as_pinned_and_what_the_page_writes_is_read_back_by_the_package(node, tmp_path):
    for rel in SAMPLE_FILES:
        assert (ROOT / rel).is_file(), rel
    js = subprocess.run([node, str(NODE_RUN), "samples", *[str(ROOT / rel) for rel in SAMPLE_FILES]], capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert js.returncode == 0, js.stderr
    page = {row["name"]: row for row in json.loads(js.stdout)}
    assert len(page) == len(SAMPLE_FILES)
    spec = tmp_path / "samples.json"
    spec.write_text(json.dumps([{"file": rel, "written_ped": page[Path(rel).name].get("written_ped")} for rel in SAMPLE_FILES]), encoding="utf-8")
    child = tmp_path / "samples_child.py"
    child.write_text(SAMPLES_CHILD, encoding="utf-8")
    run = subprocess.run([sys.executable, "-I", str(child), str(ROOT), str(spec)], capture_output=True, text=True, timeout=120)
    if run.returncode != 0 and "ModuleNotFoundError" in run.stderr:
        pytest.skip("the package's own dependencies are not installed here: " + run.stderr.strip().splitlines()[-1])
    assert run.returncode == 0, run.stderr[-2000:]
    package = {row["name"]: row for row in json.loads(run.stdout)}
    assert set(page) == set(package)
    accepted = 0
    for name, row in page.items():
        other = package[name]
        if row["ok"]:
            accepted += 1
            assert other["ok"], name
            assert row["persons"] == other["persons"] == len(row["rows"]), name
            assert row["rows"] == other["rows"], name  # the same people, parents, sex and status
            assert row["checks"] == other["checks"], name  # the same structural findings
            assert other["written_rows"] == other["rows"], name  # the package reads the page's own PED text back to the same people
            assert row["written_ped"].startswith("# " + SYNTHETIC), name
        elif name in KNOWN_JOIN_GAP:
            assert other["ok"], name  # the gap: the package reads it, the page does not
            assert row["codes"] == KNOWN_JOIN_GAP[name], name
        else:
            assert not other["ok"], name
            assert row["codes"] == [other["code"]] == ["E_PED_MULTIPLE_FAMILIES"], name  # both sides refuse the two-family file with the same code
    assert accepted == 2 and set(KNOWN_JOIN_GAP) <= set(page)
    assert all(not page[n]["ok"] for n in KNOWN_JOIN_GAP)
