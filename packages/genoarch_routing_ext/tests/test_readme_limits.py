"""The README names the limits that the code has: what the attestation row lacks (VER28C-005) and which new words are package picks (VER28C-006)."""

from __future__ import annotations

from pathlib import Path

from genoarch_routing_ext.settings import ScopePolicy

PACKAGE = Path(__file__).resolve().parents[1]
README = (PACKAGE / "README.md").read_text(encoding="utf-8")


def test_the_missing_archive_id_is_stated_in_the_readme_and_in_the_scope_docstring():
    # VER22-006 stays an owner row (OWN05-176); the gap is stated, not closed.
    assert "no archive id" in README and "OWN05-176" in README and "one per archive" in README
    assert "no archive id" in ScopePolicy.__doc__ and "one per archive" in ScopePolicy.__doc__
