"""UX04-08 and UX03-13 (INT08): the optional build-information file exists, so a first load logs no 404.

progress.js asks for data/build-info.json on every load of the first page; the footer shows the first 7 characters of the commit the site was built from, or
the word 'unknown' (F36). The file was never in the tree, so every first load drew one HTTP 404 and one console error (UX03-13: 49 of 49 requests; UX04-08:
68 of 68 runs). The page already tolerated the missing file, so the repair is the file, not a change of the code that reads it: web/data/build-info.json
says 'unknown', which is exactly what the footer showed without it. A deploy that knows the commit writes the real identifier over it.
The real-browser test that no failed request remains is tests/browser/test_no_failed_requests.py (opt-in).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "web" / "data" / "build-info.json"


def test_the_file_the_page_asks_for_is_in_the_data_folder_and_parses():
    assert FILE.is_file(), "the page requests data/build-info.json on every load; without the file the host answers 404 (UX04-08)"
    doc = json.loads(FILE.read_text(encoding="utf-8"))
    assert doc["format"] == "genoarch-build"


def test_a_committed_file_cannot_name_the_commit_it_is_in_so_it_says_unknown():
    doc = json.loads(FILE.read_text(encoding="utf-8"))
    assert doc["commit"] == "unknown"
    assert not re.search(r"\b[0-9a-f]{7,40}\b", json.dumps(doc)), "a stale identifier in the tree would be shown as the build of every copy"


def test_the_page_requests_exactly_this_file_and_nothing_else_for_the_build_identifier():
    progress = (ROOT / "web" / "js" / "progress.js").read_text(encoding="utf-8")
    assert re.findall(r"""\bo\.fetch\(\s*(["'])([^"']*)\1""", progress) == [('"', "data/build-info.json")]


def test_the_page_reads_the_placeholder_as_unknown_the_same_as_a_missing_file():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    script = (
        "const P = require(process.argv[1]); const body = process.argv[2];"
        "const doc = { getElementById: () => null };"
        "(async () => {"
        " const found = await P.readBuild({ doc, local: false, fetch: async () => ({ ok: true, json: async () => JSON.parse(body) }) });"
        " const missing = await P.readBuild({ doc, local: false, fetch: async () => ({ ok: false, json: async () => ({}) }) });"
        " process.stdout.write(JSON.stringify({ found, missing }));"
        "})();"
    )
    out = subprocess.run([node, "-e", script, str(ROOT / "web" / "js" / "progress.js"), FILE.read_text(encoding="utf-8")],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-1500:]
    both = json.loads(out.stdout)
    assert both["found"] == both["missing"] == {"commit": "unknown", "short": "unknown"}


def test_the_site_build_copies_the_file_with_the_rest_of_web():
    build = (ROOT / "scripts" / "build_static.py").read_text(encoding="utf-8")
    assert "shutil.copytree(web, site)" in build  # dist/site, and so dist/hf-space, carry web/data/build-info.json without a special step
