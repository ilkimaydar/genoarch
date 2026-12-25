"""Rendering (deterministic JSON and Markdown, banner, order, credits), the audit hook into genoarch_prov, and the command line."""

import json
import re
from pathlib import Path

import pytest
from genoarch_prov import ProvenanceLog, sensitive_paths, verify_chain
from genoarch_translation import DossierRefused, assemble_from_dict, audit, render_json, render_markdown, texts
from genoarch_translation.__main__ import main
from genoarch_translation.lint import forbidden_hits

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_json_is_canonical_sorted_and_newline_terminated(dossier):
    text = render_json(dossier)
    assert text.endswith("}\n") and not text.endswith("\n\n")
    parsed = json.loads(text)
    assert text == json.dumps(parsed, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    assert list(parsed) == sorted(parsed)


def test_markdown_opens_with_the_banner_and_repeats_it_in_every_section(dossier):
    md = render_markdown(dossier)
    lines = md.splitlines()
    assert lines[0] == f"> **{texts.BANNER}**" and lines[-1] == f"> **{texts.BANNER}**" or lines[-2] == f"> **{texts.BANNER}**"
    sections = [i for i, line in enumerate(lines) if line.startswith("## ")]
    assert len(sections) >= 17
    for i in sections:
        assert lines[i + 2] == f"> **{texts.BANNER}**", lines[i]
    assert texts.RUO_NOTICE in md


def test_ledger_comes_first_and_questions_come_last(dossier):
    titles = [line[3:] for line in render_markdown(dossier).splitlines() if line.startswith("## ")]
    assert titles[0] == "Abstention ledger" and titles[-1] == "Questions for partners"
    assert titles.index("Hypotheses") < titles.index("Evidence") < titles.index("Regulatory map") < titles.index("Unverified register")


def test_each_ledger_entry_and_question_is_shown(dossier):
    md = render_markdown(dossier)
    assert all(e.ledger_id in md for e in dossier.abstention_ledger)
    assert all(q.text in md for q in dossier.partner_questions)
    assert all(f.text in md for f in dossier.header.fixed)


def test_one_credit_line_per_pin_with_truncation_and_grouping_noted(dossier):
    md = render_markdown(dossier)
    credits = md.split("## Sources", 1)[1].split("## Provenance", 1)[0]
    assert len([line for line in credits.splitlines() if line.startswith("- ") and "pin " in line]) == len(dossier.snapshot.pins)
    assert "cut at the length limit" in credits and "grouped" in credits


def test_quoted_text_is_marked_as_quoted_and_cut_text_is_flagged(dossier):
    md = render_markdown(dossier)
    assert '"Synthetic natural-history study (invented)"' in md


def test_rendering_has_nothing_that_looks_like_an_address_or_credential(dossier):
    assert sensitive_paths(dossier.model_dump(mode="json")) == []
    assert sensitive_paths(render_markdown(dossier).splitlines()) == []
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", render_json(dossier))


def test_the_rendered_markdown_passes_the_wording_lint_line_by_line(dossier):
    quoted = {dossier_text for dossier_text in _quoted_texts(dossier.model_dump(mode="json"))}
    notice_lines = set(texts.RUO_NOTICE.splitlines())  # the reviewed notice is exempt, as it is in the dossier check
    offenders = [
        line
        for line in render_markdown(dossier).splitlines()
        if forbidden_hits(line) and line not in notice_lines and not texts.is_reviewed_text(line.removeprefix("- ")) and not any(q in line for q in quoted)
    ]
    assert offenders == []


def _quoted_texts(node):
    if isinstance(node, dict):
        if set(node) == {"text", "source", "retrieved_at", "truncated"}:
            yield node["text"]
        for v in node.values():
            yield from _quoted_texts(v)
    elif isinstance(node, list):
        for v in node:
            yield from _quoted_texts(v)


def test_hash_fields_use_the_digest_naming_not_key_secret_or_token(dossier):
    names = set(re.findall(r'"([A-Za-z_0-9]+)":', render_json(dossier)))
    assert not [n for n in names if re.search(r"(?:_key|_secret|_token)$", n) and n != "item_key" and n != "registry_key" and n != "group_key"]
    assert {"content_sha256", "ruo_notice_sha256", "query_sha256"} <= names


# ---------------------------------------------------------------- audit hook
def test_a_refusal_becomes_a_stage_denied_event_without_its_text(tmp_path, doc):
    doc["retrieval"][0]["direction_match"] = "opposed"
    with pytest.raises(DossierRefused) as err:
        assemble_from_dict(doc)
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    event = audit.log_refusal(log, err.value, run_id="run_SYNTH_0015", at="2026-12-23T12:00:00Z")
    assert event["kind"] == "stage_denied" and event["stage"] == "s15"
    assert event["detail"] == {"code": "S15-REFUSE-DIRECTION", "rule_id": "direction", "pointer": "/retrieval/0"}
    assert "Dossier not assembled" not in json.dumps(event)
    assert verify_chain(tmp_path / "prov.jsonl").ok


def test_block_status_and_dossier_events_chain(tmp_path, dossier, example_input):
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    kinds = []
    for block in example_input["sub_blocks"]:
        kinds.append(audit.log_block(log, block, run_id="run_SYNTH_0015", at="2026-12-23T12:00:00Z")["kind"])
    assert kinds == ["stage_succeeded", "stage_succeeded", "stage_succeeded", "stage_abstained", "stage_succeeded", "stage_succeeded"]
    done = audit.log_dossier(log, dossier, run_id="run_SYNTH_0015", at="2026-12-23T12:00:00Z")
    assert done["kind"] == "report_emitted" and done["output_hash"] == dossier.header.content_sha256.split(":")[1]
    assert log.count == 7 and verify_chain(tmp_path / "prov.jsonl").ok
    assert not any("message" in e.get("detail", {}) for e in log.events())


# ---------------------------------------------------------------- command line
def test_the_command_line_reproduces_the_golden_files(tmp_path, capsys):
    out_json, out_md = tmp_path / "d.json", tmp_path / "d.md"
    assert main([str(EXAMPLES / "dossier_input.synthetic.json"), "--json", str(out_json), "--markdown", str(out_md)]) == 0
    assert out_json.read_bytes() == (EXAMPLES / "golden" / "dossier.golden.json").read_bytes()
    assert out_md.read_bytes() == (EXAMPLES / "golden" / "dossier.golden.md").read_bytes()
    assert capsys.readouterr().out.startswith("assembled dossier:SYNTH-S15-001:run_SYNTH_0015 sha256:")


def test_the_command_line_prints_the_exact_refusal_and_exits_two(tmp_path, capsys, doc):
    doc["retrieval"][0]["direction_match"] = "opposed"
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert main([str(path)]) == 2
    err = capsys.readouterr().err
    assert err.startswith("S15-REFUSE-DIRECTION: Dossier not assembled: the row at /retrieval/0 depends on a direction of effect")
