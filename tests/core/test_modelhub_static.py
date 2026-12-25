"""Static checks for the models and services page (IMP21): no network, no stored key, no credential or proxy host in web/, contrast, wording, build.

The page is a release-R1 preview that connects to nothing. These tests read files only; they start no browser and no server.
"""
# ruff: noqa: E501  (long regular expressions and constructed examples read better on one line)
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
HUB_HTML = WEB / "models.html"
HUB_JS = WEB / "js" / "modelhub.js"
HUB_DATA_JS = WEB / "js" / "modelhub_data.js"
HUB_JSON = WEB / "data" / "model_hub.json"
HUB_CSS = WEB / "css" / "modelhub.css"
HUB_FILES = [HUB_HTML, HUB_JS, HUB_DATA_JS, HUB_JSON, HUB_CSS]
TEXT_SUFFIXES = {".html", ".js", ".css", ".json", ".txt", ".xml", ".md", ".svg", ".tsv", ".csv"}


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


static = _load(ROOT / "tests" / "core" / "test_web_static.py", "_imp21_web_static_helpers")
generator = _load(ROOT / "tests" / "js" / "make_modelhub_data.py", "_imp21_make_modelhub_data")


def hub_data() -> dict:
    return json.loads(HUB_JSON.read_text())


def walk_texts(node, path="$"):
    """Every text string of the data file, with its path. Fields are {text, ...}; links carry a label."""
    if isinstance(node, dict):
        if isinstance(node.get("text"), str):
            yield path, node["text"], node
        if isinstance(node.get("label"), str) and "url" in node:
            yield path + ".label", node["label"], node
        for k, v in node.items():
            if k not in ("text",):
                yield from walk_texts(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk_texts(v, f"{path}[{i}]")


# ------------------------------------------------------------------ the data files are the generator's output
def test_committed_data_files_equal_the_generator_output(tmp_path):
    generator.main(tmp_path)
    assert (tmp_path / "web" / "data" / "model_hub.json").read_bytes() == HUB_JSON.read_bytes()
    assert (tmp_path / "web" / "js" / "modelhub_data.js").read_bytes() == HUB_DATA_JS.read_bytes()


def test_the_embedded_data_is_the_json():
    body = HUB_DATA_JS.read_text()
    start = body.index("root.GenoarchModelHubData = ") + len("root.GenoarchModelHubData = ")
    end = body.index(";\n  if (typeof module")
    assert json.loads(body[start:end].replace("<\\/", "</")) == hub_data()


# ------------------------------------------------------------------ no network, no stored key
def test_page_loads_nothing_from_other_hosts_and_has_a_strict_policy():
    page = static.parse(HUB_HTML)
    assert static.remote_resources(page) == []
    assert sorted(src for tag, attr, src in page.resources if tag == "script") == ["js/modelhub.js", "js/modelhub_data.js"]
    html = HUB_HTML.read_text()
    csp = re.search(r'http-equiv="Content-Security-Policy"\s+content="([^"]+)"', html)
    assert csp, "the page declares a policy"
    rules = {r.split()[0]: r.split()[1:] for r in csp.group(1).split(";") if r.strip()}
    assert rules["default-src"] == ["'none'"]
    assert rules["connect-src"] == ["'none'"]
    assert rules["script-src"] == ["'self'"]
    assert rules["style-src"] == ["'self'"]
    assert rules["form-action"] == ["'none'"]
    assert rules["base-uri"] == ["'none'"]
    assert 'name="referrer" content="no-referrer"' in html
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html, re.IGNORECASE), "no inline script"
    assert " style=" not in html and "<style" not in html, "no inline style"
    assert not re.search(r"\son[a-z]+\s*=", html), "no inline event handler"


