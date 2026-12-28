"""A real browser walks through web/intake.html (opt-in: it needs Playwright for Python and Chrome or Chromium).

Run it with:   GENOARCH_BROWSER_TESTS=1 python -m pytest tests/browser -q
Chrome or Chromium is taken from GENOARCH_CHROME, else from the PATH, else from Playwright's own download. Without GENOARCH_BROWSER_TESTS=1, or
without Playwright or a browser, every test here is skipped, so the default run (and CI) never needs a browser.

The page is served from a loopback port out of web/ and nothing else is reachable: the test fails if the page asks for any other origin. All the
case data typed or loaded here is synthetic. What the tests cover: the five screen states (empty, partial, complete, invalid reference, blocked by a
missing attestation), the three example downloads against the golden files and the JSON Schema, loading and restoring a case, the HPO index failing
and recovering, and measurements on the rendered page (text contrast, control borders, target size, reflow, keyboard focus and accessible names).
"""
from __future__ import annotations

import functools
import gzip
import http.server
import json
import os
import re
import shutil
import socketserver
import threading
from pathlib import Path

import pytest

if os.environ.get("GENOARCH_BROWSER_TESTS") != "1":
    pytest.skip("browser tests are opt-in: set GENOARCH_BROWSER_TESTS=1 (needs Playwright for Python and Chrome or Chromium)", allow_module_level=True)

sync_api = pytest.importorskip("playwright.sync_api")
jsonschema = pytest.importorskip("jsonschema")
expect = sync_api.expect

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
FIX = ROOT / "tests" / "fixtures" / "intake"
WAIT = 20_000  # ms for an action or an expectation
LOAD = 60_000  # ms for the HPO index to be fetched and decoded
AT = chr(64)  # e-mail shaped samples are joined at run time: no address-shaped text sits in the repository (they are synthetic)

# ------------------------------------------------------------------ measurements made inside the page (function expressions, so no eval is needed)
PARSE_JS = """
  const parse = (s) => {
    const m = s.match(/rgba?\\(([^)]+)\\)/);
    if (!m) return null;
    const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number);
    return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 };
  };
  const lin = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
  const lum = (c) => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const over = (f, b) => ({ r: f.r * f.a + b.r * (1 - f.a), g: f.g * f.a + b.g * (1 - f.a), b: f.b * f.a + b.b * (1 - f.a), a: 1 });
  const shown = (el) => {
    const cs = getComputedStyle(el);
    if (cs.display === "none" || cs.visibility === "hidden") return false;
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    for (let n = el; n; n = n.parentElement) if (n.hidden) return false;
    return true;
  };
"""

CONTRAST_JS = "() => {" + PARSE_JS + """
  const bgOf = (el) => {
    const stack = [];
    for (let n = el; n; n = n.parentElement) {
      const c = parse(getComputedStyle(n).backgroundColor);
      if (c && c.a > 0) { stack.push(c); if (c.a === 1) break; }
    }
    let base = { r: 255, g: 255, b: 255, a: 1 };
    for (let i = stack.length - 1; i >= 0; i--) base = over(stack[i], base);
    return base;
  };
  const out = [], seen = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let tn;
  while ((tn = walker.nextNode())) {
    const el = tn.parentElement;
    if (!tn.nodeValue.trim() || !el || ["SCRIPT", "STYLE", "NOSCRIPT", "OPTION"].includes(el.tagName) || !shown(el)) continue;
    const cs = getComputedStyle(el), fg = parse(cs.color), bg = bgOf(el);
    if (!fg) continue;
    const r = ratio(over(fg, bg), bg), px = parseFloat(cs.fontSize);
    const large = px >= 24 || (px >= 18.66 && parseInt(cs.fontWeight, 10) >= 700), need = large ? 3 : 4.5;
    const key = String(el.className || el.tagName) + "|" + cs.color + "|" + [bg.r, bg.g, bg.b].join(",");
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ cls: String(el.className || el.tagName).slice(0, 40), text: tn.nodeValue.trim().slice(0, 30), ratio: Math.round(r * 100) / 100, need,
      ok: r >= need });
  }
  return out;
}"""

BORDER_JS = "() => {" + PARSE_JS + """
  const bgOf = (el) => {
    for (let n = el.parentElement; n; n = n.parentElement) { const c = parse(getComputedStyle(n).backgroundColor); if (c && c.a === 1) return c; }
    return { r: 255, g: 255, b: 255, a: 1 };
  };
  const out = [], seen = new Set();
  const sel = "input:not([type=hidden]):not([type=radio]):not([type=checkbox]):not([type=file]), select, textarea, .btn";
  for (const el of document.querySelectorAll(sel)) {
    if (!shown(el)) continue;
    const cs = getComputedStyle(el), own = parse(cs.backgroundColor), outside = bgOf(el), bc = parse(cs.borderTopColor);
    const bg = own && own.a === 1 ? own : outside;
    const rb = parseFloat(cs.borderTopWidth) > 0 && bc ? Math.min(ratio(bc, outside), ratio(bc, bg)) : 0;
    const filled = own && own.a === 1 && ratio(own, outside) >= 3;
    const key = el.tagName + "." + el.className + "|" + cs.borderTopColor + "|" + cs.backgroundColor;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ el: el.tagName + "." + String(el.className), border: Math.round(rb * 100) / 100, ok: rb >= 3 || filled });
  }
  return out;
}"""

