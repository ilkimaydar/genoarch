"""The single-file build runs from a file with no network (opt-in real Chrome; DOC01 F14, INT08).

README.md says that dist/genoarch.html from `make static` runs from a file with no network. DOC01 did not build or open it and its FAQ marked the claim
UNVERIFIED. This test builds it (python scripts/build_static.py, which writes the git-ignored dist/ folder), opens it by its file address in headless Chrome
with every name lookup refused (--host-resolver-rules) and every request that is not a file, data or blob address aborted and counted, chooses the Marfan-like
example set and reads the result. What it shows: this page, in this browser version, runs the analysis and prints a result with no network request. What it does
not show: other browsers, other versions, a phone, or a machine that has never had the page open (the typefaces are embedded in the file).

Run it with:   GENOARCH_BROWSER_TESTS=1 python -m pytest tests/browser/test_offline_single_file.py -q
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

if os.environ.get("GENOARCH_BROWSER_TESTS") != "1":
    pytest.skip("browser tests are opt-in: set GENOARCH_BROWSER_TESTS=1 (needs Playwright for Python and Chrome or Chromium)", allow_module_level=True)

sync_api = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parents[2]
SINGLE = ROOT / "dist" / "genoarch.html"


def chrome_path() -> str | None:
    for candidate in (os.environ.get("GENOARCH_CHROME"), *(shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"))):
        if candidate:
            return candidate
    return None


@pytest.fixture(scope="module")
def single_file():
    if not SINGLE.is_file():
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_static.py")], cwd=ROOT, capture_output=True, text=True, timeout=600)
        assert done.returncode == 0, done.stderr[-1500:]
    assert SINGLE.is_file()
    return SINGLE


def test_the_single_file_computes_and_shows_a_result_with_no_network_request(single_file):
    args = ["--disable-gpu", "--disable-dev-shm-usage", "--no-proxy-server", "--proxy-bypass-list=*", "--host-resolver-rules=MAP * ~NOTFOUND"]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        args.append("--no-sandbox")
    with sync_api.sync_playwright() as p:
        try:
            found = chrome_path()
            browser = p.chromium.launch(executable_path=found, headless=True, args=args) if found else p.chromium.launch(headless=True, args=args)
        except Exception as exc:
            pytest.skip(f"no usable Chrome or Chromium: {str(exc)[:120]}")
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, service_workers="block")
        ctx.set_default_timeout(60_000)
        refused, seen, errors = [], [], []

        def gate(route, request):
            url = request.url
            seen.append(url.split(",")[0][:40])
            if url.startswith(("file:", "data:", "blob:")):
                route.continue_()
            else:
                refused.append(url[:120])
                route.abort()

        ctx.route("**/*", gate)
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)[:200]))
        page.goto(single_file.as_uri(), wait_until="load")
        page.wait_for_function(
            "() => { const e = document.getElementById('gs-example');"
            " return !!e && /top gene is|could not be computed|not available/.test(e.textContent || ''); }",
            timeout=120_000)
        assert "top gene is FBN1" in page.inner_text("#gs-example")  # the worked example, computed from the index embedded in the file
        page.locator('#gs-example [data-example="marfan"]').click()
        page.wait_for_function("() => !document.getElementById('results').hidden", timeout=120_000)
        summary = page.inner_text("#summary")
        assert "Top gene" in summary and "Top disease" in summary
        howto = page.inner_text("#howto-list")
        assert "0.232" in howto and "0.305" in howto  # the strict pair stands beside the headline pair in the single file too
        browser.close()
    assert refused == [], refused  # the page asked for nothing outside the file
    assert errors == [], errors
    assert all(u.startswith(("file:", "data:", "blob:")) for u in seen), seen
