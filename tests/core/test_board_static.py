"""Static checks for the case board preview (IMP35, spec SI1): no network, no stored key, no credential or proxy host in web/, contrast computed from the stylesheet,
wording, the register copied word for word, the status rules and the build.

The page is a release-R1 preview that connects to nothing and shows a SYNTHETIC case. These tests read files only; they start no browser and no server.
The Node and jsdom tests of the same page are run by tests/js/test_board.py.
"""
# ruff: noqa: E501  (long regular expressions, wording lists and docstring lines read better on one line, as in tests/core/test_modelhub_static.py)
from __future__ import annotations

import csv
import hashlib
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
BOARD_HTML = WEB / "board.html"
BOARD_JS = WEB / "js" / "board.js"
BOARD_DATA_JS = WEB / "js" / "board_data.js"
BOARD_CSS = WEB / "css" / "board.css"
REGISTER = ROOT / "docs" / "impl" / "IMP35" / "SI1_message_register.snapshot.tsv"
# The planning folder is not part of the repository. Set GENOARCH_PLANNING_DIR to the folder that holds stages/ to compare the in-repo copy with the planned register.
PLANNING_DIR = os.environ.get("GENOARCH_PLANNING_DIR", "")
PLANNED_REGISTER = Path(PLANNING_DIR) / "stages" / "SI1_message_register.tsv" if PLANNING_DIR else None
BOARD_FILES = [BOARD_HTML, BOARD_JS, BOARD_DATA_JS, BOARD_CSS]
NEW_FILES = BOARD_FILES + [ROOT / "tests" / "js" / n for n in ("make_board_data.py", "board_check.mjs", "board_dom_check.mjs", "test_board.py")] + [REGISTER] + sorted(
    (ROOT / "docs" / "impl" / "IMP35").glob("*.md"))
NO_TEXT = "[NO EXACT TEXT IN SPEC]"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


static = _load(ROOT / "tests" / "core" / "test_web_static.py", "_imp35_web_static_helpers")
generator = _load(ROOT / "tests" / "js" / "make_board_data.py", "_imp35_make_board_data")


def embedded_data() -> dict:
    body = BOARD_DATA_JS.read_text(encoding="utf-8")
    start = body.index("root.GenoarchBoardData = ") + len("root.GenoarchBoardData = ")
    end = body.index(";\n  if (typeof module")
    return json.loads(body[start:end].replace("<\\/", "</"))


def register_rows() -> list[list[str]]:
    return [r for r in csv.reader(REGISTER.read_text(encoding="utf-8").splitlines(), delimiter="\t")][1:]


# ------------------------------------------------------------------ the data file is the generator's output
def test_committed_data_file_equals_the_generator_output(tmp_path):
    generator.main(tmp_path)
    assert (tmp_path / "web" / "js" / "board_data.js").read_bytes() == BOARD_DATA_JS.read_bytes()


def test_the_embedded_data_is_what_the_generator_builds():
    assert embedded_data() == json.loads(json.dumps(generator.build()))


def test_the_data_file_is_ascii_and_has_no_script_closing_sequence_inside_the_data():
    raw = BOARD_DATA_JS.read_bytes()
    assert raw.isascii()
    assert b"</script" not in raw.lower()


# ------------------------------------------------------------------ the register, copied word for word
def test_the_register_snapshot_has_174_rows_150_with_text_and_24_without():
    rows = register_rows()
    assert len(rows) == 174
    assert sum(1 for r in rows if r[3] != NO_TEXT) == 150
    assert sum(1 for r in rows if r[3] == NO_TEXT) == 24
    assert len({r[0] for r in rows}) == 174


