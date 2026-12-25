"""Golden outputs of the worked example, byte for byte, and the generated fixtures that feed them."""

from __future__ import annotations

import json

import pytest
from genoarch_connectors.fixtures_io import load_directory
from genoarch_safety import S14Output
from genoarch_safety.__main__ import main, run
from genoarch_safety.fixtures import write_fixtures
from jsonschema import Draft202012Validator

from .helpers import EXAMPLES, PACKAGE_DIR, example_input

GOLDEN = EXAMPLES / "golden"
INPUT = EXAMPLES / "s14_input.synthetic.json"
FORMATS = {"output": "s14_output.golden.json", "step15": "s14_step15.golden.json", "text": "s14_text.golden.txt"}


@pytest.mark.parametrize("fmt", sorted(FORMATS))
def test_the_command_line_output_equals_the_golden_file_byte_for_byte(fmt):
    assert run(INPUT, EXAMPLES / "fixtures", fmt).encode("utf-8") == (GOLDEN / FORMATS[fmt]).read_bytes()


def test_main_writes_the_same_bytes_to_standard_output(capsys):
    assert main([str(INPUT), "--fixtures", str(EXAMPLES / "fixtures"), "--format", "step15"]) == 0
    assert capsys.readouterr().out.encode("utf-8") == (GOLDEN / FORMATS["step15"]).read_bytes()


def test_the_golden_output_validates_against_the_models_and_the_reference_schema():
    data = json.loads((GOLDEN / FORMATS["output"]).read_text(encoding="utf-8"))
    schema = json.loads((PACKAGE_DIR / "tests" / "reference" / "s14_output.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    assert len(data) == 3
    for item in data:
        assert S14Output.model_validate(item).to_dict() == item
        assert not list(validator.iter_errors(item))


def test_the_golden_step15_blocks_carry_the_notice_and_the_research_use_flag():
    blocks = json.loads((GOLDEN / FORMATS["step15"]).read_text(encoding="utf-8"))
    assert len(blocks) == 3 and all(b["research_use_only"] is True and b["notice"].startswith("Research use only; not medical advice.") for b in blocks)
    assert [len(b["flags"]) for b in blocks] == [5, 5, 0] and all(
        b["coverage"] for b in blocks
    )  # the file is key-sorted; the key order of the live block is tested elsewhere


def test_the_golden_files_name_themselves_synthetic():
    note = (GOLDEN / "SYNTHETIC_NOTE.txt").read_text(encoding="utf-8")
    assert note.startswith("SYNTHETIC, not a real person.")
    assert sorted(p.name for p in GOLDEN.iterdir()) == sorted([*FORMATS.values(), "SYNTHETIC_NOTE.txt"])


def test_regenerating_the_fixtures_gives_the_stored_bytes(tmp_path):
    written = write_fixtures(example_input(), tmp_path)
    stored = sorted((EXAMPLES / "fixtures" / "synthetic").glob("SYNTHETIC_*.json"))
    assert sorted(p.name for p in written) == [p.name for p in stored] and len(stored) == 13
    for new, old in zip(sorted(written), stored):
        assert new.read_bytes() == old.read_bytes(), old.name


def test_the_stored_fixtures_load_through_the_connector_loader_and_cover_every_request_of_the_run():
    from .helpers import worked_result

    fixtures = load_directory(EXAMPLES / "fixtures")
    keys = {f.key for f in fixtures}
    assert len(keys) == 13
    needed = {call.request_key for call in worked_result().calls if call.request_key}
    assert needed <= keys
