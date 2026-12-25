"""The worked example of the README: one SYNTHETIC case through assess, the generalisation proposal, the egress choke point and the keyed tokens.

`run_example(path)` reads the example input (it must carry the synthetic notice), runs everything offline with the SYNTHETIC reference set and label table, and
returns plain data. The sender is a recording stand-in and the F1 gate is the one the caller passes (the example uses an allow-everything stand-in,
named as such):
nothing leaves the process. The result is the golden file `tests/golden/worked_example.synthetic.json`.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Union

from genoarch_privacy import PrivacyRequest, assess, load_fixture_corpus, make_context, synthetic_label_table
from genoarch_privacy.fields import plan_fields

from ._common import SYNTHETIC_NOTICE, assumption_stamp
from .egress import EgressDeps, GateDecision, RecordingSender, egress_send
from .ladder import propose_generalisation
from .tokens import case_tokens

EXAMPLE_KEY = bytes(range(32))  # a fixed public value for the example: it protects nothing


def _allow_everything(step: str, service: Any, model_kind: Any = None) -> GateDecision:
    """Stand-in for the F1 gate, so that the example needs no governance record file. Real use passes `GovRecordGate`."""
    return GateDecision(True, None, "allowed (example stand-in)")


def apply_drop_gene(request_doc: dict[str, Any], proposal: Any) -> dict[str, Any]:
    """The request after the person accepts a proposal that only drops genes: the gene entries leave the fields and the payload label loses `+gene`.

    Any other operation is outside this example (a real caller applies its own, or asks the person to edit the case), so it raises instead of guessing.
    """
    kinds = {op.kind for op in proposal.ops}
    if kinds - {"drop_gene"}:
        raise ValueError("this example applies drop_gene only")
    changed = copy.deepcopy(request_doc)
    changed["fields"]["phenopacket"].pop("interpretations", None)
    changed["dest"]["payload"] = changed["dest"]["payload"].replace("+gene", "")
    return changed


def run_example(path: Union[str, Path]) -> dict[str, Any]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if doc.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise ValueError("the example input must carry the synthetic notice")
    corpus, ctx = load_fixture_corpus(), make_context(table=synthetic_label_table())
    request = PrivacyRequest.model_validate(doc["request"])

    first = assess(request, corpus=corpus, context=ctx)
    view = plan_fields(doc["request"]["fields"], request.dest.payload).view
    proposal = propose_generalisation(corpus, view, request.gov.reid_tau)

    sender = RecordingSender()
    deps = EgressDeps(gate=_allow_everything, corpus=corpus, context=ctx, sender=sender)
    refused = egress_send(request, kind="scored_view", deps=deps)  # the profile is uncovered at g0: nothing is sent
    bodies_before = len(sender.requests)
    accepted_doc = apply_drop_gene(doc["request"], proposal)  # the person accepts the proposed change and the case is edited to match it
    accepted = egress_send(accepted_doc, kind="scored_view", deps=deps)

    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "step_1_assess": {
            "verdict": first.verdict,
            "label": first.label,
            "abstain_code": first.abstain.code if first.abstain else None,
            "abstain_message": first.abstain.message if first.abstain else None,
            "spans": [{"cls": s.cls, "detector": s.detector, "action": s.action} for s in first.spans],
        },
        "step_2_generalisation": proposal.to_dict(),
        "step_3_egress_as_entered": {"decision": refused.decision, "code": refused.code, "bodies_sent": bodies_before},
        "step_4_egress_after_the_change": {
            "decision": accepted.decision,
            "code": accepted.code,
            "bodies_sent": len(sender.requests) - bodies_before,
            "body": sender.requests[-1] if sender.requests else None,
        },
        "step_5_tokens": case_tokens({"profile": "example"}, {"tau": request.gov.reid_tau}, deployment_key=EXAMPLE_KEY, account_id="acct_synth_1"),
        "assumed": assumption_stamp("D-SF3-1", "D-SF3-2", "D-SF3-6"),
    }


def to_json(result: dict[str, Any]) -> str:
    return json.dumps(result, indent=1, sort_keys=True, ensure_ascii=True) + "\n"