def test_the_page_data_has_every_register_row_with_its_text_unchanged_and_invents_none():
    data = embedded_data()
    rows = register_rows()
    assert [m["id"] for m in data["messages"]] == [r[0] for r in rows]
    for m, r in zip(data["messages"], rows):
        assert m["text"] == ("" if r[3] == NO_TEXT else r[3]), r[0]
        assert (m["code"], m["trigger"], m["step"], m["audience"], m["spec"]) == (r[2], r[4], r[5], r[6], r[1]), r[0]
        if r[3] == NO_TEXT:
            assert m["status"] == "NO_TEXT"
    assert data["register"]["source_digest"] == hashlib.sha256(REGISTER.read_bytes()).hexdigest()


def test_the_snapshot_equals_the_planning_copy_when_that_is_present():
    if PLANNED_REGISTER is None or not PLANNED_REGISTER.is_file():
        pytest.skip("GENOARCH_PLANNING_DIR is not set, or the planned register is not in it (stages/SI1_message_register.tsv)")
    assert PLANNED_REGISTER.read_bytes() == REGISTER.read_bytes()


def test_the_statuses_follow_their_rules_and_the_counts_are_the_ones_the_page_prints():
    data = embedded_data()
    app = (WEB / "js" / "app.js").read_text(encoding="utf-8")
    by: dict[str, list[str]] = {}
    for m in data["messages"]:
        by.setdefault(m["status"], []).append(m["id"])
        if m["spec"].startswith("repo web/js/app.js"):
            frags = [f.strip() for f in re.split(r"\{[^{}]*\}", m["text"]) if len(f.strip()) >= 6]
            assert m["status"] == ("LIVE" if all(f in app for f in frags) else "CHANGED"), m["id"]
        else:
            assert m["status"] not in ("LIVE", "CHANGED"), m["id"]
    assert {k: len(v) for k, v in by.items()} == data["register"]["by_status"]
    assert sum(len(v) for v in by.values()) == 174
    assert sorted(by["HELD"]) == sorted(generator.HELD)


# ------------------------------------------------------------------ no network, no stored key
def test_page_loads_nothing_from_other_hosts_and_has_a_strict_policy():
    page = static.parse(BOARD_HTML)
    assert static.remote_resources(page) == []
    assert sorted(src for tag, attr, src in page.resources if tag == "script") == ["js/board.js", "js/board_data.js"]
    html = BOARD_HTML.read_text(encoding="utf-8")
    csp = re.search(r'http-equiv="Content-Security-Policy"\s+content="([^"]+)"', html)
    assert csp, "the page declares a policy"
    rules = {r.split()[0]: r.split()[1:] for r in csp.group(1).split(";") if r.strip()}
    assert rules["default-src"] == ["'none'"]
    assert rules["connect-src"] == ["'none'"]
    assert rules["script-src"] == ["'self'"]
    assert rules["style-src"] == ["'self'"]
    assert rules["form-action"] == ["'none'"]
    assert rules["base-uri"] == ["'none'"]
    assert "unsafe-inline" not in csp.group(1) and "unsafe-eval" not in csp.group(1)
    assert 'name="referrer" content="no-referrer"' in html
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html, re.IGNORECASE), "no inline script"
    assert " style=" not in html and "<style" not in html, "no inline style"
    assert not re.search(r"\son[a-z]+\s*=", html), "no inline event handler"
    assert not re.search(r"<(?:form|iframe|object|embed|img|video|audio)\b", html, re.IGNORECASE)


BANNED_IN_SCRIPT = [r"\bfetch\s*\(", r"\.setItem\s*\(", r"\.removeItem\s*\(", r"document\s*\.\s*cookie", r"\bhistory\s*\.\s*(?:pushState|replaceState|back|forward|go|state|length)\b", r"\bconsole\s*\.", r"\bindexedDB\b", r"\bpostMessage\s*\(",
                    r"\bsessionStorage\b", r"\blocalStorage\b", r"\binnerHTML\b", r"\bouterHTML\s*=", r"\binsertAdjacentHTML\b", r"document\s*\.\s*write", r"\beval\s*\(",
                    r"new\s+Function\b", r"setAttribute\(\s*[\"']style[\"']", r"location\s*\.\s*(?:hash|search|href)\s*=", r"\bwindow\.open\b", r"\.submit\s*\(\s*\)",
                    r"\bnavigator\s*\.\s*(?:sendBeacon|storage|clipboard)\b", r"\bnew\s+Image\b", r"\bnew\s+Worker\b", r"\bserviceWorker\b", r"\bsetTimeout\b", r"\bsetInterval\b",
                    r"\bDate\b", r"Math\.random", r"\bcaches\s*\.", r"\bimportScripts\b", r"\bXMLHttpRequest\b", r"\bWebSocket\b", r"\bEventSource\b"]


