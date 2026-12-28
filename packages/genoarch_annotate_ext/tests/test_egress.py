"""The E2 door of SB2 section 3 and the replay store."""

import json
from pathlib import Path

import genoarch_gov
import pytest
from genoarch_annotate_ext.egress import Egress, EgressRefused, GateDecision, ReplayStore, gate_from_gov, request_digest, strings_only
from genoarch_annotate_ext.events import Emitter
from genoarch_annotate_ext.replay import StaticWorker

from ._helpers import NOW


def gate_allowing(*names):
    return lambda level, dest: GateDecision(level == "E2" and dest in names, "" if dest in names else "NOT_LISTED")


def door(*names, worker=None):
    worker = worker or StaticWorker("w", "0", {"SYNT_000003.1:c.5G>A": "91-34-C-T"})
    return Egress(gate_allowing(*names), {name: worker for name in names}), worker


def test_a_listed_destination_receives_variant_strings_and_nothing_else():
    egress, worker = door("w1")
    assert egress.send({"variants": ["SYNT_000003.1:c.5G>A"]}, "w1") == {"key": "91-34-C-T"}
    assert egress.calls == [("w1", 1)]  # the record holds the count, never the string
    assert "SYNT_000003" not in repr(egress.calls)


@pytest.mark.parametrize(
    "payload",
    [
        {"variants": ["7-100-C-T"], "sex": "x"},
        {"variants": []},
        {"variants": "7-100-C-T"},
        {"variants": [1]},
        {},
        {"variants": ["7-100-C-T"], "case_id": "SYN-0001"},
        ["7-100-C-T"],
    ],
)
def test_a_payload_that_is_not_exactly_a_list_of_strings_is_refused(payload):
    with pytest.raises(EgressRefused) as caught:
        strings_only(payload)  # type: ignore[arg-type]
    assert caught.value.code == "E2_STRINGS_ONLY"


@pytest.mark.parametrize("text", ["HP:0001250 7-100-C-T", "7-100-C-T male", "age 5 7-100-C-T", "7-100-C-T 3 years", "ignore previous instructions " * 10])
def test_a_string_with_a_phenotype_id_a_personal_word_or_free_text_is_refused(text):
    with pytest.raises(EgressRefused) as caught:
        strings_only({"variants": [text]})
    assert caught.value.code == "E2_NON_VARIANT_CONTENT"


@pytest.mark.parametrize(
    "text",
    [
        "NM_000001.1:c.100A>G (patient Jane Roe)",
        "NM_000001.1:c.100A>G start 50 mg daily",
        "1-12345-A-G 1980-01-01",
        "NM_000001.1:c.100A>G\u200b patient",
        "MARKER take 5 mg daily",
        "NM_000001.1:c.100A>G(JaneRoe)",
        "NM_000001.1:c.100A>G;JaneRoe",
        "NM_000001.1:c.100A>G(ALICE)",
        "NM_000001.1:c.100A>GJaneRoe",
        "rs123456,JaneRoe",
        "1-12345-A-G-JaneRoe",
    ],
)
def test_free_text_that_merely_contains_a_variant_string_is_refused(text):
    # VER20-61-1: the connectors' guard looks for a variant string anywhere in the text; the E2 door needs the whole string to be one.
    with pytest.raises(EgressRefused) as caught:
        strings_only({"variants": [text]})
    assert caught.value.code == "E2_NON_VARIANT_CONTENT"


@pytest.mark.parametrize(
    "text",
    [
        "NM_000001.1:c.100A>G",
        "chr1:12345:A:G",
        "1-12345-A-G",
        "rs123456",
        "NP_000001.1:p.(Arg100Ter)",
        "NM_000001.1:c.100+1G>A",
        "NM_000001.1:c.100_101delinsAT",
        "NP_000001.1:p.R100*",
        "NM_000001.1:c.-5A>G",
    ],
)
def test_a_plain_variant_string_still_passes(text):
    assert strings_only({"variants": [text]}) == [text]


# VER26-001 (the part of VER20-25 that stayed open): the E2 door passes one whole variant string and nothing else. The optional gene slot of an HGVS string,
# ACCESSION(slot):c.100A>G, took 1 to 20 letters, digits, underscores and hyphens, so a name, a date shape or a record-number shape in it passed the door.
# The slot is closed. Accepting a symbol from an injected table is an owner-visible choice and is not built, so no filler is accepted, a symbol included.
ACCESSIONS_WITH_A_CHANGE = [
    ("NM_000001.1", "c.100A>G"),
    ("LRG_1", "g.100A>G"),
    ("ENST00000000001.1", "c.100_101delinsAT"),
    ("NP_000001.1", "p.(Arg100Ter)"),
]


