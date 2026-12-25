"""Static checks for the research findings report viewer (IMP36): no network, nothing stored, no credential, contrast, wording, build, Node and jsdom.

The page is a release-R1 preview that shows one SYNTHETIC report and connects to nothing. Most tests read files only. The last section starts Node for the pure
checks and for the jsdom checks (those are skipped with a message when jsdom is not installed; see tests/js/conftest.py for how to install it outside the repo).
One opt-in test (GENOARCH_BROWSER_TESTS=1) prints the page to PDF in headless Chrome and checks that every printed page carries the research-use-only line.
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
PAGE = WEB / "report.html"
VIEW_JS = WEB / "js" / "report_view.js"
DATA_JS = WEB / "js" / "report_data.js"
DATA_JSON = WEB / "data" / "report_example.synthetic.json"
CSS = WEB / "css" / "report.css"
DOCS = ROOT / "docs" / "impl" / "IMP36"
GENERATOR = DOCS / "make_report_data.py"
SCHEMA = DOCS / "s17_report.schema.json"
NODE_PURE = ROOT / "tests" / "js" / "report_view_check.mjs"
NODE_DOM = ROOT / "tests" / "js" / "report_view_dom_check.mjs"
THIS_FILE = Path(__file__).resolve()
CONSTANTS = ROOT / "packages" / "genoarch_dossier" / "genoarch_dossier" / "constants.py"
DOC_SUFFIXES = {".md", ".py", ".mjs", ".json", ".tsv", ".txt", ".patch"}
OWN_FILES = [PAGE, VIEW_JS, DATA_JS, DATA_JSON, CSS, NODE_PURE, NODE_DOM, THIS_FILE,
             *sorted(p for p in DOCS.rglob("*") if p.is_file() and p.suffix in DOC_SUFFIXES and "__pycache__" not in p.parts)]
PRINT_LINE = "RESEARCH USE ONLY. Research findings report. Not for clinical use. Not a medical device. Not for diagnosis."
FOOTER_LINE = "Research use only. Not a medical device. Not for diagnosis."
# Provenance of the two files copied from the S17 specification folder (plan/stages/S17_examples): a change here must be a decision, so the digests are pinned.
EXAMPLE_SHA256 = "a36daa8a62cedec5736cd9df89684067427b3e06c422e4cc0c39ec5630ad05a3"
SCHEMA_SHA256 = "c297f050f671186fa1d379efe2503c6f6cecd4a750c48332abd59c9fb39ae499"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


static = _load(ROOT / "tests" / "core" / "test_web_static.py", "_imp36_web_static_helpers")
hub = _load(ROOT / "tests" / "core" / "test_modelhub_static.py", "_imp36_modelhub_static_helpers")
generator = _load(GENERATOR, "_imp36_make_report_data")
constants = _load(CONSTANTS, "_imp36_dossier_constants")


def example() -> dict:
    return json.loads(DATA_JSON.read_text(encoding="utf-8"))


def strip_html(html: str) -> str:
    html = re.sub(r"<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


# ------------------------------------------------------------------ the data files are the generator's output and the example is the specification's
def test_the_committed_data_script_is_the_generator_output_and_plain_ascii():
    text = DATA_JS.read_text(encoding="utf-8")
    assert generator.render() == text
    assert text.isascii()
    assert generator.main(["--check"]) == 0


def test_the_embedded_data_is_the_json():
    body = DATA_JS.read_text(encoding="utf-8")
    start = body.index("root.GenoarchReportData = ") + len("root.GenoarchReportData = ")
    end = body.index(";\n  if (typeof module")
    assert "</" not in body[start:end], "a closing tag inside a script would end it"
    assert json.loads(body[start:end].replace("<\\/", "</")) == example()


def test_the_example_is_labelled_synthetic_and_its_provenance_is_pinned():
    rep = example()
    assert rep["_label"].startswith("SYNTHETIC")
    assert hashlib.sha256(DATA_JSON.read_bytes()).hexdigest() == EXAMPLE_SHA256
    assert hashlib.sha256(SCHEMA.read_bytes()).hexdigest() == SCHEMA_SHA256


def test_the_example_carries_the_exact_notice_of_the_dossier_constants():
    notice = example()["header"]["ruo_notice"]
    assert notice == constants.RUO_NOTICE
    assert hashlib.sha256(notice.encode("utf-8")).hexdigest().startswith(constants.RUO_NOTICE_SHA256_PREFIX)
    assert constants.RUO_NOTICE_SHA256_PREFIX == "0379e00fc64c"


def test_the_example_is_valid_against_the_s17_schema_and_the_schema_refuses_an_extra_part():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    public = {k: v for k, v in example().items() if not k.startswith("_")}
    assert set(public) == set(schema["required"]) and len(public) == 14
    validator = jsonschema.Draft202012Validator(schema)
    assert [e.message for e in validator.iter_errors(public)] == []
    assert list(validator.iter_errors(dict(public, surprise=1))), "an unknown top-level part is refused"
    assert list(validator.iter_errors({k: v for k, v in public.items() if k != "verdict"})), "a missing part is refused"


# ------------------------------------------------------------------ the page: policy, structure, the research-use-only lines
def test_page_loads_nothing_from_other_hosts_and_has_a_strict_policy():
    page = static.parse(PAGE)
    assert static.remote_resources(page) == []
    assert sorted(src for tag, attr, src in page.resources if tag == "script") == ["js/report_data.js", "js/report_view.js"]
    assert sorted(src for tag, attr, src in page.resources if tag == "link" and src.endswith(".css")) == ["css/app.css", "css/report.css"]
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
    assert 'class="skip" href="#rp-main"' in html and 'id="rp-main" tabindex="-1"' in html
    assert '<label for="rp-file">' in html and 'id="rp-file"' in html and 'type="file"' in html
    assert html.count('aria-current="page"') == 1
    assert 'id="rp-live"' in html and 'role="status"' in html and 'aria-live="polite"' in html
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids)), "an id is used twice"
    for target in re.findall(r'href="#([^"]+)"', html):
        assert target in ids, target
    for value in re.findall(r'aria-(?:labelledby|describedby|controls)="([^"]+)"', html):
        for one in value.split():
            assert one in ids, one
    # the script wires these ids: a rename in one place must show up here
    for needed in ("rp-body", "rp-checks", "rp-live", "rp-source", "rp-file", "rp-reset", "rp-open-status", "rp-printhead", "rp-report-start"):
        assert f'id="{needed}"' in html, needed


def test_the_research_use_only_lines_are_exact_and_stand_before_the_report():
    html = PAGE.read_text(encoding="utf-8")
    assert FOOTER_LINE in html
    assert PRINT_LINE in html, "the first printed page carries the line in every browser"
    assert PRINT_LINE in CSS.read_text(encoding="utf-8"), "the page margin box repeats it on every page where the browser supports margin boxes"
    assert html.index('id="rp-ruo"') < html.index('id="rp-body"') and html.index('id="rp-printhead"') < html.index('id="rp-body"')
    assert "No diagnosis is asserted." in html
    assert "SYNTHETIC" in html, "the page says that the report it opens with is a synthetic example"


# ------------------------------------------------------------------ the scripts: no network, no storage, no console, no markup building
BANNED_IN_SCRIPT = [
    r"\bfetch\s*\(", r"\bXMLHttpRequest\b", r"\bWebSocket\b", r"\bEventSource\b", r"\.setItem\s*\(", r"\.getItem\s*\(", r"\blocalStorage\b",
    r"\bsessionStorage\b", r"\bindexedDB\b", r"document\s*\.\s*cookie", r"\bhistory\s*\.", r"\bconsole\s*\.", r"\bpostMessage\s*\(", r"\binnerHTML\b",
    r"\bouterHTML\b", r"\binsertAdjacentHTML\b", r"document\s*\.\s*write", r"\beval\s*\(", r"new\s+Function\b", r"setAttribute\(\s*[\"']style[\"']",
    r"\.style\b", r"location\s*\.\s*(?:hash|search|href|assign|replace)\b", r"\bwindow\.open\b", r"\.submit\s*\(\s*\)", r"\bnavigator\s*\.\s*sendBeacon\b",
    r"\bnew\s+Image\b", r"\bnew\s+Worker\b", r"\bserviceWorker\b", r"\bimportScripts\b", r"\.readText\s*\(", r"\bclipboard\b", r"\bFormData\b",
    r"\bURL\.createObjectURL\b", r"\bsetTimeout\s*\(", r"\bsetInterval\s*\(", r"\brequestAnimationFrame\b",
]


@pytest.mark.parametrize("path", [VIEW_JS, DATA_JS], ids=lambda p: p.name)
def test_scripts_have_no_network_api_no_storage_no_console_and_no_markup_building(path):
    js = path.read_text(encoding="utf-8")
    assert static.script_problems(js) == []
    assert [rx for rx in BANNED_IN_SCRIPT if re.search(rx, js)] == []


def test_every_link_the_viewer_builds_stays_in_the_page_and_the_text_is_never_html():
    js = VIEW_JS.read_text(encoding="utf-8")
    hrefs = re.findall(r"\bhref\s*:\s*([^,}\n]+)", js)
    assert len(hrefs) >= 3
    assert all(h.strip().startswith('"#') for h in hrefs), hrefs
    assert not re.search(r"""["'`]\s*<\s*[a-zA-Z/!]""", js.replace('"</"', "")), "no string that looks like markup"
    assert "textContent" in js and "createElement" in js
    assert js.count("FileReader") >= 2 and "MAX_FILE_BYTES" in js and "2000000" in js