TARGET_JS = """(min) => {
  const out = [];
  const sel = "a[href], button, input:not([type=hidden]), select, textarea, summary, [tabindex='0']";
  for (const el of document.querySelectorAll(sel)) {
    const cs = getComputedStyle(el);
    if (cs.display === "none" || cs.visibility === "hidden" || el.classList.contains("skip")) continue;
    let hidden = false;
    for (let n = el; n; n = n.parentElement) if (n.hidden) hidden = true;
    const r = el.getBoundingClientRect();
    if (hidden || (r.width === 0 && r.height === 0)) continue;
    const inline = el.tagName === "A" && cs.display === "inline" && el.closest("p, li");  // WCAG 2.5.8: links inside running text are exempt
    let w = r.width, h = r.height;
    if ((el.type === "checkbox" || el.type === "radio") && el.labels && el.labels[0]) {  // the label is part of the target
      const lr = el.labels[0].getBoundingClientRect();
      w = Math.max(w, lr.width + r.width + 8);
      h = Math.max(h, lr.height);
    }
    if (!inline && (w < min || h < min)) {
      out.push({ el: el.tagName.toLowerCase() + (el.id ? "#" + el.id : ""), w: Math.round(w), h: Math.round(h), chrome: !!el.closest("header, footer") });
    }
  }
  return out;
}"""

STOP_JS = """() => {
  const e = document.activeElement;
  if (!e || e === document.body) return null;
  const cs = getComputedStyle(e), r = e.getBoundingClientRect();
  const label = e.getAttribute("aria-label") || (e.labels && e.labels[0] && e.labels[0].textContent.trim()) || e.textContent.trim().slice(0, 40) || e.id;
  return { tag: e.tagName, id: e.id, name: label.slice(0, 50), style: cs.outlineStyle, width: parseFloat(cs.outlineWidth), seen: r.width > 0 && r.height > 0 };
}"""

AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]
AXE_RUN_JS = """async (tags) => {
  const r = await axe.run(document, { runOnly: { type: "tag", values: tags } });
  return r.violations.map((v) => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.slice(0, 4).map((n) => n.target.join(" ")) }));
}"""
OVERFLOW_JS = """() => ({ scroll: document.documentElement.scrollWidth, inner: window.innerWidth })"""
MOTION_JS = """() => Array.from(document.querySelectorAll("*")).filter((e) => {
  const cs = getComputedStyle(e);
  return cs.transitionDuration.split(",").some((d) => parseFloat(d) > 0) || (cs.animationName !== "none" && parseFloat(cs.animationDuration) > 0);
}).length"""
STORAGE_JS = """async () => ({ local: localStorage.length, cookie: document.cookie, databases: (await indexedDB.databases()).length })"""


