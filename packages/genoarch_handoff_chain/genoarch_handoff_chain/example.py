"""The worked example: one synthetic case through the adapters, from the intake facts to the S05 input.

`run_example` takes the parsed example input (a synthetic case: the S02 sample map and permits, an S03 output, an S16 segregation block, S20 abstentions) and
returns a plain dictionary. It reads no clock, no file and no network; the same input gives the same bytes under `render`. S04 runs here only to show that the
flags the adapter set are read by its engine; every number in the result is the engine's own, not computed in this module.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from genoarch_evidence import assess

from .evidence import complete_draft, draft_from_segregation
from .feeds import ancestry_for_s03, permit_gate, s01_universe
from .ids import case_id_for, s05_id_gate, sample_members, variant_key_for
from .reasons import normalise_abstention
from .s03_to_s04 import build_s04_input
from .s05_inputs import build_s05_input
from .vocab import chain_build, ped_rows

SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"


def _abstention(entry: Mapping[str, Any], stage: str) -> dict[str, Any]:
    result = normalise_abstention(entry, stage=stage)
    assert result.abstention is not None
    return {
        "stage": stage, "code": result.code, "reason": result.abstention.reason.value, "reason_origin": result.reason_origin,
        "detail": result.abstention.detail,
        "actions": [a.action for a in result.abstention.resolves_with], "action_texts": [list(pair) for pair in result.action_texts],
        "notes": list(result.notes),
    }


def run_example(data: Mapping[str, Any]) -> dict[str, Any]:
    """Run the chain of adapters on the example input and return what each one produced."""
    if data.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise ValueError("the example input must carry the synthetic notice")
    case_id = case_id_for(data["case_label"])
    build = chain_build(data["build_tag"])
    s02, s03 = data["s02"], data["s03_output"]
    members = sample_members(s02["sample_map"], s02["pedigree"], s02["proband_sample"])
    gated = permit_gate(s03["models"], s02["permits"])
    s04_input, chosen = build_s04_input(s03, case_id=case_id, build=build.build)
    s04_output = assess(s04_input)
    s05 = build_s05_input(
        case_id=case_id, knowledge_asof=data["knowledge_asof"], s04_output=s04_output, s03_output=s03, gene_context=data["gene_context"],
        permits=s02["permits"],
    )
    draft = draft_from_segregation(data["s16"]["variant"], data["s16"]["segregation"])
    asserted = complete_draft(draft.drafts[0], asserted_by_ref="rev_syn1", citation="pmid:1234567", as_of=data["knowledge_asof"])
    gate = s05_id_gate([variant_key_for(data["mt_text"]), *[row["id"] for row in chosen.variants]])
    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "case_id": case_id,
        "s01_universe": s01_universe(data["universe"]),
        "s03_ancestry": ancestry_for_s03(data["ancestry_status"]),
        "build": {"word": build.build, "supported": build.supported},
        "members": {"sample_to_member": members.sample_to_member, "unmapped": list(members.unmapped), "ped_rows": ped_rows(members.members)},
        "permits": {"default_assumed": list(gated.default_assumed), "dropped_families": [list(pair) for pair in gated.dropped], "notes": list(gated.notes)},
        "s04": {
            "default_assumed": list(chosen.default_assumed), "flags": {row["id"]: row["freq"] for row in chosen.variants},
            "withheld": [list(pair) for pair in chosen.withheld], "notes": list(chosen.notes),
            "criteria": {v["id"]: [e["code"] for e in v["evidence"]] for v in s04_output["variants"]},
        },
        "s05": {
            "variants": [{k: row.model_dump()[k] for k in ("id", "tier", "p_bayes", "freq_state")} for row in s05.input.variants],
            "held_variants": [list(pair) for pair in s05.held_variants], "held_models": [list(pair) for pair in s05.held_models],
            "gene_moi": s05.input.gene_moi, "notes": list(s05.notes),
        },
        "s05_id_gate": {"accepted": list(gate.accepted), "held": [list(pair) for pair in gate.held]},
        "s16_evidence": {"default_assumed": list(draft.default_assumed), "notes": list(draft.drafts[0].notes), "item": asserted.to_item()},
        "abstentions": [
            _abstention(data["s03_abstention"], "S03"), *[_abstention(entry, "S20") for entry in data["s20_abstentions"]],
            _abstention(build.abstention, "S03"),
        ]
        if build.abstention
        else [_abstention(data["s03_abstention"], "S03"), *[_abstention(entry, "S20") for entry in data["s20_abstentions"]]],
    }


def render(result: Mapping[str, Any]) -> str:
    """The bytes of the golden file: sorted keys, two spaces, one trailing newline."""
    return json.dumps(result, indent=2, sort_keys=True) + "\n"


__all__ = ["SYNTHETIC_NOTICE", "render", "run_example"]