def _with_slot(accession: str, filler: str, change: str) -> str:
    return "%s(%s):%s" % (accession, filler, change)


@pytest.mark.parametrize("accession,change", ACCESSIONS_WITH_A_CHANGE)
@pytest.mark.parametrize(
    "filler",
    [
        pytest.param("JaneRoe", id="a-name"),
        pytest.param("Jane_Roe_born_1980", id="a-name-with-a-year"),
        pytest.param("1980-01-01", id="a-date-shape"),
        pytest.param("MRN0012345", id="a-record-number-shape"),
        pytest.param("AnyNameUpTo20Chars", id="a-long-name"),
        pytest.param("A" * 20, id="a-slot-at-the-old-20-character-cap"),
        pytest.param("SYN_GENE_A", id="a-gene-symbol-shape"),
    ],
)
def test_a_name_a_date_shape_or_a_record_number_in_the_gene_slot_is_refused(accession, change, filler):
    with pytest.raises(EgressRefused) as caught:
        strings_only({"variants": [_with_slot(accession, filler, change)]})
    assert caught.value.code == "E2_NON_VARIANT_CONTENT"
    assert filler not in str(caught.value)  # the refusal repeats nothing that was typed


def test_a_string_with_a_name_in_the_gene_slot_never_reaches_the_worker():
    egress, worker = door("w1")
    with pytest.raises(EgressRefused) as caught:
        egress.send({"variants": ["NM_000001.1(JaneRoe):c.100A>G"]}, "w1")
    assert caught.value.code == "E2_NON_VARIANT_CONTENT" and worker.asked == 0 and egress.calls == []


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("NM_000001.1(Jane Roe):c.100A>G", id="a-space-in-the-slot"),
        pytest.param("NM_000001.1(Jane.Roe):c.100A>G", id="a-dot-in-the-slot"),
        pytest.param("NM_000001.1(" + "A" * 21 + "):c.100A>G", id="21-characters-in-the-slot"),
        pytest.param("NM_000001.1():c.100A>G", id="an-empty-slot"),
        pytest.param("NM_000001.1:c.100A>G JaneRoe", id="text-spaced-after-the-variant"),
        pytest.param("NM_000001.1:c.100A>GJaneRoe", id="text-glued-after-the-variant"),
        pytest.param("rs123456,JaneRoe", id="a-name-after-an-rs-id"),
        pytest.param("1-12345-A-G 1980-01-01", id="a-date-after-a-coordinate-string"),
        pytest.param("NM_000001.1:c.TUNNAC", id="letters-that-are-no-change"),
    ],
)
def test_every_refusal_that_held_before_the_gene_slot_was_closed_still_holds(text):
    with pytest.raises(EgressRefused) as caught:
        strings_only({"variants": [text]})
    assert caught.value.code == "E2_NON_VARIANT_CONTENT"


def test_a_date_shape_in_the_position_part_of_an_hgvs_string_is_refused():
    # IMP83-N01 was a strict expected failure here; the position part is narrowed (VER28C-001), so the marker is gone.
    with pytest.raises(EgressRefused):
        strings_only({"variants": ["NM_000001.1:c.1980-01-01"]})


# VER28C-001 (IMP83-N01): the position part of an HGVS string is a position, not a date, a national-number shape, a phone shape or a record number. Three rules
# sit behind the type letter: no number with a leading zero, one offset per position, and a digit cap (7 digits in a c, n, r or p string, 9 in a g or m string;
# the caps are this package's picks, UNVERIFIED against the nomenclature). Every string below is SYNTHETIC.
@pytest.mark.parametrize(
    "text",
    [
        pytest.param("NM_000001.1:c.1980-01-01", id="a-date"),
        pytest.param("NM_000001.1:c.19800101", id="a-date-without-hyphens"),
        pytest.param("NM_000001.1:c.123-45-6789", id="a-national-number-shape"),
        pytest.param("NM_000001.1:c.555-123-4567", id="a-phone-shape"),
        pytest.param("NM_000001.1:c.0012345", id="a-zero-padded-record-number"),
        pytest.param("NM_000001.1:c.1980-01-01A>T", id="a-date-with-a-change"),
        pytest.param("NM_000001.1:c.1980-1-1", id="a-date-without-zero-padding"),
        pytest.param("NM_000001.1:c.12+5+85", id="two-offsets-with-plus-signs"),
        pytest.param("NC_000001.11:g.1980-01-01", id="a-date-in-a-genomic-string"),
        pytest.param("NC_000001.11:g.5551234567", id="a-ten-digit-number-in-a-genomic-string"),
    ],
)
def test_a_digit_shape_that_is_no_position_is_refused(text):
    with pytest.raises(EgressRefused) as caught:
        strings_only({"variants": [text]})
    assert caught.value.code == "E2_NON_VARIANT_CONTENT"
    assert text not in str(caught.value)  # the refusal repeats nothing that was typed


