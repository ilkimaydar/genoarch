"""The "Cite this run" text (B13, offline part; AT9): composed from genoarch_dag's worked example and genoarch_prov's verified event log."""

from __future__ import annotations

import copy

import pytest
from genoarch_dag.worked_example import run_example
from genoarch_prov import ProvenanceLog
from genoarch_training import CitationTable, CiteBlock, CiteError, ResourceCitation, build_cite_block, render_markdown, render_plain_text
from genoarch_training.cite import SYNTHETIC_STATEMENT, UNVERIFIED_CITATION, UNVERIFIED_STATEMENT

from ._helpers import EXAMPLES, load

SPEC_HASH = "sha256:" + "d" * 64


@pytest.fixture(scope="module")
def example(tmp_path_factory):
    """The worked example of genoarch_dag run through a hash-chained genoarch_prov log: (record dict, verified events)."""
    log = ProvenanceLog(tmp_path_factory.mktemp("prov") / "provenance.jsonl")
    result = run_example(sink=log.append)
    return result.record_dict, log.events()


def table_for(record) -> CitationTable:
    ids = [p["resource"] for p in record["resource_pins"]]
    return CitationTable(
        entries=[
            ResourceCitation(resource=r, citation=f"SYNTHETIC citation for {r}", attribution_statement=f"SYNTHETIC statement for {r}", terms="SYNTHETIC terms")
            for r in ids
        ]
    )


def test_the_block_follows_the_nesting_of_the_spec_contract(example):
    record, events = example
    block = build_cite_block(record, table_for(record), spec_hash=SPEC_HASH, events=events)
    dumped = block.model_dump()
    assert (
        {"platform", "run", "resources_used"} <= set(dumped)
        and {"version", "doi"} <= set(dumped["platform"])
        and {"run_id", "spec_hash", "as_of"} <= set(dumped["run"])
    )
    assert {"id", "pinned_version", "citation", "attribution_statement"} <= set(dumped["resources_used"][0])
    assert block.run.run_id == record["run_id"] and block.run.spec_hash == SPEC_HASH and block.run.as_of == record["request"]["knowledge_asof"]
    assert block.platform.version == "<release tag>" and block.platform.doi.startswith("<version DOI")  # placeholders until the owner sets them (D-SL11-8)


def test_only_pins_that_were_used_are_cited_and_the_refused_one_is_named_with_its_reason(example):
    record, events = example
    refused = {p["resource"] for p in record["resource_pins"] if p["asof_mode"] == "refused"}
    assert refused, "the worked example must hold a refused pin for this test to mean something"
    block = build_cite_block(record, table_for(record), spec_hash=SPEC_HASH, events=events)
    cited = [r.id for r in block.resources_used]
    assert cited == sorted(cited) and not set(cited) & refused
    assert {n.id for n in block.not_cited} >= refused and all("refused" in n.reason for n in block.not_cited if n.id in refused)
    assert set(cited) | {n.id for n in block.not_cited} == {p["resource"] for p in record["resource_pins"]}
    assert block.run.stages_run == sorted(
        {s["stage"] for s in record["stage_runs"] if s["status"] == "SUCCEEDED"}
    )  # abstained and denied stages are not listed
    assert block.missing == []


def test_a_pin_without_a_sha256_is_not_cited():
    record = load(EXAMPLES / "run_record.synthetic.json")
    record["resource_pins"][0].pop("sha256")
    block = build_cite_block(record, CitationTable())
    assert record["resource_pins"][0]["resource"] in {n.id for n in block.not_cited}
    assert any("SHA-256" in n.reason for n in block.not_cited)


def test_a_resource_without_a_citation_says_unverified_and_is_listed_as_missing(example):
    record, _ = example
    full = build_cite_block(record, table_for(record), spec_hash=SPEC_HASH)
    used = full.resources_used[0].id
    partial = CitationTable(
        entries=[e if e.resource != used else ResourceCitation(resource=used, citation="SYNTHETIC citation only") for e in table_for(record).entries]
    )
    block = build_cite_block(record, partial, spec_hash=SPEC_HASH)
    row = next(r for r in block.resources_used if r.id == used)
    assert row.citation == "SYNTHETIC citation only" and row.attribution_statement == UNVERIFIED_STATEMENT and block.missing == [used]
    empty = build_cite_block(record, CitationTable(), spec_hash=SPEC_HASH)
    assert used in empty.missing and all(r.citation == UNVERIFIED_CITATION and r.attribution_statement == UNVERIFIED_STATEMENT for r in empty.resources_used)
    assert "UNVERIFIED" in render_plain_text(empty) and "UNVERIFIED" in render_markdown(empty)
    assert build_cite_block(record, CitationTable()).run.spec_hash.startswith("UNVERIFIED")


