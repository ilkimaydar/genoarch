"""A real browser walks through the Step 1 page web/index.html (opt-in: it needs Playwright for Python and Chrome or Chromium).

Run it with:   GENOARCH_BROWSER_TESTS=1 python -m pytest tests/browser/test_step1_browser.py -q
Chrome or Chromium is taken from GENOARCH_CHROME, else from the PATH, else from Playwright's own download. Without GENOARCH_BROWSER_TESTS=1, or
without Playwright or a browser, every test here is skipped, so the default run (and CI) never needs a browser. The Pages workflow draft
(the `browser` job of infra/drafts/pages.yml) installs both and runs this file before a deploy.

Why it exists (UX03-02, UX03-10): the jsdom suite has no Web Worker, so the page runs its analysis on its own thread there, while a real browser
starts the worker and then holds only a search-tables-only engine on the page thread. The Getting started panel asked that engine for the worked
example, which threw, and every first visit in Chrome read "The worked example could not be computed here." although 15,206 tests passed.
These tests run the page the way a visitor's browser does: first load, an example, the abstention state, Retry after a failed data file, and the
skip link. The page is served from a loopback port out of web/ and nothing else is reachable; the test fails if the page asks for any other
origin. All inputs are the page's own synthetic example sets.
"""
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
LOAD = 90_000  # ms for the HPO index to be fetched, decoded and the first analysis to finish
WAIT = 30_000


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
        self.requests, self.errors = [], []
        page.on("request", lambda r: self.requests.append(r.url))
        page.on("pageerror", lambda e: self.errors.append(str(e)))


@pytest.fixture
def open_page(browser, base):
    contexts = []

    def make(wait=True):
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        ctx.set_default_timeout(WAIT)
        contexts.append(ctx)
        page = ctx.new_page()
        log = Log(page)
        page.goto(base + "/index.html", wait_until="load")
        if wait:
            settled(page)
        return page, log

    yield make
    for c in contexts:
        c.close()


GS_DONE = (
    "() => { const e = document.getElementById('gs-example');"
    " return !!e && /top gene is|could not be computed|not available/.test(e.textContent || ''); }"
)


def settled(page):
    """The first load is over when the Getting started panel has either its worked example or its failure sentence."""
    page.wait_for_function(GS_DONE, timeout=LOAD)


def only_loopback(log: Log, base: str):
    outside = [u for u in log.requests if not (u.startswith(base) or u.startswith("blob:") or u.startswith("data:"))]
    assert outside == [], outside


def test_first_load_computes_the_worked_example_in_the_browsers_own_worker(open_page, base):
    page, log = open_page()
    text = page.inner_text("#gs-example")
    assert "could not be computed" not in text, text  # UX03-02: the panel asked the search-tables-only engine, which throws
    assert "top gene is FBN1" in text, text  # the committed index gives FBN1 for the Marfan-like set (tests/js/test_getting_started.py)
    assert "not a patient" in text
    assert page.is_visible("#getting-started")
    assert log.errors == []
    only_loopback(log, base)


def test_an_example_gives_a_result_with_the_strict_pair_beside_the_headline(open_page):
    page, log = open_page()
    page.locator('#gs-example [data-example="marfan"]').click()
    page.wait_for_function("() => !document.getElementById('results').hidden", timeout=LOAD)
    page.wait_for_function("() => document.querySelectorAll('#howto-list li').length === 4", timeout=LOAD)
    summary = page.inner_text("#summary")
    assert "Top gene" in summary and "Top disease" in summary
    howto = page.inner_text("#howto-list")
    assert "0.232" in howto and "0.305" in howto, howto  # the strict figures stand beside the headline ones
    visible = page.inner_text("body").lower()
    assert "calibrated confidence" not in visible  # UX03-01 and SEC01-029: the page says model confidence
    assert log.errors == []


def test_a_nonspecific_set_reaches_the_abstention_state_and_candidates_can_be_shown(open_page):
    page, log = open_page()
    page.locator('[data-example="nonspecific"]').first.click()
    page.wait_for_function("() => !document.getElementById('results').hidden", timeout=LOAD)
    button = page.get_by_role("button", name="Show candidates anyway")
    button.wait_for(state="visible", timeout=LOAD)  # the abstention test runs in the worker and ends with this state
    button.click()
    page.wait_for_function("() => document.querySelectorAll('#results table tbody tr').length > 0", timeout=WAIT)
    assert log.errors == []


def test_retry_recovers_when_a_data_file_fails_once(browser, base):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    ctx.set_default_timeout(WAIT)
    try:
        page = ctx.new_page()
        log = Log(page)
        state = {"fail": True}
        page.route("**/data/calibration.json", lambda route: route.abort() if state["fail"] else route.continue_())
        page.goto(base + "/index.html", wait_until="load")
        page.locator("#retry-load").wait_for(state="visible", timeout=LOAD)  # the page stops with a message and offers Retry
        page.wait_for_load_state("networkidle")  # the index download ends after the calibration file failed
        status = page.inner_text("#status")
        assert "calibration file could not be loaded" in status and "Downloading" not in status, status  # UX03-07: the failure stays in the status line
        state["fail"] = False
        page.locator("#retry-load").click()
        settled(page)
        assert "top gene is" in page.inner_text("#gs-example")
        assert page.is_hidden("#load-retry")
        only_loopback(log, base)
    finally:
        ctx.close()


def test_the_skip_link_is_the_first_tab_stop_and_moves_focus_to_the_main_region(open_page):
    page, _ = open_page()
    page.keyboard.press("Tab")
    first = page.evaluate("() => { const e = document.activeElement; return { cls: e.className, href: e.getAttribute('href') }; }")
    assert first["cls"] == "skip" and first["href"] == "#main", first
    page.keyboard.press("Enter")  # F23: the skip link focuses the main region and leaves the address (and so the view) alone
    assert page.evaluate("() => ({ id: document.activeElement.id, hash: location.hash })") == {"id": "main", "hash": ""}