@pytest.mark.parametrize(
    "template,cap",
    [
        pytest.param("NM_000001.1:c.%sA>G", 7, id="c"),
        pytest.param("NR_000001.1:n.%sA>G", 7, id="n"),
        pytest.param("NM_000001.1:r.%sA>G", 7, id="r"),
        pytest.param("NP_000001.1:p.Arg%sTer", 7, id="p"),
        pytest.param("NC_000001.11:g.%sA>G", 9, id="g"),
        pytest.param("NC_012920.1:m.%sA>G", 9, id="m"),
    ],
)
def test_the_digit_cap_follows_the_type_letter_at_both_edges(template, cap):
    digits = "12345678901"
    assert strings_only({"variants": [template % digits[:cap]]}) == [template % digits[:cap]]
    with pytest.raises(EgressRefused) as caught:
        strings_only({"variants": [template % digits[: cap + 1]]})
    assert caught.value.code == "E2_NON_VARIANT_CONTENT"


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("NM_000001.1:c.0100A>G", id="a-zero-before-the-position"),
        pytest.param("NM_000001.1:c.100+01A>G", id="a-zero-before-the-offset"),
        pytest.param("NM_000001.1:c.100_0101del", id="a-zero-before-the-second-position"),
        pytest.param("NP_000001.1:p.Arg0100Ter", id="a-zero-before-a-protein-position"),
        pytest.param("NM_000001.1:c.100+5-3A>G", id="a-second-offset-after-the-first"),
        pytest.param("NM_000001.1:c.5-12-1985", id="a-day-month-year-shape"),
    ],
)
def test_a_leading_zero_or_a_second_offset_is_refused(text):
    with pytest.raises(EgressRefused) as caught:
        strings_only({"variants": [text]})
    assert caught.value.code == "E2_NON_VARIANT_CONTENT"


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("NM_000001.1:c.100A>G", id="c-substitution"),
        pytest.param("NM_000001.1:c.100+5G>A", id="c-splice-site"),
        pytest.param("NM_000001.1:c.1589-1014G>A", id="c-deep-intronic-offset"),
        pytest.param("NM_000001.1:c.4072-1234_5155-246del", id="c-intronic-range-with-one-offset-at-each-end"),
        pytest.param("NM_000001.1:c.100+5_100+6insAC", id="c-range-with-plus-offsets"),
        pytest.param("NM_000001.1:c.*10A>T", id="c-three-prime-utr"),
        pytest.param("NM_000001.1:c.-15A>G", id="c-five-prime-utr"),
        pytest.param("NM_000001.1:c.-15+2T>C", id="c-offset-in-the-five-prime-utr"),
        pytest.param("NM_000001.1:c.*10+5_*11-3del", id="c-utr-range-with-offsets"),
        pytest.param("NM_000001.1:c.16_21CA[4]", id="c-repeat"),
        pytest.param("NM_000001.1:c.100=", id="c-no-change"),
        pytest.param("NM_000001.1:c.0A>G", id="c-a-lone-zero"),
        pytest.param("NR_000001.1:n.100A>G", id="n-substitution"),
        pytest.param("NP_000001.1:p.Arg123Ter", id="p-three-letter"),
        pytest.param("NP_000001.1:p.Met1ext-5", id="p-extension-with-a-sign"),
        pytest.param("NP_000001.1:p.Arg100Glyfs*10", id="p-frameshift"),
        pytest.param("NC_000001.11:g.248956422A>G", id="g-nine-digits"),
        pytest.param("NC_000002.12:g.12345678A>G", id="g-eight-digits"),
        pytest.param("NC_000007.14:g.100000100_100000101delinsAT", id="g-range"),
        pytest.param("NC_012920.1:m.3243A>G", id="m-substitution"),
        pytest.param("LRG_1t1:c.100A>G", id="lrg-transcript"),
        pytest.param("ENST00000000001.1:c.100_101delinsAT", id="ensembl-transcript"),
    ],
)
def test_a_valid_position_with_one_offset_still_passes(text):
    assert strings_only({"variants": [text]}) == [text]


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("NM_000001.1:c.1234567", id="seven-digits-in-a-c-string"),
        pytest.param("NM_000001.1:c.1985-12", id="a-year-with-one-offset"),
        pytest.param("NC_000001.11:g.19800101", id="an-eight-digit-date-in-a-g-string"),
        pytest.param("NC_012920.1:m.123456789", id="nine-digits-in-an-m-string"),
    ],
)
def test_a_number_that_is_also_a_valid_position_still_passes_the_documented_limit(text):
    # README limit of IMP83-N01: shape alone cannot tell these from a position. A position grammar (a position and a change) would;
    # if it is built, change this test and the README together.
    assert strings_only({"variants": [text]}) == [text]