# ------------------------------------------------------------------ the loopback server and the browser
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def chrome_path() -> str | None:
    for candidate in (os.environ.get("GENOARCH_CHROME"), *(shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"))):
        if candidate:
            return candidate
    return None


@pytest.fixture(scope="module")
def base():
    handler = functools.partial(Quiet, directory=str(WEB))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{httpd.server_address[1]}"
        finally:
            httpd.shutdown()


@pytest.fixture(scope="module")
def browser():
    args = ["--disable-gpu", "--disable-dev-shm-usage", "--no-proxy-server", "--proxy-bypass-list=*"]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        args.append("--no-sandbox")  # Chrome refuses to start as root otherwise (a container, for instance)
    with sync_api.sync_playwright() as p:
        try:
            found = chrome_path()
            b = p.chromium.launch(executable_path=found, headless=True, args=args) if found else p.chromium.launch(headless=True, args=args)
        except Exception as exc:  # no browser installed: nothing to test here
            pytest.skip(f"no usable Chrome or Chromium: {str(exc)[:120]}")
        yield b
        b.close()


class Log:
    def __init__(self, page):
        self.requests, self.console, self.errors = [], [], []
        page.on("request", lambda r: self.requests.append(r.url))
        page.on("console", lambda m: self.console.append((m.type, m.text)))
        page.on("pageerror", lambda e: self.errors.append(str(e)))


@pytest.fixture
def open_page(browser, base):
    contexts = []

    def make(viewport=(1280, 900), reduced_motion=None, wait=True, route=None):
        ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, accept_downloads=True, reduced_motion=reduced_motion)
        ctx.set_default_timeout(WAIT)
        contexts.append(ctx)
        page = ctx.new_page()
        log = Log(page)
        if route:
            page.route("**/data/index.json.gz", route)
        page.goto(base + "/intake.html")
        if wait:
            ready(page)
        return page, log

    yield make
    for ctx in contexts:
        ctx.close()


# ------------------------------------------------------------------ small helpers
def ready(page):
    expect(page.locator("#data-line")).to_contain_text("HPO release", timeout=LOAD)


def txt(page, selector: str) -> str:
    return re.sub(r"\s+", " ", page.inner_text(selector)).strip()


def active(page) -> str:
    return page.evaluate("() => document.activeElement.id")


def verdict(page) -> str:
    return txt(page, "#triage-body .verdict-label")


def example(page, name: str):
    page.click(f'[data-example="{name}"]')
    if page.is_visible("#confirm-box"):
        page.click("#confirm-yes")
    expect(page.locator("#start-msg")).to_contain_text("Every value is invented.")


def attest(page, ticked=True):
    for i in (1, 2, 3):
        (page.check if ticked else page.uncheck)(f"#f-attest-{i}")


def download(page, tmp_path: Path, name: str) -> tuple[str, str]:
    with page.expect_download() as info:
        page.click("#btn-download", force=True)  # an aria-disabled button stays clickable by design, so the page can say why nothing happened
    target = tmp_path / name
    info.value.save_as(str(target))
    return info.value.suggested_filename, target.read_text()


def golden(name: str) -> str:
    return (FIX / f"golden_{name}.synthetic.json").read_text()


@pytest.fixture(scope="module")
def validator():
    return jsonschema.Draft202012Validator(json.loads((WEB / "data" / "case_intake.schema.json").read_text()))


def clean(log: Log):
    assert log.errors == []
    assert [c for c in log.console if c[0] in ("error", "warning")] == []


# ------------------------------------------------------------------ the page loads, and loads only from its own origin
def test_page_loads_with_same_origin_requests_only_and_no_errors(open_page, base):
    page, log = open_page()
    clean(log)
    assert [u for u in log.requests if not u.startswith((base, "blob:", "data:"))] == []
    paths = sorted({u[len(base):] for u in log.requests if u.startswith(base)})
    assert paths[0] == "/css/app.css" and "/intake.html" in paths and "/data/index.json.gz" in paths
    assert sorted(p for p in paths if p.startswith("/js/")) == ["/js/engine.js", "/js/intake.js", "/js/intake_rules.js"]
    assert all(p.endswith((".html", ".css", ".js", ".woff2", ".gz")) for p in paths), paths
    assert page.evaluate("() => document.forms.length") == 0
    assert page.evaluate("() => document.title") == "Case intake | Genoarch"
    assert page.evaluate("() => typeof window.GenoarchIntake") == "object"


def test_content_security_policy_is_enforced(open_page):
    page, log = open_page()
    refused = page.evaluate("""async () => {
      try { await fetch("https://example.invalid/x"); return "allowed"; } catch (e) { return "refused"; }
    }""")
    assert refused == "refused"  # connect-src 'self'
    violations = [text for kind, text in log.console if kind == "error"]
    assert violations and all("Content Security Policy" in text for text in violations) and log.errors == []  # the browser logs what it refused
    assert [u for u in log.requests if "example.invalid" in u] == []  # the request never left the page


# ------------------------------------------------------------------ the five screen states of the walkthrough
def test_state_empty(open_page):
    page, log = open_page()
    assert page.is_visible("h1") and txt(page, "h1") == "Case intake"
    assert verdict(page) == "Hold"
    assert "Analysis cannot start yet." in txt(page, "#triage-body") and "Data-use record (F1) is open" in txt(page, "#triage-body")
    assert page.get_attribute("#btn-download", "aria-disabled") == "true" and page.get_attribute("#btn-save", "aria-disabled") == "true"
    assert page.is_hidden("#error-summary") and page.is_hidden("#confirm-box") and page.is_hidden("#restore-box") and page.is_hidden("#index-error")
    assert [page.is_checked(f"#f-attest-{i}") for i in (1, 2, 3)] == [False, False, False]
    assert page.input_value("#f-case-ref") == "" and page.locator("#present-list li").count() == 0
    assert re.fullmatch(r"20\d\d|2100|", page.input_value("#f-intake-year"))
    assert txt(page, "#save-hint") == "Not ready yet: 1 problem to fix and the three statements to confirm. Select a button to see the list."
    assert page.locator("[data-example]").count() == 3
    clean(log)


def test_state_partial_then_ready_with_limits(open_page):
    page, log = open_page()
    page.click("#btn-make-ref")
    assert re.fullmatch(r"CASE-[BCDFGHJKLMNPQRSTVWXZ2-9]{4}-[BCDFGHJKLMNPQRSTVWXZ2-9]{4}", page.input_value("#f-case-ref"))
    page.fill("#f-present", "seiz")
    expect(page.locator("#present-results")).to_be_visible()
    assert page.locator("#present-results [role=option]").count() >= 2 and page.get_attribute("#f-present", "aria-expanded") == "true"
    page.keyboard.press("Enter")
    expect(page.locator("#present-list li")).to_have_count(1)
    assert txt(page, "#present-list li .i-name") == "Seizure" and "HP:0001250" in txt(page, "#present-list li")
    page.fill("#f-absent", "HP:0001627")
    expect(page.locator("#absent-results")).to_be_visible()
    page.keyboard.press("Enter")
    expect(page.locator("#absent-list li")).to_have_count(1)
    page.select_option("#f-onset-hpo", "HP:0003593")
    assert verdict(page) == "Hold"  # the data-use record (F1) is still "not known"
    page.select_option("#f-f1-gate", "OPEN")
    expect(page.locator("#triage-body .verdict-label")).to_have_text("Ready with limits")
    assert "limiting" in txt(page, "#triage-body .counts")
    assert page.get_attribute("#btn-download", "aria-disabled") == "true"  # the statements are still unticked
    assert "the three statements to confirm" in txt(page, "#save-hint")
    clean(log)


@pytest.mark.parametrize("bad", ["John Smith 1985", "jane.doe" + AT + "example.org", "+44 7700 900123", "1985-03-14", "123-45-6789", "MRN-0012345"])
def test_state_invalid_reference_is_refused_with_a_message_and_marked(open_page, bad):
    page, log = open_page()
    page.fill("#f-case-ref", bad)
    page.press("#f-case-ref", "Tab")
    message = txt(page, "#m-f-case-ref")
    assert message.startswith("Error:") and bad not in message  # the message never repeats what was typed
    assert page.get_attribute("#f-case-ref", "aria-invalid") == "true"
    assert "m-f-case-ref" in page.get_attribute("#f-case-ref", "aria-describedby")
    page.fill("#f-case-ref", "CASE-7K2M-9Q4X")
    expect(page.locator("#m-f-case-ref")).to_have_text("")
    assert page.get_attribute("#f-case-ref", "aria-invalid") in (None, "false")
    clean(log)


def test_state_invalid_reference_blocks_the_file_and_the_error_summary_leads_to_the_field(open_page):
    page, log = open_page()
    page.fill("#f-case-ref", "John Smith 1985")
    page.press("#f-case-ref", "Tab")
    page.click("#btn-download", force=True)
    expect(page.locator("#error-summary")).to_be_visible()
    assert active(page) == "error-summary"  # focus moves to the summary
    items = page.locator("#error-summary-list li").all_inner_texts()
    assert items and any("Case reference" in t for t in items)
    page.click("#error-summary-list li:first-child a")
    assert active(page) == "f-case-ref"
    assert page.evaluate("() => document.querySelector('a[href=\"#f-case-ref\"]') !== null")
    clean(log)


def test_state_blocked_by_a_missing_attestation(open_page):
    page, log = open_page()
    example(page, "complete")
    assert verdict(page) == "Ready" and txt(page, "#synthetic-note").startswith("SYNTHETIC - not real patient data.")
    page.click("#btn-download", force=True)
    expect(page.locator("#error-summary")).to_be_visible()
    assert page.locator("#error-summary-list li").all_inner_texts() == ["Statements to confirm: This needs your attestation in this session."]
    assert active(page) == "error-summary"
    page.click("#error-summary-list li:first-child a")
    assert active(page) in ("f-attest", "f-attest-1")
    page.check("#f-attest-1")
    page.check("#f-attest-2")
    assert page.get_attribute("#btn-download", "aria-disabled") == "true"  # two of three is not enough
    page.check("#f-attest-3")
    assert page.get_attribute("#btn-download", "aria-disabled") == "false" and txt(page, "#save-hint").startswith("Ready.")
    expect(page.locator("#error-summary")).to_be_hidden()
    page.uncheck("#f-attest-2")
    assert page.get_attribute("#btn-download", "aria-disabled") == "true"  # a statement can be withdrawn
    clean(log)


def test_state_complete_downloads_the_golden_file_which_validates_and_loads_back(open_page, tmp_path, validator):
    page, log = open_page()
    example(page, "complete")
    attest(page)
    name, text = download(page, tmp_path, "complete.json")
    assert name == "genoarch-case-intake_SYNTH-BASE-0001.json"
    assert text == golden("complete")  # byte for byte
    assert list(validator.iter_errors(json.loads(text))) == []
    assert txt(page, "#save-msg") == "Downloaded genoarch-case-intake_SYNTH-BASE-0001.json. Nothing was sent off your device."
    # the file loads back, and the statements are never part of a file
    attest(page, False)
    example(page, "incomplete")
    page.set_input_files("#load-file", str(tmp_path / "complete.json"))
    expect(page.locator("#start-msg")).to_contain_text("Loaded the case file: 5 present and 2 absent phenotypes")
    assert page.input_value("#f-case-ref") == "SYNTH-BASE-0001" and verdict(page) == "Ready"
    assert [page.is_checked(f"#f-attest-{i}") for i in (1, 2, 3)] == [False, False, False]
    assert "attest" not in text.lower() and "consent" not in text.lower()
    clean(log)


@pytest.mark.parametrize("name", ["incomplete", "hold"])
def test_the_other_examples_download_their_golden_files(open_page, tmp_path, validator, name):
    page, log = open_page()
    example(page, name)
    attest(page)
    file_name, text = download(page, tmp_path, f"{name}.json")
    assert text == golden(name) and list(validator.iter_errors(json.loads(text))) == []
    assert file_name == f"genoarch-case-intake_{json.loads(text)['case_intake']['f1_case_ref']}.json"
    assert verdict(page) == {"incomplete": "Ready with limits", "hold": "Hold"}[name]  # a Hold case can be saved: the hold is about analysis
    clean(log)


# ------------------------------------------------------------------ loading, restoring and replacing a case
def test_loading_files_good_and_bad_and_replacing_a_form(open_page, tmp_path):
    index = json.loads(gzip.open(WEB / "data" / "index.json.gz").read())
    alt_id, term = index["alt"][0]
    current = f"HP:{index['terms']['hp'][term]:07d}"
    base_file = json.loads(golden("complete"))

    def write(name: str, doc) -> str:
        path = tmp_path / name
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc))
        return str(path)

    def variant(**changes):
        doc = json.loads(json.dumps(base_file))
        for path, value in changes.items():
            node = doc
            parts = path.split("/")
            for part in parts[:-1]:
                node = node[part]
            node[parts[-1]] = value
        return doc

    page, log = open_page()
    page.set_input_files("#load-file", write("good.json", base_file))
    expect(page.locator("#start-msg")).to_contain_text("Loaded the case file: 5 present and 2 absent phenotypes, 1 variants, 2 earlier tests.")
    assert "confirm them again" in txt(page, "#start-msg")  # the statements of section 8 are not in a file
    assert page.input_value("#f-case-ref") == "SYNTH-BASE-0001" and page.locator("#present-list li").count() == 5
    refused = [
        ("not_json.json", "this is not json {", "This file is not JSON, so it was not loaded."),
        ("big.json", " " * 300_000 + "{}", "This file is too large to be a case file, so it was not loaded."),
        ("type.json", variant(file_type="something.else"), "Fields: File type."),
        ("version.json", variant(file_version="9.9"), "Fields: File version."),
        ("ref.json", variant(**{"case_intake/f1_case_ref": "John Smith 1985"}), "Fields: Case reference."),
        ("extra.json", variant(**{"case_intake/free_text": "x"}), "Fields: An unexpected field."),
        ("term.json", variant(**{"case_spec/present_phenotypes": ["not an id"]}), "Fields: Present phenotypes, item 1."),
        ("list.json", "[1, 2]", "not"),
    ]
    for name, content, expected in refused:
        page.set_input_files("#load-file", write(name, content))
        expect(page.locator("#start-msg")).to_contain_text(expected)
        assert page.input_value("#f-case-ref") == "SYNTH-BASE-0001" and page.locator("#present-list li").count() == 5, name  # the form is untouched
    for _, content, _ in refused:
        assert "John" not in txt(page, "#start-msg") and "Smith" not in txt(page, "#start-msg")
    # an alternative id in a file is replaced by its current id, and the person is told
    with_alt = [*base_file["case_spec"]["present_phenotypes"], f"HP:{alt_id:07d}"]
    page.set_input_files("#load-file", write("alt.json", variant(**{"case_spec/present_phenotypes": with_alt})))
    expect(page.locator("#start-msg")).to_contain_text(f"HP:{alt_id:07d} was replaced by its current id {current}.")
    assert page.locator("#present-list li").count() == 6
    # a bare S19 pair (no page envelope) loads too; a dirty form asks first and stays as it was when the answer is No
    bare = {"case_spec": base_file["case_spec"], "case_intake": base_file["case_intake"]}
    page.fill("#f-case-ref", "MY-CASE-1")
    page.set_input_files("#load-file", write("bare.json", bare))
    expect(page.locator("#confirm-box")).to_be_visible()
    assert txt(page, "#confirm-text") == "Replace what is in the form? The current entries are lost unless you downloaded or saved them."
    assert active(page) == "confirm-yes"
    page.click("#confirm-no")
    assert page.input_value("#f-case-ref") == "MY-CASE-1" and active(page) == "load-file" and page.is_hidden("#confirm-box")
    page.set_input_files("#load-file", write("bare.json", bare))
    page.click("#confirm-yes")
    expect(page.locator("#start-msg")).to_contain_text("Loaded the case file")
    assert page.input_value("#f-case-ref") == "SYNTH-BASE-0001"
    clean(log)