# ------------------------------------------------------------------ credentials, addresses, proxy hosts and the owner's handle
OWNER = re.match(r"https://([a-z0-9-]+)\.github\.io/", static.SITE_URL).group(1)


def owner_mentions(text: str) -> list[str]:
    return re.findall(re.escape(OWNER), text, re.I)


def test_the_owner_check_finds_the_handle_in_constructed_text_only():
    assert owner_mentions("see " + OWNER.upper() + "/repo")
    assert not owner_mentions("a neutral sentence about a report")


def test_no_new_file_holds_a_credential_an_email_address_a_proxy_host_or_the_owners_handle():
    problems = {}
    for path in OWN_FILES:
        text = path.read_text(encoding="utf-8", errors="replace")
        found = hub.scan_text(text) + (["owner handle"] if owner_mentions(text) else [])
        if found:
            problems[str(path.relative_to(ROOT))] = found
    assert problems == {}
    assert {"README.md", "PATCH_NOTES.md", "make_report_data.py", "s17_report.schema.json"} <= {p.name for p in OWN_FILES}


# built from pieces so that this file does not match itself
LOCAL_PARTS = [("/ho", "me/claude"), ("/Us", "ers/"), ("/sess", "ions/"), ("/ro", "ot/"), ("C:" + chr(92), "Users")]
LOCAL_PATH = re.compile("|".join(re.escape(a + b) for a, b in LOCAL_PARTS))


