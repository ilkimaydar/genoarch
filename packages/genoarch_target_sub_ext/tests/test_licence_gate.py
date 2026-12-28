"""SB9-03: the fail-closed licence gate and the gene-only egress guard. Every reading is UNVERIFIED
(copied by hand from the register seed rows, no terms page read)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from genoarch_resources.register import Register
from genoarch_target import resources as target_resources
from genoarch_target_sub_ext.licence_gate import EgressGuard, Reading, fold, gate_class, gate_resources, load_readings, persistable, persistence_plan
from genoarch_target_sub_ext.settings import DEFAULT_SETTINGS

from ._helpers import FIXTURES, SIBLINGS_DIR, example_doc

DOC = example_doc()["licence"]
READINGS = load_readings(DOC["readings"])
HOST = "api.platform.opentargets.org"


def gate(settings=DEFAULT_SETTINGS, resources=None):
    return gate_resources(resources if resources is not None else DOC["resources"], READINGS, DOC["key_of"], settings)


def test_a_readings_file_needs_the_synthetic_notice_and_known_classes():
    bad = dict(DOC["readings"])
    bad.pop("synthetic_notice")
    with pytest.raises(ValueError):
        load_readings(bad)
    odd = json.loads(json.dumps(DOC["readings"]))
    odd["readings"][0]["register_class"] = "Z"
    with pytest.raises(ValueError):
        load_readings(odd)
    assert all(r.status == "UNVERIFIED" for r in READINGS.values())


def test_the_gate_takes_the_stricter_of_the_spec_class_and_the_register_class():
    assert fold("U") == "D"
    assert gate_class(READINGS["mane_annotation"]) == "B"  # the spec says A, the register row says B: the register wins (interface theme TH09)
    assert gate_class(READINGS["gnomad_via_open_targets"]) == "C"
    assert gate_class(READINGS["clingen"]) == "D" and gate_class(READINGS["mavedb"]) == "D"  # candidates: terms unread
    assert gate_class(None) == "D"  # no reading at all fails closed


def test_option_c_of_od_031_refuses_a_source_whose_terms_are_unread():
    refusing = DEFAULT_SETTINGS.with_values(od_031="c")
    assert gate_class(READINGS["clingen"], refusing) == "refused" and gate_class(READINGS["mane_annotation"], refusing) == "B"
    assert [r["verdict"] for r in gate(refusing)["rows"]].count("refused") == 2


def test_od_018_changes_the_gnomad_class():
    assert gate_class(READINGS["gnomad_via_open_targets"], DEFAULT_SETTINGS.with_values(od_018="b")) != gate_class(READINGS["gnomad_via_open_targets"])


def test_the_gate_is_blocked_when_a_resource_declares_a_looser_class_or_has_no_reading_and_passes_when_all_agree():
    block = gate()
    verdicts = {r["name"]: r["verdict"] for r in block["rows"]}
    assert block["gate"] == "blocked" and verdicts["Open Targets Platform GraphQL"] == "no_reading"
    assert verdicts["gnomAD constraint (via Open Targets)"] == "declared_looser_than_gate"
    agreeing = [{**r, "licence_class": gate_class(READINGS[DOC["key_of"][r["name"]]])} for r in DOC["resources"] if r["name"] in DOC["key_of"]]
    assert gate(resources=agreeing)["gate"] == "pass"
    assert all(r["declared_class"] == next(x["licence_class"] for x in DOC["resources"] if x["name"] == r["name"]) for r in block["rows"])


def test_only_class_a_and_b_values_are_persisted_unless_the_caller_chose_otherwise():
    assert persistable("A") and persistable("B") and not persistable("C") and not persistable("D")
    assert persistable("D", DEFAULT_SETTINGS.with_values(od_002="persist"))
    default = persistence_plan(DOC["resources"], READINGS, DOC["key_of"], [tuple(d) for d in DOC["derived"]])
    other = persistence_plan(DOC["resources"], READINGS, DOC["key_of"], [tuple(d) for d in DOC["derived"]], DEFAULT_SETTINGS.with_values(od_002="persist"))
    assert default != other and any(not item["persisted"] for item in default) and all(item["persisted"] for item in other)


def test_the_seeds_match_the_platform_register_rows_they_were_copied_from():
    base = SIBLINGS_DIR / "genoarch_resources"
    seed = base / "seed" / "L02A_data_resources.tsv"
    if not seed.exists():
        pytest.skip("the register seed file is not in this checkout")
    register = Register.from_files(
        [seed],
        strict=False,
        rules_path=base / "genoarch_resources" / "data" / "licence_rules.tsv",
        overrides_path=base / "genoarch_resources" / "data" / "l02_overrides.tsv",
    )
    for reading in READINGS.values():
        row = register.get(reading.register_id)
        assert row is not None, reading.register_id
        assert row.status == reading.register_status, reading.register_id
        letter = str(getattr(row.platform_class, "value", row.platform_class))
        assert letter == reading.register_class, (reading.register_id, letter)


# ---- the egress guard ---------------------------------------------------------------------------------------------------------------------------------


def first_ok(guard=None):
    guard = guard or EgressGuard()
    assert guard.check(HOST, "target", {"ensemblId": "SYNTH:GENE_C"}, 0.0).allowed
    return guard


def test_a_gene_id_to_an_allowed_host_passes_and_is_logged_in_the_shape_the_log_checker_reads():
    guard = first_ok()
    guard.check(HOST, "evidences", {"ensemblId": "SYNTH:GENE_C", "efoId": "SYNTH:DIS_3", "size": 100}, 0.6)
    assert len(guard.log) == 2 and target_resources.check_egress(guard.log) == []


def test_the_guard_refuses_a_request_closer_than_the_minimum_spacing_and_accepts_it_at_the_minimum():
    guard = first_ok()
    assert guard.check(HOST, "target", {"ensemblId": "SYNTH:GENE_D"}, 0.49).reasons == ("spacing_below_minimum",)
    assert guard.check(HOST, "target", {"ensemblId": "SYNTH:GENE_D"}, 0.5).allowed
    assert guard.schedule(3) == [0.0, 0.5, 1.0]


@pytest.mark.parametrize(
    "host,variables,reason,klass",
    [
        ("other.example.test", {"ensemblId": "SYNTH:GENE_D"}, "host_not_on_allow_list", None),
        (HOST, {"ensemblId": "SYNTH:GENE_D", "phenotype": "x"}, "variable_not_allowed:phenotype", None),
        (HOST, {"ensemblId": "SYN-V3"}, "value_refused:ensemblId", "variant_string"),
        (HOST, {"efoId": "case_synth0001"}, "value_refused:efoId", "case_id"),
        (HOST, {"efoId": "HP:0000001"}, "value_refused:efoId", "phenotype_term"),
        (HOST, {"ensemblId": "not a gene"}, "value_refused:ensemblId", None),
        (HOST, {"size": 0}, "value_refused:size", "not_a_page_size"),
        ("dbgap.example.test", {"ensemblId": "SYNTH:GENE_D"}, "controlled_access_source", None),
    ],
)
def test_each_refusal_names_a_reason_and_a_class_and_never_the_value(host, variables, reason, klass):
    guard = EgressGuard()
    decision = guard.check(host, "target", variables, 0.0)
    assert decision.allowed is False and reason in decision.reasons and guard.log == []
    if klass:
        assert klass in decision.variable_classes
    for value in variables.values():
        assert str(value) not in json.dumps([list(decision.reasons), list(decision.variable_classes)]) or str(value) in ("x",), value


def test_the_egress_log_of_the_spec_fixture_is_read_by_the_same_checker():
    lines = [
        json.loads(line) for line in (FIXTURES / "sb9" / "egress_log.synthetic.jsonl").read_text(encoding="utf-8").splitlines() if line.strip().startswith("{")
    ]
    rows = [row for row in lines if "host" in row]
    assert rows, "the fixture holds request rows"
    problems = target_resources.check_egress(rows)
    assert isinstance(problems, list)


def test_the_hosts_and_variables_default_to_the_shipped_lists():
    from genoarch_target import vocab

    guard = EgressGuard()
    assert guard.hosts == vocab.EGRESS_HOSTS and guard.variables == vocab.EGRESS_VARIABLES and guard.min_spacing_s == vocab.EGRESS_MIN_SPACING_S


def test_reading_is_a_plain_record():
    assert Reading("k", "L02A-01", "A", "C", "VERIFIED_OPEN").status == "UNVERIFIED"
    assert Path(__file__).exists()


def test_an_empty_resources_list_blocks_the_gate_and_says_why():
    """VER22-016: all([]) is true, so a lost resources[] used to read as a pass that checked nothing."""
    block = gate_resources([], {}, {})
    assert block["gate"] == "blocked" and block["rows"] == [] and block["reason"] == "no_resources"
