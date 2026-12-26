"""The S15 assembler: one dated research dossier from the stage records, the six SB12 blocks and the regulatory table (S15 sections 3 and 4).

Deterministic and offline: no clock, no network, no language model, no random value. Every text is a fixed string, an upstream string copied
verbatim, or a slot filled by rule. The assembler reads the date the run was assembled from the input (``assembled_at``), never from the machine.
Assembly ends in the twelve checks; one refusal and nothing is exported (``DossierRefused``).

What is not here: production adapters for Steps 1 to 14 (S15 task 2). The case summary, evidence, target and retrieval sections arrive as the
small shim models of ``dossier.py``; the hypotheses, the cascade and the abstention ledger are read from the envelopes. The sections for
screening (S12, S13) and safety (S14) are not modelled; their abstentions still enter the ledger.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

from pydantic import ValidationError

from . import checks, texts
from .checks import BLOCK_KEY_OF, Refusal
from .dossier import (
    Cascade,
    Dossier,
    DossierInput,
    FixedText,
    Header,
    Hypothesis,
    InputDigest,
    LintBlock,
    Provenance,
    ProvEvent,
    Snapshot,
    SnapshotPin,
    StageLedgerRow,
    StageSnapshot,
)
from .keys import digest
from .landscape import build_regulatory_map, build_trial_landscape, orphan_designations_not_queried
from .ledger import adapt, build_coverage, build_unverified_register
from .models import Measured
from .questions import build_questions
from .vocab import S15_STAGES

ASSEMBLER_VERSION = "0.1.0"
BASE_FIXED = ("no_rec", "no_dx", "no_e2e", "trial_note", "reg_note", "prepared_not_sent", "safety_note")
CALIBRATED = checks.CALIBRATED


class DossierRefused(Exception):
    """The dossier was not assembled. ``code`` is ``S15-REFUSE-<NAME>``; ``message`` is the exact refusal text; ``refusals`` lists every finding."""

    def __init__(self, refusals: Sequence[Refusal]) -> None:
        first = refusals[0]
        super().__init__(first.message)
        self.code, self.message, self.pointer, self.rule = first.code, first.message, first.pointer, first.rule
        self.refusals = tuple(refusals)


def _measured(value: float, unit: str, prov: Sequence[str], label: str = "reported_by_source", ledger_ref: Optional[str] = None) -> Measured:
    return Measured(value=value, unit=unit, prov=sorted(set(prov)), label=label, ledger_ref=ledger_ref)  # type: ignore[arg-type]


def _is_number(value: Any) -> bool:
    """A number as ``Measured`` reads it: an int, or a float that is finite; never a boolean, text, NaN or an infinity (VER30C-004).

    An int is never tested with ``math.isfinite``: that call raises ``OverflowError`` for an int too large for a float, which ``Measured`` still reads.
    """
    return isinstance(value, (int, float)) and not isinstance(value, bool) and (isinstance(value, int) or math.isfinite(value))


def _answered_below_threshold(gate: Mapping[str, Any]) -> bool:
    """S05 section 5: a gate answers only if the top posterior reaches tau, so ``answered`` with a lower confidence contradicts itself (equality passes)."""
    confidence, threshold = gate.get("confidence"), gate.get("threshold")
    real = _is_number(confidence) and _is_number(threshold)
    return bool(gate.get("answered")) and real and confidence < threshold  # type: ignore[operator]


def _content_digest(doc: Mapping[str, Any]) -> str:
    """The digest that excludes ``assembled_at``, the lint block and itself, so a reassembly of the same input is byte-stable."""
    body = {k: v for k, v in doc.items() if k != "lint"}
    header = {k: v for k, v in body["header"].items() if k not in ("content_sha256", "assembled_at")}
    return digest({**body, "header": header})


def _hypotheses(inp: DossierInput, envs: Mapping[str, Any], allow_variants: bool) -> List[Hypothesis]:
    payload = envs["S05"].payload
    gate = payload.get("gate") or {}
    carried = set(payload.get("carry_forward", []))
    out = []
    for h in payload.get("hypotheses", []):
        out.append(
            Hypothesis(
                rank=h["rank"],
                disease_id=h["disease_id"],
                gene=h["gene_symbol"],
                variants=list(h["variants"]) if allow_variants else [],
                posterior=_measured(h["posterior"], "probability", h["evidence_ids"]),
                gate_state="answered" if gate.get("answered") else "withheld",
                withheld_because=gate.get("withheld_because"),
                carried_forward=h["rank"] in carried,
                evidence_ids=list(h["evidence_ids"]),
            )
        )
    return out


def _cascade(envs: Mapping[str, Any]) -> Cascade:
    s05 = envs["S05"]
    gate = s05.payload.get("gate") or {}
    label = CALIBRATED.get(s05.risk_ledger.guarantee, "uncalibrated")
    rows = []
    for stage in S15_STAGES:
        rl = envs[stage].risk_ledger
        rows.append(
            StageLedgerRow(
                stage=stage,
                guarantee=rl.guarantee,
                stratum=rl.stratum,
                n_cal=_measured(rl.n_cal, "reference_cases", [f"ledger:{stage}"]) if rl.n_cal is not None else None,
                alpha_spent=_measured(rl.alpha_spent, "error_budget", [f"ledger:{stage}"]) if rl.alpha_spent is not None else None,
                calibration_asof=rl.calibration_asof,
            )
        )  # type: ignore[arg-type]
    first_event = (s05.prov_events or ["ledger:S05"])[0]
    return Cascade(
        gate_answered=bool(gate.get("answered")),
        gate_confidence=_measured(gate["confidence"], "probability", ["ledger:S05"], label, "S05"),
        gate_threshold=_measured(gate["threshold"], "probability", ["ledger:S05"]),
        target_risk=_measured(gate["target_risk"], "error_rate", ["ledger:S05"]),
        nota_mass=_measured(s05.payload["nota_mass"], "probability", [first_event]),
        stage_ledger=rows,
        end_to_end_guarantee="none_claimed",
    )


def _snapshot(inp: DossierInput, envs: Mapping[str, Any], block_pins: Set[int]) -> Snapshot:
    used: Set[int] = set(block_pins)
    for env in inp.envelopes:
        used |= set(env.pins)
    used |= {e.pin_id for e in inp.evidence} | {r.pin_id for r in inp.retrieval}
    if inp.trial_lookup is not None:
        used.add(inp.trial_lookup.pin_id)
    by_id = {p.pin_id: p for p in inp.pins}
    asof = inp.knowledge_asof
    pins = []
    for pid in sorted(used & set(by_id)):
        p = by_id[pid]
        age = _measured((asof - p.published_at).days, "days", [f"pin:{pid}"], "derived") if p.published_at else None
        pins.append(
            SnapshotPin(
                pin_id=pid,
                resource=p.resource,
                version_label=p.version_label,
                version_kind=p.version_kind,
                published_at=p.published_at,
                retrieved_at=p.retrieved_at,
                digest=p.digest,
                date_quality=p.date_quality,
                licence_class=p.licence_class,
                verified=p.verified,
                age_days=age,
            )
        )
    stages = []
    for stage in S15_STAGES:
        env = envs[stage]
        dated = [(by_id[i].published_at, i) for i in env.pins if i in by_id and by_id[i].published_at]
        newest = max(dated) if dated else None
        cal = env.risk_ledger.calibration_asof
        stages.append(
            StageSnapshot(
                stage=stage,
                pin_ids=sorted(env.pins),
                newest_pin_published=newest[0] if newest else None,
                snapshot_gap_days=_measured((asof - newest[0]).days, "days", [f"pin:{newest[1]}"], "derived") if newest else None,
                calibration_asof=cal,
                calibration_gap_days=_measured((asof - cal).days, "days", [f"ledger:{stage}"], "derived") if cal else None,
            )
        )
    return Snapshot(pins=pins, stages=stages)


def assemble(inp: DossierInput, assembler_version: str = ASSEMBLER_VERSION) -> Dossier:
    """Assemble one dossier or raise ``DossierRefused``. The result's header carries ``content_sha256``; ``assembled_at`` is the input's."""
    refusals = checks.check_inputs(inp)
    if refusals:
        raise DossierRefused(refusals)
    envs = {e.stage: e for e in inp.envelopes}
    asof, run_date = inp.knowledge_asof, inp.assembled_at.date()
    fixed_ids = list(BASE_FIXED)
    allow_variants = inp.profile == "internal" or checks.live_level2(inp.share_attestation, asof)
    case_summary = inp.case_summary
    if not allow_variants:
        case_summary = case_summary.model_copy(update={"variants": []})
        fixed_ids.append("redacted_variants")
    gate = envs["S05"].payload.get("gate")
    if not gate or any(k not in gate for k in ("confidence", "threshold", "target_risk")) or "nota_mass" not in envs["S05"].payload:
        raise DossierRefused(
            [
                Refusal(
                    "S15-REFUSE-INPUT",
                    texts.s15_refusal_text("INPUT", detail="stage S05 sent no gate with confidence, threshold and target risk"),
                    "/envelopes/S05/payload/gate",
                    "gate",
                )
            ]
        )
    s05_numbers = (
        ("gate confidence", "gate/confidence", gate["confidence"]),
        ("gate threshold", "gate/threshold", gate["threshold"]),
        ("gate target risk", "gate/target_risk", gate["target_risk"]),
        ("nota mass", "nota_mass", envs["S05"].payload["nota_mass"]),
    )
    for name, path, value in s05_numbers:  # a text token would reach `Measured` and come back inside a raw pydantic error (VER28D-009)
        if not _is_number(value):
            detail = f"stage S05 sent a {name} that is not a number"
            raise DossierRefused([Refusal("S15-REFUSE-INPUT", texts.s15_refusal_text("INPUT", detail=detail), f"/envelopes/S05/payload/{path}", "gate")])
    if _answered_below_threshold(gate):
        detail = "stage S05 reports an answered gate whose confidence is below its threshold"
        raise DossierRefused([Refusal("S15-REFUSE-INPUT", texts.s15_refusal_text("INPUT", detail=detail), "/envelopes/S05/payload/gate", "gate")])
    hypotheses = _hypotheses(inp, envs, allow_variants)
    if len(hypotheses) < 3:
        fixed_ids.append("fewer3")
    ledger = adapt(inp.envelopes)
    genes = list(dict.fromkeys([h.gene for h in hypotheses] + [t.gene for t in inp.targets]))
    s09_by_gene = {t.gene: list(t.mechanism_set) for t in inp.targets}
    landscape = build_trial_landscape(inp.trial_lookup, asof, run_date, None, inp.s11_seed_ids, s09_by_gene)
    if landscape.status == "queried" and asof < run_date:
        fixed_ids.append("retro_trial")
    if any(e.taint for e in inp.evidence) or any(r.taint for r in inp.retrieval):
        fixed_ids.append("licence_c")
    shown_jurisdictions = set(inp.jurisdictions) | {"INT"}
    table = inp.regulatory_table.model_copy(update={"rows": [r for r in inp.regulatory_table.rows if r.jurisdiction in shown_jurisdictions]})
    regulatory_map = build_regulatory_map(table, asof, run_date)
    unverified = build_unverified_register(inp.pins, inp.envelopes, inp.sub_blocks, regulatory_map.rows)
    orphan = orphan_designations_not_queried()
    questions = build_questions(
        partner_types=inp.partner_types,
        profile=inp.profile,
        jurisdictions=inp.jurisdictions,
        ledger=ledger,
        landscape=landscape,
        retrieval=inp.retrieval,
        regulatory_map=regulatory_map,
        orphan_status=orphan.status,
        targets=inp.targets,
        top_gene=hypotheses[0].gene if hypotheses else None,
    )
    blocks: Dict[str, Any] = {}
    for block in inp.sub_blocks:
        key = BLOCK_KEY_OF[block.stage]
        if key in blocks:
            raise DossierRefused(
                [
                    Refusal(
                        "S15-REFUSE-INPUT", texts.s15_refusal_text("INPUT", detail=f"block {block.stage} was sent twice"), f"/sub_blocks/{block.stage}", "block"
                    )
                ]
            )
        blocks[key] = block
    block_pins: Set[int] = set()
    for block in inp.sub_blocks:
        block_pins |= set(block.pins)
    fixed = [FixedText(id=i, text=texts.S15_FIXED[i]) for i in sorted(set(fixed_ids))]  # type: ignore[arg-type]
    header = Header(
        dossier_id=f"dossier:{inp.case_id}:{inp.run_id}",
        case_id=inp.case_id,
        run_id=inp.run_id,
        profile=inp.profile,
        assembled_at=inp.assembled_at,
        knowledge_asof=asof,
        assembler_version=assembler_version,
        jurisdictions=list(inp.jurisdictions),
        ruo_notice=texts.RUO_NOTICE,
        ruo_notice_sha256=digest(texts.RUO_NOTICE),
        fixed=fixed,
        content_sha256="sha256:" + "0" * 64,
    )
    events = [ProvEvent(id=e.id, stage=e.stage, kind=e.kind, pin_ids=e.pin_ids) for e in sorted(inp.prov_events, key=lambda e: e.id)]
    inputs = [
        InputDigest(stage=s, digest=digest({k: v for k, v in envs[s].model_dump(mode="json").items() if k != "output_hash"}), status=envs[s].status)
        for s in S15_STAGES
    ]
    dossier = Dossier(
        header=header,
        case_summary=case_summary,
        coverage=build_coverage(inp.envelopes, ledger, genes),
        hypotheses=hypotheses,
        cascade=_cascade(envs),
        evidence=inp.evidence,
        snapshot=_snapshot(inp, envs, block_pins),
        targets=inp.targets,
        retrieval=inp.retrieval,
        trial_landscape=landscape,
        orphan_designations=orphan,
        matchmaking=inp.matchmaking,
        regulatory_map=regulatory_map,
        partner_questions=questions,
        abstention_ledger=ledger,
        unverified_register=unverified,
        provenance=Provenance(events=events, inputs=inputs),
        lint=LintBlock(assembler_version=assembler_version, result="passed", checks=list(checks.CHECK_ORDER)),
        **blocks,
    )
    doc = dossier.model_dump(mode="json")
    found = checks.run_checks(doc, inp, dossier)
    for message in checks.check_sources_and_dates(doc):
        pointer = message.split(":", 1)[0]
        found.append(Refusal("S15-REFUSE-PROVENANCE", texts.s15_refusal_text("PROVENANCE", pointer=pointer), pointer, "source_and_date"))
    if found:
        raise DossierRefused(found)
    doc["header"]["content_sha256"] = _content_digest(doc)
    return Dossier.model_validate(doc)


def assemble_from_dict(document: Mapping[str, Any], assembler_version: str = ASSEMBLER_VERSION) -> Dossier:
    """Parse the input document and assemble. A document that does not fit the input models is refused with ``S15-REFUSE-INPUT``."""
    try:
        inp = DossierInput.model_validate(document)
    except ValidationError as err:
        first = err.errors()[0]
        last = len(first["loc"]) - 1
        # the name of an unknown key comes from the input, so a refusal for it never repeats the name (VER14-F28)
        pointer = "/" + "/".join("<unknown key>" if first["type"] == "extra_forbidden" and i == last else str(p) for i, p in enumerate(first["loc"]))
        raise DossierRefused(
            [
                Refusal(
                    "S15-REFUSE-INPUT",
                    texts.s15_refusal_text("INPUT", detail=f"the input does not fit the contract at {pointer} ({first['type']})"),
                    pointer,
                    "input_model",
                )
            ]
        ) from err
    return assemble(inp, assembler_version)


__all__ = ["ASSEMBLER_VERSION", "DossierRefused", "assemble", "assemble_from_dict"]