def test_the_new_files_name_no_session_id_and_no_path_of_a_working_machine():
    assert LOCAL_PATH.search("see " + "/ho" + "me/claude/x") and not LOCAL_PATH.search("web/js/report_view.js")
    for path in OWN_FILES:
        assert not LOCAL_PATH.search(path.read_text(encoding="utf-8", errors="replace")), path.name


# ------------------------------------------------------------------ contrast (WCAG 2.x), read from the tokens of report.css
def tokens() -> dict[str, str]:
    block = re.search(r"\.rp-page\s*\{(.*?)\}", CSS.read_text(encoding="utf-8"), re.S).group(1)
    return dict(re.findall(r"--rp-([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;", block))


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
    used = set(re.findall(r"var\(--rp-([a-z0-9-]+)\)", body))
    assert used <= set(tokens()), used - set(tokens())
    fg_used = {m for decl in re.findall(r"(?<![-\w])color\s*:\s*([^;}]+)", body) for m in re.findall(r"var\(--rp-([a-z0-9-]+)\)", decl)}
    bg_used = {m for decl in re.findall(r"(?<![-\w])background(?:-color)?\s*:\s*([^;}]+)", body) for m in re.findall(r"var\(--rp-([a-z0-9-]+)\)", decl)}
    assert fg_used and fg_used <= set(TEXT_TOKENS), fg_used
    assert bg_used and bg_used <= set(BACKGROUND_TOKENS), bg_used
    # the light rule colour is for decorative separators only: never for a control, a tag, an outline or the focus ring
    for prop in re.findall(r"([a-z-]+)\s*:[^;{}]*var\(--rp-rule\)", body):
        assert prop in ("border-bottom", "border-top"), prop


