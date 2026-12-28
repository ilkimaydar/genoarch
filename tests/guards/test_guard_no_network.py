"""The website and the built site load nothing from other hosts and make no network call except same-origin fetches of relative paths.

The rules are the repository's own, in tests/core/test_web_static.py (is_remote, remote_resources, css_references, script_problems). This guard
applies them to every page, stylesheet and script in web/ and to every file of a fresh static build (site, the legacy hf-space copy and the single-file
page), where that test checks the three original scripts and the index page. It adds the HTML routes a page can use without a resource tag:
form targets, meta refresh, base href, link pings and inline scripts. Plain anchors may point anywhere. Nothing here uses the network.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest
from guard_support import ROOT

WEB = ROOT / "web"


def _load_rules():
    path = ROOT / "tests" / "core" / "test_web_static.py"
    spec = importlib.util.spec_from_file_location("genoarch_web_static_rules", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rules = _load_rules()


class Extras(HTMLParser):
    """Routes to another host that the repository's Page parser does not look at."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.problems: list[str] = []
        self.inline_scripts: list[str] = []
        self._script: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "form" and a.get("action") and rules.is_remote(a["action"]):
            self.problems.append(f"form action {a['action'][:50]}")
        if tag == "base" and a.get("href") and rules.is_remote(a["href"]):
            self.problems.append(f"base href {a['href'][:50]}")
        if tag == "meta" and a.get("http-equiv", "").lower() == "refresh" and re.search(r"url\s*=\s*\S*(?:https?:|//)", a.get("content", ""), re.I):
            self.problems.append("meta refresh to another host")
        if tag in ("a", "area") and a.get("ping"):
            self.problems.append("link ping")
        if tag == "script" and not a.get("src") and "json" not in a.get("type", "").lower():
            self._script = []

    def handle_endtag(self, tag):
        if tag == "script" and self._script is not None:
            self.inline_scripts.append("".join(self._script))
            self._script = None

    def handle_data(self, data):
        if self._script is not None:
            self._script.append(data)


def html_problems(text: str) -> list[str]:
    page = rules.Page()
    page.feed(text)
    page.close()
    extras = Extras()
    extras.feed(text)
    extras.close()
    found = rules.remote_resources(page) + extras.problems
    for script in extras.inline_scripts:
        found += [f"inline script: {problem[:40]}" for problem in rules.script_problems(script)]
    return found


def file_problems(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if path.suffix in (".html", ".htm"):
        return html_problems(text)
    if path.suffix == ".css":
        return [f"css {ref[:60]}" for ref in rules.css_references(text) if rules.is_remote(ref)]
    if path.suffix in (".js", ".mjs"):
        return [f"script {problem[:60]}" for problem in rules.script_problems(text)]
    return []


def checkable(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file() and p.suffix in (".html", ".htm", ".css", ".js", ".mjs"))


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("guard_static") / "out"
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_static.py"), "--out", str(out)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr[-500:]
    return out


def test_every_page_stylesheet_and_script_in_web_loads_nothing_remote():
    files = checkable(WEB)
    assert [p.name for p in files if p.name == "index.html"] and [p for p in files if p.suffix == ".js"] and [p for p in files if p.suffix == ".css"]
    bad = {p.relative_to(ROOT).as_posix(): file_problems(p) for p in files if file_problems(p)}
    assert bad == {}


def test_every_file_of_a_fresh_static_build_loads_nothing_remote(built):
    files = checkable(built)
    names = {p.relative_to(built).as_posix() for p in files}
    assert {"site/index.html", "hf-space/index.html", "genoarch.html"} <= names
    bad = {p.relative_to(built).as_posix(): file_problems(p) for p in files if file_problems(p)}
    assert bad == {}


def test_the_single_file_page_has_no_external_resource_tag_at_all(built):
    page = rules.Page()
    page.feed((built / "genoarch.html").read_text(encoding="utf-8"))
    page.close()
    assert [r for r in page.resources if r[0] in ("script", "img", "iframe", "embed", "object", "video", "audio", "source", "track")] == []
    assert [r for r in page.resources if r[0] == "link" and rules.is_remote(r[2])] == []  # an icon may be a data: URI; a stylesheet may not be remote


@pytest.mark.parametrize("sample", [
    '<script src="https://cdn.example.org/lib.js"></script>',
    '<link rel="stylesheet" href="//cdn.example.org/a.css">',
    '<link rel="preconnect" href="https://fonts.example.org">',
    '<img src="http://example.org/x.png">',
    '<iframe src="https://example.org/"></iframe>',
    '<style>@import url("https://example.org/a.css");</style>',
    '<style>body { background: url(https://example.org/a.png); }</style>',
    '<div style="background:url(//example.org/a.png)"></div>',
    '<form action="https://example.org/collect" method="post"></form>',
    '<meta http-equiv="refresh" content="0; url=https://example.org/">',
    '<base href="https://example.org/">',
    '<a href="/x" ping="https://example.org/ping">x</a>',
    '<script>const r = new XMLHttpRequest();</script>',
    '<script>fetch("https://example.org/api")</script>',
    '<script>navigator.sendBeacon("/x")</script>',
    '<script>const s = document.createElement("script");</script>',
    '<script>import("./x.js")</script>',
])
def test_each_rule_flags_its_sample(sample):
    assert html_problems(sample) != []


def test_clean_pages_pass():
    clean = ('<link rel="stylesheet" href="css/app.css"><script src="js/app.js"></script><img src="data:image/png;base64,AAAA">'
             '<a href="https://example.org/paper">a plain anchor may point anywhere</a><form action="#"></form>'
             '<style>@font-face { src: url(../fonts/a.woff2) }</style><script>fetch("data/index.json.gz")</script>'
             '<script type="application/json">{"url": "https://example.org/ in data, not a request"}</script>')
    assert html_problems(clean) == []
    assert file_problems(Path(__file__)) == []  # a Python file is not a web file: nothing to check
