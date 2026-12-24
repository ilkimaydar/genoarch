"""FIX04 item 8 (CLOSE11B N3, SEC02-002): the root Dockerfile's base image is a floating tag; docs/DEPLOY.md says in one line what the owner runs to pin it.

A probe on a document line. No digest is written anywhere, because no registry could be read: the note must name the command and say UNVERIFIED, and must not hold a 64-digit hex string.
"""
# ruff: noqa: E501  (long literal strings and docstring lines; one statement per line reads better here, as in tests/core/test_modelhub_static.py)
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = (ROOT / "docs" / "DEPLOY.md").read_text(encoding="utf-8")
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")


def _note() -> str:
    lines = [ln for ln in DEPLOY.splitlines() if "SEC02-002" in ln and "docker buildx imagetools inspect" in ln]
    assert len(lines) == 1, "docs/DEPLOY.md needs exactly one line that names SEC02-002 and the registry command"
    return lines[0]


def test_the_note_names_the_command_the_file_to_change_and_says_unverified():
    note = _note()
    for needle in ("docker buildx imagetools inspect python:3.12-slim", "root `Dockerfile`", "FROM python:3.12-slim@sha256:", "UNVERIFIED", "infra/drafts/Dockerfile"):
        assert needle in note, needle


def test_no_digest_is_invented_in_the_note_or_the_root_dockerfile_while_the_tag_floats():
    assert re.search(r"[0-9a-f]{64}", _note()) is None
    from_lines = [ln for ln in DOCKERFILE.splitlines() if ln.startswith("FROM ")]
    assert from_lines, "the root Dockerfile has a FROM line"
    for ln in from_lines:
        digest = re.search(r"@sha256:([0-9a-f]{64})$", ln.strip())
        assert digest is not None or "@" not in ln, ln  # either a full digest read by the owner, or the plain tag; never a partial or placeholder digest
