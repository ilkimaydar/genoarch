"""F21 and F22 (UX01): the Privacy text names the two things a visitor cannot see (a link to another site, the logs of the host), and the page looks for the
optional API only when the host opted in with a meta tag. The DOM tests use jsdom, not a real browser."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"


def privacy_text() -> str:
    html = (WEB / "index.html").read_text()
    block = re.search(r"<h2[^>]*>Privacy</h2>(.*?)<h2", html, re.S).group(1)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", block)).strip()


@pytest.fixture(scope="module")
def rule(node, tmp_path_factory):
    spec = tmp_path_factory.mktemp("server") / "spec.json"
    spec.write_text("{}")
    proc = subprocess.run([node, str(ROOT / "tests" / "js" / "firstuse_check.mjs"), "server_rule", str(spec)], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-2000:]
    return json.loads(proc.stdout)


# ------------------------------------------------------------------ F21
def test_the_privacy_text_names_external_links_and_host_logs():
    text = privacy_text()
    assert "loads no third-party resources" in text and "locally hosted typefaces" in text  # the earlier sentences stay
    assert ("A link to another site, such as the page of a term on the HPO site, is a normal web request: that site receives the address you open, "
            "which names one term, and your browser’s usual connection details, but not the rest of your list.") in text
    assert ("The host that serves this page may keep ordinary web-server logs of the files it sends, under its own policy, which this page cannot see; "
            "the part of a link after # is not sent to the host.") in text
    assert "The optional server mode is off unless the host turns it on" in text


def test_the_sentences_match_what_the_link_and_the_term_links_do():
    app = (WEB / "js" / "app.js").read_text()
    # the link of Make a link to this list keeps the list after "#", and nothing is put into the query string or the history
    assert re.search(r'`\$\{location\.href\.split\("#"\)\[0\]\}#analyze\?\$\{GE\.permalinkPayload\(state\.terms\)\}`', app)
    assert "history.pushState" not in app and "history.replaceState" not in app and "location.search" not in app
    # every link that opens another site in a new tab is opened without a referrer and without access to this page
    for name in ("index.html", "js/app.js", "js/firstuse.js"):
        text = (WEB / name).read_text()
        for anchor in re.findall(r'<a [^>]*target="_blank"[^>]*>', text):
            assert 'rel="noopener noreferrer"' in anchor, (name, anchor)
    # the term links are the one place a term identifier goes to another site
    assert 'const hpoLink = (id) => `https://hpo.jax.org/browse/term/${encodeURIComponent(id)}`' in app


# ------------------------------------------------------------------ F22
def test_the_shipped_page_does_not_opt_in_and_the_guess_by_host_name_is_gone():
    assert "genoarch-server" not in (WEB / "index.html").read_text()
    app = (WEB / "js" / "app.js").read_text()
    assert "STATIC_HOSTS" not in app and "github.io" not in app and "hf.space" not in app
    assert 'FU.serverDetectionOn(document, location)' in app


def test_a_page_without_the_tag_never_asks_for_health_and_a_page_with_it_does(dom):
    off = dom("server_detect_flow", health={"status": "ok", "ontology_version": "x", "annotation_version": "y"}, noServerTag=True)
    on = dom("server_detect_flow", health={"status": "ok", "ontology_version": "x", "annotation_version": "y"})
    assert off["page_errors"] == [] and on["page_errors"] == []
    assert "health" not in off["requests"] and off["switch_hidden"] is True and off["tag"] is None
    assert "health" in on["requests"] and on["switch_hidden"] is False and on["tag"] == "detect"


def test_the_rule_needs_the_tag_a_served_page_and_no_embedded_index(rule):
    assert rule["detect"] is True and rule["detect_upper_and_spaces"] is True
    assert not any(rule[k] for k in ("off", "empty", "no_tag", "from_disk", "embedded_index", "no_document", "no_location"))


def test_deploy_notes_explain_the_opt_in():
    text = (ROOT / "docs" / "DEPLOY.md").read_text()
    assert '<meta name="genoarch-server" content="detect">' in text
    assert "on every load the page requests `health`" not in text  # the old behaviour is not described as current
    assert "off by default" in text or "opt-in" in text