def test_page_script_has_no_network_api_no_storage_no_timer_no_clock_and_no_console():
    js = BOARD_JS.read_text(encoding="utf-8")
    assert static.script_problems(js) == []
    found = [rx for rx in BANNED_IN_SCRIPT if re.search(rx, js)]
    assert found == []
    for path in (BOARD_HTML, BOARD_JS, BOARD_DATA_JS):  # the repository-wide storage rule (tests/docs_user, F15) lists exactly two scripts that may touch storage
        assert not re.search(r"\b(sessionStorage|localStorage|indexedDB|document\.cookie|navigator\.storage|caches\.(?:open|match))\b", path.read_text(encoding="utf-8")), path.name


def test_page_script_writes_text_only_through_text_nodes_and_text_content():
    js = BOARD_JS.read_text(encoding="utf-8")
    assert "createTextNode" in js and "textContent" in js
    assert not re.search(r"\.(?:innerHTML|outerHTML)\b", js)
    assert len(re.findall(r"createElement\(", js)) >= 2


# ------------------------------------------------------------------ credentials, addresses and proxy hosts in what this work adds
FRAG = {
    "hf": "h" + "f_", "gh": "g" + "hp_", "pat": "github" + "_pat_", "sk": "s" + "k-", "ai": "AI" + "za", "akia": "AK" + "IA", "bearer": "Bearer" + " ",
}
CRED_PATTERNS = {
    "huggingface token": re.compile(FRAG["hf"] + r"[A-Za-z0-9]{20,}"),
    "github token": re.compile(r"\b(?:" + FRAG["gh"] + "|gh" + r"[ousr]_)[A-Za-z0-9]{20,}"),
    "github fine-grained token": re.compile(FRAG["pat"] + r"[A-Za-z0-9_]{20,}"),
    "secret key": re.compile(r"\b" + FRAG["sk"] + r"[A-Za-z0-9_-]{20,}"),
    "google api key": re.compile(FRAG["ai"] + r"[A-Za-z0-9_-]{30,}"),
    "cloud access key id": re.compile(r"\b" + FRAG["akia"] + r"[A-Z0-9]{16}\b"),
    "bearer header": re.compile(FRAG["bearer"] + r"[A-Za-z0-9._~+/-]{16,}"),
    "private key block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "email address": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
    "key-like assignment": re.compile(r"""(?i)\b(?:api[_-]?key|secret|token|passwd|password)\b["']?\s*[:=]\s*["'][A-Za-z0-9_\-]{20,}["']"""),
    "library proxy host": re.compile(r"(?i)\b[a-z0-9.-]*(?:ezproxy|libproxy|oclc\.org|idm\.oclc|proxy\.library|\.proxy\.)[a-z0-9./-]*"),
    "session id parameter": re.compile(r"(?i)[?&;](?:sid|sessionid|jsessionid|phpsessid|sesskey|ticket)="),
}


def scan_text(text: str) -> list[str]:
    return [name for name, rx in CRED_PATTERNS.items() if rx.search(text)]


