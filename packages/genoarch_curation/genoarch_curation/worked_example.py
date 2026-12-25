"""The worked example: one synthetic case through 4b, 4e, 4f and 4g, from a JSON input file to a printed text.

Run it from the repository root (the conftest of the tests puts the sibling packages on the path; outside the tests set PYTHONPATH to the package directories):

    PYTHONPATH=packages/genoarch_curation:packages/genoarch_schema:packages/genoarch_interop:packages/genoarch_prov:packages/genoarch_resources \\
        python -m genoarch_curation.worked_example packages/genoarch_curation/examples/case_syn0420.synthetic.json

The input carries the header `SYNTHETIC, not a real person`. The point tables used for the de novo draft are PLACEHOLDERS. Nothing here is a clinical result.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, List, Mapping, Sequence

from genoarch_resources import Pin

from . import s04_shim
from .bridge import PLACEHOLDER_TABLES, BridgeInput, bridge, explain
from .mechanism import SYNTHETIC_TABLES, SourceRecord, combine_genes
from .shims import S03Variant
from .splice import PinnedScoreFile, score_variants
from .vocab import RUO_NOTICE
from .workspace import Decision, Workspace, verify_entries


def _evidence(v: Mapping[str, Any]) -> str:
    return ", ".join(f"{e['code']} {e['points']:+d}" for e in v["evidence"]) or "none"


def _abstained(v: Mapping[str, Any]) -> str:
    return ", ".join(a["code"] + (f" ({a['detail']})" if "detail" in a else "") for a in v["abstentions"]) or "none"


def run(doc: Mapping[str, Any]) -> str:
    """Run the example on a loaded input document and return the text that the command prints (the golden file holds exactly this text)."""
    lines: List[str] = [f"{doc['_header']} (case {doc['case_id']})", RUO_NOTICE, ""]

    # 4b: the pinned score file is checked against its pin, then every variant is routed and scored.
    sf = doc["score_file"]
    pin = Pin(path=sf["pin"]["path"], sha256=sf["pin"]["sha256"], size=sf["pin"]["size"])
    scores = PinnedScoreFile.load(sf["source"], sf["release"], sf["text"].encode("utf-8"), pin)
    variants = [S03Variant.from_dict(v) for v in doc["variants"]]
    rows = [r for v in variants for r in scores.lookup(v.id)]
    out4b = score_variants(variants, rows, licence_mode=doc["licence_mode"], operator_profile=doc["operator_profile"], as_of=doc["as_of"][:10])
    lines.append(
        f"4b routing and splice scoring (mode {doc['licence_mode']}, operator profile {doc['operator_profile']}, "
        f"score file pin {'ok' if not scores.problem else scores.problem})"
    )
    for v in out4b["variants"]:
        lines.append(f"  {v['id']}  {v['location_class']:<14} route={v['route']:<14} evidence: {_evidence(v)}; abstentions: {_abstained(v)}")
    for row in out4b["lane_table"]["rows"]:
        lines.append(f"  lane {row['licence_mode']:<11} admits: {', '.join(row['admitted']) or 'nothing'}")
    lines.append("")

    # 4e: a dated source for each gene; the record made by S09 is refused.
    genes = {g: [SourceRecord(**r) for r in recs] for g, recs in doc["genes"].items()}
    out4e = combine_genes(genes, SYNTHETIC_TABLES, as_of=doc["as_of"][:10], archives=doc["archives"])
    lines.append(f"4e mechanism and inheritance source (snapshot {out4e['snapshot']['snapshot']}, {out4e['snapshot']['quality']})")
    for g in out4e["genes"]:
        lines.append(
            f"  {g['hgnc_id']}: moi {','.join(g['moi']) or 'unknown'} ({g['moi_state']}), mechanism set {','.join(g['mechanism_set']) or 'none'}, "
            f"pvs1_allowed {str(g['pvs1_allowed']).lower()}, pp3_cap {g['pp3_cap'] or 'none'}, refused {len(g['rejected'])}, "
            f"abstentions: {', '.join(a['code'] for a in g['abstentions']) or 'none'}"
        )
    lines.append("")

    # 4f: first run, before a person has stated the phenotype-match level; second run, after.
    b = doc["bridge"]
    first = bridge(BridgeInput.from_dict(dict(b, person=b["person_before"], as_of=doc["as_of"][:10])), PLACEHOLDER_TABLES)
    second = bridge(BridgeInput.from_dict(dict(b, person=b["person_after"], as_of=doc["as_of"][:10])), PLACEHOLDER_TABLES)
    lines.append("4f case-evidence bridge, first run (no phenotype-match level stated)")
    lines.extend(
        f"  draft {d['code']} points {d['points']} status {d['status']} gates passed {sum(g['ok'] for g in d['gates'])} of {len(d['gates'])}"
        for d in first["drafts"]
    )
    lines.extend("  needs: " + text for text in explain(first))
    lines.append("4f second run (a person stated level L_mid; the table is a PLACEHOLDER)")
    for d in second["drafts"]:
        lines.append(
            f"  draft {d['code']} points {d['points']} strength {d['strength']} status {d['status']} ruleset {d['ruleset']} "
            f"gates passed {sum(g['ok'] for g in d['gates'])} of {len(d['gates'])}"
        )
    lines.append("")

    # 4g: the draft enters the pending lane; nothing pending is counted; one person accepts it; the replay at the as-of date counts it.
    w = doc["workspace"]
    draft = second["drafts"][0]
    payload = {
        "variant": b["variant"],
        "code": draft["code"],
        "points": draft["points"],
        "evidence_date": w["evidence_date"],
        "citation_ref": w["citation_ref"],
    }
    space = Workspace(policy=w["policy"])
    space.ingest([(draft["draft_id"], "4f", payload)], at=w["ingest_at"])
    before = space.output(w["ingest_at"])
    item = space.item(draft["draft_id"])
    dec = w["decision"]
    entry = space.decide(
        Decision(
            item_id=item.item_id,
            seq=space.log.next_seq,
            actor=dec["actor"],
            at=dec["at"],
            action=dec["action"],
            reason_code=dec["reason_code"],
            bound_sha256=item.payload_sha256,
        )
    )
    after = space.output(doc["as_of"])
    lines.append(f"4g curation workspace (policy {after['policy']})")
    lines.append(
        f"  before any decision: pending {len(before['pending'])}, counted {len(before['replay']['counted'])}; message: {before['abstentions'][0]['message']}"
    )
    lines.append(
        f"  decision at position {entry['seq']}: {dec['actor']} {dec['action']} {draft['code']} with reason {dec['reason_code']}, "
        f"bound to payload {item.payload_sha256[:12]}"
    )
    counted = ", ".join(f"{row['code']} {row['points']:+d}" for row in after["to_s04"]) or "none"
    lines.append(f"  replay at {doc['as_of']}: counted {counted}; pending {len(after['pending'])}; history entries {len(space.log.entries)}")
    lines.append(f"  history chain problems: {len(verify_entries(space.log.entries))}")
    lines.append("")

    # What S04 would see: the 4b PP3 line, the S03 PM2 line, and the curated item. The labels are research-triage bands.
    base = dict(doc["base_points"])
    mine = next((v for v in out4b["variants"] if v["id"] == b["variant"]), None)
    for e in mine["evidence"] if mine else []:
        base[e["code"]] = e["points"]  # the 4b evidence of this variant: PP3 here; nothing when the score file failed its pin
    curated = sum(row["points"] for row in after["to_s04"])
    summary = s04_shim.summarise(base, curated)
    lines.append("S04 preview (integration shim, research-triage band, not a clinical result)")
    lines.append(
        f"  evidence: {', '.join(f'{k} {v:+d}' for k, v in summary['base'].items())}, {draft['code']} {curated:+d} (curated_draft); "
        f"total {summary['total']}; band {summary['tier']}; "
        f"points to LP {summary['points_to']['LP']}, to LB {summary['points_to']['LB']}"
    )
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] = ()) -> int:
    """Command line: one argument, the path of the input file. Prints the text; returns 0."""
    args = list(argv) if argv else sys.argv[1:]
    if len(args) != 1:
        print("usage: python -m genoarch_curation.worked_example INPUT.json", file=sys.stderr)
        return 2
    sys.stdout.write(run(json.loads(Path(args[0]).read_text(encoding="utf-8"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
