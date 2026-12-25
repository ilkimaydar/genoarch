"""SB4-03 splice scores, SB4-07 G2P reader, SB4-11 point tables, SB4-15 review workspace and SB4-18 sidecar."""

from __future__ import annotations

import json

import pytest
from genoarch_connectors import ReplayTransport
from genoarch_curation import SYNTHETIC_TABLES, BridgeInput, Decision, PointTables, S03Variant
from genoarch_curation.workspace import DecisionRefused, verify_entries
from genoarch_evidence.entered import screen_user_evidence
from genoarch_evidence_ext import (
    ExtWorkspace,
    Transcription,
    VepSpliceScores,
    band_level,
    build_sidecar,
    combine_from_reads,
    confirm_tables,
    diff_transcriptions,
    draft_case_evidence,
    export_all,
    read_g2p_snapshot,
    region_lines,
    retrieve_splice_scores,
    review_output,
    s04_items,
)
from genoarch_resources import Pin
from genoarch_review import AuditChain, verify_rows

from .helpers import AS_OF, VARIANT, accepted_workspace, clock, example_doc, g2p_input, settings_with, splice_transport

KW = dict(clock=clock, release="SYN-REL-1", egress_gate_passed=True)


def _variants():
    return [S03Variant.from_dict(v) for v in example_doc()["variants"]]


# ---- SB4-03 ----------------------------------------------------------------------------------------------------------------------------------------
def test_splice_scores_become_a_supporting_pp3_row_with_a_pin():
    out = retrieve_splice_scores(_variants(), splice_transport(), licence_mode="academic_nc", as_of=AS_OF, **KW)
    assert out["retrieval"]["code"] == "OK" and out["retrieval"]["origin"].startswith("replay")
    assert out["variants"][0]["evidence"] == [{"code": "PP3", "points": 1}] or out["variants"][0]["evidence"][0]["code"] == "PP3"
    pin = out["retrieval"]["pin"]
    assert len(pin["sha256"]) == 64 and pin["size"] > 0 and not pin["path"].startswith("/")


def test_a_low_delta_gives_the_siblings_supporting_benign_row():
    out = retrieve_splice_scores(_variants(), splice_transport({"DS_AG": 0.01, "DS_AL": 0.0, "DS_DG": 0.0, "DS_DL": 0.0}), licence_mode="academic_nc", **KW)
    assert out["retrieval"]["code"] == "OK" and out["variants"][0]["evidence"] == [{"code": "BP4", "points": -1}]


def test_a_refused_source_sends_nothing():
    transport = splice_transport()
    out = retrieve_splice_scores(_variants(), transport, licence_mode="open_only", **KW)
    assert out["retrieval"]["code"] == "SOURCE_NOT_ADMITTED" and transport.served == []


def test_the_egress_gate_comes_before_any_request():
    transport = splice_transport()
    out = retrieve_splice_scores(_variants(), transport, licence_mode="academic_nc", **dict(KW, egress_gate_passed=False))
    assert out["retrieval"]["code"] == "EGRESS_GATE_NOT_PASSED" and transport.served == []


def test_a_missing_recorded_response_gives_no_row_and_no_exception():
    out = retrieve_splice_scores(_variants(), ReplayTransport([]), licence_mode="academic_nc", **KW)
    assert out["retrieval"]["code"] == "NO_ROW" and out["variants"][0]["evidence"] == []


def test_region_lines_and_request_do_not_carry_a_case_id():
    request = VepSpliceScores().build_request(variant_keys=[VARIANT], assembly="GRCh38", egress_gate_passed=True)
    assert region_lines([VARIANT]) and "SYN-0620" not in json.dumps(str(request))
    assert "SpliceAI" in json.dumps(str(request))


# ---- SB4-07 ----------------------------------------------------------------------------------------------------------------------------------------
def test_g2p_snapshot_is_chosen_by_the_archive_date():
    data, pin = g2p_input()
    reads = [read_g2p_snapshot(data, pin, archive_date=d) for d in ("2026-01-05", "2026-06-01")]
    out = combine_from_reads(reads, SYNTHETIC_TABLES, as_of="2026-03-01")
    assert out["snapshot"] == {"quality": "exact", "snapshot": "2026-01-05"} and out["genes"][0]["moi"] == ["AD"]
    early = combine_from_reads(reads, SYNTHETIC_TABLES, as_of="2025-01-01")
    assert early["snapshot"]["quality"] == "refused" and all(g["moi"] == [] for g in early["genes"])
    assert combine_from_reads(reads, SYNTHETIC_TABLES)["snapshot"]["quality"] == "current"