def test_page_script_has_no_network_api_and_no_way_to_store_or_log_a_key():
    js = HUB_JS.read_text()
    assert static.script_problems(js) == []
    banned = [r"\bfetch\s*\(", r"\.setItem\s*\(", r"\.removeItem\s*\(", r"\.clear\s*\(\s*\)\s*;?\s*//\s*storage", r"document\s*\.\s*cookie", r"\bhistory\s*\.",
              r"\bconsole\s*\.", r"\bindexedDB\b", r"\bpostMessage\s*\(", r"\.readText\s*\(", r"\bsessionStorage\b", r"\binnerHTML\b", r"\bouterHTML\s*=",
              r"\binsertAdjacentHTML\b", r"document\s*\.\s*write", r"\beval\s*\(", r"new\s+Function\b", r"setAttribute\(\s*[\"']style[\"']", r"location\s*\.\s*(?:hash|search|href)\s*=",
              r"\bwindow\.open\b", r"\.submit\s*\(\s*\)", r"\bnavigator\s*\.\s*sendBeacon\b", r"\bnew\s+Image\b", r"\bnew\s+Worker\b", r"\bserviceWorker\b"]
    found = [rx for rx in banned if re.search(rx, js)]
    assert found == []
    storage_uses = re.findall(r"\blocalStorage\b[^;\n]*", js)
    assert storage_uses, "the credit preview reads the simulation's state"
    assert all("getItem" in u or "typeof" in u or "storage" in u.lower() for u in storage_uses), storage_uses
    assert len(re.findall(r"\.getItem\(", js)) == 1, "one read, of the simulation's key"


def test_page_script_does_not_touch_the_simulation_pages():
    js = HUB_JS.read_text()
    assert "sim/" not in js and "web/sim" not in js
    assert not (WEB / "sim").exists() or not any("modelhub" in p.name for p in (WEB / "sim").rglob("*"))
    data = hub_data()
    assert data["credits"]["sim_key"] == "genoarch.sim.v1.state"


# ------------------------------------------------------------------ credentials and proxy hosts
FRAG = {
    "hf": "h" + "f_", "gh": "g" + "hp_", "pat": "github" + "_pat_", "sk": "s" + "k-", "ai": "AI" + "za", "akia": "AK" + "IA", "bearer": "Bearer" + " ",
    "jwt": "eyJ" + "hbGciOiJIUzI1NiJ9" + ".",
}
CRED_PATTERNS = {
    "huggingface token": re.compile(FRAG["hf"] + r"[A-Za-z0-9]{20,}"),
    "github token": re.compile(r"\b(?:" + FRAG["gh"] + "|gh" + r"[ousr]_)[A-Za-z0-9]{20,}"),
    "github fine-grained token": re.compile(FRAG["pat"] + r"[A-Za-z0-9_]{20,}"),
    "secret key": re.compile(r"\b" + FRAG["sk"] + r"[A-Za-z0-9_-]{20,}"),
    "google api key": re.compile(FRAG["ai"] + r"[A-Za-z0-9_-]{30,}"),
    "cloud access key id": re.compile(r"\b" + FRAG["akia"] + r"[A-Z0-9]{16}\b"),
    "bearer header": re.compile(FRAG["bearer"] + r"[A-Za-z0-9._~+/-]{16,}"),
    "json web token": re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}"),
    "private key block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "email address": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
    "key-like assignment": re.compile(r"""(?i)\b(?:api[_-]?key|secret|token|passwd|password)\b["']?\s*[:=]\s*["'][A-Za-z0-9_\-]{20,}["']"""),
}
PROXY_PATTERNS = {
    "library proxy host": re.compile(r"(?i)\b[a-z0-9.-]*(?:ezproxy|libproxy|oclc\.org|idm\.oclc|proxy\.library|\.proxy\.)[a-z0-9./-]*"),
    "session id parameter": re.compile(r"(?i)[?&;](?:sid|sessionid|jsessionid|phpsessid|sesskey|ticket)="),
    "session id path": re.compile(r"(?i);jsessionid="),
}