def test_css_declares_focus_reduced_motion_forced_colours_target_size_and_print_blocks():
    css = css_text()
    assert ":focus-visible" in css and re.search(r"outline:\s*2px solid var\(--rp-accent\)", css)
    assert "prefers-reduced-motion: reduce" in css and "forced-colors: active" in css and "@media print" in css
    assert all(re.match(r"\s*:\s*none", css[m.end():]) for m in re.finditer(r"\b(?:animation|transition)\b(?!-)", css)), "no motion other than none"
    assert "@keyframes" not in css and "url(" not in css and "@import" not in css
    assert re.search(r"min-height:\s*28px", css) and re.search(r"min-height:\s*44px", css) and re.search(r"min-height:\s*24px", css)
    assert "@top-center" in css and "break-inside: avoid" in css and "display: none !important" in css
    for state in ("live", "candidate", "stale", "abstained", "needs_second_review", "not_reviewed", "withdrawn", "refused"):
        assert f'data-state="{state}"' in css, state
    # every state is told by its border style as well as its colour (WCAG 1.4.1)
    assert "1px dashed" in css and "3px double" in css


# ------------------------------------------------------------------ wording
def test_the_page_text_and_the_strings_of_the_script_say_nothing_clinical_without_a_denial():
    texts = [strip_html(PAGE.read_text(encoding="utf-8"))]
    texts += [t for t in re.findall(r'"((?:[^"\\\n]|\\.){12,})"', VIEW_JS.read_text(encoding="utf-8")) if " " in t]
    bad = []
    for text in texts:
        bad += [f"{rx}: {s[:120]}" for rx, s in hub.risky_unnegated(text)]
    assert bad == []


def test_no_file_claims_a_real_patient_a_real_case_or_a_real_person():
    flat = " ".join(strip_html(p.read_text(encoding="utf-8")) for p in (PAGE,)) + " " + VIEW_JS.read_text(encoding="utf-8")
    assert not re.search(r"(?i)\bpatient (?:name|id|record)\b|\bmedical record number\b|\bMRN\b|\bdate of birth\b|\bsocial security\b", flat)
    assert "SYNTHETIC" in DATA_JSON.read_text(encoding="utf-8")


# ------------------------------------------------------------------ shared files and the build
LINK_LINE = '      <a href="report.html">Report viewer</a>\n'


def test_the_main_page_has_one_new_line_that_links_to_the_viewer():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert html.count('href="report.html"') == 1
    assert LINK_LINE in html


def test_the_viewer_files_ship_in_both_site_builds_and_the_committed_files_are_unchanged(tmp_path):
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
        for rel in ("report.html", "js/report_view.js", "js/report_data.js", "css/report.css", "data/report_example.synthetic.json"):
            assert rel in names, (target.name, rel)
        assert (target / "data" / "report_example.synthetic.json").read_bytes() == DATA_JSON.read_bytes()
        assert (target / "report.html").read_bytes() == PAGE.read_bytes()
        checked += 1
    assert checked == 2, "the site and the Space builds"
    assert (web / "data" / "report_example.synthetic.json").read_bytes() == DATA_JSON.read_bytes()
    # The single-file page has no neighbouring report.html. It carries a dead link until scripts/build_static.py strips the line the way it does for the other
    # separate pages (docs/impl/IMP36/PATCH_NOTES.md has the one line); the test passes before and after that line is added.
    single = (out / "genoarch.html").read_text(encoding="utf-8")
    script = (ROOT / "scripts" / "build_static.py").read_text(encoding="utf-8")
    strips = 'href="report.html">Report viewer</a>' in script
    assert single.count('href="report.html"') == (0 if strips else 1)


