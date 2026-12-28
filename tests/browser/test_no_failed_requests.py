"""A real browser loads every page of the site and no request fails (opt-in; UX04-08, UX03-13).

Run it with:   GENOARCH_BROWSER_TESTS=1 python -m pytest tests/browser/test_no_failed_requests.py -q
Chrome or Chromium is taken from GENOARCH_CHROME, else from the PATH. Without GENOARCH_BROWSER_TESTS=1, or without Playwright or a browser, every test here
is skipped, so the default run never needs a browser. Before the repair every first load of the first page asked for data/build-info.json and got an HTTP 404
and one console error. The pages are served from a loopback port out of web/; a request to any other origin fails the test.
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
PAGES = ["index.html", "intake.html", "models.html", "roadmap.html", "structure.html"]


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


@pytest.mark.parametrize("page_name", PAGES)
def test_a_first_load_has_no_failed_request_and_no_console_error(browser, base, page_name):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    ctx.set_default_timeout(30_000)
    page = ctx.new_page()
    requests, failed, console_errors, page_errors = [], [], [], []
    page.on("request", lambda r: requests.append(r.url))
    page.on("response", lambda r: failed.append((r.status, r.url)) if r.status >= 400 else None)
    page.on("requestfailed", lambda r: failed.append(("requestfailed", r.url)))
    page.on("console", lambda m: console_errors.append(m.text[:200]) if m.type == "error" else None)
    page.on("pageerror", lambda e: page_errors.append(str(e)[:200]))
    page.goto(f"{base}/{page_name}", wait_until="load")
    if page_name == "index.html":  # the first load is over when the Getting started panel has its worked example or its failure sentence
        page.wait_for_function(
            "() => { const e = document.getElementById('gs-example');"
            " return !!e && /top gene is|could not be computed|not available/.test(e.textContent || ''); }", timeout=90_000)
    else:
        page.wait_for_timeout(1500)
    ctx.close()
    outside = [u for u in requests if not (u.startswith(base) or u.startswith("blob:") or u.startswith("data:"))]
    assert outside == [], outside
    assert failed == [], failed
    assert console_errors == [], console_errors
    assert page_errors == [], page_errors
    if page_name == "index.html":
        assert f"{base}/data/build-info.json" in requests  # the optional file is still asked for, and now it is there