def test_save_in_this_browser_tab_restore_and_forget(open_page, tmp_path):
    page, log = open_page()
    example(page, "complete")
    assert page.is_hidden("#restore-box")
    page.click("#btn-save", force=True)
    expect(page.locator("#error-summary")).to_be_visible()  # blocked until the statements are ticked, like the download
    assert page.evaluate("() => sessionStorage.length") == 0
    attest(page)
    page.click("#btn-save", force=True)
    expect(page.locator("#save-msg")).to_contain_text("Saved in this browser tab")
    stored = page.evaluate("() => sessionStorage.getItem('genoarch.intake.case')")
    assert json.loads(stored)["file_type"] == "genoarch.case_intake" and "attest" not in stored.lower()
    assert page.evaluate("() => sessionStorage.length") == 1
    page.reload()
    ready(page)
    expect(page.locator("#restore-box")).to_be_visible()
    assert page.input_value("#f-case-ref") == "" and page.locator("#present-list li").count() == 0  # nothing comes back by itself
    page.click("#btn-restore")
    expect(page.locator("#f-case-ref")).to_have_value("SYNTH-BASE-0001")
    assert [page.is_checked(f"#f-attest-{i}") for i in (1, 2, 3)] == [False, False, False]
    assert verdict(page) == "Ready"
    page.click("#btn-forget")
    expect(page.locator("#restore-box")).to_be_hidden()
    assert page.evaluate("() => sessionStorage.length") == 0
    assert page.evaluate(STORAGE_JS) == {"local": 0, "cookie": "", "databases": 0}  # nothing else was ever written
    clean(log)