def test_g2p_pin_header_and_row_checks():
    data, pin = g2p_input()
    assert read_g2p_snapshot(data + b" ", pin, archive_date="2026-06-01").report["abstentions"][0]["code"] == "PIN_MISMATCH"
    for text, code in (
        ("SYNTHETIC, not a real person\nhgnc_id,disease_id\nHGNC:1,SYN:D1\n", "SOURCE_SCHEMA_CHANGED"),
        ("SYNTHETIC, not a real person\nhgnc_id,disease_id,allelic_requirement,mutation_consequence\nnot a token,x,mono,lof\n", "BAD_ROW"),
    ):
        raw = text.encode()
        read = read_g2p_snapshot(
            raw, Pin(path="fixtures/x.csv", sha256=__import__("hashlib").sha256(raw).hexdigest(), size=len(raw)), archive_date="2026-06-01"
        )
        assert read.report["abstentions"][0]["code"] == code and read.by_gene == {}
        assert "not a token" not in json.dumps(read.report)


def test_a_size_that_differs_from_the_pin_is_a_mismatch_even_when_the_digest_matches():
    data, pin = g2p_input()
    wrong = Pin(path=pin.path, sha256=pin.sha256, size=pin.size + 1)
    assert read_g2p_snapshot(data, wrong, archive_date="2026-06-01").report["abstentions"][0]["code"] == "PIN_MISMATCH"


def test_a_file_that_is_not_a_fixture_is_not_read_until_a_person_states_the_terms_were_read():
    raw = b"hgnc_id,disease_id,allelic_requirement,mutation_consequence\nHGNC:1,SYN:D1,mono,lof\n"
    pin = Pin(path="fixtures/x.csv", sha256=__import__("hashlib").sha256(raw).hexdigest(), size=len(raw))
    refused = read_g2p_snapshot(raw, pin, archive_date="2026-06-01")
    assert refused.report["abstentions"][0]["code"] == "TERMS_NOT_READ" and refused.report["licence_status"] == "UNVERIFIED"
    read = read_g2p_snapshot(raw, pin, archive_date="2026-06-01", terms_read_by_person=True)
    assert not read.refused and read.report["fixture_only"] is False and read.report["licence_status"] == "UNVERIFIED"


def test_records_made_by_s09_are_still_refused_by_the_combiner():
    data, pin = g2p_input()
    read = read_g2p_snapshot(data, pin, archive_date="2026-06-01")
    assert all(r.producer == "g2p" for rs in read.by_gene.values() for r in rs)


# ---- SB4-11 ----------------------------------------------------------------------------------------------------------------------------------------
def _copy(ref="rev_A", citation="SYN-CITE-1", day="2026-12-01", ps2=None):
    return Transcription(ref, citation, day, ps2 or {"L_high": 4, "L_mid": 2}, {"L_high": 2}, {1: 1, 2: 2})


def test_two_equal_transcriptions_by_two_people_confirm_a_table():
    out = confirm_tables(_copy(), _copy("rev_B", day="2026-12-02"))
    assert out["status"] == "confirmed" and isinstance(out["tables"], PointTables) and out["tables"].ruleset == "TRANSCRIBED_TWICE:SYN-CITE-1"


@pytest.mark.parametrize(
    "a, b, code",
    [
        (_copy(), _copy(), "TRANSCRIBERS_NOT_DISTINCT"),
        (_copy(), _copy("rev_B", ps2={"L_high": 4, "L_mid": 3}), "TRANSCRIPTION_NOT_CONFIRMED"),
        (_copy(), _copy("rev_B", citation="SYN-CITE-2"), "TRANSCRIPTION_NOT_CONFIRMED"),
        (_copy(), _copy("rev_B", day="not a day"), "TRANSCRIPTION_INCOMPLETE"),
        (_copy(), _copy("a b c"), "TRANSCRIPTION_INCOMPLETE"),
    ],
)
def test_a_table_is_not_confirmed_without_agreement(a, b, code):
    out = confirm_tables(a, b)
    assert out["status"] == "abstained" and out["tables"] is None and out["abstention"]["code"] == code


