"""INT11 additions to the tests of the user documents: what the R14 integration changes in docs/user.

Each test ties a sentence of a guide to the file that it speaks about. They fail on the r13 guides: those name the r13 branch, say nothing about the seven
SI1 preview pages and do not list the words that the R14 wave changed on three pages. No network, no clock, no planning folder.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
USER = ROOT / "docs" / "user"
WEB = ROOT / "web"
SI1_PAGES = ["gate", "evidence", "asof", "runs", "export", "account", "review"]


def read(name: str) -> str:
    return (USER / name).read_text(encoding="utf-8")


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


BRANCH = "integration-r16-2026-12-25"  # the one constant that each integration round changes
BRANCH_NAME = re.compile(r"integration-r[0-9]+-2026-12-[0-9]+")
GUIDES_THAT_NAME_THE_BRANCH = ("GETTING_STARTED.md", "PREVIEW_PAGES.md", "PRIVACY_DRAFT.md", "WHAT_IS_BUILT.md")


def test_every_guide_that_names_a_branch_names_the_r16_integration_branch():
    """FIX10A (VER32A-002): the set of branch names in each guide equals the set that the guide must carry,
    so a name of any older round beside the current one fails."""
    for name in GUIDES_THAT_NAME_THE_BRANCH:
        text = read(name)
        assert f"`{BRANCH}`" in text, name
        assert set(BRANCH_NAME.findall(text)) == {BRANCH}, (name, sorted(set(BRANCH_NAME.findall(text))))
    for path in sorted(USER.glob("*.md")):
        if path.name not in GUIDES_THAT_NAME_THE_BRANCH:
            assert set(BRANCH_NAME.findall(path.read_text(encoding="utf-8"))) <= {BRANCH}, path.name


def test_what_is_built_lists_one_row_for_each_of_the_67_package_folders():
    text = read("WHAT_IS_BUILT.md")
    folders = sorted(p.name for p in (ROOT / "packages").iterdir() if p.is_dir() and not p.name.startswith((".", "_")))
    assert len(folders) == 67
    assert "- Packages found under `packages/`: 67." in text
    rows = re.findall(r"^\| `(genoarch_[a-z0-9_]+)` \|", text, re.M)
    assert sorted(rows) == folders


def test_the_guide_names_the_seven_si1_pages_and_each_is_a_preview_that_no_menu_links_to():
    guide = flat(read("PREVIEW_PAGES.md"))
    assert "Seven more preview pages were added to `web/`" in guide and "nobody has opened them in a browser yet" in guide
    others = [p for p in WEB.rglob("*") if p.is_file() and p.suffix in (".html", ".js") and not p.name.startswith("si1_")]
    for name in SI1_PAGES:
        page = WEB / f"si1_{name}.html"
        assert page.is_file(), page
        assert f"`web/si1_{name}.html`" in guide, name
        assert "(preview) - Genoarch</title>" in page.read_text(encoding="utf-8"), name
        for other in others:
            assert f"si1_{name}.html" not in other.read_text(encoding="utf-8", errors="replace"), (name, other.name)


def test_the_words_that_the_r14_wave_changed_are_in_the_page_files_and_in_the_guide():
    ped = (WEB / "js" / "pedigree.js").read_text(encoding="utf-8")
    lim = (WEB / "js" / "limits.js").read_text(encoding="utf-8")
    board = (WEB / "js" / "board.js").read_text(encoding="utf-8")
    assert "give one family per case" in ped and "Rename each person to P, F, M or S1 to S99, and the family to a short code such as FAM1." in ped
    assert "const PED_TEXT_LIMIT = 20000;" in ped
    assert "It lets a flagged word through when a negator such as not or no stands within 60 characters" in lim
    assert "This page could not start: its embedded data failed its own check." in board and '"Steps and roadmap status, table"' in board
    guide = flat(read("PREVIEW_PAGES.md"))
    for needle in (
        "Changed after the r13 integration, by the R14 wave",
        "\"give one family per case\"",
        "rename each person to P, F, M or S1 to S99 and the family to a short code such as FAM1",
        "longer than 20000 characters is refused",
        "a negator such as not or no within 60 characters",
        "This page could not start: its embedded data failed its own check",
        "Steps and roadmap status, table",
    ):
        assert needle in guide, needle