# ------------------------------------------------------------------ editing: phenotypes, variants, earlier tests, clearing
def test_paste_move_remove_and_the_focus_that_follows(open_page):
    page, log = open_page()
    page.click("#block-present summary")
    page.fill("#f-present-paste", "HP:0001250, HP:0001263 HP:0001252 HP:0000118 HP:9999999 HP:0003593 HP:1251 hello world HP:12345678")
    page.click("#present-paste-add")
    expect(page.locator("#paste-msg")).to_contain_text("Added 5 terms to the present list.")
    message = txt(page, "#paste-msg")
    for part in ("Not phenotype terms: HP:0003593.", "Not in this HPO release: HP:9999999.", "Not valid HPO ids: HP:12345678.",
                 "2 other words were ignored: free text is not read."):
        assert part in message
    assert "hello" not in message and "world" not in message  # free text is counted, never echoed
    assert [t.split("\n")[0] for t in page.locator("#present-list li").all_inner_texts()] == [
        "Seizure", "Global developmental delay", "Hypotonia", "Phenotypic abnormality", "Ataxia"]  # the short id HP:1251 is read as HP:0001251
    assert "top of the phenotype tree" in txt(page, "#m-f-present")
    page.fill("#f-present-paste", '{"present": ["HP:0001250"]}')
    page.click("#present-paste-add")
    assert txt(page, "#paste-msg") == "That looks like JSON, not a list of HPO ids. Use Load a case file to read a file."
    page.fill("#f-present-paste", "")
    page.click("#present-paste-add")
    assert txt(page, "#paste-msg") == "Enter at least one HPO id."
    page.click('#present-list li:nth-child(1) [data-act="move-term"]')
    assert page.locator("#present-list li").count() == 4 and page.locator("#absent-list li").count() == 1
    expect(page.locator("#status")).to_have_text("Moved Seizure to the absent list.")  # the live region is filled 30 ms after it is cleared
    assert page.evaluate("() => document.activeElement.textContent") == "Move to absent"  # focus stays in the list, on the next item
    page.click('#absent-list li:nth-child(1) [data-act="remove-term"]')
    assert page.locator("#absent-list li").count() == 0
    expect(page.locator("#status")).to_have_text("Removed Seizure from the absent list.")
    assert active(page) == "f-absent"  # the list is empty, so focus goes to the box that fills it
    page.fill("#f-present", "HP:0001263")
    expect(page.locator("#present-results")).to_be_visible()
    page.keyboard.press("Enter")
    assert "Already listed: HP:0001263." in txt(page, "#m-f-present") and active(page) == "f-present"
    page.fill("#f-present", "zzzzqq")
    expect(page.locator("#m-f-present")).to_contain_text("No HPO term matches that text.")
    assert page.is_hidden("#present-results")
    expect(page.locator("#status")).to_have_text("No suggestions.")
    clean(log)