def scan_text(text: str) -> list[str]:
    hits = [name for name, rx in CRED_PATTERNS.items() if rx.search(text)]
    hits += [name for name, rx in PROXY_PATTERNS.items() if rx.search(text)]
    return hits


def web_text_files():
    return [p for p in sorted(WEB.rglob("*")) if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES and "fonts" not in p.parts]


def test_the_scanner_finds_constructed_credentials_and_proxy_hosts_and_passes_ordinary_text():
    positives = [
        FRAG["hf"] + "a" * 30, FRAG["gh"] + "B" * 30, FRAG["pat"] + "C1" * 15, FRAG["sk"] + "d" * 30, FRAG["ai"] + "E" * 35, FRAG["akia"] + "ABCDEFGH12345678",
        FRAG["bearer"] + "abcdefgh12345678", FRAG["jwt"] + "abcdefghijk.abcd", "-----BEGIN " + "RSA PRIVATE KEY-----", "someone" + "@" + "example.org",
        'api_key = "' + "z" * 24 + '"', "https://library." + "ezproxy" + ".example/login", "https://host.example/path?" + "sid" + "=123", "x;" + "jsessionid" + "=1",
        "https://www-" + "oclc" + ".org/x",
    ]
    for text in positives:
        assert scan_text(text), text
    negatives = ["EXAMPLE-NOT-A-KEY", "Bearer of bad news", "The task is to ask a skeleton question: sk-1", "https://zenodo.org/records/10813168",
                 "https://huggingface.co/google/cellgemma-e4b", "no address here", "token limit 5000", "Replace the key with your own"]
    for text in negatives:
        assert scan_text(text) == [], text


def test_no_file_in_web_holds_a_credential_an_email_address_or_a_proxy_host():
    problems = {}
    for path in web_text_files():
        hits = scan_text(path.read_text(errors="replace"))
        if hits:
            problems[str(path.relative_to(ROOT))] = hits
    assert problems == {}


def test_every_link_in_the_data_goes_straight_to_the_provider():
    urls = [n["url"] for _, _, n in walk_texts(hub_data()) if "url" in n]
    assert len(urls) >= 15
    for u in urls:
        assert re.fullmatch(r"https://[a-z0-9.-]+\.[a-z]{2,}(?:/[A-Za-z0-9._~/-]*)?", u), u
        assert "?" not in u and "#" not in u and "@" not in u
        assert not PROXY_PATTERNS["library proxy host"].search(u)


# ------------------------------------------------------------------ contrast (WCAG 2.x)
def tokens() -> dict[str, str]:
    block = re.search(r"\.mh-page\s*\{(.*?)\}", HUB_CSS.read_text(), re.S).group(1)
    return dict(re.findall(r"--mh-([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;", block))


def luminance(hex_colour: str) -> float:
    rgb = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# (foreground token, background token, where it is used). Every text pair of modelhub.css is listed; borders and the focus ring need 3:1.
TEXT_PAIRS = [
    ("ink", "bg", "body text"), ("ink", "surface", "tables head, held line, stamp line"), ("ink", "accent-tint", "research-use-only line"),
    ("ink", "warn-tint", "preview banner, status line, refusal"), ("ink-2", "bg", "notes, captions, empty examples"), ("ink-2", "surface", "captions on a grey row"),
    ("ink-2", "accent-tint", "notes on the research-use-only line"), ("ink-2", "warn-tint", "notes on a banner"), ("ink-3", "surface", "disabled button"),
    ("ink-3", "bg", "disabled text"), ("accent", "bg", "buttons, summaries, links"), ("accent", "accent-tint", "VERIFIED_PRIMARY tag, hover"),
    ("accent", "surface", "button on a grey area"), ("warn", "bg", "error text"), ("warn", "warn-tint", "UNVERIFIED tag"), ("warn", "surface", "error on a grey area"),
]
UI_PAIRS = [("rule-strong", "bg", "input and button borders"), ("rule-strong", "surface", "tag and held-line borders"), ("accent", "bg", "focus ring")]


