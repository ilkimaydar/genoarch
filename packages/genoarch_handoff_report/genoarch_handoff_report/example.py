"""The worked example: one synthetic case through the adapters to the report (research use only; SYNTHETIC, not a real person).

`run_example` reads the example input (a dictionary), validates each stage output with the model of its own package, makes the S05 rank link for the S07
candidates by a join,
builds the report input with `build_report_input`, assembles the report with `genoarch_report` and returns everything the golden text prints. No clock,
file or network is used
by the functions; `main` reads and writes the files named on the command line.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Mapping

from genoarch_mechanism.models import VerdictOut
from genoarch_omics.models import Candidate as S07InputCandidate
from genoarch_omics.outputs import S07Output
from genoarch_reconcile.models_s05 import S05Output
from genoarch_report import assemble_or_refuse
from genoarch_report.coverage import coverage_map
from genoarch_report.model import S04Payload, S17Input
from genoarch_review.models import DecisionRevision, Session
from genoarch_routing.contract import S08Output

from .chain import build_report_input, input_digest, s06_envelope
from .disease import disease_fields
from .ids import id_problems
from .next_evidence import unify_next_evidence
from .picks import DEFAULT_PICKS, labels_of
from .pins import pinref_to_report_pin, to_pinref
from .review_gate import evidence_digest, signoff_from_decision, wording_digest
from .s05_s17 import s05_envelope
from .s07_s17 import rank_link, s07_envelope
from .s08_s17 import s08_envelope
from .status import s06_stage_word

NOTICE = "SYNTHETIC, not a real person"


def run_example(data: Mapping[str, Any], *, picks: Any = DEFAULT_PICKS) -> dict[str, Any]:
    """The example through the chain. Returns the report input, the report (a dictionary, or None) and the refusals of the report as `{code, message}` lines."""
    if data.get("synthetic_notice") != NOTICE:
        raise ValueError("the example input must carry the synthetic notice")
    case = data["case"]
    problems = id_problems(case_id=case["case_id"], run_id=case["run_id"])
    if problems:
        raise ValueError("the example ids do not have the shared shapes")
    s05 = S05Output.model_validate(data["s05_output"])
    s07 = S07Output.model_validate(data["s07_output"])
    inputs = [S07InputCandidate.model_validate(item) for item in data["s07_candidates_in"]]
    s08 = S08Output.model_validate(data["s08_output"])
    verdicts = [VerdictOut.model_validate(item).model_dump(mode="json") for item in data["s06_verdicts"]]
    links = rank_link(s07.candidates, s05.hypotheses, inputs=inputs, case_build=case["build"])
    common = {
        "case_id": case["case_id"],
        "run_id": case["run_id"],
        "knowledge_asof": case["knowledge_asof"],
        "assembled_at": case["assembled_at"],
        "s05": s05,
        "s06_verdicts": verdicts,
        "s07": s07,
        "links": links,
        "s08": s08,
        "shim_envelopes": data["shim_envelopes"],
        "pin_register": data["pin_register"],
        "pin_rows": data["pin_rows"],
        "pin_lookup": data["pin_lookup"],
        "stage_pins": data["stage_pins"],
        "stage_prov": data["stage_prov"],
        "coverage": data["coverage"],
        "picks": picks,
    }
    signoffs: list[Any] = []
    review = data.get("review")
    if review:
        base = S17Input.model_validate(
            build_report_input(**common)
        )  # the input without sign-offs, so that the report's own coverage view and evidence hash can be used
        s04 = {v.id: v for v in S04Payload.model_validate(base.model_dump(mode="json")["envelopes"][3]["payload"]).variants}
        subject = review["revision"]["decision"]["subject"]["variant"]
        evidence = evidence_digest(s04[subject], data["shim_envelopes"]["S04"]["pins"], coverage_map(base).get(s04[subject].gene), base.hgvs_checks)
        signoffs = signoff_from_decision(
            DecisionRevision.model_validate(review["revision"]),
            Session.model_validate(review["session"]),
            case_id=case["case_id"],
            signoff_id=review["signoff_id"],
            evidence=evidence,
            wording=wording_digest(),
            reviewer_display=review.get("reviewer_display"),
            picks=picks,
        )
    report_input = build_report_input(signoffs=signoffs, **common)
    report, refusals = assemble_or_refuse(report_input)
    return {
        "links": dict(links),
        "report_input": report_input,
        "input_digest": input_digest(report_input),
        "report": report.model_dump(mode="json") if report is not None else None,
        "refusals": [{"code": r.code, "message": r.message} for r in refusals],
        "labels": labels_of(
            rank_link,
            s05_envelope,
            s06_envelope,
            s06_stage_word,
            s07_envelope,
            s08_envelope,
            to_pinref,
            pinref_to_report_pin,
            disease_fields,
            unify_next_evidence,
            *([signoff_from_decision] if signoffs else []),
        ),
    }


def golden_text(result: Mapping[str, Any]) -> str:
    """The text of the golden file: what the chain built and what the report said, with no clock and no path."""
    report = result["report"]
    lines = [NOTICE, "Worked example: hand-off adapters to the research findings report (research use only).", ""]
    lines.append("Rank link (S07 candidate id to S05 rank): " + ", ".join(f"{k}={v}" for k, v in sorted(result["links"].items())))
    lines.append("Report input digest: " + result["input_digest"])
    lines.append("Decisions built under a default: " + ", ".join(f"{x['label']} {x['decision']}" for x in result["labels"]))
    lines.append("Report refusals: " + (", ".join(f"{r['code']}" for r in result["refusals"]) or "none"))
    if report is not None:
        verdict = report["verdict"]
        lines.append(f"Composed status: {verdict['status']} (answer withheld: {verdict['answer_withheld']}); downgraded by: {verdict['downgraded_by']}")
        lines.append("Hypotheses: " + "; ".join(f"{h['rank']} {h['gene_symbol']} s06={h['s06']} s07={h['s07']}" for h in report["hypotheses"]))
        reviews = [f"{v.get('variant_id', v.get('id'))}: {v['investigator_review']['state']}" for v in report.get("variants", []) if "investigator_review" in v]
        lines.append("Review states: " + ("; ".join(reviews) or "none"))
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    """`python -m genoarch_handoff_report <example input> [golden output]`: print the golden text, or write it to the second path."""
    data = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    text = golden_text(run_example(data, picks=DEFAULT_PICKS))
    if len(argv) > 1:
        Path(argv[1]).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
