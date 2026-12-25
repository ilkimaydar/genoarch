"""Command line for the worked examples: `python -m genoarch_compounds s11|reports|split <input.json>`.

Offline; it reads one synthetic input file and prints a result."""

import json
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from pydantic import ValidationError

from .assemble import run_s11
from .models import LaneInputs, S11Input, S11Output
from .split import no_leak, split_rows
from .treatment_reports import ReportsInput, build_reading_list


def load_input(path: Path) -> dict:
    """Read an example file. Every example carries a `_label` that starts with SYNTHETIC; a file without it is refused."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not str(doc.get("_label", "")).startswith("SYNTHETIC"):
        raise SystemExit("refused: the input file must carry a _label that starts with SYNTHETIC")
    return doc


def compute_s11(doc: dict) -> List[S11Output]:
    """Validate one example document and run S11 on it; one output per target."""
    inp = S11Input.model_validate(doc["input"])
    lanes = {key: LaneInputs.model_validate(value) for key, value in doc["lane_inputs"].items()}
    return run_s11(inp, lanes, asof_mode=doc.get("asof_mode", "approximate"))


def format_s11(out: S11Output) -> str:
    """A short text view of one result. It lists records by tier; it states no benefit and no recommendation."""
    lines = [out.notice, f"S11 result for {out.gene_symbol} (case {out.case_id}, as of {out.as_of or 'no date'}): decision {out.decision}"]
    lines.append("lanes: " + " ".join(f"{lane}={out.lanes[lane]}" for lane in ("open", "share_alike", "graph", "signature")))
    for row in out.compounds:
        act, mat = row.activity, row.maturity
        detail = f"documents={act.n_independent_documents} median_pchembl={act.median_pchembl}" if act else "display only"
        us = f" us={mat.us.application}" if mat.us else ""
        lines.append(f"  {row.compound.parent_chembl:<8} {row.tier} {detail} direction={row.direction_match} max_phase={mat.max_phase}{us}")
    for row in out.below_floor:
        # type: ignore[union-attr]
        lines.append(f"  below floor (unranked): {row.compound.parent_chembl} documents={row.activity.n_independent_documents} p_noise={row.activity.p_noise}")
    lines.append("  excluded: " + ", ".join(f"{e.compound or e.ref}:{e.why}" for e in out.excluded) if out.excluded else "  excluded: none")
    lines.append("  context (unranked): " + (", ".join(f"{c.compound.parent_chembl}:{c.tier}" for c in out.context) or "none"))
    for abstention in out.abstentions:
        lines.append(f"  abstained: {abstention.detail_code} ({abstention.reason})")
    lines.append("  negative: " + ", ".join(f"{n.claim}={n.status}" for n in out.negative_evidence))
    lines.append(f"  stats: {json.dumps(out.stats, sort_keys=True)}")
    return "\n".join(lines)


def format_reports(out: dict) -> str:
    """A short text view of one 11e reading list. It lists reports by design and size; it states no benefit and no recommendation."""
    lines = [out["notice"], f"11e reading list: verdict {out['verdict']}, as of {out['asof'].get('date', 'no date')}"]
    for report in out["reports"]:
        n = report.get("n_reported", {}).get("size_band", "not_stated")
        outcome = report.get("outcome", {}).get("category", "not read")
        names = ", ".join(i["label"] for i in report["interventions"]) or "none read"
        lines.append(f"  {report['id']:<14} {report['design']:<17} {n:<10} authors report: {outcome:<22} interventions: {names}")
    if out["excluded"]:
        lines.append("  excluded: " + ", ".join(f"{e['id']}:{e['reason']}" for e in out["excluded"]))
    if out.get("withheld"):
        lines.append(f"  withheld: {out['withheld']['n']} ({out['withheld']['code']})")
    if out.get("statement"):
        lines.append("  " + out["statement"]["text"])
    for abstention in out["abstentions"]:
        lines.append(f"  abstained: {abstention['detail_code']} ({abstention['reason']})")
    lines.append("  trial pointers (opaque): " + (", ".join(out["handoff"]["s15"]["trial_ids_opaque"]) or "none"))
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point of `python -m genoarch_compounds`; returns the exit status (0 ran, 2 refused)."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 2 or args[0] not in ("s11", "reports", "split"):
        print("usage: python -m genoarch_compounds s11|reports|split <input.json> [--json]", file=sys.stderr)
        return 2
    try:
        return _run(args)
    except ValidationError as err:
        # only the location and the reason: the rejected value is never printed
        print("refused: the input does not match the record models", file=sys.stderr)
        for item in err.errors(include_url=False, include_input=False, include_context=False)[:20]:
            print("  " + ".".join(str(part) for part in item["loc"]) + ": " + item["msg"], file=sys.stderr)
        return 2


def _run(args: List[str]) -> int:
    doc = load_input(Path(args[1]))
    as_json = "--json" in args[2:]
    if args[0] == "s11":
        results = compute_s11(doc)
        print(
            json.dumps([r.model_dump(mode="json") for r in results], indent=2, sort_keys=True, ensure_ascii=False)
            if as_json
            else "\n\n".join(format_s11(r) for r in results)
        )
    elif args[0] == "reports":
        out = build_reading_list(ReportsInput.model_validate(doc["input"]))
        print(json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False) if as_json else format_reports(out))
    else:
        rows = LaneInputs.model_validate(next(iter(doc["lane_inputs"].values()))).activity_rows
        for by in ("document", "assay", "document_or_assay"):
            result = split_rows(rows, by=by, test_fraction=0.4)
            print(f"by {by}: train={len(result.train)} test={len(result.test)} no_leak={no_leak(rows, result, by)}")
    return 0
