"""F34: the page lists supported browsers only after feature-detecting what it needs.

web/js/a11y.js holds REQUIRED (every browser feature the page's scripts need, with the first version of each browser that has it, from MDN browser-compat-data
8.1.14) and detectSupport(window), which tests each feature on a window object and never reads the user agent string. The tests run the detection under Node on
made-up windows, so no browser is needed, and check that docs/DEPLOY.md gives the same table. The versions were read from the data package on 2026-12-23;
they are the first versions with each feature, not versions on which Genoarch was run (it was run in Chrome for Testing 159 only).
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
A11Y = ROOT / "web" / "js" / "a11y.js"
IDS = ["fetch", "DecompressionStream", "Blob.prototype.stream", "ReadableStream.prototype.pipeThrough", "Response", "TextDecoder", "TextEncoder",
       "Array.prototype.flatMap"]
OPTIONAL = ["URL.createObjectURL", "FileReader", "navigator.clipboard.writeText"]
PRELUDE = """
const A = require(process.argv[1]);
const full = () => {
  const w = { fetch() {}, DecompressionStream: function () {}, Blob: function () {}, ReadableStream: function () {}, Response: function () {},
    TextDecoder: function () {}, TextEncoder: function () {}, Array, URL: { createObjectURL() {} }, FileReader: function () {},
    navigator: { clipboard: { writeText() {} } } };
  w.Blob.prototype.stream = () => {}; w.ReadableStream.prototype.pipeThrough = () => {};
  return w;
};
"""
WITHOUT = """
const w = full();
if (id === "Blob.prototype.stream") w.Blob = function () {};
else if (id === "ReadableStream.prototype.pipeThrough") w.ReadableStream = function () {};
else if (id === "Array.prototype.flatMap") w.Array = function () {};
else delete w[id];
return w;
"""


def node_json(node, body: str):
    code = PRELUDE + f"const out = (() => {{ {body} }})(); process.stdout.write(JSON.stringify(out));"
    return json.loads(subprocess.run([node, "-e", code, str(A11Y)], capture_output=True, text=True, check=True).stdout)


def test_a_window_with_every_feature_passes_and_an_empty_one_lacks_all_of_them(node):
    ok, empty = node_json(node, "return [A.detectSupport(full()), A.detectSupport({})];")
    assert ok["ok"] is True and ok["missing"] == [] and ok["optional_missing"] == []
    assert empty["ok"] is False and [m["id"] for m in empty["missing"]] == IDS
    assert [m["id"] for m in empty["optional_missing"]] == OPTIONAL


def test_each_missing_feature_is_found_alone(node):
    body = ("const res = {}; for (const id of A.REQUIRED.map((r) => r.id)) {"
            " res[id] = A.detectSupport((() => {" + WITHOUT + "})()).missing.map((m) => m.id); } return res;")
    out = node_json(node, body)
    assert out == {i: [i] for i in IDS}


def test_a_window_without_a_readablestream_global_is_judged_by_the_stream_a_blob_gives(node):
    # jsdom has no ReadableStream global, but the page pipes new Blob([...]).stream(), which Node's Blob provides
    body = ("const w = full(); delete w.ReadableStream; w.Blob.prototype.stream = () => ({ pipeThrough() {} }); const a = A.detectSupport(w).ok;"
            " w.Blob.prototype.stream = () => ({}); const b = A.detectSupport(w).missing.map((m) => m.id); return [a, b];")
    ok, missing = node_json(node, body)
    assert ok is True and missing == ["ReadableStream.prototype.pipeThrough"]


def test_the_detection_tests_features_and_does_not_read_the_user_agent(node):
    # a window that claims to be a new Chrome but has no DecompressionStream is unsupported
    ok = node_json(node, "const w = full(); w.navigator.userAgent = 'Chrome/999'; delete w.DecompressionStream; return A.detectSupport(w).ok;")
    assert ok is False
    detection = A11Y.read_text().split("F34:", 1)[1].split("const FORM_CONTROLS", 1)[0]
    assert "userAgent" not in detection and "navigator.appVersion" not in detection


def test_the_page_minimum_is_the_largest_per_feature_version(node):
    support = node_json(node, "return A.detectSupport(full());")
    assert support["minimum"] == {"chrome": "80", "edge": "80", "firefox": "113", "safari": "16.4"}
    assert support["browsers"] == "Chrome 80, Edge 80, Firefox 113, Safari 16.4"
    two = "[{ since: { chrome: '9', safari: '10.1' } }, { since: { chrome: '10', safari: '9.3' } }]"
    assert node_json(node, f"return A.minimumVersions({two});") == {"chrome": "10", "safari": "10.1"}  # numeric, not text, comparison


def test_the_message_names_what_is_missing_and_the_list_is_written_nowhere_else(node):
    message = node_json(node, "const w = full(); delete w.DecompressionStream; return A.unsupportedMessage(A.detectSupport(w));")
    assert message.startswith("This browser cannot run Genoarch: it lacks DecompressionStream (reads the gzip-compressed HPO index).")
    assert "Chrome 80, Edge 80, Firefox 113, Safari 16.4" in message and "MDN browser-compat-data 8.1.14" in message and "Detail" not in message
    page = (ROOT / "web" / "index.html").read_text() + (ROOT / "web" / "js" / "app.js").read_text()
    assert "Firefox 113" not in page  # the list is built from the detection result when something is missing; it is not written on the page


def test_deploy_md_gives_the_same_table_as_the_code(node):
    required = node_json(node, "return A.REQUIRED.map((r) => ({ id: r.id, since: r.since }));")
    doc = (ROOT / "docs" / "DEPLOY.md").read_text().split("## Browser support", 1)[1].split("## Release checklist", 1)[0]
    version = r"(\d+(?:\.\d+)?)"
    row = re.compile(rf"^\| ([A-Za-z.]+) \| [^|]+ \| {version} \| {version} \| {version} \| {version} \|$", re.M)
    rows = {m.group(1): m.groups()[1:] for m in row.finditer(doc)}
    assert set(rows) == {r["id"] for r in required}
    for r in required:
        assert rows[r["id"]] == (r["since"]["chrome"], r["since"]["edge"], r["since"]["firefox"], r["since"]["safari"]), r["id"]
    assert "| **Page as a whole** | the largest of the above | **80** | **80** | **113** | **16.4** |" in doc
    assert "Chrome for Testing\n159" in doc or "Chrome for Testing 159" in doc
