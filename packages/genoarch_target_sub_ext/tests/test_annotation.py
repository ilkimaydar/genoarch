"""SB9-12: the annotation lookup feeds the reach engine of IMP39 and never guesses (LICENCE annotation columns, UNVERIFIED; DEFAULT_ASSUMED SB9-D2, OD-056)."""

from __future__ import annotations

import pytest
from genoarch_target.models import ExpressionIn
from genoarch_target_sub_ext.annotation import COLUMNS, lookup_cds, parse_mane_tsv, reach_with_annotation
from genoarch_target_sub_ext.reach_seeds import seed_table
from genoarch_target_sub_ext.settings import CHOICE_LABEL, DEFAULT_LABEL, DEFAULT_SETTINGS, SYNTHETIC_NOTICE

from ._helpers import EXAMPLES, example_doc

PIN = {"version": "SYN-MANE-0.1", "released": "2026-12-01"}


def _mane_text() -> str:
    return (EXAMPLES / "mane_select.synthetic.tsv").read_text(encoding="utf-8")


def _run(gene: str, capacity, settings=DEFAULT_SETTINGS, rules="seed"):
    doc = example_doc()["reach"]
    table = seed_table(doc["seed"]) if rules == "seed" else rules
    expression = {k: ExpressionIn(**v) for k, v in doc["expression"].items()}
    lookup = lookup_cds(parse_mane_tsv(_mane_text(), PIN), [gene])
    return reach_with_annotation(
        considered=doc["considered"], tissues=doc["tissues"], rules=table, lookup=lookup, capacity=capacity, expression=expression, settings=settings
    )


def test_the_example_annotation_file_has_the_notice_the_header_and_synthetic_ids():
    lines = _mane_text().splitlines()
    assert lines[0] == SYNTHETIC_NOTICE
    assert tuple(lines[1].split("\t")) == COLUMNS
    assert all(line.split("\t")[0].startswith("SYNTH:") for line in lines[2:])


@pytest.mark.parametrize(
    "text",
    [
        "not the notice\n" + "\t".join(COLUMNS) + "\n",
        SYNTHETIC_NOTICE + "\nwrong\theader\n",
        SYNTHETIC_NOTICE + "\n" + "\t".join(COLUMNS) + "\nG\tE\tT\tabc\n",
        SYNTHETIC_NOTICE + "\n" + "\t".join(COLUMNS) + "\nG\tE\tT\t0\n",
        SYNTHETIC_NOTICE + "\n" + "\t".join(COLUMNS) + "\nG\tE\tT\n",
        SYNTHETIC_NOTICE + "\n",  # the notice line alone: no header (VER22-029; this used to raise IndexError)
        SYNTHETIC_NOTICE,
        "",
    ],
)
def test_a_malformed_annotation_file_is_refused(text):
    with pytest.raises(ValueError):  # always the documented error, never an IndexError from the line count
        parse_mane_tsv(text, PIN)


def test_a_file_with_only_the_notice_line_is_refused_for_its_missing_header():
    with pytest.raises(ValueError, match="header"):
        parse_mane_tsv(SYNTHETIC_NOTICE + "\n", PIN)


def test_a_refusal_names_the_line_number_and_never_the_line():
    text = SYNTHETIC_NOTICE + "\n" + "\t".join(COLUMNS) + "\nSECRET_GENE\tE\tT\tnotanumber\n"
    with pytest.raises(ValueError) as error:
        parse_mane_tsv(text, PIN)
    assert "line 3" in str(error.value) and "SECRET_GENE" not in str(error.value)


def test_lookup_found_absent_ambiguous_and_pin_missing():
    table = parse_mane_tsv(_mane_text(), PIN)
    found = lookup_cds(table, ["SYNTH:GENE_C"])
    assert (found.status, found.cds_length_nt, found.transcript) == ("found", 5400, "SYN-TX-C1") and dict(found.pin) == PIN
    assert lookup_cds(table, ["SYNTH:NO_SUCH_GENE"]).status == "absent"
    assert lookup_cds(table, [None]).status == "absent" and lookup_cds(table, []).status == "absent"
    assert lookup_cds(table, ["SYNTH:GENE_E"]).status == "ambiguous" and lookup_cds(table, ["SYNTH:GENE_E"]).cds_length_nt is None
    no_pin = lookup_cds(parse_mane_tsv(_mane_text(), None), ["SYNTH:GENE_C"])
    assert (no_pin.status, no_pin.cds_length_nt, no_pin.pin) == ("pin_missing", None, None)
    assert lookup_cds(parse_mane_tsv(_mane_text(), {"released": "2026-12-01"}), ["SYNTH:GENE_C"]).status == "pin_missing"