def test_the_scanner_finds_constructed_credentials_and_proxy_hosts_and_passes_ordinary_text():
    positives = [FRAG["hf"] + "a" * 30, FRAG["gh"] + "B" * 30, FRAG["pat"] + "C1" * 15, FRAG["sk"] + "d" * 30, FRAG["ai"] + "E" * 35, FRAG["akia"] + "ABCDEFGH12345678",
                 FRAG["bearer"] + "abcdefgh12345678", "-----BEGIN " + "RSA PRIVATE KEY-----", "someone" + "@" + "example.org", 'api_key = "' + "z" * 24 + '"',
                 "https://library." + "ezproxy" + ".example/login", "https://host.example/path?" + "sid" + "=123"]
    for text in positives:
        assert scan_text(text), text
    for text in ["EXAMPLE-NOT-A-KEY", "Bearer of bad news", "no address here", "token limit 5000", "Add your own AlphaGenome key in Settings."]:
        assert scan_text(text) == [], text


def test_no_file_this_work_adds_holds_a_credential_an_email_address_or_a_proxy_host():
    problems = {}
    for path in NEW_FILES:
        assert path.is_file(), path
        hits = scan_text(path.read_text(encoding="utf-8", errors="replace"))
        if hits:
            problems[str(path.relative_to(ROOT))] = hits
    assert problems == {}


def test_no_file_this_work_adds_names_an_absolute_workspace_path():
    # The planning folder and the sandbox lie outside the repository, so no fixed path to them may enter it. The jsdom default prefixes that the sibling
    # tests already use (see tests/js/conftest.py) are the only paths that may stay; the planning folder is read from GENOARCH_PLANNING_DIR instead.
    allowed = ("/tmp/" + "imp08_jsdom", "/tmp/" + "genoarch_jsdom")
    rx = re.compile("/ho" + "me/|/ro" + "ot/|/Us" + "ers/|/ses" + "sions/|/m" + "nt/|/t" + "mp/|/v" + "ar/|[A-Za-z]:\\\\")
    problems = {}
    for path in NEW_FILES:
        text = path.read_text(encoding="utf-8", errors="replace")
        for fixed in allowed:
            text = text.replace(fixed, "")
        hits = sorted(set(m.group(0) for m in rx.finditer(text)))
        if hits:
            problems[str(path.relative_to(ROOT))] = hits
    assert problems == {}


def test_no_page_file_names_an_http_address_except_the_svg_namespace_of_the_inline_icon():
    for path in BOARD_FILES:
        text = path.read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
        assert not re.search(r"https?://", text), path.name


# ------------------------------------------------------------------ links stay on this site and point at files that exist
def test_every_link_of_the_page_and_of_its_cards_goes_to_a_page_of_this_site_that_exists():
    page = static.parse(BOARD_HTML)
    targets = [a for a in page.anchors if not a.startswith("#")]
    data = embedded_data()
    for card in data["cards"]:
        for action in card["parts"].get("actions", []):
            if action["kind"] == "link":
                targets.append(action["href"])
    assert len(targets) >= 8
    index = (WEB / "index.html").read_text(encoding="utf-8")
    for t in targets:
        name, _, frag = t.partition("#")
        assert re.fullmatch(r"[a-z]+\.html", name), t
        assert (WEB / name).is_file(), t
        if frag:
            assert f'data-route="{frag}"' in index, t


def test_the_main_page_has_one_new_line_that_links_to_the_board_after_the_models_link():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert html.count('href="board.html"') == 1
    assert '      <a href="models.html">Models and services</a>\n      <a href="board.html">Case board</a>\n' in html


# ------------------------------------------------------------------ contrast (WCAG 2.x), computed from the stylesheet
SURFACES = ("bg", "surface", "accent-tint", "warn-tint")


def css_text() -> str:
    return re.sub(r"/\*.*?\*/", "", BOARD_CSS.read_text(encoding="utf-8"), flags=re.S)


def tokens() -> dict[str, str]:
    block = re.search(r"\.bd-page\s*\{(.*?)\}", css_text(), re.S).group(1)
    return dict(re.findall(r"--bd-([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;", block))


