"""Shared test helpers: example files and small builders. Everything is SYNTHETIC."""

from __future__ import annotations

from pathlib import Path

from genoarch_landscape import synthetic as base
from genoarch_landscape_ext import synthetic
from genoarch_landscape_ext.files import strip_synthetic_header

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def raw(name: str) -> bytes:
    """The body of one raw example file (header line removed)."""
    return strip_synthetic_header((EXAMPLES / "raw" / name).read_bytes())


def r12_fixture() -> dict:
    return base.replay_fixture()


def release_body(index: int) -> bytes:
    return raw(("orphadata_2026-07.synthetic.xml", "orphadata_2026-12.synthetic.xml")[index])


def xml_with(body: bytes, old: str, new: str) -> bytes:
    text = body.decode("utf-8")
    assert old in text
    return text.replace(old, new, 1).encode("utf-8")


__all__ = ["EXAMPLES", "base", "raw", "r12_fixture", "release_body", "synthetic", "xml_with"]