def test_a_gene_is_found_by_either_of_its_two_ids():
    text = SYNTHETIC_NOTICE + "\n" + "\t".join(COLUMNS) + "\nSYNTH:HGNC_1\tSYNTH:ENSG_1\tSYN-TX-1\t1200\n"
    table = parse_mane_tsv(text, PIN)
    assert lookup_cds(table, ["SYNTH:HGNC_1"]).cds_length_nt == 1200
    assert lookup_cds(table, ["SYNTH:ENSG_1"]).cds_length_nt == 1200


def test_a_coding_sequence_longer_than_the_entered_capacity_sets_the_fit_fact_false_and_no_cell_is_reachable():
    out = _run("SYNTH:GENE_C", 4700)
    assert out["facts"] == {"coding_sequence_fits_vector": False, "delivery_feasible": None}
    assert out["reach_map"]["inputs"]["cds_length_nt"] == 5400
    assert "S09B-CDS_EXCEEDS_CAPACITY" in out["reach_map"]["flags"] and "S09B-RULE_UNREVIEWED" in out["reach_map"]["flags"]
    assert all(cell["verdict"] != "reachable" for cell in out["reach_map"]["cells"])


def test_a_coding_sequence_within_capacity_sets_the_fit_fact_true_but_delivery_stays_null_under_a_draft_table():
    out = _run("SYNTH:GENE_D", 4700)
    assert out["facts"]["coding_sequence_fits_vector"] is True and out["facts"]["delivery_feasible"] is None
    assert all(cell["verdict"] != "reachable" for cell in out["reach_map"]["cells"])


def test_a_missing_length_or_capacity_gives_no_fact_and_never_a_false_delivery_fact():
    for gene, capacity in (("SYNTH:NO_SUCH_GENE", 4700), ("SYNTH:GENE_E", 4700), ("SYNTH:GENE_C", None)):
        out = _run(gene, capacity)
        assert out["facts"]["coding_sequence_fits_vector"] is None, (gene, capacity)
        assert out["facts"]["delivery_feasible"] is None, (gene, capacity)
    assert _run("SYNTH:GENE_C", None)["reach_map"]["inputs"]["vector_capacity_nt"] is None
    assert "S09B-CAPACITY_MISSING" in _run("SYNTH:GENE_C", None)["reach_map"]["flags"]


def test_the_lookup_status_pin_and_the_licence_reading_are_written_into_the_block():
    out = _run("SYNTH:GENE_C", 4700)
    assert out["lookup"] == {"status": "found", "transcript": "SYN-TX-C1", "pin": PIN}
    assert "UNVERIFIED" in out["licence_note"] and "L02A-53" in out["licence_note"]
    absent = _run("SYNTH:NO_SUCH_GENE", 4700)
    assert absent["lookup"] == {"status": "absent", "transcript": None, "pin": PIN}


def test_the_block_is_labelled_default_assumed_for_both_decisions_and_a_caller_value_changes_the_label():
    out = _run("SYNTH:GENE_C", 4700)
    assert [(a["decision"], a["label"]) for a in out["assumptions"]] == [("SB9-D2", DEFAULT_LABEL), ("OD-056", DEFAULT_LABEL)]
    flipped = _run("SYNTH:GENE_C", 4700, DEFAULT_SETTINGS.with_values(sb9_d2_second_person=False))
    assert [(a["decision"], a["label"]) for a in flipped["assumptions"]] == [("SB9-D2", CHOICE_LABEL), ("OD-056", DEFAULT_LABEL)]
    assert out["assumptions"] != flipped["assumptions"]


@pytest.mark.parametrize("cell", ["\u00b2", "\u0661\u0662", "\uff11\uff12"])
def test_a_length_cell_with_non_ascii_digits_is_refused_by_line_number_and_never_echoed(cell):
    text = SYNTHETIC_NOTICE + "\n" + "\t".join(COLUMNS) + "\nG\tE\tT\t" + cell + "\n"
    with pytest.raises(ValueError) as error:
        parse_mane_tsv(text, PIN)
    assert "line 3" in str(error.value) and cell not in str(error.value)
