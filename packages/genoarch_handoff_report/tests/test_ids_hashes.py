"""Variant keys, identifier shapes, hashes, provenance references and the audit sink (AD02, AD04, AD13, AD18, AD24, AD29, AD30)."""

import json

import pytest
from genoarch_entry.ids import QUESTION_ID
from genoarch_handoff_report import (
    AuditSink,
    HandoffRefusal,
    audit_line,
    bare,
    canonical_hash,
    check_hex,
    hgvsg_to_key,
    id_problems,
    key_to_display_hgvsg,
    keys_for_display,
    prefixed,
    prov_seq,
    prov_seqs,
    rename_digest_fields,
    variant_id_to_key,
    variant_text_to_key,
)
from genoarch_handoff_report.hashes import legacy_json_dumps_hash, same_digest_both_recipes, shield_risky_names
from genoarch_handoff_report.ids import ID_CLASSES
from genoarch_handoff_report.provenance import KNOWN_ACTIONS, audit_actions_in_chain, rename_evidence_ids
from genoarch_interop import gate_hgvs
from genoarch_prov import EVENT_KINDS
from handoff_helpers import example_input


def test_key_round_trip_through_display_text():
    key = hgvsg_to_key("chr3:g.50000200G>A", "GRCh38")
    assert key == "3-50000200-G-A"
    assert key_to_display_hgvsg(key) == "3:g.50000200G>A"
    assert hgvsg_to_key(key_to_display_hgvsg(key), "GRCh38") == key
    assert variant_text_to_key(key, "GRCh38") == key  # a canonical key passes as it is


@pytest.mark.parametrize("text", ["c.100G>A", "chr3:g.50000200_50000201del", "", "3-50000200-G-A-extra", "chrM:g.100A>G"[:5]])
def test_text_that_is_not_a_substitution_is_refused(text):
    with pytest.raises(HandoffRefusal) as caught:
        hgvsg_to_key(text, "GRCh38")
    assert caught.value.code in ("HR-KEY-TEXT", "HR-KEY-REFUSED")
    assert text not in str(caught.value) or text == ""  # the refusal never repeats the input


def test_a10_text_is_refused_by_the_shipped_hgvs_gate_so_it_is_display_only():
    gated = gate_hgvs("chr3:g.50000200G>A")
    assert (gated.status, gated.code) == ("refused", "E_HGVS_NO_ACCESSION")  # no accession: the A10 text cannot be a wire form (IF02-002)
    assert gate_hgvs("NC_000003.12:g.50000200G>A").key == hgvsg_to_key("chr3:g.50000200G>A", "GRCh38")  # with an accession the gate gives the same key


def test_mitochondrial_and_indel_keys_have_no_display_text_and_are_held_back():
    shown, held = keys_for_display(["3-50000200-G-A", "MT-3243-A-G", "7-100-AC-A"])
    assert shown == ["3:g.50000200G>A"]
    assert [row["key"] for row in held] == ["MT-3243-A-G", "7-100-AC-A"]
    with pytest.raises(HandoffRefusal):
        key_to_display_hgvsg("MT-3243-A-G")


def test_bare_m_becomes_mt_and_bad_ids_are_refused():
    assert variant_id_to_key("M-100-A-G") == "MT-100-A-G"
    assert variant_id_to_key("7-100000100-C-T") == "7-100000100-C-T"
    with pytest.raises(HandoffRefusal):
        variant_id_to_key("not a key")


def test_identifier_shapes_follow_the_shipped_patterns():
    assert id_problems(case_id="case_synth0001", run_id="run_synth0001", question_id="q_abcdefgh", variant_key="3-50000200-G-A") == []
    bad = dict(id_problems(case_id="SYNTH-0001", run_id="run_x", question_id="Q1", variant_key="chr3:g.50000200G>A"))
    assert set(bad) == {"case_id", "run_id", "question_id", "variant_key"}
    assert QUESTION_ID.match("q_abcdefgh") and not QUESTION_ID.match("Q1")  # the entry package and this package agree on the question id form
    assert set(ID_CLASSES) >= {"case_id", "run_id", "question_id", "variant_key"}


def test_hash_prefix_round_trip_and_checks():
    digest = canonical_hash({"a": 1})
    assert prefixed(digest) == "sha256:" + digest and bare(prefixed(digest)) == digest
    assert check_hex(digest) == digest
    for bad in ("", "abc", "sha256:" + "z" * 64, "A" * 64):
        with pytest.raises(HandoffRefusal):
            check_hex(bad)


def test_one_canonical_hash_and_the_old_recipe_differs_on_floats():
    assert canonical_hash({"x": 1.0, "y": [1e-07]}) == canonical_hash({"y": [1e-07], "x": 1.0})
    assert same_digest_both_recipes({"k": "v"}) is True
    assert same_digest_both_recipes({"x": 1.0}) is False  # json.dumps writes 1.0 where the canonical form writes 1 (IF02-098)
    assert legacy_json_dumps_hash({"x": 1.0}) != canonical_hash({"x": 1.0})
    with pytest.raises(HandoffRefusal):
        canonical_hash({"x": float("nan")})


def test_digest_field_renames_and_risky_names():
    renamed = rename_digest_fields({"item_key": "a" * 64, "nested": [{"hypothesis_key": "b" * 64}]})
    assert renamed == {"item_digest": "a" * 64, "nested": [{"hypothesis_hash": "b" * 64}]}
    assert shield_risky_names({"item_key": "a" * 64})
    # a name that is not in the table is left alone (negative case): the scan still finds it, so the caller sees it
    unknown = {"other_key": "c" * 64}
    assert rename_digest_fields(unknown) == unknown and shield_risky_names(unknown)
    data = example_input()
    assert shield_risky_names(data) == [] and shield_risky_names(json.loads(json.dumps(renamed))) == []


def test_provenance_reference_forms():
    assert [prov_seq(x) for x in (3001, "3001", "prov_event:3001")] == [3001, 3001, 3001]
    assert prov_seqs(["prov_event:1", 1, "2"]) == [1, 2]
    for bad in (True, -1, "prov:1", "x", None, 1.5):
        with pytest.raises(HandoffRefusal):
            prov_seq(bad)
    assert rename_evidence_ids({"evidence_edge_ids": ["a"]}) == {"evidence_ids": ["a"]}
    with pytest.raises(HandoffRefusal):
        rename_evidence_ids({"evidence_edge_ids": [], "evidence_ids": []})


def test_audit_lines_stay_outside_the_chain_and_refuse_extra_fields():
    sink = AuditSink()
    line = sink.append({"action": "consent.event", "case_ref": "case_synth0001", "at": "2026-12-23T10:00:00Z", "code": "CE-01"})
    assert json.loads(line)["action"] == "consent.event" and sink.lines == (line,)
    for bad in ({"action": "consent.event", "name": "someone"}, {"action": "not.an.action"}, {"action": "consent.event", "at": "2026-12-23"}):
        with pytest.raises(HandoffRefusal):
            audit_line(bad)
    assert audit_actions_in_chain() == []
    assert not set(KNOWN_ACTIONS) & set(EVENT_KINDS)
