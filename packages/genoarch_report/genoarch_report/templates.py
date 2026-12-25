"""Versioned templates: every sentence the assembler and the renderers write that is not a fixed statement or a stage's own text.

A template set is immutable once released: its text map is hashed (`template_digest`) and the report records the set id, version and digest in
`methods.template_set`. A wording change therefore needs a new version, and a stored report is checked against the set it names, not against
whatever the newest set says. `tests/test_templates.py` pins the digest of version 1, so an edit without a version bump fails.

Texts marked S17 5 are the exact messages of S17 section 5 (`S05_MSG`, `DOWN_MSG` in the reference assembler; `NOTA_MSG`, `ANS_MSG` are S17's own, which
section 5 says live in the assembler). The coverage sentences are the reference's `NEG_TEXT`. Every other text is this package's own wording (my pick,
UNVERIFIED, counsel review open as D-S17-4) and passes the report lint.
"""

from __future__ import annotations

import string
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

from .hashing import sha_obj

TEMPLATE_SET_ID = "genoarch.report.templates"
TEMPLATE_VERSION = "1"  # my pick: the label is not taken from a specification


class TemplateError(ValueError):
    """An unknown template or version, or slots that do not match the template."""


_V1: dict[str, str] = {
    # ---- verdict messages (S17 section 5)
    "verdict.withheld": (
        "No single diagnosis can be named at your error budget. The leading hypothesis, {gene} ({disease}), has a model-estimated probability of {p1}, "
        "below the {tau} needed to answer at a {alpha} error budget. The ranked list below is for hypothesis generation only. This is a "
        "research-use-only result, not a diagnosis or clinical advice. Evidence that could separate the candidates: {next_evidence}."
    ),
    "verdict.nota": (
        "No hypothesis led over 'none of the above' at your error budget. Any ranked list below is for hypothesis generation only. "
        "This is a research-use-only result, not a diagnosis or clinical advice. Evidence that could separate the candidates: {next_evidence}."
    ),
    "verdict.downgrade": (
        "The reconciliation stage answered for {gene} ({disease}), but {stage} reports {label}. This report therefore lists {gene} as a candidate "
        "and states no answer. This is a research-use-only result, not a diagnosis or clinical advice."
    ),
    "verdict.answered": (
        "The reconciliation stage answered at its stated error budget: leading hypothesis {gene} ({disease}), model-estimated probability {p1}, "
        "threshold {tau}, target risk {alpha}. This is a hypothesis for investigator review. This is a research-use-only result, not a diagnosis or "
        "clinical advice."
    ),
    "verdict.upstream_not_run": (
        "The reconciliation stage sent no answer gate, so this report states no answer. This is a research-use-only result, not a diagnosis or "
        "clinical advice. Evidence that could separate the candidates: {next_evidence}."
    ),
    # ---- typed negative sentences by coverage state (the reference's NEG_TEXT)
    "coverage.assessed_adequately": (
        "No candidate variant passed the platform filters in {gene}. Coverage was assessed as adequate ({ref}). This is not an exclusion of any variant."
    ),
    "coverage.assessed_with_gaps": (
        "No candidate variant passed the platform filters in {gene}. Coverage had gaps ({detail}; {ref}), so variants in those regions could not be seen. "
        "This is not an exclusion of any variant."
    ),
    "coverage.not_assessed": "{gene} was not assessed ({detail}); nothing can be said about it.",
    "coverage.coverage_unknown": (
        "No candidate variant passed the platform filters in {gene}. No coverage evidence was supplied, so the platform cannot say whether the gene was "
        "adequately covered. This is not an exclusion of any variant."
    ),
    # ---- limits the assembler writes into the abstention ledger under stage S17
    "limit.hgvs_unvalidated": "Nomenclature for {variant} has no passing validation record; coordinates are shown instead.",
    "limit.stale_signoff": "The investigator review of {variant} was recorded on evidence that has since changed.",
    "limit.needs_second_review": "The review of {variant} needs a second reviewer; no classification is shown.",
    "limit.no_review": "No investigator review is recorded for {variant}.",
    "limit.coverage_state": "{gene}: coverage state {state}.",
    "limit.modality_not_assessed": "{modality} was not assessed: no owning stage sent a successful result record.",
    "limit.answer_withheld": "The composed status withholds an answer.",
    "limit.s08_reads_s05_only": "S08 reports ANSWERED because it reads the S05 gate only; the composed status here is lower.",
    "limit.stage_status": "Stage {stage} status {status}.",
    "limit.gate_withheld": "S05 gate withheld: confidence {confidence} against threshold {threshold}.",
    "limit.verdict_abstained": "{stage} verdict {verdict} for {subject}.",
    "limit.verdict_abstained_stage": "{stage} verdict abstained.",
    "limit.lane_not_testable": "{stage} {lane} lane not testable: {reason}.",
    "limit.status_not_answer": "{stage} reports a status that is not an answer.",
    # ---- next evidence the assembler adds on its own account
    "evidence.coverage_report": "A coverage report (Step 2c) would replace coverage_unknown with a typed state.",
    "evidence.investigator_review": "{n_none} variants have no investigator review and {n_stale} have a stale one.",
    # ---- short labels
    "review.platform_label": "Points tier computed by the platform; not a classification.",
    "unverified.stage_flag": "stage text carries the UNVERIFIED flag",
    "unverified.verified_false": "verified is false",
    "unverified.synthetic_validator": "validator records are synthetic; no validator was run",
    "unverified.no_coverage_source": "no coverage source was supplied",
    "unverified.s07_rank_link": "S07 candidate-to-S05 rank link is not in the S07 spec; S17 requires an explicit rank",
    # ---- rendering labels (Markdown and HTML)
    "render.title": "Research findings report",
    "render.case": "Case",
    "render.run": "Run",
    "render.knowledge_asof": "Knowledge as of",
    "render.assembled_at": "Assembled",
    "render.content_hash": "Content hash",
    "render.template_set": "Template set",
    "render.status": "Composed status",
    "render.withheld": "Answer withheld",
    "render.rule": "Rule",
    "render.composed_guarantee": "Composed guarantee",
    "render.none_claimed": "none claimed",
    "render.yes": "yes",
    "render.no": "no",
    "render.supports": "Supports",
    "render.caveats": "Caveats",
    "render.downgraded_by": "Downgraded by",
    "render.s08_status": "Routing status reported by S08",
    "render.none": "none",
    "render.hypotheses": "Candidate hypotheses",
    "render.no_hypotheses": "No hypothesis was listed.",
    "render.col.rank": "Rank",
    "render.col.disease": "Disease",
    "render.col.gene": "Gene",
    "render.col.variants": "Variants",
    "render.col.posterior": "Model-estimated probability",
    "render.col.s06": "S06",
    "render.col.s07": "S07",
    "render.col.stage": "Stage",
    "render.col.kind": "Kind",
    "render.col.code": "Code",
    "render.col.message": "Message",
    "render.col.resolves_with": "Resolves with",
    "render.col.source": "Source",
    "render.col.state": "State",
    "render.col.detail": "Detail",
    "render.col.owner_stages": "Owning stages",
    "render.col.variant": "Variant",
    "render.col.names": "Validated names",
    "render.col.tier": "Points tier (platform)",
    "render.col.points": "Points total",
    "render.col.review": "Review",
    "render.col.decision": "Decision",
    "render.col.class": "Class",
    "render.col.reason": "Reason code",
    "render.col.reviewer": "Reviewer",
    "render.col.decided": "Decided",
    "render.col.signoff": "Record",
    "render.col.resource": "Resource",
    "render.col.version": "Version",
    "render.col.published": "Published",
    "render.col.age": "Age at as-of date (days)",
    "render.col.licence": "Licence class",
    "render.col.attribution": "Attribution",
    "render.col.guarantee": "Guarantee",
    "render.col.stratum": "Stratum",
    "render.col.n_cal": "Calibration cases",
    "render.col.pointer": "Place in the report",
    "render.col.evidence": "Evidence",
    "render.col.pointer_short": "Pointer",
    "render.col.reason_short": "Reason",
    "render.col.id": "Id",
    "render.col.run_on": "Run on",
    "render.col.digest": "Digest",
    "render.limits_none": "No limit was recorded by the assembler.",
    "render.ledger_caption": "Abstention ledger",
    "render.resolving": "Evidence that would change the status",
    "render.ledger_intro": "Every abstention, denial, step not run and limit from the stages, followed by the limits this report adds on its own account.",
    "render.unverified": "Unverified items",
    "render.unverified_none": "No unverified item was recorded.",
    "render.coverage_genes": "Coverage by gene",
    "render.coverage_modalities": "Modalities",
    "render.coverage_default": "A gene with no coverage source reads coverage_unknown.",
    "render.variants_none": "No candidate variant was listed.",
    "render.review_summary": "Reviews: {n_reviewed} live, {n_stale} stale, {n_not_reviewed} not reviewed, {n_total} variants in all.",
    "render.signoff_log": "Sign-off records",
    "render.signoff_log_none": "No sign-off record was supplied.",
    "render.versions_stages": "Stages and model versions",
    "render.versions_pins": "Resource versions",
    "render.versions_validators": "Nomenclature validators",
    "render.author_only": "Items only the authors can supply",
    "render.cascade": "Stage guarantees as reported (not composed)",
    "render.end_to_end": "End-to-end guarantee",
    "render.card_heading": "Method and validation card",
    "render.trace_intro": "Each claim below cites the evidence ids that support it; each evidence id resolves to a record of this run.",
    "render.trace_claims": "Claims and their evidence",
    "render.trace_index": "Evidence index",
    "render.generated_by": "Assembled by {name} {version}; no clock, network or language model was used.",
    "render.skip_link": "Skip to the report",
    "render.html_lang": "en",
    "render.print_banner": "Research use only. Not for clinical use.",
}

