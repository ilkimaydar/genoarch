"""The worked example: one invented case through every module of this package, from a JSON input file to a printed text.

Run it from the repository root with PYTHONPATH set to the package directories of this package and of the siblings it imports (the README shows the whole
command and a test runs it; the conftest of the tests sets the path for the tests themselves):

    python -m genoarch_evidence_ext.worked_example packages/genoarch_evidence_ext/examples/example_input.synthetic.json

The text it prints is kept as `examples/example_output.golden.txt` and a test compares the two byte for byte. Nothing is sent anywhere: the one request
goes to a replay transport that holds a recorded, invented response. Every choice that the owner has not made is printed with its decision id and the
label DEFAULT_ASSUMED.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from genoarch_connectors import ReplayTransport, fetch
from genoarch_connectors.fixtures_io import SYNTHETIC, Fixture
from genoarch_connectors.wire import Response
from genoarch_curation import SYNTHETIC_TABLES, BridgeInput, Decision, S03Variant, make_item
from genoarch_evidence.entered import screen_user_evidence
from genoarch_resources import Pin
from genoarch_review import AuditChain

from .context import ConstraintRow, HaploRow, gene_context
from .cspec import CspecSpecifications, detect_specification, synthetic_response_body
from .forms import submit_many
from .g2p import combine_from_reads, read_g2p_snapshot
from .licence_gate import RunContext, gate_run
from .review import ExtWorkspace, review_output
from .scores import VepSpliceScores, retrieve_splice_scores
from .settings import DEFAULT_SETTINGS
from .sidecar import build_sidecar, export_stub
from .svi import Transcription, confirm_tables, draft_case_evidence
from .wording import RUO_NOTICE, ensure_tree_clean

_NOTICE_LINE = "SYNTHETIC, not a real person"


def _clock() -> datetime:
    return datetime(2026, 12, 11, 9, 0, 0, tzinfo=timezone.utc)


def _splice_transport(doc: Mapping[str, Any]) -> ReplayTransport:
    adapter = VepSpliceScores()
    keys = [v["id"] for v in doc["variants"]]
    request = adapter.build_request(variant_keys=keys, assembly="GRCh38", egress_gate_passed=True)
    items = []
    for key in keys:
        items.append(
            {
                "input": key,
                "most_severe_consequence": "splice_region_variant",
                "transcript_consequences": [
                    {
                        "gene_symbol": "GENE_A",
                        "transcript_id": "SYN-T1",
                        "consequence_terms": ["splice_region_variant"],
                        "spliceai": doc["splice"]["deltas"][key],
                    }
                ],
            }
        )
    from .scores import region_lines

    for item, line in zip(items, region_lines(keys)):
        item["input"] = line
    body = json.dumps(items, sort_keys=True).encode("utf-8")
    response = Response(200, (("content-type", "application/json"),), body)
    return ReplayTransport([Fixture(kind=SYNTHETIC, fixture_id="syn_splice_1", adapter=adapter.name, request=request, response=response, header={})])


def run(doc: Mapping[str, Any]) -> str:
    """Run the example on a loaded input document and return the text that the command prints (the golden file holds exactly this text)."""
    out: list[str] = [_NOTICE_LINE + f" (case {doc['case_id']})", RUO_NOTICE, ""]
    settings = DEFAULT_SETTINGS
    as_of = doc["as_of"]

    out.append("S4-04 licence gate (predictors, by licence mode)")
    for mode in ("open_only", "academic_nc", "byo"):
        gate = gate_run(doc["predictors"], RunContext(mode=mode), settings=settings)
        out.append(f"  {mode:<11} used: {', '.join(gate['used']) or 'none'}; denied: {', '.join(d['predictor'] for d in gate['denied']) or 'none'}")
    dated = gate_run(doc["predictors"], RunContext(mode="academic_nc", as_of=as_of), settings=settings)
    out.append(f"  academic_nc dated {as_of}: used {', '.join(dated['used']) or 'none'}; reasons {', '.join(sorted({d['reason'] for d in dated['denied']}))}")
    out.append(f"  decision {gate['decisions'][0]['decision_id']} {gate['decisions'][0]['label']} = {gate['decisions'][0]['value']}")
    out.append("")

    ctx = gene_context(
        ["HGNC:1001", "HGNC:1002"],
        [ConstraintRow(**r) for r in doc["constraint_rows"]],
        [HaploRow(**r) for r in doc["haplo_rows"]],
        as_of=as_of,
        settings=settings,
    )
    out.append("S4-09 gene context (adds no points)")
    for g in ctx["genes"]:
        c, h = g["constraint"], g["haploinsufficiency"]
        out.append(
            f"  {g['hgnc_id']}: release {c['release']} reading {c['reading']}; haploinsufficiency archive {h['archive_date']}"
            f" score {h['hi_score']}; adds_points {str(g['adds_points']).lower()}"
        )
    lic, stamp = ctx["licence"]["gnomad"], ctx["decisions"][0]
    out.append(f"  gnomad licence class {lic['class']} ({lic['taint']}); decision {stamp['decision_id']} {stamp['label']}")
    out.append("")

    spec_transport = ReplayTransport(
        [
            Fixture(
                kind=SYNTHETIC,
                fixture_id="syn_cspec_1",
                adapter=CspecSpecifications.name,
                request=CspecSpecifications().build_request(gene="GENE_A"),
                response=Response(200, (("content-type", "application/json"),), synthetic_response_body(doc["cspec_list"])),
                header={},
            )
        ]
    )
    listed = fetch(CspecSpecifications(), spec_transport, clock=_clock, gene="GENE_A")
    banner = detect_specification(listed, gene="GENE_A", as_of=as_of)
    out.append("S4-11 gene-specific specification banner (replayed list, no threshold changes)")
    out.append(f"  found {str(banner['found']).lower()}: {banner['banner']}")
    later = detect_specification(listed, gene="GENE_A", as_of="2026-01-01")
    out.append(f"  as of 2026-01-01: {later['code']}")
    out.append("")

    forms = submit_many(doc["forms"], variant_ids={v["id"] for v in doc["variants"]}, run_as_of=as_of, settings=settings)
    out.append(f"S4-12 evidence forms (wording {forms['wording_status']})")
    out.append(f"  accepted {len(forms['accepted'])}, refused {len(forms['refused'])}")
    for conflict in forms["conflicts"]:
        out.append(f"  conflict {conflict['code']}: {conflict['message']}")
    out.append(f"  decision {forms['decisions'][0]['decision_id']} {forms['decisions'][0]['label']} = {forms['decisions'][0]['value']}")
    out.append("")

    variants = [S03Variant.from_dict(v) for v in doc["variants"]]
    scored = retrieve_splice_scores(
        variants,
        _splice_transport(doc),
        clock=_clock,
        licence_mode="academic_nc",
        release=doc["splice"]["release"],
        egress_gate_passed=True,
        as_of=as_of,
        settings=settings,
    )
    out.append("SB4-03 splice scores through the replay transport")
    out.append(f"  retrieval {scored['retrieval']['code']} origin {scored['retrieval']['origin']} pin size {scored['retrieval']['pin']['size']}")
    for v in scored["variants"]:
        evidence = ", ".join(f"{e['code']} {e['points']:+d}" for e in v["evidence"]) or "none"
        out.append(f"  {v['id']} route {v['route']} evidence {evidence}")
    refused = retrieve_splice_scores(
        variants, _splice_transport(doc), clock=_clock, licence_mode="open_only", release=doc["splice"]["release"], egress_gate_passed=True, settings=settings
    )
    out.append(f"  open_only: {refused['retrieval']['code']}")
    out.append(f"  decision {scored['decisions'][0]['decision_id']} {scored['decisions'][0]['label']} = {scored['decisions'][0]['value']}")
    out.append("")

    pin = Pin(path=doc["g2p"]["pin"]["path"], sha256=doc["g2p"]["pin"]["sha256"], size=doc["g2p"]["pin"]["size"])
    reads = [read_g2p_snapshot(a["csv"].encode("utf-8"), pin, archive_date=a["archive_date"], settings=settings) for a in doc["g2p"]["archives"]]
    combined = combine_from_reads(reads, SYNTHETIC_TABLES, as_of=as_of, settings=settings)
    out.append(f"SB4-07 G2P snapshot reader (fixture only, licence UNVERIFIED; snapshot {combined['snapshot']['snapshot']} {combined['snapshot']['quality']})")
    for g in combined["genes"]:
        out.append(f"  {g['hgnc_id']}: moi {','.join(g['moi']) or 'unknown'}, mechanism set {','.join(g['mechanism_set']) or 'none'}")
    early = combine_from_reads(reads, SYNTHETIC_TABLES, as_of="2025-01-01", settings=settings)
    out.append(f"  as of 2025-01-01: snapshot {early['snapshot']['quality']}")
    out.append(f"  decision {combined['decisions'][0]['decision_id']} {combined['decisions'][0]['label']} = {combined['decisions'][0]['value']}")
    out.append("")

    svi = doc["svi"]

    def _copy(d: Mapping[str, Any]) -> Transcription:
        return Transcription(d["transcriber_ref"], d["citation_ref"], d["transcribed_on"], d["ps2"], d["pm6"], {int(k): v for k, v in d["pm3"].items()})

    confirmed = confirm_tables(_copy(svi["copy_a"]), _copy(svi["copy_b"]))
    out.append(f"SB4-11 point tables from two transcriptions: {confirmed['status']} ({confirmed['tables'].ruleset})")
    drafted = draft_case_evidence(BridgeInput.from_dict(dict(svi["bridge"], as_of=as_of)), confirmed["tables"], settings=settings)
    for d in drafted["drafts"]:
        out.append(f"  draft {d['code']} points {d['points']} status {d['status']} level source {drafted['level_source']}")
    out.append(f"  decision {drafted['decisions'][0]['decision_id']} {drafted['decisions'][0]['label']} = {drafted['decisions'][0]['value']}")
    out.append("")

    chain = AuditChain()
    ws = ExtWorkspace(chain=chain, case_id=doc["case_id"], settings=settings)
    w = doc["workspace"]
    item = make_item("item_1", "4f", w["item"])
    ws.ingest([("item_1", "4f", item.payload)], at=w["ingest_at"])
    d = w["decision"]
    ws.decide(
        Decision(
            item_id="item_1",
            seq=ws.log.next_seq,
            actor=d["actor"],
            at=d["at"],
            action=d["action"],
            reason_code=d["reason_code"],
            bound_sha256=ws.item("item_1").payload_sha256,
        )
    )
    reviewed = review_output(ws, as_of + "T00:00:00Z", w["citation_map"])
    screen = screen_user_evidence(reviewed["s04_hand_off"]["items"], variant_ids={v["id"] for v in doc["variants"]}, run_as_of=as_of)
    out.append(f"SB4-15 curation workspace (policy {reviewed['policy']}, audit rows {reviewed['audit']['rows']})")
    hand_off = reviewed["s04_hand_off"]
    out.append(f"  hand-off to S04: {len(hand_off['items'])} item, refused {len(hand_off['refused'])}; evidence screen accepted {len(screen.accepted)}")
    out.append(f"  reviewed_by edges {len(reviewed['graph_edges'])}, each with an audit row hash: {all(e['audit_hash'] for e in reviewed['graph_edges'])}")
    out.append(f"  decisions {', '.join(s['decision_id'] + ' ' + s['label'] for s in reviewed['decisions'])}")
    out.append("")

    sidecar = build_sidecar(reviewed["s04_hand_off"], as_of=as_of, settings=settings)
    stub = export_stub(sidecar, "seqr", settings)
    out.append("SB4-18 sidecar (shape only)")
    out.append(f"  statements {len(sidecar['statements'])}, vrs_id {sidecar['statements'][0]['vrs_id']}, score files {len(sidecar['score_files'])}")
    out.append(
        f"  seqr export: {stub['kind']} ({stub['abstention']['code']}); decision {sidecar['decisions'][0]['decision_id']} {sidecar['decisions'][0]['label']}"
    )
    text = "\n".join(out) + "\n"
    return ensure_tree_clean(text)


def main(argv: list[str]) -> int:
    """The command: `argv` is the program name and one input file. Returns 0, or 2 when the input is missing or not marked synthetic."""
    if len(argv) != 2:
        sys.stderr.write("usage: python -m genoarch_evidence_ext.worked_example INPUT.json\n")
        return 2
    doc = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    if doc.get("synthetic_notice") != _NOTICE_LINE:
        sys.stderr.write("the input is not marked as synthetic; nothing was run\n")
        return 2
    sys.stdout.write(run(doc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
