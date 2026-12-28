"""F07: the public site names no brand domain that does not exist yet.

The About text said that the tool "will live at" a domain that was not registered (UX01 F07). The sentence is gone, the pointer to the issue tracker of
the source repository stays, and no file served from web/ may carry that domain name again: a page, a script, a style sheet, a data file or the
decompressed content of a gzip file. Everything below is read from the files; nothing is typed from memory except the string that must not appear.
"""
from __future__ import annotations

import gzip
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
# Built from two pieces so that this file itself is not a hit when somebody scans the repository for the domain name.
DOMAIN = "genoarch" + ".ai"


def served_files() -> list[Path]:
    return sorted(p for p in WEB.rglob("*") if p.is_file())


def content_of(path: Path) -> bytes:
    data = path.read_bytes()
    if path.suffix == ".gz":
        data = gzip.decompress(data)
    return data


def test_the_domain_name_appears_in_no_file_under_web():
    files = served_files()
    assert len(files) >= 15, "the scan found too few files under web/ to mean anything"
    assert any(p.suffix == ".gz" for p in files), "the gzip index is part of the scan"
    hits = [str(p.relative_to(ROOT)) for p in files if DOMAIN.encode() in content_of(p).lower()]
    assert hits == []


def test_the_scan_would_notice_the_name(tmp_path):
    """The check itself works: a copy of the page with the old sentence put back is a hit, in plain text and inside a gzip file."""
    page = tmp_path / "index.html"
    page.write_text(f"<p>Genoarch will live at {DOMAIN} (domain not yet registered).</p>")
    packed = tmp_path / "x.json.gz"
    packed.write_bytes(gzip.compress(f'{{"note": "{DOMAIN.upper()}"}}'.encode()))
    assert all(DOMAIN.encode() in content_of(p).lower() for p in (page, packed))


def about_section() -> str:
    html = (WEB / "index.html").read_text()
    m = re.search(r'<section class="view prose-view" data-view="about".*?</section>', html, re.S)
    assert m, "the About view was not found"
    return m.group(0)


def test_about_keeps_the_pointer_to_the_issue_tracker_of_the_source_repository():
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", about_section()))
    assert "use the issue tracker of the source repository" in text
    assert 'href="https://github.com/ilkimaydar/genoarch"' in about_section()
    assert "domain" not in text.lower() and "registered" not in text.lower() and "will live" not in text.lower()
    assert re.search(r"<h2>Contact</h2>", about_section())


def test_the_footer_still_links_the_issue_tracker():
    html = (WEB / "index.html").read_text()
    assert 'href="https://github.com/ilkimaydar/genoarch/issues">Issue tracker</a>' in html
