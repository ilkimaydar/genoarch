import json
import re

import pytest
from genoarch_dossier import FORMATS, build, load_json, synthetic, verify_content_hash
from genoarch_dossier.canonical import sha256_hex
from genoarch_dossier.cli import main

from .golden_tools import GOLDEN, NAMES, example_text, golden_bytes, regenerate


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("name", NAMES)
def test_regenerating_a_dossier_reproduces_the_golden_file_byte_for_byte(name, fmt):
    assert regenerate(name)[fmt].encode("utf-8") == golden_bytes(name, fmt)


@pytest.mark.parametrize("name", NAMES)
def test_the_committed_example_input_is_what_the_generator_writes(name):
    assert example_text(name) == synthetic.input_text(name)


@pytest.mark.parametrize("name", NAMES)
def test_the_command_line_writes_the_golden_files(name, tmp_path):
    out = tmp_path / "out"
    assert (
        main(
            [
                "render",
                str(GOLDEN.parent.parent / "examples" / f"{name}.input.json"),
                "--format",
                "json",
                "--format",
                "md",
                "--format",
                "html",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    for fmt in FORMATS:
        assert (out / f"dossier.{fmt}").read_bytes() == golden_bytes(name, fmt)


@pytest.mark.parametrize("name", NAMES)
def test_the_golden_json_carries_hashes_that_match_the_example_and_its_own_content(name):
    data = json.loads(golden_bytes(name, "json"))
    assert data["hashes"]["input_sha256"] == sha256_hex(load_json(example_text(name)))
    assert verify_content_hash(build(load_json(example_text(name))))
    blanked = {**data, "hashes": {**data["hashes"], "content_sha256": ""}}
    assert data["hashes"]["content_sha256"] == sha256_hex(blanked)


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("name", NAMES)
def test_golden_files_use_lf_line_ends_one_final_newline_and_no_trailing_space_in_text_formats(name, fmt):
    raw_bytes = golden_bytes(name, fmt)
    text = raw_bytes.decode("utf-8")
    assert b"\r" not in raw_bytes and text.endswith("\n") and not text.endswith("\n\n")
    if fmt != "html":
        assert not any(line.endswith(" ") for line in text.split("\n"))


def test_the_three_goldens_show_the_three_scenarios():
    states = {name: {s["id"]: s["status"] for s in json.loads(golden_bytes(name, "json"))["sections"]} for name in NAMES}
    assert set(states["full_reported"].values()) == {"REPORTED"}
    assert states["abstained_ranking"]["genes_diseases"] == "ABSTAINED" and states["abstained_ranking"]["mechanism"] == "NOT_RUN"
    assert states["denied_stage"]["routing"] == "DENIED"


def test_every_golden_is_labelled_synthetic_and_names_the_stage_examples_it_came_from():
    for name in NAMES:
        data = json.loads(golden_bytes(name, "json"))
        assert data["synthetic"] is True and data["synthetic_label"].startswith("SYNTHETIC EXAMPLE")
        assert len(data["built_from"]) >= 16 and all(re.match(r"S\d{2}_examples|S17_examples", item) for item in data["built_from"])
