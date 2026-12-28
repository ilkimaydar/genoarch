"""SB1-14 (the schemas part): the 2c current-run result follows the SB1 coverage report schema, a byte copy of the spec's own file.

The lenses, limitation payloads, abstentions and parameters that `coverage_for_run` returns are checked item by item against the matching part of the schema,
for the worked example and for a plain VCF; a damaged item is refused, so the check has teeth. Next-evidence kinds, the S17 hook and the report envelope are
not built here. Every input is SYNTHETIC.
"""

import copy
import json

import pytest
from genoarch_variants import ExonTable, coverage_for_run, parse_vcf
from genoarch_variants.abstain import TEMPLATES
from var_helpers import EXAMPLES

jsonschema = pytest.importorskip("jsonschema")

SB1 = EXAMPLES / "spec_copies" / "SB1"
SCHEMA = json.loads((SB1 / "schemas" / "sb1_coverage_report.schema.json").read_text(encoding="utf-8"))
TABLE = ExonTable.from_text((SB1 / "data" / "synthetic_exons.tsv").read_text(encoding="utf-8"))
GENES = ["SYN_GENE_A", "SYN_GENE_B", "SYN_GENE_C", "SYN_GENE_D", "SYN_GENE_X"]


def result(name, genes=GENES):
    parsed = parse_vcf((SB1 / "data" / name).read_text(encoding="utf-8"), require_synthetic_marker=False)
    return coverage_for_run(parsed, TABLE, genes)


def errors(part, items):
    validator = jsonschema.Draft202012Validator(SCHEMA["properties"][part]["items"])
    return [error.message[:120] for item in items for error in validator.iter_errors(item)]


def test_the_lenses_limitations_and_abstentions_of_the_worked_example_follow_the_spec_schema():
    run = result("synthetic_sample.g.vcf")
    assert len(run.lenses) == 4 and len(run.limitations) == 4 and len(run.abstentions) == 2
    assert errors("lenses", run.lenses) == [] and errors("limitations", run.limitations) == [] and errors("abstentions", run.abstentions) == []
    assert list(jsonschema.Draft202012Validator(SCHEMA["properties"]["params"]).iter_errors(run.params)) == []
    assert run.verdict in SCHEMA["properties"]["verdict"]["enum"]


def test_the_abstention_of_a_plain_file_follows_the_spec_schema():
    run = result("synthetic_plain.vcf")
    assert [a["code"] for a in run.abstentions] == ["GVCF_NO_REFERENCE_BLOCKS"] and errors("abstentions", run.abstentions) == []
    assert run.verdict in SCHEMA["properties"]["verdict"]["enum"]


def test_a_damaged_item_is_refused_by_the_schema():
    run = result("synthetic_sample.g.vcf")
    lens = copy.deepcopy(run.lenses[0])
    lens["state"] = "assessed_and_fine"
    unknown = copy.deepcopy(run.lenses[0])
    unknown["invented_field"] = 1
    abstention = copy.deepcopy(run.abstentions[0])
    abstention["code"] = "EMPTY_GENE_LIST"
    ending = copy.deepcopy(run.abstentions[0])
    ending["message"] = ending["message"].replace(" Nothing was sent off your device.", "")
    assert errors("lenses", [lens]) and errors("lenses", [unknown]) and errors("abstentions", [abstention]) and errors("abstentions", [ending])


def test_every_abstention_code_that_the_schema_lists_has_a_template_here():
    codes = SCHEMA["properties"]["abstentions"]["items"]["properties"]["code"]["enum"]
    assert len(codes) == 7 and set(codes) <= set(TEMPLATES)