def test_the_colour_tokens_are_the_ones_this_test_measures():
    assert set(tokens()) == {"bg", "surface", "ink", "ink-2", "ink-3", "rule", "rule-strong", "accent", "accent-tint", "warn", "warn-tint"}


@pytest.mark.parametrize("fg,bg,where", TEXT_PAIRS)
def test_text_contrast_is_at_least_4_5_to_1(fg, bg, where):
    t = tokens()
    assert ratio(t[fg], t[bg]) >= 4.5, f"{fg} on {bg} ({where}) is {ratio(t[fg], t[bg]):.2f}"


@pytest.mark.parametrize("fg,bg,where", UI_PAIRS)
def test_borders_and_focus_ring_contrast_is_at_least_3_to_1(fg, bg, where):
    t = tokens()
    assert ratio(t[fg], t[bg]) >= 3.0, f"{fg} on {bg} ({where}) is {ratio(t[fg], t[bg]):.2f}"


def test_the_contrast_function_is_correct_on_known_pairs():
    assert round(ratio("#000000", "#ffffff"), 2) == 21.0
    assert round(ratio("#777777", "#ffffff"), 2) == 4.48
    assert ratio("#ffffff", "#ffffff") == 1.0


def test_css_uses_only_tokens_for_colour_and_declares_the_access_blocks():
    css = re.sub(r"/\*.*?\*/", "", HUB_CSS.read_text(), flags=re.S)
    body = css.split("}", 1)[1]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", body.split("@media", 1)[0]), "a colour outside the token block"
    assert "prefers-reduced-motion" in css and "forced-colors" in css and ":focus-visible" in css
    assert "animation" not in css.replace("animation: none", "") and "transition" not in css.replace("transition: none", "")
    assert "url(" not in css and "@import" not in css
    assert re.search(r"min-height:\s*(?:24|28|44)px", css)


# ------------------------------------------------------------------ wording
def test_the_page_names_no_licence_or_provider_term_in_its_templates():
    """Terms live in the data file with a source and a status; the code and the page shell carry none."""
    words = re.compile(r"(?i)apache|cc[ -]by|non-?commercial|hai-def|gemma terms|odbl|mit licen|restricted|attribution|share-?alike|\bgpl\b|terms of (?:use|service)")
    for path in (HUB_JS, HUB_HTML):
        text = re.sub(r"(?m)(?:^|\s)//[^\n]*", " ", re.sub(r"/\*.*?\*/|<!--.*?-->", " ", path.read_text(), flags=re.S))
        found = sorted({m.group(0).lower() for m in words.finditer(text)})
        assert found == [], (path.name, found)


NEGATORS = re.compile(r"(?i)\b(?:no|not|never|nothing|none|cannot|can't|without|nor|neither|does not|do not|is not|are not|was not|were not|isn't|aren't|bars?|forbids?|forbidden|"
                      r"never say|admits?)\b")
# Words that would claim more than the evidence or move toward clinical use. Allowed only inside a sentence that negates or forbids them,
# or in the "Not for" field, which the card prints under that heading.
RISKY = [r"validated", r"accurate", r"clinical[- ]grade", r"ai-powered", r"likely pathogenic", r"\bpositive\b", r"\bnegative\b", r"ruled out", r"\bhealthy\b", r"\bdose\b", r"\btherapy\b",
         r"\btreatment\b", r"diagnos\w+", r"clinical (?:use|decisions?|practice|care|validity|utility)", r"clinically (?:useful|valid)", r"patient care",
         r"medical (?:advice|decisions?|device)", r"\breliable\b", r"\bproven\b", r"\bcure\b", r"prescri\w+"]


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def risky_unnegated(text: str) -> list[tuple[str, str]]:
    out = []
    for s in sentences(text):
        for rx in RISKY:
            if re.search(rx, s, re.I) and not NEGATORS.search(s):
                out.append((rx, s))
    return out


