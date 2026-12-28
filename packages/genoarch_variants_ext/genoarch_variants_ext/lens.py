"""SB1 sub-step 2b, task SB1-10: the gene-level lens from lab tables and coded statements, test linking, the S19 `feeds.s02` handling.

R1 slice (SB1 section 4, 2b): "parsers, ledger and gene-level states from lab tables and statements; positional kinds are parsed and stored, and become
states when the exon table lands". So this module reads only the two gene-level kinds (PER_GENE_TABLE, REPORT_STATEMENT). A lab claim is judged against our
own rule (depth `d_neg`), as SB1 section 4 says: adequate at a lower depth reads as unknown at ours, gaps at a lower depth stay gaps, none covered is
`not_assessed`. Attested claims never upgrade measured data (that combination is SB1-13 and not built here); several attested claims on one gene keep the
weakest and raise SOURCES_DISAGREE when they differ.

Defaults: D166 (SB1-D1, thin ledger in 2b; S19 supersedes it by test_id) and D169 (SB1-D4, GRCh38 only: gene-level evidence has no coordinates, so it is
never gated by build). Every lens and limitation here carries `default_label` = `DEFAULT_ASSUMED:D166` in its envelope, not in the SB1 fields themselves
(those are closed by the schema).

Limitation texts: the four texts of the SYNTHETIC expected report and the fifth (`LIM_NOT_ASSESSED`, gene level) of the example's reference table.
They never say "excluded" (AT-2c-3).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any, Optional

from genoarch_variants import ExonTable, make_abstention

from ._common import IngestError
from .assumptions import DEFAULTS, Assumptions, label
from .ingest import GENE_LEVEL_KINDS, AttestedClaim, SeenMap

STRENGTH = {"assessed_adequately": 3, "assessed_with_gaps": 2, "not_assessed": 1}
LENS_LABEL = label("D166")

LIMITATION_TEMPLATES: dict[str, str] = {
    "LIM_ADEQUATE_GENE_LEVEL": "{gene}: {test} reports adequate coverage at gene level only; exon-level detail was not available.",
    "LIM_WITH_GAPS_GENE_LEVEL": (
        "{gene}: {test} reports gaps in this gene at gene level only; exon-level detail was not available, so a variant may have been missed."
    ),
    "LIM_ADEQUATE": "{gene} ({transcript}): every assessed coding exon met the depth rule in {test}; variant types outside this analysis were not assessed.",
    "LIM_WITH_GAPS": (
        "{gene} ({transcript}): {k} of {n} assessed coding exons did not fully meet the depth rule in {test}; a variant in those exons may have been missed."
    ),
    "LIM_NOT_ASSESSED": "{gene}: not assessed in {test}; the evidence shows it was not covered.",
    "LIM_UNKNOWN": "{gene}: coverage in {test} is unknown, so it cannot be said whether a variant was not seen or not covered.",
}
_TEMPLATE_FOR_STATE = {
    "assessed_adequately": "LIM_ADEQUATE_GENE_LEVEL",
    "assessed_with_gaps": "LIM_WITH_GAPS_GENE_LEVEL",
    "not_assessed": "LIM_NOT_ASSESSED",
    "coverage_unknown": "LIM_UNKNOWN",
}


def transcripts_from_table(table: ExonTable, genes: Sequence[str]) -> dict[str, str]:
    """Gene -> transcript of the pinned exon table (the first transcript listed), for the genes the table knows."""
    return {gene: table.exons_of(gene)[0].transcript for gene in genes if table.exons_of(gene)}


def attested_state(claim: AttestedClaim, d_neg: int) -> tuple[str, set[str]]:
    """The state a lab's claim supports at OUR depth rule, and any flags (SB1 section 4, 2b).

    * `not_covered` at any depth means not covered at ours: `not_assessed`;
    * a stated depth at or above ours takes the claim as made (adequate or gaps);
    * a lower or unstated depth turns "adequate" into `coverage_unknown` (flag LAB_THRESHOLD_BELOW_RULE or LAB_THRESHOLD_UNSTATED) and leaves "gaps" as
      gaps, because gaps can only grow at a higher depth.
    """
    if claim.status == "not_covered":
        return "not_assessed", set()
    if claim.threshold is not None and claim.threshold >= d_neg:
        return ("assessed_adequately" if claim.status == "adequate" else "assessed_with_gaps"), set()
    flag = "LAB_THRESHOLD_UNSTATED" if claim.threshold is None else "LAB_THRESHOLD_BELOW_RULE"
    return ("coverage_unknown" if claim.status == "adequate" else "assessed_with_gaps"), {flag}


_TEST_ID = re.compile(r"T[0-9]{2}\Z")  # IFC01-S02TESTID: T followed by two digits
_GENE_SYMBOL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,38}\Z")


def _require_test_id(test_id: object) -> None:
    """VER20-60-3: a test id goes into the package's own limitation sentence, so it must be shaped like one; the error never repeats the value."""
    if not isinstance(test_id, str) or _TEST_ID.match(test_id) is None:
        raise IngestError("TEST_ID_INVALID", "a test id is T followed by two digits")


