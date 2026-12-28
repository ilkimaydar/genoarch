"""Golden-file tests: every fixture, parsed by its adapter with a fixed clock, must equal the stored golden JSON.

To refresh the golden files after an intended parser change or a new recording, run this file once with GENOARCH_UPDATE_GOLDEN=1, read
the diff in version control, and commit it. The golden files are parser output, not fixtures: they never hold a response body.
"""

from __future__ import annotations

import json
import os

import pytest
from conn_helpers import GOLDEN_DIR, RETRIEVED_AT, all_fixture_files, to_plain
from genoarch_connectors.errors import ConnectorError
from genoarch_connectors.registry import get_adapter

FIXTURES = all_fixture_files()
UPDATE = os.environ.get("GENOARCH_UPDATE_GOLDEN") == "1"


def _parse(fixture):
    adapter = get_adapter(fixture.adapter)
    try:
        return to_plain(adapter.parse_response(fixture.request, fixture.replay_response(), retrieved_at=RETRIEVED_AT))
    except ConnectorError as exc:
        return {"raises": type(exc).__name__, "message": str(exc)}


@pytest.mark.parametrize("fixture", FIXTURES, ids=[f.fixture_id for f in FIXTURES])
def test_parsed_fixture_equals_golden_file(fixture) -> None:
    actual = _parse(fixture)
    path = GOLDEN_DIR / f"{fixture.fixture_id}.json"
    if UPDATE:
        GOLDEN_DIR.mkdir(exist_ok=True)
        path.write_text(json.dumps(actual, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
        pytest.skip("golden file rewritten")
    assert path.exists(), f"no golden file for {fixture.fixture_id}; run once with GENOARCH_UPDATE_GOLDEN=1 and review it"
    assert actual == json.loads(path.read_text(encoding="utf-8"))


def test_every_golden_file_belongs_to_a_fixture() -> None:
    ids = {f.fixture_id for f in FIXTURES}
    stray = sorted(p.name for p in GOLDEN_DIR.glob("*.json") if p.stem not in ids)
    assert stray == []


def test_golden_files_carry_no_response_body_and_a_fixed_timestamp() -> None:
    for path in GOLDEN_DIR.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if "raises" in data:
            continue
        assert data["retrieved_at"] == RETRIEVED_AT
        assert data["content_hash"].startswith("sha256:")
        assert "body" not in data