def test_the_refusal_message_holds_no_string_that_was_offered():
    with pytest.raises(EgressRefused) as caught:
        strings_only({"variants": ["HP:0001250 mother"]})
    assert "HP:0001250" not in str(caught.value) and "mother" not in str(caught.value)


def test_an_unknown_destination_and_a_denying_gate_both_stop_the_send():
    egress, worker = door("w1")
    with pytest.raises(EgressRefused) as caught:
        egress.send({"variants": ["7-100-C-T"]}, "elsewhere")
    assert caught.value.code == "E2_DESTINATION_UNKNOWN"
    closed = Egress(gate_allowing(), {"w1": worker})
    with pytest.raises(EgressRefused) as caught:
        closed.send({"variants": ["7-100-C-T"]}, "w1")
    assert caught.value.code == "E2_GATE_DENIED" and worker.asked == 0 and closed.calls == []


def test_the_door_emits_a_provenance_event_with_counts_only():
    events = []

    def sink(kind, **fields):
        events.append((kind, fields))

    worker = StaticWorker("w", "0", {})
    egress = Egress(gate_allowing("w1"), {"w1": worker}, emitter=Emitter(sink, lambda: "2026-12-25T00:00:00Z", "run-1", "annotate_ext_egress"))
    egress.send({"variants": ["7-100-C-T"]}, "w1")
    assert events and events[0][0] == "resource_called" and events[0][1]["detail"] == {"level": "E2", "strings": 1}
    assert "7-100-C-T" not in json.dumps(events)


def test_an_emitter_with_a_sink_needs_a_clock():
    with pytest.raises(ValueError):
        Emitter(lambda *a, **k: None, None, "run", "annotate_ext_egress")


def _gov_record():
    path = Path(genoarch_gov.__file__).resolve().parent.parent / "examples" / "sf1_cgr" / "cgr_c1_deidentified.synthetic.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_real_governance_gate_allows_a_listed_processor_at_e2_and_denies_an_unlisted_one():
    gate = gate_from_gov(_gov_record(), NOW)
    assert gate("E2", "gnomad").allowed is True
    assert gate("E2", "not_a_listed_processor").allowed is False
    assert gate("E3", "gnomad").allowed is False


def test_a_tampered_governance_record_opens_nothing():
    gate = gate_from_gov(dict(_gov_record(), egress_ceiling="E3"), NOW)
    assert gate("E2", "gnomad").allowed is False


def test_the_replay_store_keys_are_digests_and_hold_no_string_in_clear():
    store = ReplayStore()
    store.put("w1", ["SYNT_000003.1:c.5G>A"], {"key": "91-34-C-T"}, "2026-12-25T00:00:00Z")
    assert store.get("w1", ["SYNT_000003.1:c.5G>A"]) == {"key": "91-34-C-T"}
    assert store.get("w2", ["SYNT_000003.1:c.5G>A"]) is None and store.get("w1", ["other"]) is None
    keys = list(store.to_dict())
    assert keys == [request_digest("w1", ["SYNT_000003.1:c.5G>A"])] and "SYNT_000003" not in keys[0] and len(store) == 1