def luminance(hex_colour: str) -> float:
    rgb = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def rules() -> list[tuple[str, dict[str, str]]]:
    out = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css_text()):
        decls = {k.strip(): v.strip() for k, v in re.findall(r"([a-z-]+)\s*:\s*([^;]+);?", body)}
        out.append((sel.strip(), decls))
    return out


def token_of(value: str) -> str | None:
    m = re.search(r"var\(--bd-([a-z0-9-]+)\)", value)
    return m.group(1) if m else None


def test_the_contrast_function_is_correct_on_known_pairs():
    assert round(ratio("#000000", "#ffffff"), 2) == 21.0
    assert round(ratio("#777777", "#ffffff"), 2) == 4.48
    assert ratio("#ffffff", "#ffffff") == 1.0


def test_the_colour_tokens_are_the_eleven_this_test_measures_and_the_page_uses_no_other_colour():
    assert set(tokens()) == {"bg", "surface", "ink", "ink-2", "ink-3", "rule", "rule-strong", "accent", "accent-tint", "warn", "warn-tint"}
    body = css_text().split("}", 1)[1]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", body), "a colour outside the token block"
    assert not re.search(r"\b(?:rgb|rgba|hsl|hsla)\(", css_text())


def test_every_text_colour_in_the_stylesheet_has_at_least_4_5_to_1_on_the_ground_it_sits_on():
    t = tokens()
    checked = 0
    for sel, decls in rules():
        fg = token_of(decls.get("color", ""))
        if not fg or sel.startswith("@"):
            continue
        bg = token_of(decls.get("background", decls.get("background-color", "")))
        grounds = (bg,) if bg else SURFACES  # a rule that sets no ground may sit on any of the four, so all four are measured
        for ground in grounds:
            checked += 1
            assert ratio(t[fg], t[ground]) >= 4.5, f"{sel}: {fg} on {ground} is {ratio(t[fg], t[ground]):.2f}"
    assert checked >= 40


def test_every_card_state_label_colour_has_at_least_4_5_to_1_on_the_card_ground():
    t = tokens()
    seen = 0
    for sel, decls in rules():
        m = re.fullmatch(r'\.bd-card\[data-state="([a-z_]+)"\] \.bd-state', sel)
        if m:
            seen += 1
            ground = "surface" if m.group(1) == "superseded" else "bg"
            assert ratio(t[token_of(decls["color"])], t[ground]) >= 4.5, sel
    assert seen == 7  # the answered state keeps the base label colour, ink


def test_borders_and_the_focus_ring_have_at_least_3_to_1_on_both_grounds_except_hairline_rules():
    t = tokens()
    used = set()
    for sel, decls in rules():
        for prop, value in decls.items():
            if prop.startswith("border") or prop.startswith("outline"):
                tok = token_of(value)
                if tok and tok != "rule":  # --bd-rule is the decorative hairline under headings and between table rows
                    used.add(tok)
    assert {"accent", "warn", "ink-3", "rule-strong"} <= used
    for tok in used:
        for ground in ("bg", "surface"):
            assert ratio(t[tok], t[ground]) >= 3.0, f"{tok} on {ground} is {ratio(t[tok], t[ground]):.2f}"


def test_the_stylesheet_declares_the_access_blocks_and_no_animation():
    css = css_text()
    assert "prefers-reduced-motion" in css and "forced-colors" in css and ":focus-visible" in css and "@media print" in css
    assert not re.search(r"outline\s*:\s*(?:none|0)", css)
    assert "outline: 2px solid var(--bd-accent)" in css
    assert "animation" not in css.replace("animation: none", "") and "transition" not in css.replace("transition: none", "")
    assert "url(" not in css and "@import" not in css
    assert re.search(r"min-height:\s*28px", css) and re.search(r"max-width:\s*860px\)\s*\{[^@]*min-height:\s*44px", css)


