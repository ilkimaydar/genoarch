"""The structure viewer's files, read as text (no browser, no node): nothing remote, nothing inline, nothing stored, fixtures reproducible and synthetic.

The viewer is the page web/structure.html with web/js/structview.js, web/js/structview_parse.js, web/css/structview.css and the synthetic examples in
web/data/structure_fixtures. tests/core/test_web_static.py reads only the main page and its three scripts,
so these rules are stricter and apply to the new files.
The same rules are checked behaviourally in tests/js/test_structview_dom.py (no request, no storage) and tests/js/structview_check.mjs (source scan).
"""

from __future__ import annotations

import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
FIXTURES = WEB / "data" / "structure_fixtures"
GENERATOR = ROOT / "tests" / "js" / "make_structure_fixtures.py"
PAGE = WEB / "structure.html"
CODE = [WEB / "js" / "structview.js", WEB / "js" / "structview_parse.js"]
OWN = [PAGE, WEB / "css" / "structview.css", *CODE, *sorted(FIXTURES.iterdir()), GENERATOR]


class _Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.refs: list[tuple[str, str, str]] = []  # (tag, attribute, value) for every resource or link attribute
        self.scripts: list[str] = []
        self.inline_script = False
        self.inline_style = False
        self.style_attrs = 0
        self.handlers: list[str] = []
        self.meta: dict[str, str] = {}
        self.forms: list[dict[str, str]] = []
        self.tabindex: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        for attr in ("src", "href", "action", "data", "poster", "srcset", "formaction", "xlink:href"):
            if attr in a:
                self.refs.append((tag, attr, a[attr]))
        if tag == "script":
            if "src" in a:
                self.scripts.append(a["src"])
            else:
                self.inline_script = True
        if tag == "style":
            self.inline_style = True
        if "style" in a:
            self.style_attrs += 1
        self.handlers += [k for k in a if k.startswith("on")]
        if tag == "meta" and ("http-equiv" in a or "name" in a):
            self.meta[(a.get("http-equiv") or a.get("name")).lower()] = a.get("content", "")
        if tag == "form":
            self.forms.append(a)
        if "tabindex" in a:
            self.tabindex.append(a["tabindex"])


@pytest.fixture(scope="module")
def page() -> _Page:
    p = _Page()
    p.feed(PAGE.read_text(encoding="utf-8"))
    return p


def test_the_page_loads_only_its_own_relative_files_in_dependency_order(page):
    assert page.scripts == ["js/structview_parse.js", "data/structure_fixtures/fixtures.js", "js/structview.js"]  # the viewer starts when its page is ready
    for tag, attr, value in page.refs:
        if tag == "a" and value.startswith("#"):
            continue
        assert not re.match(r"(?i)^(?:[a-z][a-z0-9+.-]*:|//)", value) or value.startswith("data:image/"), f"{tag} {attr}={value[:60]}"
        if attr in ("src", "href") and not value.startswith(("data:", "#")) and not value.endswith(".html") and ".html#" not in value:
            assert (WEB / value).is_file(), f"{value} does not exist under web/"
    css = [v for t, a, v in page.refs if t == "link"]
    assert "css/app.css" in css and "css/structview.css" in css


def test_no_inline_script_style_or_event_handler_and_no_positive_tabindex(page):
    assert not page.inline_script and not page.inline_style and page.style_attrs == 0 and page.handlers == []
    assert all(t in ("0", "-1") for t in page.tabindex)


def test_the_page_policy_forbids_every_request_and_form_submission(page):
    csp = {d.split()[0]: d.split()[1:] for d in page.meta["content-security-policy"].split(";") if d.strip()}
    assert csp["default-src"] == ["'none'"] and csp["connect-src"] == ["'none'"] and csp["form-action"] == ["'none'"] and csp["base-uri"] == ["'none'"]
    assert csp["script-src"] == ["'self'"] and csp["style-src"] == ["'self'"]
    assert not any("unsafe" in v or "http" in v or "*" in v for vals in csp.values() for v in vals)
    assert page.meta["referrer"] == "no-referrer"
    assert all(f.get("action", "") == "" and f.get("method", "").lower() != "post" for f in page.forms)


def test_the_stylesheet_has_no_remote_resource_and_no_motion_outside_the_reduced_motion_rule():
    css = re.sub(r"/\*.*?\*/", "", (WEB / "css" / "structview.css").read_text(encoding="utf-8"), flags=re.S)
    assert "@import" not in css and not re.search(r"url\(\s*[\"']?(?:https?:|//)", css, re.I) and "@font-face" not in css
    outside = re.sub(r"@media \(prefers-reduced-motion: reduce\)\s*\{.*?\}\s*\}", "", css, flags=re.S)
    assert not re.search(r"\b(?:transition|animation|@keyframes|scroll-behavior\s*:\s*smooth)\b", outside)
    assert "prefers-reduced-motion" in css