_FORMATTER = string.Formatter()


@dataclass(frozen=True)
class TemplateSet:
    """One immutable version of the template text map."""

    set_id: str
    version: str
    texts: Mapping[str, str]

    def slots(self, template_id: str) -> frozenset[str]:
        """The slot names of one template."""
        try:
            text = self.texts[template_id]
        except KeyError:
            raise TemplateError(f"unknown template {template_id}") from None
        return frozenset(name for _, name, _, _ in _FORMATTER.parse(text) if name)

    def render(self, template_id: str, **slots: Any) -> str:
        """Fill a template. The slots given must be exactly the slots of the template: a missing or extra slot is an error, so wording never half-fills."""
        wanted = self.slots(template_id)
        if set(slots) != wanted:
            raise TemplateError(f"template {template_id} takes {sorted(wanted)} and got {sorted(slots)}")
        return self.texts[template_id].format(**slots)

    def get(self, template_id: str) -> str:
        """A template with no slots, as written."""
        if self.slots(template_id):
            raise TemplateError(f"template {template_id} has slots; use render")
        return self.texts[template_id]

    @property
    def digest(self) -> str:
        """The hash of the set: id, version and every text, in canonical JSON."""
        return sha_obj({"id": self.set_id, "version": self.version, "texts": dict(self.texts)})

    def describe(self) -> dict[str, str]:
        """The record the report keeps in `methods.template_set`."""
        return {"id": self.set_id, "version": self.version, "digest": self.digest}


TEMPLATE_SETS: Mapping[str, TemplateSet] = MappingProxyType(
    {"1": TemplateSet(TEMPLATE_SET_ID, "1", MappingProxyType(dict(_V1)))}
)  # released sets cannot be edited at run time


def get_template_set(version: str = TEMPLATE_VERSION) -> TemplateSet:
    """The released template set of a version. An unknown version is an error, never a fallback to another one."""
    try:
        return TEMPLATE_SETS[version]
    except KeyError:
        raise TemplateError(f"unknown template version {version}") from None


def template_digest(version: str = TEMPLATE_VERSION) -> str:
    """The digest of a released template set."""
    return get_template_set(version).digest