def test_each_of_the_eight_states_has_its_own_border_rule_and_a_label_in_words():
    css = css_text()
    states = [s["id"] for s in embedded_data()["states"]]
    for s in states:
        assert re.search(rf'\.bd-card\[data-state="{s}"\]\s*\{{[^}}]*border', css), s
    styles = {re.search(rf'\.bd-card\[data-state="{s}"\]\s*\{{([^}}]*)\}}', css).group(1).split("border:")[1].split(";")[0].strip().rsplit(" ", 1)[0] for s in states if s != "superseded"}
    assert len(styles) >= 5  # dotted, solid 2px, solid 1px, dashed 1px, double 3px: the border is a second cue beside the word
    for c in embedded_data()["cards"]:
        assert c["label"].strip(), c["id"]


# ------------------------------------------------------------------ wording
NEGATORS = re.compile(r"(?i)\b(?:no|not|never|nothing|none|cannot|can't|without|nor|neither|does not|do not|is not|are not|was not|were not|isn't|aren't)\b")
RISKY = [r"validated", r"accurate", r"clinical[- ]grade", r"ai-powered", r"likely pathogenic", r"\bpositive\b", r"\bnegative\b", r"ruled out", r"\bhealthy\b", r"\bdose\b", r"\btherapy\b",
         r"\btreatment\b", r"diagnos\w+", r"clinical (?:use|decisions?|practice|care|validity|utility)", r"medical (?:advice|decisions?)", r"\breliable\b", r"\bproven\b", r"\bcure\b",
         r"prescri\w+"]


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def risky_unnegated(text: str) -> list[tuple[str, str]]:
    return [(rx, s) for s in sentences(text) for rx in RISKY if re.search(rx, s, re.I) and not NEGATORS.search(s)]


def page_owned_strings(data: dict) -> list[str]:
    out = [v["text"] for v in data["page"].values()]
    for r in data["not_connected"]:
        out += [r["item"], r["detail"]]
    for r in data["summary"]:
        out += [r["label"], r["text"]]
    out += [data["run_controls"]["hint"]["text"], data["run_controls"]["announce"], data["state_note"], data["roadmap"]["caveat"]]
    for s in data["states"]:
        out += s["labels"] + [s["from"], s["shows"], s["border"]]
    for s in data["statuses"]:
        out += [s["label"], s["meaning"]]
    for c in data["cards"]:
        out += [c["heading"], c["label"], c["where"]["text"]]
        for blocks in c["parts"].values():
            out += [b["text"] for b in blocks if "text" in b] + [b["label"] for b in blocks if "label" in b]
    out += [m["status_reason"] for m in data["messages"]]
    return out


def test_the_wording_check_catches_constructed_claims_and_passes_denials():
    assert risky_unnegated("This model is clinically validated and accurate.")
    assert risky_unnegated("A positive result means the variant is likely pathogenic.")
    assert risky_unnegated("Use it for diagnosis of your patient.")
    assert not risky_unnegated("Research use only. Not a medical device. Not for diagnosis.")
    assert not risky_unnegated("No class was issued, and that is a result.")


def test_risky_wording_appears_only_in_sentences_that_deny_or_forbid_it():
    bad = [f"{rx}: {s[:120]}" for text in page_owned_strings(embedded_data()) for rx, s in risky_unnegated(text)]
    assert bad == [], "\n".join(bad)


def test_the_research_use_only_line_and_the_footer_are_exact():
    data = embedded_data()
    assert data["page"]["ruo"]["text"] == "Research use only. Not a medical device. Not for diagnosis."
    html = BOARD_HTML.read_text(encoding="utf-8")
    assert '<p class="ruo-footer">Research use only. Not a medical device. Not for diagnosis.</p>' in html
    assert '<p class="meta">Preview. Connected to nothing.</p>' in html


