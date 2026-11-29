"""The static front end loads nothing from other hosts and carries its own typefaces.

Plain anchors (source repository, HPO) may point anywhere. Resources may not: stylesheets, scripts, images, fonts, CSS
imports, preloads and fetches must be relative, data: or blob: references. The built single-file page is checked too.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
FONT_FILES = [
    "ibm-plex-sans-latin-400-normal.woff2",
    "ibm-plex-sans-latin-500-normal.woff2",
    "ibm-plex-sans-latin-600-normal.woff2",
    "ibm-plex-mono-latin-400-normal.woff2",
    "ibm-plex-mono-latin-500-normal.woff2",
]
ROUTES = ["analyze", "method", "literature", "about", "legal"]
SINGLE_FILE_LIMIT = 3_500_000  # bytes

RESOURCE_ATTRS = {"link": ("href",), "script": ("src",), "img": ("src", "srcset"), "source": ("src", "srcset"), "iframe": ("src",),
                  "embed": ("src",), "object": ("data",), "video": ("src", "poster"), "audio": ("src",), "track": ("src",),
                  "input": ("src",)}
CSS_COMMENT = re.compile(r"/\*.*?\*/", re.S)
CSS_URL = re.compile(r"""url\(\s*(["']?)(.*?)\1\s*\)""", re.S | re.I)
CSS_IMPORT = re.compile(r"""@import\s+(?:url\(\s*)?(["']?)([^"')\s;]+)\1""", re.I)
FETCH_LITERAL = re.compile(r"""\bfetch\(\s*(["'`])([^"'`]*)\1""")
LOADJSON_LITERAL = re.compile(r"""\bloadJSON\(\s*["'`][^"'`]*["'`]\s*,\s*(["'`])([^"'`]*)\1""")


def is_remote(url: str) -> bool:
    return url.strip().lower().startswith(("http:", "https:", "ftp:", "ws:", "wss:", "//"))


class Page(HTMLParser):
    """What an HTML page references: resource URLs, anchors, CSS text, views and nav routes."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.resources: list[tuple[str, str, str]] = []
        self.anchors: list[str] = []
        self.css: list[str] = []
        self.views: list[str] = []
        self.routes: list[str] = []
        self.tags: list[str] = []
        self._style: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        self.tags.append(tag)
        for attr in RESOURCE_ATTRS.get(tag, ()):
            for part in a.get(attr, "").split(","):
                if part.strip():
                    self.resources.append((tag, attr, part.split()[0]))
        if a.get("style"):
            self.css.append(a["style"])
        if tag == "a" and a.get("href"):
            self.anchors.append(a["href"])
        if tag == "section" and "data-view" in a:
            self.views.append(a["data-view"])
        if "data-route" in a:
            self.routes.append(a["data-route"])
        if tag == "style":
            self._style = []

    def handle_endtag(self, tag):
        if tag == "style" and self._style is not None:
            self.css.append("".join(self._style))
            self._style = None

    def handle_data(self, data):
        if self._style is not None:
            self._style.append(data)


def parse(path: Path) -> Page:
    page = Page()
    page.feed(path.read_text())
    page.close()
    return page


def css_references(css: str) -> list[str]:
    css = CSS_COMMENT.sub("", css)
    return [m.group(2) for m in CSS_URL.finditer(css)] + [m.group(2) for m in CSS_IMPORT.finditer(css)]


def script_problems(js: str) -> list[str]:
    """Network access other than same-origin fetches of relative paths."""
    problems = [api for api in ("XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon", "importScripts") if api in js]
    problems += [m.group(0) for m in re.finditer(r"""createElement\(\s*["'](?:script|link|img|iframe)["']""", js)]
    problems += [m.group(0) for m in re.finditer(r"""\bimport\(\s*["'`]""", js)]
    for rx in (FETCH_LITERAL, LOADJSON_LITERAL):
        problems += [m.group(0) for m in rx.finditer(js) if is_remote(m.group(2))]
    return problems


def remote_resources(page: Page) -> list[str]:
    found = [f"{tag}[{attr}]={url[:60]}" for tag, attr, url in page.resources if not url.startswith(("data:", "blob:", "#")) and is_remote(url)]
    found += [f"css {ref[:60]}" for css in page.css for ref in css_references(css) if is_remote(ref)]
    return found


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Path:
    base = tmp_path_factory.mktemp("web_static")
    web, out = base / "web", base / "out"
    shutil.copytree(WEB, web)
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_static.py"), "--web", str(web), "--out", str(out)],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    return out


def test_source_page_loads_nothing_from_other_hosts():
    page = parse(WEB / "index.html")
    assert remote_resources(page) == []
    assert ("link", "href", "css/app.css") in page.resources
    css = (WEB / "css" / "app.css").read_text()
    refs = css_references(css)
    assert len(refs) == len(FONT_FILES)
    assert [r for r in refs if is_remote(r)] == []
    assert "googleapis" not in css and "gstatic" not in css and "Google Fonts" not in css


def test_scripts_only_fetch_relative_paths():
    for name in ("app.js", "engine.js", "literature.js"):
        js = (WEB / "js" / name).read_text()
        assert script_problems(js) == [], name
    app = (WEB / "js" / "app.js").read_text()
    fetched = [m.group(2) for rx in (FETCH_LITERAL, LOADJSON_LITERAL) for m in rx.finditer(app)]
    assert "data/index.json.gz" in fetched and "analyze" in fetched and len(fetched) >= 4  # the patterns still see the real calls
    assert "data/literature.json" in fetched  # the Literature page loads its records through loadJSON, relative path
    assert "Google Fonts" not in app


def test_typeface_files_ship_with_the_page():
    for name in FONT_FILES:
        data = (WEB / "fonts" / name).read_bytes()
        assert data[:4] == b"wOF2", name
        assert len(data) > 5_000, name
    ofl = (WEB / "fonts" / "OFL.txt").read_text()
    assert "SIL OPEN FONT LICENSE Version 1.1" in ofl
    assert "IBM" in ofl
    css = (WEB / "css" / "app.css").read_text()
    for ref in css_references(css):
        assert (WEB / "css" / ref).resolve().is_file(), ref
        assert Path(ref).name in FONT_FILES
    assert css.count("@font-face") == len(FONT_FILES)


def test_views_are_the_tool_routes():
    page = parse(WEB / "index.html")
    assert page.views == ROUTES
    assert page.routes == ROUTES
    html = (WEB / "index.html").read_text()
    app = (WEB / "js" / "app.js").read_text()
    assert re.search(r"""ROUTES\s*=\s*\[\s*"analyze",\s*"method",\s*"literature",\s*"about",\s*"legal"\s*\]""", app)
    for text in (html, app):
        assert "pricing" not in text.lower()
        assert 'data-view="home"' not in text
    assert 'class="hero' not in html


def test_privacy_text_states_the_font_and_resource_policy():
    html = (WEB / "index.html").read_text()
    privacy = re.search(r"<h2[^>]*>Privacy</h2>(.*?)<h2", html, re.S)
    assert privacy, "Privacy section not found"
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", privacy.group(1)))
    assert "loads no third-party resources" in text
    assert "locally hosted typefaces" in text
    assert "Google Fonts" not in html


def test_single_file_build_embeds_the_fonts_and_loads_nothing_remote(built):
    single = built / "genoarch.html"
    assert single.stat().st_size < SINGLE_FILE_LIMIT
    text = single.read_text()
    assert text.count("data:font/woff2;base64,") == len(FONT_FILES)
    assert "../fonts/" not in text
    assert "SIL OPEN FONT LICENSE Version 1.1" in text
    page = parse(single)
    assert remote_resources(page) == []
    assert [r for r in page.resources if r[0] in ("script", "img", "iframe")] == []  # everything is inline
    assert [r for r in page.resources if r[0] == "link" and "stylesheet" in r[2]] == []
    assert page.views == ROUTES
    refs = [ref for css in page.css for ref in css_references(css)]
    assert len(refs) == len(FONT_FILES) and all(ref.startswith("data:font/woff2;base64,") for ref in refs)


def test_site_and_space_builds_carry_the_font_files(built):
    for target in ("site", "hf-space"):
        fonts = built / target / "fonts"
        assert sorted(p.name for p in fonts.glob("*.woff2")) == sorted(FONT_FILES)
        assert (fonts / "OFL.txt").is_file()
        page = parse(built / target / "index.html")
        assert remote_resources(page) == []
        assert ("link", "href", "css/app.css") in page.resources
    readme = (built / "hf-space" / "README.md").read_text()
    assert "colorFrom: gray" in readme and "colorTo: gray" in readme
