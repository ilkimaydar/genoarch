"""FIX04 item 4 (CLOSE11A): infra/drafts/ACTIVATION.md carries the owner step that deletes the repository secret HF_TOKEN.

A probe on a document: the step must name the secret, describe the place in the GitHub settings in words, say that deleting does not revoke the token, say that the
wording of the buttons is UNVERIFIED, and hold no token-shaped string.
"""
# ruff: noqa: E501  (long literal strings and docstring lines; one statement per line reads better here, as in tests/core/test_modelhub_static.py)
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / "infra" / "drafts" / "ACTIVATION.md").read_text(encoding="utf-8")


def _section() -> str:
    parts = TEXT.split("## The repository secret `HF_TOKEN`", 1)
    assert len(parts) == 2, "ACTIVATION.md has no section on the repository secret HF_TOKEN"
    return parts[1]


def test_the_order_list_points_to_the_hf_token_step():
    order = TEXT.split("## Order", 1)[1].split("## Markers", 1)[0]
    assert re.search(r"(?m)^7\. Delete the repository secret `HF_TOKEN`", order)


def test_the_section_names_the_place_in_the_settings_in_words():
    body = _section()
    for words in ("Settings", "Security", "Secrets and variables", "Actions", "Repository secrets", "trash-can", "confirm"):
        assert words in body, words
    assert "owner" in body.lower() and "docs/ARCHITECTURE-HF.md" in body


def test_the_section_says_deleting_does_not_revoke_and_marks_the_wording_unverified():
    body = _section()
    assert "does not revoke the token" in body
    assert re.search(r"UNVERIFIED: the names and the order of the buttons", body) and "not tested against the live" in body


def test_the_file_holds_no_token_shaped_string():
    prefixes = ["h" + "f_", "g" + "hp_", "g" + "ho_", "github_" + "pat_", "s" + "k-"]
    for prefix in prefixes:
        assert re.search(re.escape(prefix) + r"[A-Za-z0-9_\-]{16,}", TEXT) is None, prefix