def test_the_page_says_what_is_not_connected_and_never_claims_a_running_connection():
    data = embedded_data()
    assert len(data["not_connected"]) >= 10 and all(r["state"] == "Not connected" for r in data["not_connected"])
    assert all(r["text"].startswith("Not connected.") for r in data["summary"])
    flat = " ".join(page_owned_strings(data))
    assert not re.search(r"(?i)\bconnected to (?:the )?(?:provider|api|server)\b|\bis now live\b|\bis available now\b|\bavailable today\b", flat)
    assert "connected to nothing" in data["page"]["preview"]["text"]


def test_no_number_of_the_step_1_evaluation_is_printed_beside_or_without_its_strict_partner():
    flat = json.dumps(embedded_data())
    for figure in ("0.613", "0.658", "0.232", "0.305"):
        assert figure not in flat, "the headline pair never stands alone, so the board prints none of the four numbers"


def test_each_card_uses_only_register_messages_that_are_live_or_specified():
    data = embedded_data()
    status = {m["id"]: m["status"] for m in data["messages"]}
    used = [b["message"] for c in data["cards"] for blocks in c["parts"].values() for b in blocks if "message" in b]
    assert len(used) >= 6
    assert {status[u] for u in used} <= {"LIVE", "SPECIFIED"}


def test_the_card_heading_is_the_roadmap_name_and_the_status_words_are_the_roadmaps():
    road = json.loads((WEB / "data" / "roadmap.json").read_text(encoding="utf-8"))
    rows = {r["id"]: r for r in road["rows"] if r["kind"] == "Step"}
    for c in embedded_data()["cards"]:
        assert c["heading"].startswith(f"Step {c['step']}. {rows[c['step']]['name']}")
        assert f"Roadmap status of this step: {rows[c['step']]['status']}" in c["where"]["text"]


# ------------------------------------------------------------------ the page shell
def test_the_page_shell_has_a_language_a_title_a_main_landmark_skip_links_and_a_live_region():
    html = BOARD_HTML.read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>") and '<html lang="en">' in html
    assert "<title>Case board (preview) - Genoarch</title>" in html
    assert 'name="viewport" content="width=device-width, initial-scale=1"' in html
    assert html.count("<main") == 1 and 'id="bd-main" tabindex="-1"' in html
    first_links = re.findall(r'<a class="skip" href="(#[a-z-]+)">', html)
    assert first_links == ["#bd-main", "#bd-steps"]
    assert html.index('class="skip"') < html.index("<header")
    assert 'id="bd-live" class="sr-only" role="status" aria-live="polite" aria-atomic="true"' in html
    assert "<noscript>" in html and "needs JavaScript" in html
    assert 'aria-current="page">Case board</a>' in html


def test_the_title_is_not_used_by_another_page():
    others = [p for p in sorted(WEB.glob("*.html")) if p.name != "board.html"]
    title = re.search(r"<title>(.*?)</title>", BOARD_HTML.read_text(encoding="utf-8")).group(1)
    for p in others:
        assert re.search(r"<title>(.*?)</title>", p.read_text(encoding="utf-8"), re.S).group(1).strip() != title, p.name


# ------------------------------------------------------------------ shared files and the build
def test_the_board_files_ship_in_both_builds_and_the_build_leaves_the_data_untouched(tmp_path):
    web = tmp_path / "web"
    shutil.copytree(WEB, web)
    out = tmp_path / "out"
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_static.py"), "--web", str(web), "--out", str(out)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    seen = 0
    for target in sorted(p for p in out.iterdir() if p.is_dir()):
        names = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
        if "index.html" not in names:
            continue
        seen += 1
        for rel in ("board.html", "js/board.js", "js/board_data.js", "css/board.css"):
            assert rel in names, (target.name, rel)
        assert (target / "js" / "board_data.js").read_bytes() == BOARD_DATA_JS.read_bytes()
    assert seen >= 1
    assert (web / "js" / "board_data.js").read_bytes() == BOARD_DATA_JS.read_bytes()