def test_combobox_keyboard_and_roles(open_page):
    page, log = open_page()
    box = page.locator("#f-present")
    assert box.get_attribute("role") == "combobox" and box.get_attribute("aria-autocomplete") == "list" and box.get_attribute("aria-expanded") == "false"
    box.fill("seiz")
    expect(page.locator("#present-results")).to_be_visible()
    options = page.locator("#present-results [role=option]")
    assert options.count() >= 2 and page.get_attribute("#present-results", "role") == "listbox"
    page.keyboard.press("ArrowDown")  # the first option is active at once; the arrow moves to the second
    first, second = options.nth(0).inner_text().split("\n")[0], options.nth(1).inner_text().split("\n")[0]
    active_option = page.get_attribute("#f-present", "aria-activedescendant")
    assert active_option and page.get_attribute(f"#{active_option}", "aria-selected") == "true"
    page.keyboard.press("Enter")
    expect(page.locator("#present-list li")).to_have_count(1)
    assert txt(page, "#present-list li .i-name") == second and second != first
    box.fill("seiz")
    expect(page.locator("#present-results")).to_be_visible()
    page.keyboard.press("Escape")
    assert page.is_hidden("#present-results") and page.get_attribute("#f-present", "aria-expanded") == "false" and page.input_value("#f-present") == "seiz"
    clean(log)


def test_variants_earlier_tests_and_reported_variants(open_page):
    page, log = open_page()
    for value, outcome in (("chr1:g.100000001A>G", None), ("chr1:g.100000001A>G", "Error: That variant is already listed."),
                           ("banana", "Error: Use a single genomic change such as chr1:g.100000001A>G (chromosome, position, reference base, new base)."),
                           ("", "Error: Enter a genomic change first."), ("chrX:g.5000C>T", None)):
        page.fill("#f-variants", value)
        page.press("#f-variants", "Enter")
        assert txt(page, "#m-f-variants") == (outcome or "")
    assert page.locator("#variants-list li").count() == 2
    page.click("#f-add-test")
    assert page.locator("#tests-list .card").count() == 1 and page.input_value("#f-prior-tests-status") == "LISTED" and active(page) == "f-t-T01-method"
    page.select_option("#f-t-T01-method", "EXOME")
    page.select_option("#f-t-T01-result", "VUS_ONLY")
    page.fill("#f-t-T01-report-year", "20x8")
    page.press("#f-t-T01-report-year", "Tab")
    assert txt(page, "#m-f-t-T01-report-year") == "Error: Enter a four-digit year from 1990 to 2100, or leave it empty if not known."
    assert page.get_attribute("#f-t-T01-report-year", "aria-invalid") == "true"
    page.fill("#f-t-T01-report-year", "2018")
    expect(page.locator("#m-f-t-T01-report-year")).to_have_text("")
    page.select_option("#f-prior-tests-status", "NONE_DONE")  # contradicts the card above, so the select goes back
    assert page.input_value("#f-prior-tests-status") == "LISTED"
    assert txt(page, "#m-f-prior-tests-status") == "Error: Remove the listed tests first, or choose Listed below."
    page.click("#f-add-prior-variant", force=True)
    assert page.locator("#prior-variants-list .card").count() == 1 and active(page) == "f-pv-V01-test-id"
    page.fill("#f-pv-V01-gene", "QQQQ9")
    page.press("#f-pv-V01-gene", "Tab")
    assert txt(page, "#m-f-pv-V01-gene") == "Note: This is not in the gene list of this index. Check the spelling."
    page.fill("#f-pv-V01-gene", "amt")
    page.press("#f-pv-V01-gene", "Tab")
    expect(page.locator("#m-f-pv-V01-gene")).to_have_text("")
    page.fill("#f-pv-V01-hgvs-g", "bad")
    page.press("#f-pv-V01-hgvs-g", "Tab")
    assert txt(page, "#m-f-pv-V01-hgvs-g").startswith("Error: Use a single genomic change")
    page.fill("#f-pv-V01-hgvs-g", "")
    page.click("#rm-t-T01", force=True)  # the test cannot go while a reported variant belongs to it
    assert page.locator("#tests-list .card").count() == 1
    expect(page.locator("#status")).to_have_text("Reported variants V01 belong to this test. Remove or change them first.")
    page.click('#card-pv-V01 [data-act="remove-variant-card"]')
    assert page.locator("#prior-variants-list .card").count() == 0 and page.input_value("#f-prior-variants-status") == "UNKNOWN"
    assert active(page) == "f-add-prior-variant"
    page.click("#rm-t-T01", force=True)
    assert page.locator("#tests-list .card").count() == 0 and page.input_value("#f-prior-tests-status") == "UNKNOWN" and active(page) == "f-add-test"
    clean(log)


def test_clear_form_asks_first_and_escape_cancels(open_page):
    page, log = open_page()
    example(page, "incomplete")
    page.fill("#f-case-ref", "MY-CASE-1")
    page.click("#btn-clear")
    expect(page.locator("#confirm-box")).to_be_visible()
    assert txt(page, "#confirm-text") == "Clear the form? The current entries are lost unless you downloaded or saved them." and active(page) == "confirm-yes"
    page.keyboard.press("Escape")
    expect(page.locator("#confirm-box")).to_be_hidden()
    assert active(page) == "btn-clear" and page.input_value("#f-case-ref") == "MY-CASE-1"
    page.click("#btn-clear")
    page.click("#confirm-yes")
    assert page.input_value("#f-case-ref") == "" and page.locator("#present-list li").count() == 0 and txt(page, "#start-msg") == "The form was cleared."
    assert active(page) == "btn-clear" and verdict(page) == "Hold"
    clean(log)


