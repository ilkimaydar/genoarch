"""Workflow events through `genoarch_prov` (A10 section 3.3 kinds).

One stage per result, counts and codes only, nothing from a case (backlog B9 hooks, SB10-03).
"""

import json
import re

import pytest
from genoarch_compounds import StageDenied, StageFailed, vocab
from genoarch_compounds.provenance import failure_event, output_digest, reading_list_events, s11_events
from genoarch_prov import ProvenanceLog, read_events, verify_chain

from .helpers import reading_list, run_one

AT = "2026-12-25T10:00:00.000Z"


def kinds(path):
    return [e["kind"] for e in read_events(path)]


def test_a_ranked_result_gives_started_resources_and_succeeded_and_the_chain_verifies(tmp_path):
    log = ProvenanceLog(tmp_path / "p.jsonl")
    out = run_one()
    written = s11_events(log, out, run_id="run_demo", at=AT)
    assert written == 2 + len(out.resources) and verify_chain(log.path).ok
    assert kinds(log.path) == ["stage_started"] + ["resource_called"] * len(out.resources) + ["stage_succeeded"]
    last = list(read_events(log.path))[-1]
    assert last["stage"] == vocab.STAGE_NAME and last["output_hash"] == output_digest(out)


def test_an_abstention_gives_stage_abstained_and_an_upstream_skip_gives_stage_skipped(tmp_path):
    empty = run_one(lambda d: d["lane_inputs"]["ENSG_SYN_X"].update(activity_rows=[]))
    log = ProvenanceLog(tmp_path / "a.jsonl")
    s11_events(log, empty, run_id="run_a", at=AT)
    assert kinds(log.path)[-1] == "stage_abstained"
    skipped = run_one(lambda d: d["input"]["targets"][0]["target_assessment"].update(decision="abstain"))
    log2 = ProvenanceLog(tmp_path / "b.jsonl")
    s11_events(log2, skipped, run_id="run_b", at=AT)
    assert kinds(log2.path)[-1] == "stage_skipped"


def test_the_event_details_hold_counts_and_codes_only(tmp_path):
    log = ProvenanceLog(tmp_path / "p.jsonl")
    out = run_one()
    s11_events(log, out, run_id="run_demo", at=AT)
    text = json.dumps(list(read_events(log.path)))
    for compound in out.compounds:
        assert not re.search(r"(?<![A-Za-z0-9-])" + re.escape(compound.compound.parent_chembl) + r"(?![A-Za-z0-9-])", text)
    assert out.case_id not in text and out.gene_symbol not in text


def test_the_digest_is_stable_and_changes_with_the_content():
    assert output_digest(run_one()) == output_digest(run_one())
    assert output_digest(run_one()) != output_digest(run_one(lambda d: d["input"].update(as_of="2023-01-01")))
    assert len(output_digest(reading_list())) == 64


def test_the_reading_list_events_and_the_refusal_events(tmp_path):
    log = ProvenanceLog(tmp_path / "r.jsonl")
    assert reading_list_events(log, reading_list(), run_id="run_r", at=AT) == 2
    assert kinds(log.path) == ["stage_started", "stage_succeeded"]
    refused = reading_list(lambda i: i["case"].update(alias_collides=True))
    assert reading_list_events(log, refused, run_id="run_r", at=AT) == 2
    assert kinds(log.path)[-1] == "stage_abstained" and verify_chain(log.path).ok
    detail = list(read_events(log.path))[-1]["detail"]
    assert detail["codes"] == "AMBIGUOUS_GENE_SYMBOL" and set(detail) <= {"verdict", "n_reports", "n_excluded", "codes", "n_withheld"}


def test_a_malformed_output_is_refused_before_anything_is_written(tmp_path):
    log = ProvenanceLog(tmp_path / "x.jsonl")
    with pytest.raises(Exception):
        reading_list_events(log, {"verdict": "listed"}, run_id="run_x", at=AT)
    assert not (tmp_path / "x.jsonl").exists() or kinds(tmp_path / "x.jsonl") == []


def test_a_stage_failure_and_a_denial_are_logged_with_the_reason_only(tmp_path):
    log = ProvenanceLog(tmp_path / "f.jsonl")
    failure_event(log, StageFailed("lane_read_failed", "lane read failed"), run_id="run_f", at=AT)
    failure_event(log, StageDenied("purpose_not_allowed", "purpose not allowed"), run_id="run_f", at=AT)
    assert kinds(log.path) == ["stage_failed", "stage_denied"]
    assert [e["detail"] for e in read_events(log.path)] == [{"reason": "lane_read_failed"}, {"reason": "purpose_not_allowed"}]