def test_risky_wording_appears_only_in_sentences_that_deny_or_forbid_it():
    bad = []
    for path, text, _ in walk_texts(hub_data()):
        if path.endswith(".not_for"):
            continue
        for rx, s in risky_unnegated(text):
            bad.append(f"{path}: {s[:140]}")
    assert bad == [], "\n".join(bad)


def test_the_wording_check_catches_constructed_claims_and_passes_denials():
    assert risky_unnegated("This model is clinically validated and accurate.")
    assert risky_unnegated("Use it for diagnosis of your patient.")
    assert risky_unnegated("A positive result means the variant is likely pathogenic.")
    assert risky_unnegated("Recommended dose for treatment.")
    assert not risky_unnegated("Research use only. These models are not clinically validated and give no diagnosis or advice.")
    assert not risky_unnegated("Clinical use: the provider's README says it is not validated or approved for any clinical use.")
    assert not risky_unnegated("No dose, no patient, no free text.")


def test_the_research_use_only_line_and_the_footer_are_exact():
    data = hub_data()
    assert data["page"]["ruo"]["text"] == "Research use only. These models are not clinically validated and give no diagnosis or advice."
    assert "Research use only. Not a medical device. Not for diagnosis." in HUB_HTML.read_text()


def test_every_entry_says_it_is_not_connected_and_no_entry_claims_a_running_connection():
    data = hub_data()
    assert len(data["entries"]) == 12
    for e in data["entries"]:
        assert e["connected"] is False
        assert e["status_line"]["text"].startswith("NOT CONNECTED in this release.")
    flat = " ".join(t for _, t, _ in walk_texts(data))
    assert not re.search(r"(?i)\bconnected to (?:the )?(?:provider|api|server)\b|\bis now live\b|\bis available now\b|\bavailable today\b", flat)


def test_prices_quotas_and_limits_are_unverified_unless_a_register_row_gives_them():
    data = hub_data()
    allowed_sources = ("plan/licences/L02B_models_services.tsv", "plan/licences/TERMS01_register_updates.tsv")
    figure = re.compile(r"\b\d[\d,]*\s*(?:credits?|tokens?|jobs?|requests?|calls?|per day|a day|minutes?|%|USD|dollars?)\b|\$\s?\d")
    for e in data["entries"]:
        for key in ("who_pays", "provider_limits"):
            field = e[key]
            if figure.search(field["text"]) and field["status"] != "UNVERIFIED":
                assert field["source"].startswith(allowed_sources), (e["id"], key, field["text"], field["source"])
    ag = next(e for e in data["entries"] if e["id"] == "alphagenome2_api")
    assert ag["provider_limits"]["status"] == "UNVERIFIED"
    assert data["credits"]["example_price_note"]["status"] == "UNVERIFIED"


# ------------------------------------------------------------------ shared files and the build
def test_the_main_page_has_one_new_line_that_links_to_the_hub():
    html = (WEB / "index.html").read_text()
    assert html.count('href="models.html"') == 1
    assert 'href="models.html">Models and services</a>' in html


def test_the_hub_files_ship_in_both_builds_and_the_committed_data_is_unchanged(tmp_path):
    web = tmp_path / "web"
    shutil.copytree(WEB, web)
    out = tmp_path / "out"
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_static.py"), "--web", str(web), "--out", str(out)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    for target in sorted(p for p in out.iterdir() if p.is_dir()):
        names = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
        if "index.html" not in names:
            continue
        for rel in ("models.html", "js/modelhub.js", "js/modelhub_data.js", "css/modelhub.css", "data/model_hub.json"):
            assert rel in names, (target.name, rel)
        assert (target / "data" / "model_hub.json").read_bytes() == HUB_JSON.read_bytes()
    assert (web / "data" / "model_hub.json").read_bytes() == HUB_JSON.read_bytes()