def test_triage_go_to_buttons_move_focus_to_the_field(open_page):
    page, log = open_page()
    example(page, "incomplete")
    buttons = page.locator("#triage-body button[data-goto]")
    count = buttons.count()
    assert count >= 8
    for i in range(count):
        key = buttons.nth(i).get_attribute("data-goto")
        buttons.nth(i).click()
        want = page.evaluate("(k) => GenoarchIntake.fieldId(k)", {"tests": "prior_tests_status", "prior_variants": "prior_variants_status"}.get(key, key))
        got = active(page)
        assert got == want or page.evaluate("() => document.activeElement.tagName") == "H2", (key, want, got)  # a disabled field sends focus to its heading
        assert page.evaluate("() => !!document.activeElement.closest('#intake-form')")
    clean(log)


# ------------------------------------------------------------------ the HPO index fails and comes back
def test_the_index_failing_is_said_plainly_and_retry_recovers(open_page):
    mode = {"now": "404"}

    def route(r):
        if mode["now"] == "404":
            r.fulfill(status=404, body="no")
        elif mode["now"] == "abort":
            r.abort()
        elif mode["now"] == "garbage":
            r.fulfill(status=200, body=b"not gzip data", content_type="application/gzip")
        else:
            r.continue_()

    page, log = open_page(wait=False, route=route)
    expect(page.locator("#index-error")).to_be_visible(timeout=LOAD)
    assert "The HPO index could not be loaded (HTTP 404)." in txt(page, "#index-error")
    assert all(page.is_disabled(s) for s in ("#f-present", "#f-absent", "#f-present-paste", "#present-paste-add"))
    page.click('[data-example="complete"]')  # terms are in the form, but they cannot be checked against the index
    attest(page)
    page.click("#btn-download", force=True)
    expect(page.locator("#error-summary")).to_be_visible()
    assert any("HPO" in t for t in page.locator("#error-summary-list li").all_inner_texts())
    page.click("#error-summary-list li:first-child a")
    assert page.evaluate("() => document.activeElement.tagName") == "H2"  # the field is disabled, so focus goes to its section heading
    mode["now"] = "abort"
    page.click("#btn-retry-index")
    expect(page.locator("#index-error-text")).to_contain_text("Check the network connection and reload the page.")
    mode["now"] = "garbage"
    page.click("#btn-retry-index")
    expect(page.locator("#index-error-text")).to_contain_text("could not be read")
    assert "Detail:" not in txt(page, "#index-error")  # no raw error text is shown
    mode["now"] = "ok"
    page.click("#btn-retry-index")
    ready(page)
    expect(page.locator("#index-error")).to_be_hidden()
    assert page.is_enabled("#f-present") and page.is_enabled("#f-absent")
    assert [t.split("\n")[0] for t in page.locator("#present-list li").all_inner_texts()][:2] == ["Seizure", "Global developmental delay"]  # names appear now
    page.click("#btn-download", force=True)
    expect(page.locator("#error-summary")).to_be_hidden()  # the download is possible again
    assert [c for c in log.console if c[0] == "warning"] == [] and log.errors == []


# ------------------------------------------------------------------ measurements on the rendered page
def rendered_checks(page, min_target: int):
    contrast = page.evaluate(CONTRAST_JS)
    assert len(contrast) > 20
    assert [c for c in contrast if not c["ok"]] == []
    borders = page.evaluate(BORDER_JS)
    assert len(borders) > 5 and [b for b in borders if not b["ok"]] == []
    assert page.evaluate(TARGET_JS, 24) == []  # WCAG 2.5.8 (AA)
    small = [t for t in page.evaluate(TARGET_JS, min_target) if not t["chrome"]]
    assert small == [], small  # the page's own controls (the shared header and footer are the analysis page's)


def test_rendered_contrast_borders_and_targets_in_every_state(open_page):
    page, log = open_page()
    rendered_checks(page, 24)  # empty
    example(page, "hold")
    attest(page)
    page.click("#btn-download", force=True)  # the Hold verdict, plus the download
    page.fill("#f-case-ref", "John Smith 1985")
    page.press("#f-case-ref", "Tab")
    page.fill("#f-intake-year", "20")
    page.press("#f-intake-year", "Tab")
    page.click("#btn-download", force=True)
    expect(page.locator("#error-summary")).to_be_visible()
    rendered_checks(page, 24)  # Hold, the error summary and invalid fields
    example(page, "incomplete")
    page.click("#f-add-test", force=True)
    rendered_checks(page, 24)  # Ready with limits, cards and the full triage list
    example(page, "complete")
    page.fill("#f-case-ref", "MY-CASE-1")  # an edited form asks before it is cleared
    page.click("#btn-clear")
    assert page.is_visible("#confirm-box")
    rendered_checks(page, 24)  # the confirmation box
    clean(log)


