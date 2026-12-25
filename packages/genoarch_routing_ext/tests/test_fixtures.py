"""The committed fixtures are what the generator writes (byte for byte)."""

from __future__ import annotations

from pathlib import Path

from .make_fixtures import write_all

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_regenerating_the_fixtures_gives_the_same_bytes(tmp_path):
    written = write_all(tmp_path)
    assert written
    for path in written:
        relative = path.relative_to(tmp_path)
        assert path.read_bytes() == (FIXTURES / relative).read_bytes(), str(relative)
