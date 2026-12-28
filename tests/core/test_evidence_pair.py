"""The headline pair (0.613 and 0.658, case's own paper in the index) never stands without its strict partner (0.232 and 0.305,
case's own paper withheld) in the public text. Added by REPO03 after the public main corrected the figures (decision D-130)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILES = (
    "README.md", "CHANGELOG.md", "docs/MODEL_CARD.md", "docs/DATA_CARD.md", "docs/ADOPTION.md", "docs/EVALUATION.md", "web/index.html",
    "web/roadmap.html", "web/js/app.js", "web/js/roadmap.js", "core/genoarch_core/method_card.py",
)
HEADLINE = re.compile(r"(?<![\d.])0\.(613|658)(?!\d)")
WINDOW = 20  # lines on each side; the Model card keeps its configuration table 16 lines below the strict table


def test_headline_pair_has_its_strict_partner_nearby() -> None:
    missing = []
    for rel in FILES:
        lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if HEADLINE.search(line):
                near = "\n".join(lines[max(0, i - WINDOW): i + WINDOW + 1])
                if "0.232" not in near or "0.305" not in near:
                    missing.append(f"{rel}:{i + 1}")
    assert not missing, missing


def test_strict_pair_is_in_every_page_that_states_the_headline_pair() -> None:
    for rel in ("README.md", "docs/MODEL_CARD.md", "web/index.html", "web/js/app.js", "core/genoarch_core/method_card.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "0.232" in text and "0.305" in text, rel


def test_readme_and_legal_page_say_the_figures_describe_solved_cases() -> None:
    for rel in ("README.md", "web/index.html"):
        flat = re.sub(r"\s+", " ", (ROOT / rel).read_text(encoding="utf-8"))
        assert "undiagnosed" in flat and ("not a measurement on undiagnosed" in flat or "describe solved, published cases" in flat), rel