def _require_ids(test_id: object, gene: object) -> None:
    _require_test_id(test_id)
    if not isinstance(gene, str) or _GENE_SYMBOL.match(gene) is None:
        raise IngestError("GENE_INVALID", "a gene is a symbol of letters, digits, dot, underscore and hyphen")


def gene_level_lens(test_id: str, gene: str, transcript: str, sources: Sequence[SeenMap], *, d_neg: int = 20) -> dict[str, Any]:
    _require_ids(test_id, gene)
    """One lens (SB1 section 2c `lenses[]`) from the attested claims on one gene in the gene-level sources of one test."""
    flags: set[str] = set()
    states: list[str] = []
    fractions: list[float] = []
    claims = 0
    for source in sources:
        claim = source.gene_attested.get(gene)
        if claim is None:
            continue
        claims += 1
        state, claim_flags = attested_state(claim, d_neg)
        flags |= claim_flags
        states.append(state)
        if claim.fraction is not None and not claim_flags:
            fractions.append(claim.fraction)
    definite = [s for s in states if s in STRENGTH]
    if len(set(definite)) > 1:
        flags.add("SOURCES_DISAGREE")
    state = min(definite, key=STRENGTH.__getitem__) if definite else "coverage_unknown"
    assurance = "attested" if claims else "none"
    if claims:
        flags.add("ATTESTED_ONLY")
    return {
        "assurance": assurance,
        "callable_fraction": round(min(fractions), 4) if fractions and state != "coverage_unknown" else None,
        "exons": [],
        "flags": sorted(flags),
        "gene": gene,
        "source_kinds": sorted({s.kind for s in sources}),
        "state": state,
        "test_id": test_id,
        "transcript": transcript,
        "unknown_fraction": None,
    }


def limitation_for(lens: Mapping[str, Any], *, d_neg: int = 20, q_neg: int = 20) -> dict[str, Any]:
    """The limitation entry of a lens: a payload plus a fixed template text (SB1 section 2c; S17's own text wins when it exists).

    A lens with exon detail gets the exon-level texts `LIM_ADEQUATE` and `LIM_WITH_GAPS` (the wording of the SYNTHETIC expected report); a
    gene-level lens gets the
    gene-level texts. `gap_exon_ranks` lists the exons whose state is not FULL.
    """
    _require_ids(lens["test_id"], lens["gene"])
    exons = list(lens.get("exons") or [])
    gaps = sorted(e["rank"] for e in exons if e["state"] != "FULL")
    template = _TEMPLATE_FOR_STATE[lens["state"]]
    if exons and lens["state"] == "assessed_adequately":
        template = "LIM_ADEQUATE"
    elif exons and lens["state"] == "assessed_with_gaps":
        template = "LIM_WITH_GAPS"
    payload = {"assurance": lens["assurance"], "d_neg": d_neg, "gap_exon_ranks": gaps, "n_exons": len(exons), "q_neg": q_neg}
    text = LIMITATION_TEMPLATES[template].format(gene=lens["gene"], test=lens["test_id"], transcript=lens.get("transcript"), k=len(gaps), n=len(exons))
    return {"gene": lens["gene"], "payload": payload, "template": template, "test_id": lens["test_id"], "text": text}