@pytest.mark.parametrize("path", CODE, ids=lambda p: p.name)
def test_the_scripts_use_no_network_storage_timer_loop_or_evaluation_api(path):
    code = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
    code = re.sub(r"^\s*//.*$", "", code, flags=re.M)
    banned = [
        r"\bfetch\s*\(",
        r"XMLHttpRequest",
        r"WebSocket",
        r"EventSource",
        r"sendBeacon",
        r"importScripts",
        r"\bimport\s*\(",
        r"\blocalStorage\b",
        r"\bsessionStorage\b",
        r"\bindexedDB\b",
        r"document\s*\.\s*cookie",
        r"\beval\s*\(",
        r"new\s+Function\s*\(",
        r"\binnerHTML\b",
        r"\bouterHTML\b",
        r"insertAdjacentHTML",
        r"document\s*\.\s*write",
        r"requestAnimationFrame",
        r"setInterval",
        r"\bnavigator\b",
        r"\bpostMessage\b",
        r"\bWorker\s*\(",
        r"\bwindow\.open\b",
        r"createObjectURL",
        r"https?://",
    ]
    assert [b for b in banned if re.search(b, code)] == []


def test_fixtures_regenerate_byte_for_byte_and_are_all_marked_synthetic(tmp_path):
    out = tmp_path / "regen"
    proc = subprocess.run([sys.executable, "-I", str(GENERATOR), "--out", str(out)], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-2000:]
    made = sorted(p.name for p in out.iterdir())
    assert made == sorted(p.name for p in FIXTURES.iterdir())
    for name in made:
        assert (out / name).read_bytes() == (FIXTURES / name).read_bytes(), (
            f"{name} differs from what the generator writes: rerun tests/js/make_structure_fixtures.py"
        )
    for p in FIXTURES.iterdir():
        assert "synthetic" in p.name or p.name == "fixtures.js"
        assert "SYNTHETIC" in p.read_text(encoding="utf-8")[:600].upper()


def test_no_fixture_holds_a_real_looking_structure_identifier_or_a_contact():
    # a PDB header line carries an accession in columns 63 to 66; the synthetic files have none
    for p in FIXTURES.glob("*.pdb"):
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.startswith(("HEADER", "DBREF", "SEQRES", "JRNL", "AUTHOR", "REVDAT", "COMPND", "SOURCE", "KEYWDS")):
                pytest.fail(f"{p.name}: {line[:30]} is a record type a real entry carries; the synthetic files leave it out")
    text = "\n".join(p.read_text(encoding="utf-8") for p in FIXTURES.iterdir())
    assert not re.search(r"@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text) and "doi.org" not in text.lower() and "pubmed" not in text.lower()


def test_none_of_the_new_files_holds_an_address_token_or_proxy_name():
    # patterns are assembled from pieces so that this file does not contain what it searches for
    patterns = [
        r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        "gh" + r"[pousr]_[A-Za-z0-9]{20,}",
        "sk" + r"-[A-Za-z0-9]{20,}",
        "AK" + r"IA[0-9A-Z]{12,}",
        "hf" + r"_[A-Za-z0-9]{20,}",
        r"(?i)\bBearer\s+[A-Za-z0-9._-]{20,}",
        r"(?i)proxy[-_ ]?(?:url|host|authorization)",
        r"(?i)\bsession[-_ ]?id\b\s*[:=]",
        r"(?i)claude\.ai/(?:chat|share|code)",
        r"(?i)anthropic\.com",
        r"(?i)/home/claude",
        r"(?i)/tmp/imp\d+",
    ]
    hits = [(p.name, pat) for p in OWN for pat in patterns if re.search(pat, p.read_text(encoding="utf-8"))]
    assert hits == []


def test_the_new_files_are_plain_ascii_without_emoji_or_look_alike_characters():
    bad = {
        p.name: sorted({c for c in p.read_text(encoding="utf-8") if ord(c) > 126})[:5] for p in OWN if any(ord(c) > 126 for c in p.read_text(encoding="utf-8"))
    }
    assert bad == {}


def test_the_main_page_links_to_the_viewer_with_one_plain_link():
    index = (WEB / "index.html").read_text(encoding="utf-8")
    assert index.count('href="structure.html"') == 1
    assert (WEB / "structure.html").is_file()
