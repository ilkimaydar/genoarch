"""Every column of every table on the Models page is at least 60 px wide at 320, 390, 768 and 1280 px (opt-in real browser; UX04-05, CLOSE11B N1).

Run it with:   GENOARCH_BROWSER_TESTS=1 python -m pytest tests/browser/test_models_table_columns.py -q
Chrome or Chromium comes from GENOARCH_CHROME, else from the PATH. Without GENOARCH_BROWSER_TESTS=1, Playwright or a browser, every test here is skipped. The page is served
from a loopback port out of web/ and a request to any other origin fails the test. All details elements are opened first, so the tables inside them are measured.
The older test that only reads the 40rem rule from the CSS stays in tests/js/modelhub_dom_check.mjs; this one measures.
"""
# ruff: noqa: E501  (long literal strings and docstring lines; one statement per line reads better here, as in tests/core/test_modelhub_static.py)
from __future__ import annotations

import functools
import http.server
import os
import shutil
import socketserver
import threading
from pathlib import Path

import pytest

if os.environ.get("GENOARCH_BROWSER_TESTS") != "1":
    pytest.skip("browser tests are opt-in: set GENOARCH_BROWSER_TESTS=1 (needs Playwright for Python and Chrome or Chromium)", allow_module_level=True)

sync_api = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
WIDTHS = (320, 390, 768, 1280)
MIN_COLUMN_PX = 60

MEASURE = """() => {
  const out = {tables: [], brokenWords: [], unnamedScrollers: [], pageScrollWidth: document.documentElement.scrollWidth, windowWidth: window.innerWidth};
  document.querySelectorAll('table.mh-table').forEach((t, i) => {
    const caption = (t.querySelector('caption') || {}).textContent || ('table ' + i);
    let minCol = 1e9, minCell = '';
    t.querySelectorAll('tr').forEach(r => [...r.children].forEach(c => { const w = c.getBoundingClientRect().width; if (w < minCol) { minCol = w; minCell = c.textContent.trim().slice(0, 30); } }));
    const box = t.parentElement;
    const scrolls = box.scrollWidth > box.clientWidth + 1;
    if (scrolls && !(box.classList.contains('mh-scroll') && box.getAttribute('role') === 'region' && box.getAttribute('tabindex') === '0' && box.getAttribute('aria-label'))) out.unnamedScrollers.push(caption);
    out.tables.push({caption, minCol, minCell, scrolls});
    t.querySelectorAll('td, th').forEach(c => {
      if (c.classList.contains('mh-src')) return;  // a long file path may break; prose may not
      const walker = document.createTreeWalker(c, NodeFilter.SHOW_TEXT); let n;
      while ((n = walker.nextNode())) {
        const re = /[^\\s-]+/g; let m;
        while ((m = re.exec(n.nodeValue))) {
          const rg = document.createRange(); rg.setStart(n, m.index); rg.setEnd(n, m.index + m[0].length);
          if (new Set([...rg.getClientRects()].map(x => Math.round(x.top / 3))).size > 1) out.brokenWords.push(m[0] + ' (' + caption.slice(0, 30) + ')');
        }
      }
    });
  });
  return out;
}"""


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
        args.append("--no-sandbox")
    with sync_api.sync_playwright() as p:
        try:
            found = chrome_path()
            b = p.chromium.launch(executable_path=found, headless=True, args=args) if found else p.chromium.launch(headless=True, args=args)
        except Exception as exc:
            pytest.skip(f"no usable Chrome or Chromium: {str(exc)[:120]}")
        yield b
        b.close()


@pytest.mark.parametrize("width", WIDTHS)
def test_no_column_is_narrower_than_60_px_no_prose_word_breaks_and_a_wide_table_scrolls_in_its_own_named_region(browser, base, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    off_origin = []
    page.on("request", lambda r: off_origin.append(r.url) if not (r.url.startswith(base) or r.url.startswith("data:")) else None)
    page.goto(base + "/models.html", wait_until="load")
    page.wait_for_timeout(800)
    page.evaluate("() => document.querySelectorAll('details').forEach(d => d.open = true)")
    page.wait_for_timeout(200)
    result = page.evaluate(MEASURE)
    page.close()
    assert off_origin == []
    assert len(result["tables"]) >= 18, len(result["tables"])
    narrow = [(t["caption"][:40], round(t["minCol"]), t["minCell"]) for t in result["tables"] if t["minCol"] < MIN_COLUMN_PX]
    assert narrow == [], f"columns under {MIN_COLUMN_PX} px at {width} px: {narrow}"
    assert result["brokenWords"] == [], f"words broken across lines at {width} px: {result['brokenWords'][:8]}"
    assert result["unnamedScrollers"] == [], result["unnamedScrollers"]
    assert result["pageScrollWidth"] <= result["windowWidth"], "the page itself must not scroll sideways"
    if width <= 390:
        assert any(t["scrolls"] for t in result["tables"]), "at a narrow width the tables scroll inside their own regions"
