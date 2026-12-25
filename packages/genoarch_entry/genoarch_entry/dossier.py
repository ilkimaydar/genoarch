"""F1b: the question dossier, 14 stage envelopes, skip reasons, the 4c sub-block and egress capture (SX1 sections 2, 4, 6; task SX1-05; tests F1B-3 to F1B-5).

`run_question` takes a raw question, the allow-list, the gate records, the audience and an injected step client. It validates, builds the `cgr/1.1`
record, then builds the 14 envelopes S01 to S14: SUCCEEDED (an offered public-record step that was requested), DENIED (step 11 without the purpose flag,
nothing sent), or SKIPPED with one of three reasons: `no_case` (a case-bound step; `resolves_with` is `enter_case`), `not_offered` (steps 10, 12, 13, or a
step the allow-list does not offer or that is not question-capable) or `not_requested`. Step 4c is a sub-block of S04, which itself is SKIPPED `no_case`.
The dossier states that no patient case was analysed; that sentence describes the input and is not an all-clear: the skipped steps are listed beside it.
Research use only.

Optional provenance: pass a `genoarch_prov.ProvenanceLog` and an injected time, and the run writes `run_started`, one stage event per envelope and
`run_finished`.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

from genoarch_prov import ProvenanceLog
from genoarch_schema import StageStatus, canonical_json, sha256_hex

from .allowlist import AllowEntry, AllowList
from .egress import EgressCapture, StepClient, guarded_call
from .qrecord import QuestionRecord, check_question_invariants, question_record, record_summary
from .question import QuestionCheck, QuestionSpec, check_question
from .texts import f1b_text

ENVELOPE_STAGES: Tuple[str, ...] = tuple("S%02d" % i for i in range(1, 15))
CASE_BOUND: Tuple[str, ...] = ("S01", "S02", "S03", "S04", "S05", "S07", "S08")  # need a patient case: SKIPPED no_case
NEVER_OFFERED: Tuple[str, ...] = ("S10", "S12", "S13")  # SKIPPED not_offered (SX1 section 1: steps 12 and 13 and user sequences never)
SKIP_REASONS = ("no_case", "not_offered", "not_requested")
DENIAL_CODE = "GOV_USE_NOT_PERMITTED"
RESOLVES_WITH_ENTER_CASE = {"kind": "enter_case"}  # SX1 wording: `kind`; genoarch_schema.ResolveWith names the field `action` (listed as a spec conflict)


class AttestationMissing(RuntimeError):
    """The caller did not state that a person made the per-run `no_patient_data` attestation in an interactive session (SX1-D3 default a). Nothing ran."""


class QuestionRun:
    """The outcome of `run_question`: a refusal (with the check that refused it), or a dossier, its record and the payloads that left."""

    __slots__ = ("check", "record", "dossier", "egress")

    def __init__(
        self, check: QuestionCheck, record: Optional[QuestionRecord] = None, dossier: Optional[Dict[str, Any]] = None, egress: Tuple[str, ...] = ()
    ) -> None:
        self.check = check
        self.record = record
        self.dossier = dossier
        self.egress = egress

    @property
    def refused(self) -> Optional[str]:
        """The refusal code, or None when the question ran."""
        return None if self.check.ok else self.check.code


def _skip(stage: str, reason: str) -> Dict[str, Any]:
    text_code = {"no_case": "SKIP_NO_CASE", "not_offered": "SKIP_NOT_OFFERED", "not_requested": "SKIP_NOT_REQUESTED"}[reason]
    env: Dict[str, Any] = {"stage": stage, "status": StageStatus.SKIPPED.value, "skip_reason": reason, "message": f1b_text(text_code, stage=stage)}
    if reason == "no_case":
        env["resolves_with"] = dict(RESOLVES_WITH_ENTER_CASE)
    return env


def _stage_events(prov: ProvenanceLog, run_id: str, at: str, envelope: Mapping[str, Any]) -> None:
    kind = {"SUCCEEDED": "stage_succeeded", "SKIPPED": "stage_skipped", "DENIED": "stage_denied"}[envelope["status"]]
    detail: Dict[str, Any] = {}
    for key in ("skip_reason", "code"):
        if key in envelope:
            detail[key] = envelope[key]
    prov.append(kind, run_id=run_id, at=at, stage=envelope["stage"].lower(), detail=detail, output_hash=envelope.get("output_hash"))


def run_question(
    raw: Any,
    allow: AllowList,
    gates: Mapping[str, str],
    audience: str,
    client: StepClient,
    *,
    attestation_made: bool,
    drug_development_research: bool = False,
    prov: Optional[ProvenanceLog] = None,
    at: Optional[str] = None,
) -> QuestionRun:
    """Run one question end to end on an injected client. Never reaches a network; nothing is sent for a refused question or a skipped or denied step.

    `attestation_made` is the caller's statement that a person made the `no_patient_data` attestation in an interactive session for this run (SX1-D3
    default a); this library cannot verify it and raises `AttestationMissing` when it is not True. `drug_development_research` is the purpose flag step 11
    needs (default off).
    """
    if attestation_made is not True:
        raise AttestationMissing("the per-run no_patient_data attestation was not stated; nothing ran")
    if prov is not None and not at:
        raise ValueError("a provenance log needs an injected time `at`")
    verdict = check_question(raw, allow, gates, audience)
    if not verdict.ok or verdict.question is None:
        return QuestionRun(verdict)
    question: QuestionSpec = verdict.question
    record = question_record(question, drug_development_research=drug_development_research)
    if check_question_invariants(record.model_dump(mode="json", by_alias=True)):
        raise RuntimeError("the question record broke its own invariants")  # unreachable by construction; kept as a guard
    capture = EgressCapture()
    requested = set(question.stages)
    envelopes: List[Dict[str, Any]] = []
    for stage in ENVELOPE_STAGES:
        entry: Optional[AllowEntry] = allow.entry_for_envelope(stage)
        if stage in CASE_BOUND:
            envelopes.append(_skip(stage, "no_case"))
        elif stage in NEVER_OFFERED or entry is None or not entry.question_capable:
            envelopes.append(_skip(stage, "not_offered"))
        elif entry.key not in requested:
            envelopes.append(_skip(stage, "not_requested"))
        elif entry.needs_purpose and not getattr(record.platform_uses, entry.needs_purpose, False):
            envelopes.append({"stage": stage, "status": StageStatus.DENIED.value, "code": DENIAL_CODE, "message": f1b_text(DENIAL_CODE), "nothing_sent": True})
        else:
            answer = guarded_call(client, capture, stage, question.ids, knowledge_asof=question.knowledge_asof, mechanism_set=question.mechanism_set)
            envelopes.append(
                {
                    "stage": stage,
                    "status": StageStatus.SUCCEEDED.value,
                    "research_use_only": True,
                    "output_hash": sha256_hex(canonical_json({k: v for k, v in answer.items() if k != "pins"})),
                    "pins": [dict(p) for p in answer.get("pins", [])],
                }
            )
    sub_blocks: List[str] = []
    sub_blocks_not_run: List[Dict[str, str]] = []
    sub_entry = allow.stages.get("4c")
    if "4c" in requested and sub_entry is not None and sub_entry.question_capable:
        if question.genes:
            guarded_call(client, capture, "4c", question.genes, knowledge_asof=question.knowledge_asof, mechanism_set=question.mechanism_set)
            sub_blocks.append("4c")
        else:  # a gene-level sub-block with no gene in the question: UNVERIFIED pick (the specification names no reason code for it)
            sub_blocks_not_run.append({"sub_block": "4c", "reason": "no_gene_in_question"})
    pins = {e["stage"]: e["pins"] for e in envelopes if e["status"] == "SUCCEEDED"}
    dossier: Dict[str, Any] = {
        "case": {"profile": "question", "case_id": None, "question_id": question.question_id},
        "sentence": f1b_text("NO_CASE_SENTENCE"),
        "research_use_only": True,
        "mechanism_set": list(question.mechanism_set),
        "knowledge_asof": question.knowledge_asof,
        "requested_stages": list(question.stages),
        "envelopes": envelopes,
        "sub_blocks": sub_blocks,
        "sub_blocks_not_run": sub_blocks_not_run,
        "governance": record_summary(record),
        "run": {"audience": audience, "allowlist_version": allow.version, "allowlist_digest": allow.digest, "step_pins": pins},
    }
    dossier["dossier_digest"] = sha256_hex(canonical_json(dossier))
    if prov is not None and at:
        run_id = "run_" + question.question_id[2:]
        prov.append("run_started", run_id=run_id, at=at, detail={"profile": "question", "allowlist_version": allow.version, "allowlist_digest": allow.digest})
        for envelope in envelopes:
            _stage_events(prov, run_id, at, envelope)
        prov.append("run_finished", run_id=run_id, at=at, detail={"status": "COMPLETE", "dossier_digest": dossier["dossier_digest"]})
    return QuestionRun(verdict, record, dossier, capture.sent)