def gene_level_lenses(test_id: str, sources: Sequence[SeenMap], genes: Sequence[str], transcripts: Mapping[str, str], *, d_neg: int = 20) -> dict[str, Any]:
    """Lenses, limitations and abstentions for the candidate genes of one test, from its gene-level sources.

    A gene the pinned table does not know is counted, not guessed (GENE_NOT_RESOLVED). Positional sources of the test are ignored here (SB1-13).
    """
    _require_test_id(test_id)
    if not genes:  # VER11-031: an abstained verdict with no reason breaks the rule that every abstention has one, so an empty list is an input error
        raise IngestError("NO_CANDIDATE_GENES", "a gene-level lens needs at least one candidate gene")
    gene_sources = [s for s in sources if s.test_id == test_id and s.kind in GENE_LEVEL_KINDS]
    resolved = [g for g in genes if g in transcripts]
    unresolved = [g for g in genes if g not in transcripts]
    lenses = [gene_level_lens(test_id, g, transcripts[g], gene_sources, d_neg=d_neg) for g in resolved]
    abstentions: list[dict[str, Any]] = []
    if unresolved:
        abstentions.append(make_abstention("GENE_NOT_RESOLVED", quantity=float(len(unresolved)), k=len(unresolved)).model_dump(mode="json"))
    unknown = sum(1 for lens in lenses if lens["state"] == "coverage_unknown")
    if unknown:
        abstentions.append(make_abstention("COVERAGE_UNKNOWN", quantity=float(unknown), k=unknown, test=test_id).model_dump(mode="json"))
    verdict = "abstained" if not lenses else "partial" if (unresolved or unknown) else "complete"
    return {
        "abstentions": abstentions,
        "default_label": LENS_LABEL,
        "lenses": lenses,
        "limitations": [limitation_for(lens, d_neg=d_neg) for lens in lenses],
        "unresolved_genes": len(unresolved),
        "verdict": verdict,
    }


def abstentions_from_feeds(
    feeds_s02: Mapping[str, Any], lenses: Sequence[Mapping[str, Any]], n_candidate_genes: int, *, settings: Assumptions = DEFAULTS
) -> list[dict[str, Any]]:
    """AT-2b-3: every test id that S19 lists in `feeds.s02.coverage_unknown_test_ids` yields COVERAGE_UNKNOWN naming the test.

    The keys are those of the S19 feeds as `genoarch_schema.Feeds.s02` carries them (`coverage_ingest_test_ids`, `coverage_unknown_test_ids`). A test that S19
    expected coverage for (`coverage_ingest_test_ids`) but that has no lens here is unknown too. A test with lenses counts its own `coverage_unknown` lenses.
    With no source at all the text is COVERAGE_UNKNOWN_NO_SOURCE (SB1 section 5). `settings` keeps the D166 default in view: the ledger stays in 2b.
    """
    if settings.ledger_home != "thin_ledger_in_2b":
        return []
    by_test: dict[str, int] = {}
    for lens in lenses:
        by_test.setdefault(lens["test_id"], 0)
        if lens["state"] == "coverage_unknown":
            by_test[lens["test_id"]] += 1
    wanted = list(dict.fromkeys([*feeds_s02.get("coverage_unknown_test_ids", []), *feeds_s02.get("coverage_ingest_test_ids", [])]))
    out: list[dict[str, Any]] = []
    for test_id in wanted:
        k: Optional[int] = by_test[test_id] if test_id in by_test else n_candidate_genes
        if k:
            out.append(make_abstention("COVERAGE_UNKNOWN", quantity=float(k), k=k, test=test_id).model_dump(mode="json"))
    if not wanted and not lenses and n_candidate_genes:
        out.append(make_abstention("COVERAGE_UNKNOWN_NO_SOURCE", quantity=float(n_candidate_genes), k=n_candidate_genes).model_dump(mode="json"))
    return out


__all__ = [
    "LENS_LABEL",
    "LIMITATION_TEMPLATES",
    "STRENGTH",
    "abstentions_from_feeds",
    "attested_state",
    "gene_level_lens",
    "gene_level_lenses",
    "limitation_for",
    "transcripts_from_table",
]