# ------------------------------------------------------------------ Node and jsdom
def jsdom_prefix() -> str | None:
    for prefix in (os.environ.get("GENOARCH_JSDOM_PREFIX", ""), str(ROOT / "tests" / "js"), "/tmp/imp08_jsdom", "/tmp/genoarch_jsdom"):
        if prefix and (Path(prefix) / "node_modules" / "jsdom" / "package.json").is_file():
            return prefix
    return None


def run_node_tests(node: str, script: Path, env: dict | None = None) -> dict:
    proc = subprocess.run([node, "--test", str(script)], capture_output=True, text=True, cwd=ROOT, env=env, timeout=300)
    counts = {k: int(v) for k, v in re.findall(r"^# (tests|pass|fail|skipped|cancelled) (\d+)$", proc.stdout, re.M)}
    counts["returncode"] = proc.returncode
    counts["tail"] = proc.stdout[-3000:] + proc.stderr[-1000:]
    return counts


@pytest.mark.parametrize("path", [VIEW_JS, DATA_JS, NODE_PURE, NODE_DOM, DOCS / "browser_check.mjs"], ids=lambda p: p.name)
def test_node_accepts_the_syntax_of_every_new_script(node, path):
    proc = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr


def test_validation_claims_evidence_references_viewer_checks_and_text_building_in_node(node):
    c = run_node_tests(node, NODE_PURE)
    assert c["returncode"] == 0, c["tail"]
    assert c["fail"] == 0 and c["cancelled"] == 0, c["tail"]
    assert c["tests"] >= 60 and c["pass"] == c["tests"], c["tail"]


def test_the_page_in_jsdom_sections_claims_states_files_refusal_and_print_header(node):
    prefix = jsdom_prefix()
    if prefix is None:
        pytest.skip("jsdom not found: run `npm install --prefix /tmp/imp08_jsdom jsdom` (outside the repository) or set GENOARCH_JSDOM_PREFIX")
    c = run_node_tests(node, NODE_DOM, dict(os.environ, GENOARCH_JSDOM_PREFIX=prefix))
    assert c["returncode"] == 0, c["tail"]
    assert c["fail"] == 0 and c["cancelled"] == 0, c["tail"]
    assert c["tests"] >= 25 and c["pass"] == c["tests"], c["tail"]


# ------------------------------------------------------------------ opt-in: print to PDF in headless Chrome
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
            pdf = tmp_path / f"report{attempt}.pdf"
            cmd = [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-component-update", "--disable-background-networking", "--no-first-run",
                   f"--user-data-dir={tmp_path / f'profile{attempt}'}", "--no-pdf-header-footer", f"--print-to-pdf={pdf}",
                   f"http://127.0.0.1:{server.server_address[1]}/report.html"]
            run = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
            note = f"attempt {attempt + 1}: exit {run.returncode}, pdf written {pdf.is_file()}, stderr tail {run.stderr[-300:]!r}"
            if not pdf.is_file():
                continue
            text = subprocess.run([pdftotext, "-layout", str(pdf), "-"], capture_output=True, text=True, timeout=60, check=True).stdout
            pages = [p for p in text.split("\f") if p.strip()]
            note += f", {len(pages)} pages with text"
            if len(pages) >= 2:
                break
    finally:
        server.shutdown()
        server.server_close()
    assert len(pages) >= 2, "the example report prints on several pages; " + note
    missing = [i + 1 for i, p in enumerate(pages) if PRINT_LINE not in re.sub(r"\s+", " ", p)]
    assert missing == [], f"pages without the notice line: {missing}"