def test_the_case_reference_governance_id_and_input_hashes_never_appear(example):
    record, events = example
    request = record["request"]
    secrets_of_the_case = [str(request["case_ref"]), str(request["governance_id"])] + [str(v) for v in request["case_input_hashes"].values()]
    assert all(len(v) >= 6 for v in secrets_of_the_case)
    block = build_cite_block(record, table_for(record), spec_hash=SPEC_HASH, events=events)
    everything = block.model_dump_json() + render_plain_text(block) + render_markdown(block)
    for value in secrets_of_the_case:
        assert value not in everything
    assert block.run.case_id is None  # a case id is printed only when the caller passes one


def test_a_demo_case_id_and_the_synthetic_statement_are_added_only_when_asked(example):
    record, _ = example
    plain = build_cite_block(record, table_for(record))
    demo = build_cite_block(record, table_for(record), case_id="SYNTH-0001", synthetic_case=True)
    assert SYNTHETIC_STATEMENT not in plain.statements and SYNTHETIC_STATEMENT in demo.statements and ", case SYNTH-0001," in render_plain_text(demo)
    assert "case SYNTH-0001" not in render_plain_text(plain)
    assert all("diagnos" not in s.lower() or "not " in s.lower() for s in demo.statements)


def test_tampered_events_stop_the_citation(example):
    record, events = example
    edited = copy.deepcopy(events)
    edited[1]["detail"] = {**edited[1]["detail"], "amount": 99}
    with pytest.raises(CiteError, match="do not verify"):
        build_cite_block(record, table_for(record), events=edited)
    with pytest.raises(CiteError):
        build_cite_block(record, table_for(record), events=events[:2] + events[3:])  # a removed event breaks the chain
    assert build_cite_block(record, table_for(record), events=events).run.run_id == record["run_id"]


@pytest.mark.parametrize(
    "change", [lambda r: r.pop("run_id"), lambda r: r.pop("resource_pins"), lambda r: r.update({"resource_pins": "none"}), lambda r: r.update({"run_id": 5})]
)
def test_a_record_without_a_run_id_or_a_pin_list_is_refused(change):
    record = load(EXAMPLES / "run_record.synthetic.json")
    change(record)
    with pytest.raises(CiteError):
        build_cite_block(record, CitationTable())


def test_the_plain_text_is_one_list_without_a_table_and_the_markdown_is_escaped():
    record = load(EXAMPLES / "run_record.synthetic.json")
    hostile = CitationTable(
        entries=[ResourceCitation(resource="synthetic_release_db", citation="<script>alert(1)</script> | a_b", attribution_statement="[x](y) `z`")]
    )
    block = build_cite_block(record, hostile, spec_hash=SPEC_HASH)
    text = render_plain_text(block)
    assert "|" not in text.replace("<script>alert(1)</script> | a_b", "") and text.count("\n- ") == len(block.resources_used)
    md = render_markdown(block)
    assert "<script>" not in md and "\\<script\\>" in md and "[x](y)" not in md and md.endswith("\n")
    assert render_markdown(block) == render_markdown(copy.deepcopy(block))


def test_a_citation_table_rejects_empty_text_and_extra_fields():
    with pytest.raises(ValueError):
        ResourceCitation(resource="x", citation="")
    with pytest.raises(ValueError):
        ResourceCitation.model_validate({"resource": "x", "surprise": 1})
    assert CitationTable(entries=[ResourceCitation(resource="x")]).get("x") is not None and CitationTable().get("x") is None


def test_the_worked_example_output_equals_its_golden_file():
    record = load(EXAMPLES / "run_record.synthetic.json")
    table = CitationTable.model_validate(load(EXAMPLES / "citations.synthetic.json"))
    block = build_cite_block(record, table, spec_hash=SPEC_HASH, case_id="SYNTH-0001", synthetic_case=True)
    assert render_plain_text(block) == (EXAMPLES / "cite_this_run.golden.txt").read_text(encoding="utf-8")
    assert isinstance(block, CiteBlock) and block.missing == ["synthetic_dated_archive"]
    assert [n.id for n in block.not_cited] == ["synthetic_live_api_expired"]


def test_the_spec_example_names_the_same_fields_as_the_block():
    spec_example = load(EXAMPLES / "cite_this_run.spec_example.synthetic.json")
    assert spec_example["_label"].startswith("SYNTHETIC")
    record = load(EXAMPLES / "run_record.synthetic.json")
    block = build_cite_block(record, CitationTable(), spec_hash=SPEC_HASH).model_dump()
    assert set(spec_example["platform"]) - {"citation_file"} <= set(block["platform"])
    assert set(spec_example["run"]) <= set(block["run"])
    assert set(spec_example["resources_used"][0]) - {"used_for"} <= set(block["resources_used"][0]) | {"terms"}