@pytest.mark.parametrize("size,min_target", [((320, 640), 44), ((390, 844), 44), ((768, 1024), 44), ((1100, 800), 24), ((1920, 1080), 24)])
def test_reflow_without_horizontal_scroll_and_targets_by_width(open_page, tmp_path, size, min_target):
    page, log = open_page(viewport=size, reduced_motion="reduce")
    page.set_input_files("#load-file", str(FIX / "golden_complete.synthetic.json"))
    expect(page.locator("#start-msg")).to_contain_text("Loaded the case file")
    page.click("#f-add-test", force=True)
    box = page.evaluate(OVERFLOW_JS)
    assert box["scroll"] <= box["inner"], box  # WCAG 1.4.10: no two-dimensional scrolling down to 320 CSS pixels
    assert page.evaluate(MOTION_JS) == 0  # reduced motion: nothing moves
    assert page.evaluate(TARGET_JS, 24) == []
    small = [t for t in page.evaluate(TARGET_JS, min_target) if not t["chrome"]]
    assert small == [], small
    assert [c for c in page.evaluate(CONTRAST_JS) if not c["ok"]] == []
    verdict_brief = page.is_visible("#verdict-brief")
    assert verdict_brief == (size[0] < 1101)  # the one-line verdict near the top shows when the panel is below the form
    clean(log)


def test_keyboard_only_every_stop_has_a_visible_ring_and_nothing_traps(open_page):
    page, log = open_page()
    page.set_input_files("#load-file", str(FIX / "golden_incomplete.synthetic.json"))
    expect(page.locator("#start-msg")).to_contain_text("Loaded the case file")
    page.evaluate("() => { document.activeElement.blur(); window.scrollTo(0, 0); }")
    stops = []
    for _ in range(600):
        page.keyboard.press("Tab")
        info = page.evaluate(STOP_JS)
        if info is None:
            break
        stops.append(info)
    assert stops[0]["name"] == "Skip to content" and len(stops) > 80
    assert stops[-1]["tag"] == "A" and stops[-1]["name"] == "Data card"  # the last footer link of the shared chrome
    assert [s for s in stops if s["style"] == "none" or s["width"] < 2 or not s["seen"]] == []  # a ring of at least 2 px, on a box that is shown
    names = [s["id"] or s["name"] for s in stops]
    assert len(names) == len(set(names)), sorted({n for n in names if names.count(n) > 1})  # no stop twice: no keyboard trap
    page.focus("#f-parental-consanguinity-yes")
    page.keyboard.press("ArrowRight")
    assert page.is_checked("#f-parental-consanguinity-no")  # arrow keys move inside a radio group
    clean(log)


def test_accessible_names_roles_and_landmarks(open_page):
    page, log = open_page()
    by_role = page.get_by_role
    assert by_role("heading", level=1).count() == 1 and by_role("heading", level=1).inner_text() == "Case intake"
    assert [n.get_attribute("aria-label") for n in page.locator("nav").all()] == ["Main", "On this page"]
    assert by_role("main").count() == 1 and by_role("banner").count() == 1 and by_role("contentinfo").count() == 1
    assert by_role("textbox", name="Case reference", exact=True).count() == 1
    assert by_role("combobox", name="Add a phenotype that is present", exact=True).count() == 1
    assert by_role("combobox", name="Add a phenotype that was looked for and is absent", exact=True).count() == 1
    assert by_role("combobox", name="Age of onset", exact=True).count() == 1  # a select
    assert by_role("checkbox").count() == 3 and by_role("checkbox", name=re.compile("^I (have not entered|am authorised|understand)")).count() == 3
    assert by_role("group", name="Parents related by blood").count() == 1
    assert by_role("button", name="Download the case file", exact=True).count() == 1
    assert by_role("button", name="Save in this browser tab", exact=True).count() == 1
    assert by_role("link", name="Skip to content").count() == 1
    unnamed = page.evaluate("""() => Array.from(document.querySelectorAll("input:not([type=hidden]), select, textarea, button")).filter((e) => {
      const named = e.getAttribute("aria-label") || e.getAttribute("aria-labelledby") || (e.labels && e.labels.length)
        || (e.tagName === "BUTTON" && e.textContent.trim());
      return !named;
    }).map((e) => e.tagName + "#" + e.id)""")
    assert unnamed == []
    snapshot = page.locator("#s-pheno").aria_snapshot()
    assert "combobox" in snapshot and "Phenotypes" in snapshot
    clean(log)


@pytest.fixture(scope="module")
def axe_source():
    path = os.environ.get("GENOARCH_AXE_JS")
    if not path or not Path(path).is_file():
        pytest.skip("set GENOARCH_AXE_JS to a local copy of axe.min.js (axe-core, MPL-2.0, not part of this repository) to run the axe-core check")
    return Path(path).read_text()


@pytest.mark.parametrize("size", [(1280, 900), (390, 844)])
def test_axe_core_reports_no_violations_in_six_states(open_page, axe_source, size):
    """axe-core is an independent rule set (WCAG 2.0 to 2.2 A and AA, plus best practice); it runs through the debugger protocol, which the page CSP allows."""
    page, log = open_page(viewport=size)

    def violations(label: str):
        page.wait_for_timeout(300)  # the completeness panel re-renders 180 ms after the last edit
        page.evaluate(axe_source)
        found = page.evaluate(AXE_RUN_JS, AXE_TAGS)
        assert found == [], (label, found)

    violations("empty")
    example(page, "incomplete")
    page.click("#f-add-test", force=True)
    page.click("#f-add-prior-variant", force=True)
    violations("incomplete example with a test card and a reported variant card")
    page.fill("#f-case-ref", "John Smith 1985")
    page.press("#f-case-ref", "Tab")
    page.click("#btn-download", force=True)
    expect(page.locator("#error-summary")).to_be_visible()
    violations("invalid reference with the error summary")
    page.fill("#f-case-ref", "CASE-7K2M-9Q4X")
    attest(page)
    violations("statements ticked")
    page.fill("#f-present", "seiz")
    expect(page.locator("#present-results")).to_be_visible()
    violations("phenotype suggestions open")
    page.keyboard.press("Escape")
    example(page, "hold")
    violations("hold example")
    clean(log)
