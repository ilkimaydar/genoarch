"""SEC01-027: the Legal view keeps saying that the terms of OMIM, Orphanet and DECIPHER are not verified for this site.

LIC01 (the decision on those terms) is the owner's and is still open. Until it is decided, the sentence stays, and so does the NOTICE text it points to.
When the owner decides, change this test in the same commit as the Legal view and NOTICE. Added by INT06 (CLOSE03: no test guarded the sentence).
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SENTENCE = "The terms of use of these three sources have not been verified for this site"


def legal_view(html: str) -> str:
    start = html.index('data-view="legal"')
    return re.sub(r"\s+", " ", html[start:html.index("</section>", start)])


def sources_item(view: str) -> str | None:
    for item in re.findall(r"<li>(.*?)</li>", view):
        if "OMIM" in item:
            return item
    return None


def test_the_legal_view_names_the_three_sources_and_the_unverified_terms() -> None:
    item = sources_item(legal_view((ROOT / "web" / "index.html").read_text(encoding="utf-8")))
    assert item is not None
    for name in ("OMIM", "Orphanet", "DECIPHER"):
        assert name in item
    assert SENTENCE in item
    assert "NOTICE file</a> records what has been read" in item


def test_the_notice_file_still_says_the_terms_are_not_verified() -> None:
    notice = re.sub(r"\s+", " ", (ROOT / "NOTICE").read_text(encoding="utf-8"))
    assert notice.count("terms not verified by the maintainers") >= 2  # OMIM and Orphanet
    assert "Whether these terms govern the DECIPHER rows of the HPO annotation file is not established by the maintainers" in notice


def test_the_check_fails_when_the_sentence_is_removed() -> None:
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    trimmed = html.replace(SENTENCE, "These three sources are used")
    assert trimmed != html
    assert SENTENCE not in (sources_item(legal_view(trimmed)) or "")
