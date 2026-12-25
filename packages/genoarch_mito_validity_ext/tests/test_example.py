"""The worked example: inputs carry the SYNTHETIC header, the output is byte-stable and equals the committed golden file."""

import json

from ._helpers import EXAMPLES, builder, example_files, example_text

HEADER = "SYNTHETIC, not a real person"


def test_every_input_carries_the_synthetic_header():
    for path in sorted(EXAMPLES.glob("*.tsv")):
        assert path.read_text(encoding="utf-8").split("\n", 1)[0] == HEADER, path.name
    for name in ("synthetic_case.json", "synthetic_case.golden.json"):
        assert json.loads(example_text(name))["synthetic_notice"] == HEADER


def test_the_committed_inputs_equal_the_builder_output():
    mod = builder()
    assert mod.tables() == example_files()
    assert example_text("synthetic_case.json") == mod.dumps(mod.build_input())


def test_the_golden_output_is_byte_stable():
    mod = builder()
    case = json.loads(example_text("synthetic_case.json"))
    first = mod.dumps(mod.run_case(case, example_files()))
    second = mod.dumps(mod.run_case(case, example_files()))
    assert first == second == example_text("synthetic_case.golden.json")


def test_the_golden_output_says_what_the_defaults_did():
    g = json.loads(example_text("synthetic_case.golden.json"))
    assert g["s4a"]["without_table"] == ["COMBINING_TABLE_NOT_SUPPLIED"]
    assert g["s4a"]["output_digest"] != g["s4a"]["digest_under_gnomad_setting"]
    assert g["s4c"]["open_only"]["dropped_submitters"] == ["SYN_PANELAPP_LIKE"] and g["s4c"]["empty_table"] == ["GENCC_TABLE_EMPTY"]
    assert {x["hgnc"]: x["state"] for x in g["s4c"]["genes"]}["GENE_A"] == "CONFLICT"
    assert g["s4d"]["for_s08_accepted"] == [] and g["s4d"]["counts_in_s05_view"] == 0 and g["s4d"]["a8_findings"] == []
    assert any(line.startswith("OPEN_FINDING") for line in g["checks"])
    assert g["s4d"]["model_attestation"]["language_model"] == "none"