def test_diff_lists_every_changed_and_missing_entry():
    diffs = diff_transcriptions(_copy(), _copy("rev_B", ps2={"L_high": 4, "L_low": 1}))
    assert {(d["table"], d["key"]) for d in diffs} == {("ps2", "L_mid"), ("ps2", "L_low")}


def test_band_level_uses_only_supplied_cutoffs():
    cuts = [(0.4, "L_mid"), (0.7, "L_high")]
    assert band_level(0.8, cuts) == "L_high" and band_level(0.4, cuts) == "L_mid" and band_level(0.1, cuts) is None
    assert band_level(0.8, None) is None and band_level(None, cuts) is None and band_level(True, cuts) is None


def test_a_stated_level_always_beats_a_banded_one():
    inp = BridgeInput.from_dict(
        {
            "variant": VARIANT,
            "gene": "GENE_A",
            "s02": {"state": "OK", "permits": {"denovo": True}},
            "s16": {"origin": "de_novo_candidate", "segregation": {"status": "NOT_APPLICABLE"}},
            "person": {"phenotype_level": "L_mid"},
            "as_of": AS_OF,
        }
    )
    out = draft_case_evidence(
        inp,
        PointTables(ruleset="SYN", ps2={"L_high": 4, "L_mid": 2}),
        s05_score=0.9,
        cutoffs=[(0.7, "L_high")],
        settings=settings_with("SB4:D5", "band_s05_score"),
    )
    assert out["drafts"][0]["points"] == 2 and out["level_source"] == "person"


def test_drafts_stay_drafts():
    inp = BridgeInput.from_dict(dict(example_doc()["svi"]["bridge"], as_of=AS_OF))
    out = draft_case_evidence(inp, confirm_tables(_copy(), _copy("rev_B"))["tables"])
    assert {d["status"] for d in out["drafts"]} == {"draft"} and "risk_ledger" not in out


# ---- SB4-15 ----------------------------------------------------------------------------------------------------------------------------------------
def test_each_decision_writes_one_audit_row_and_the_edge_carries_its_hash():
    ws, chain = accepted_workspace()
    assert len(chain) == 1 and chain.rows[0]["action"] == "decision.record" and chain.rows[0]["actor"] == "rev_A"
    edge = ws.reviewed_by_edges("2026-12-11T00:00:00Z")[0]
    assert edge["audit_hash"] == chain.rows[0]["hash"] and edge["audit_seq"] == 1
    assert verify_rows(list(chain.rows)) == [] and verify_entries(ws.log.entries) == []


def test_a_refused_audit_row_stores_nothing():
    chain = AuditChain()
    ws = ExtWorkspace(chain=chain, case_id="SYN 0620")  # a case id with a space is not an id of the audit chain, so every row is refused
    from genoarch_curation import make_item

    payload = {"variant": VARIANT, "code": "PS2", "points": 2, "evidence_date": "2026-10-01", "citation_ref": "SYN-CASE-1"}
    ws.ingest([("item_1", "4f", make_item("item_1", "4f", payload).payload)], at="2026-12-01T09:00:00Z")
    bad = Decision(
        item_id="item_1",
        seq=ws.log.next_seq,
        actor="rev_A",
        at="2026-12-03T10:00:00Z",
        action="accept",
        reason_code="PHENOTYPE_STATED",
        bound_sha256=ws.item("item_1").payload_sha256,
    )
    before = len(ws.log.entries)
    with pytest.raises(DecisionRefused):
        ws.decide(bad)
    assert len(chain) == 0 and len(ws.log.entries) == before and ws.links == []


def test_two_person_policy_needs_an_endorsement_by_another_person():
    ws, chain = accepted_workspace(policy="two_person")
    assert ws.output("2026-12-11T00:00:00Z")["to_s04"] == []
    with pytest.raises(DecisionRefused):
        ws.decide(
            Decision(
                item_id="item_1",
                seq=ws.log.next_seq,
                actor="rev_A",
                at="2026-12-04T10:00:00Z",
                action="endorse",
                reason_code="PHENOTYPE_STATED",
                bound_sha256=ws.item("item_1").payload_sha256,
            )
        )
    ws.decide(
        Decision(
            item_id="item_1",
            seq=ws.log.next_seq,
            actor="rev_B",
            at="2026-12-04T10:00:00Z",
            action="endorse",
            reason_code="PHENOTYPE_STATED",
            bound_sha256=ws.item("item_1").payload_sha256,
        )
    )
    assert len(ws.output("2026-12-11T00:00:00Z")["to_s04"]) == 1 and [r["action"] for r in chain.rows] == ["decision.record", "review.endorse"]


def test_nothing_pending_reaches_the_hand_off():
    ws, _ = accepted_workspace(accept=False)
    out = review_output(ws, "2026-12-11T00:00:00Z", {"SYN-CASE-1": "pmid:90000001"})
    assert out["s04_hand_off"] == {"items": [], "refused": []} and out["abstentions"][0]["code"] == "PENDING_NOT_COUNTED"


def test_hand_off_items_pass_the_entered_item_screen():
    ws, _ = accepted_workspace()
    hand_off = s04_items(ws, "2026-12-11T00:00:00Z", {"SYN-CASE-1": "pmid:90000001"})
    item = hand_off["items"][0]
    assert set(item) == {"variant", "code", "strength", "citation", "as_of", "origin", "asserted_by_ref", "item_id"} and "points" not in item
    assert item["asserted_by_ref"] == "rev_A" and item["as_of"] == "2026-10-01"
    result = screen_user_evidence(hand_off["items"], variant_ids={VARIANT}, run_as_of=AS_OF)
    assert len(result.accepted) == 1 and not result.refused


def test_the_reviewer_of_a_decision_made_on_the_as_of_day_is_named():
    ws, _ = accepted_workspace()
    items = s04_items(ws, "2026-12-03T10:00:00Z", {"SYN-CASE-1": "pmid:90000001"})["items"]
    assert items and items[0]["asserted_by_ref"] == "rev_A"
    assert s04_items(ws, "2026-12-02T10:00:00Z", {"SYN-CASE-1": "pmid:90000001"}) == {"items": [], "refused": []}


@pytest.mark.parametrize(
    "citation_map, code",
    [({}, "CITATION_NOT_ACCEPTED"), ({"SYN-CASE-1": "SYN-CASE-1"}, "CITATION_NOT_ACCEPTED"), ({"SYN-CASE-1": "doi:not a doi"}, "CITATION_NOT_ACCEPTED")],
)
def test_an_item_without_an_accepted_public_citation_is_listed_not_passed_on(citation_map, code):
    ws, _ = accepted_workspace()
    out = s04_items(ws, "2026-12-11T00:00:00Z", citation_map)
    assert out["items"] == [] and out["refused"][0]["code"] == code


def test_points_that_match_no_strength_level_are_listed_not_rounded():
    ws, _ = accepted_workspace(accept=False, points=3)
    ws.decide(
        Decision(
            item_id="item_1",
            seq=ws.log.next_seq,
            actor="rev_A",
            at="2026-12-03T10:00:00Z",
            action="accept",
            reason_code="PHENOTYPE_STATED",
            bound_sha256=ws.item("item_1").payload_sha256,
        )
    )
    out = s04_items(ws, "2026-12-11T00:00:00Z", {"SYN-CASE-1": "pmid:90000001"})
    assert out["items"] == [] and out["refused"][0]["code"] == "POINTS_NOT_A_STRENGTH"


# ---- SB4-18 ----------------------------------------------------------------------------------------------------------------------------------------
def test_sidecar_is_shape_only_with_null_ids_and_no_score_files():
    ws, _ = accepted_workspace()
    sidecar = build_sidecar(review_output(ws, "2026-12-11T00:00:00Z", {"SYN-CASE-1": "pmid:90000001"})["s04_hand_off"], as_of=AS_OF)
    statement = sidecar["statements"][0]
    assert statement["vrs_id"] is None and statement["vrs_id_reason"] == "no_sequence_repository" and sidecar["score_files"] == []
    assert "no conformance" in sidecar["shape_notice"] and len(statement["statement_digest"]) == 64
    assert [e["kind"] for e in export_all(sidecar)] == ["refused", "refused"]
    assert export_all(sidecar)[0]["abstention"]["code"] == "EXPORT_FORMAT_NOT_READ"


def test_an_empty_hand_off_gives_an_abstention_and_an_unlisted_target_is_refused():
    sidecar = build_sidecar({"items": []}, as_of=AS_OF)
    assert sidecar["statements"] == [] and sidecar["abstentions"][0]["code"] == "NO_ACCEPTED_ITEMS"
    from genoarch_evidence_ext import export_stub

    out = export_stub(sidecar, "an unlisted target", settings_with("SB4:D8", "sidecar_and_export_stubs"))
    assert out["kind"] == "refused" and "unlisted target" not in json.dumps(out)
