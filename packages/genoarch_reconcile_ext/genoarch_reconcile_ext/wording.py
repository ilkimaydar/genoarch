"""S05 task T10: message text, the next-evidence mapping and the wording review.

Built under the default `S05-T10` (flag OWNER, wording; A9 review): the exact S05 section 5 template stays as it is, the no-VCF ask of section 7 is
appended after it,
every message is registered with a lint verdict and the status UNREVIEWED (a person reviews wording, not code), and free text from the input is never put into a
sentence in the package's voice without a label (VER13-007).

The lint here is a STAND-IN for the production forbidden-content guard (V04 SG-1; none exists in the shared packages): a negator within
`NEGATION_WINDOW` tokens before a
forbidden stem in the same sentence makes the hit `negated`; dose units and nucleotide runs come from `genoarch_routing.common.scope_lint` and are
never negatable.
Two windows give different verdicts on one phrase of the S05 template (3 tokens: "clinical" in "not a diagnosis or clinical advice" is a hit; 5
tokens: it is negated),
and a test records both. A lexical check proves nothing about meaning.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable, Literal, Sequence

from genoarch_reconcile import S05Result
from genoarch_reconcile import constants as C
from genoarch_reconcile.assay import MESSAGES as MESSAGES_6A
from genoarch_reconcile.models_s05 import NextEvidence
from genoarch_reconcile.nextbest import MSG_EMPTY, MSG_NOISE
from genoarch_reconcile.reconcile import MSG_BELOW, MSG_NOTA, MSG_UPSTREAM, MSG_VOID
from genoarch_reconcile.reverse import MSG_SPARSE
from genoarch_routing.common import scope_lint

from ._base import Id, Short, Strict
from .defaults import DEFAULT_LABEL, DEFAULT_SETTINGS, ExtSettings, assumed

NEGATION_WINDOW = 5  # tokens before a forbidden stem, inside one sentence (UNVERIFIED pick; the 3-token window is tested beside it)
NEGATORS = frozenset({"not", "no", "never", "without", "cannot", "nor", "neither", "nothing"})
_ZERO_WIDTH = {ord(c): None for c in "\u200b\u200c\u200d\u2060\ufeff"}
_TOKEN = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")
_SENTENCE = re.compile(r"[.;:!?\n]+")
_STEMS: tuple[tuple[str, str], ...] = (  # (regex on a token, class label): the words R13 brief item 11 lists, with their obvious forms
    (r"diagnos\w*", "diagnosis"),
    (r"treat\w*", "treatment"),
    (r"dos(?:e|es|ed|ing|age|ages)", "dose"),
    (r"patient-ready", "patient-ready"),
    (r"clinical\w*", "clinical"),
    (r"saf(?:e|ely|er|ety)", "safe"),
    (r"prescri\w*", "prescribe"),
    (r"therap\w*", "therapy"),
)
_PHRASES: tuple[tuple[str, str], ...] = ((r"pathogenic call for care", "pathogenic call for care"),)
_DATA_SPAN = re.compile(r'"[^"]*"')  # text between double quotes is input data (no template of the package family holds a double quote; a test pins that)
V21_REVIEW_IDS = ("V21-T01", "V21-T02")  # tracker rows of review VER21: the scope-guard gap (Risks), where the quoting of input slots lives (Decisions Needed)
_DOSE_UNITS = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:mg|mcg|[\u00b5\u03bc]g|ug|ml|g|iu|units?|tablets?|capsules?)\b")  # a number with a dose unit: never negatable
FALLBACK_TEXT = "This text was withheld by the wording guard because it holds wording that the research-use-only rules forbid."
# this package's wording (S05 section 7 only says the message asks for a VCF)
VCF_ASK = "To let the variant evidence contribute, add a variant call file (VCF) for this case."
S05_TEMPLATE_EXACT = (
    "No single diagnosis can be named at your error budget. The leading hypothesis, {gene} ({disease}), has a model-estimated probability of "
    "{p1}, below the {tau} "
    "needed to answer at a {alpha} error budget. The ranked list below is for hypothesis generation only. This is a research-use-only result, "
    "not a diagnosis or "
    "clinical advice. Evidence that could separate the candidates: {next_evidence}."
)  # S05 section 5, "User-facing message (exact template)"


class LintHit(Strict):
    term: Short
    negated: bool


class LintResult(Strict):
    verdict: Literal["CLEAR", "NEGATED_ONLY", "HIT"]
    hits: list[LintHit]
    window: int


def _normalise(text: str) -> str:
    return unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).lower()


_ROW_REF = re.compile(r"\b(?:row|step|sub-step|stage)\s+\d+[a-z]\b")  # a register row such as "row 4g" is a name, not an amount


def _hits_in(norm: str, window: int, excusable: bool) -> list[LintHit]:
    """The forbidden-wording hits of one normalised stretch of text; with `excusable` False no hit counts as negated (the stretch is input data)."""
    hits: list[LintHit] = []
    for sentence in _SENTENCE.split(norm):
        tokens = _TOKEN.findall(sentence)
        for i, token in enumerate(tokens):
            for pattern, label in _STEMS:
                if re.fullmatch(pattern, token):
                    hits.append(LintHit(term=label, negated=excusable and any(t in NEGATORS for t in tokens[max(0, i - window) : i])))
        for pattern, label in _PHRASES:
            for m in re.finditer(pattern, sentence):
                before = _TOKEN.findall(sentence[: m.start()])
                hits.append(LintHit(term=label, negated=excusable and any(t in NEGATORS for t in before[-window:])))
    hits += [LintHit(term=f"scope:{cls}", negated=False) for cls in scope_lint(norm) if cls in ("sequence_run", "dose_word")]
    if _DOSE_UNITS.search(_ROW_REF.sub(" ", norm)):
        hits.append(LintHit(term="dose unit", negated=False))
    return hits


def lint(text: str, window: int = NEGATION_WINDOW) -> LintResult:
    """Forbidden wording in `text`: stems of diagnosis, treatment, dose, patient-ready, clinical, safe, prescribe, therapy and the phrase `pathogenic
    call for care`,
    each marked negated when a negator stands within `window` tokens before it in the same sentence; plus dose units and nucleotide runs (never negated).

    Text between double quotes is input data (finding VER21-011): a hit inside it is never negated, whatever stands before it, and a sentence mark inside it
    does not end the span. The package's own templates hold no double quote, so everything quoted came from an input slot."""
    norm = _normalise(text)
    hits = _hits_in(_DATA_SPAN.sub(" ", norm), window, True)
    for span in _DATA_SPAN.findall(norm):
        hits += _hits_in(span, window, False)
    if any(not h.negated for h in hits):
        verdict: Literal["CLEAR", "NEGATED_ONLY", "HIT"] = "HIT"
    else:
        verdict = "NEGATED_ONLY" if hits else "CLEAR"
    return LintResult(verdict=verdict, hits=hits, window=window)


class GuardedText(Strict):
    text: str
    verdict: Literal["CLEAR", "NEGATED_ONLY", "HIT"]
    replaced: bool
    default_assumed: list[dict[str, Any]] = []


def guard(text: str, window: int = NEGATION_WINDOW) -> GuardedText:
    """The text itself unless the lint finds a non-negated hit; then the fixed fallback (the ranked list and the abstention are untouched)."""
    result = lint(text, window)
    if result.verdict == "HIT":
        return GuardedText(text=FALLBACK_TEXT, verdict="HIT", replaced=True)
    return GuardedText(text=text, verdict=result.verdict, replaced=False)


def quote_label(text: str, label: str = "input label", limit: int = 80) -> str:
    """Free text that came from the input, quoted and labelled so that it never reads as the package's own statement; withheld when it holds forbidden
    wording."""
    cleaned = " ".join("".join(ch if ch.isprintable() else " " for ch in text).split()).replace('"', "'")[:limit]
    if lint(f'"{cleaned}"').verdict == "HIT":  # as data: a negator before a stem does not excuse it
        return f'{label}: "<withheld by the wording guard>"'
    return f'{label}: "{cleaned}"'


def v21_assumed() -> list[dict[str, Any]]:
    """The label records of the review ids V21-T01 and V21-T02: the default is that input slots are quoted as data in the base package (DEFAULT_ASSUMED)."""
    return [{"label": DEFAULT_LABEL, "decision_id": review_id, "setting": None, "value": None} for review_id in V21_REVIEW_IDS]


def with_vcf_ask(result: S05Result, settings: ExtSettings = DEFAULT_SETTINGS) -> GuardedText:
    """The S05 message after the three wording steps: the no-VCF ask appended when the run is phenotype-only without a VCF (S05 section 7), then the guard."""
    base = result.message or ""
    if settings.append_vcf_ask and result.output.mode == "phenotype_only" and "NO_VCF_ASK_FOR_ONE" in result.flags and base:
        base = f"{base} {VCF_ASK}"
    return guard(base).model_copy(update={"default_assumed": assumed("S05-T10", settings) + v21_assumed()})


# ---------------------------------------------------------------------------------------------------------------- next-evidence mapping
class Trigger(Strict):
    id: Id
    when: Short
    kinds: tuple[str, ...]
    source: Literal["S01", "S03", "S04", "S05"]
    spec: Short


TRIGGERS: tuple[Trigger, ...] = (
    Trigger(
        id="NE1",
        when="the top two hypotheses differ in gene and each rests on a variant of uncertain significance",
        kinds=("variant_reclassification", "parental_genotypes", "segregation"),
        source="S04",
        spec="S05 section 5 trigger table, row 1",
    ),
    Trigger(
        id="NE2",
        when="the top two hypotheses share the gene and differ in disease",
        kinds=("extra_hpo_terms",),
        source="S01",
        spec="S05 section 5 trigger table, row 2",
    ),
    Trigger(
        id="NE3",
        when="a strong phenotype has no qualifying variant",
        kinds=("rna_or_sv_analysis", "reanalysis_later"),
        source="S05",
        spec="S05 section 5 trigger table, row 3",
    ),
    Trigger(
        id="NE4",
        when="variants with unresolved ancestry sit in candidate genes",
        kinds=("ancestry_matched_frequencies",),
        source="S03",
        spec="S05 section 5 trigger table, row 4",
    ),
    Trigger(
        id="NE5",
        when="one qualifying allele sits in a recessive gene",
        kinds=("second_allele_search",),
        source="S05",
        spec="SB5 section 4 (5b item 5), G01-017",
    ),
)
PHRASES: dict[str, str] = {  # plain wording per kind; this package's proposal for the owner's wording review
    "parental_genotypes": "genotypes of the parents",
    "segregation": "how the variant travels in the family",
    "extra_hpo_terms": "extra HPO terms",
    "variant_reclassification": "new evidence on a variant of uncertain significance",
    "rna_or_sv_analysis": "RNA or structural-variant analysis of data already held",
    "ancestry_matched_frequencies": "ancestry-matched frequencies",
    "reanalysis_later": "reanalysis after new knowledge",
    "functional_assay": "a published or in-house functional result for the variant",
    "second_allele_search": "a search for a second allele in data already held",
    "intake_item": "a missing case detail entered by you",
}


def render_next_evidence(items: Iterable[NextEvidence]) -> str:
    """The `{next_evidence}` slot of the S05 messages: each kind once, in order, in plain words."""
    phrases = list(dict.fromkeys(PHRASES.get(n.kind, "an item outside the closed list") for n in items))
    return ", ".join(phrases) if phrases else "none identified"


def mapping_problems(result: S05Result) -> list[str]:
    """Next-evidence entries of a result that no trigger allows (kind, or the source named for that kind): an empty list means the output follows the table."""
    allowed = {(k, t.source) for t in TRIGGERS for k in t.kinds}
    allowed_kinds = {k for t in TRIGGERS for k in t.kinds}
    problems = []
    for i, n in enumerate(result.output.next_evidence):
        if n.kind not in allowed_kinds:
            problems.append(f"next_evidence[{i}]: kind is in no trigger")
        elif (n.kind, n.source) not in allowed:
            problems.append(f"next_evidence[{i}]: source differs from every trigger of this kind")
    return problems


# ---------------------------------------------------------------------------------------------------------------- the register
_INPUT_SLOTS = frozenset({"gene", "disease", "id", "basis", "what", "licence"})  # slots that can hold text a caller typed


class RegisterRow(Strict):
    """One message of the package family: where it comes from, what the lint says, which slots echo input, and that nobody has reviewed it."""

    id: Id
    spec: Short
    origin: Literal["spec_exact", "package_wording", "sb5_example_wording"]
    lint_verdict: Literal["CLEAR", "NEGATED_ONLY", "HIT"]
    slots: list[str]
    input_slots: list[str]
    review_status: Literal["UNREVIEWED"] = "UNREVIEWED"


def _row(row_id: str, spec: str, origin: str, template: str) -> RegisterRow:
    slots = sorted(set(re.findall(r"\{(\w+)\}", template)))
    return RegisterRow(
        id=row_id, spec=spec, origin=origin, lint_verdict=lint(template).verdict, slots=slots, input_slots=[s for s in slots if s in _INPUT_SLOTS]
    )


def message_register() -> list[RegisterRow]:
    """Every user-facing message of `genoarch_reconcile`, as a register row. The S05 gate template is `spec_exact` only when it equals the spec's text."""
    rows = [
        _row("S05-below_threshold", "S05 section 5", "spec_exact" if MSG_BELOW == S05_TEMPLATE_EXACT else "package_wording", MSG_BELOW),
        _row("S05-nota_leads", "S05 section 5", "package_wording", MSG_NOTA),
        _row("S05-calibration_void", "S05 section 5", "package_wording", MSG_VOID),
        _row("S05-upstream_abstained", "S05 section 7", "package_wording", MSG_UPSTREAM),
        _row("5a-ANNOTATION_SPARSE", "SB5 section 5 (5a)", "package_wording", MSG_SPARSE),
        _row("5b-NO_ITEM_ABOVE_NOISE", "SB5 section 5 (5b)", "package_wording", MSG_NOISE),
        _row("5b-EMPTY", "SB5 section 7", "package_wording", MSG_EMPTY),
    ]
    rows += [_row(f"6a-{code}", "SB5 section 5 (6a)", "sb5_example_wording", MESSAGES_6A[code]) for code in C.CODES_6A]
    return rows


class WordingReview(Strict):
    rows: list[RegisterRow]
    n_unreviewed: int
    n_hit: int
    note: Short = "A lexical check only; a person reviews the wording (S05 T10, A9 review)."
    default_assumed: list[dict[str, Any]]


def wording_review(settings: ExtSettings = DEFAULT_SETTINGS) -> WordingReview:
    """The register with counts. `n_hit` must stay 0; `n_unreviewed` is every row until the owner records a review elsewhere."""
    rows = message_register()
    return WordingReview(
        rows=rows,
        n_unreviewed=sum(r.review_status == "UNREVIEWED" for r in rows),
        n_hit=sum(r.lint_verdict == "HIT" for r in rows),
        default_assumed=assumed("S05-T10", settings) + v21_assumed(),
    )


def strings_of(node: Any) -> Iterable[str]:
    """Every string in a tree of dictionaries, lists and strings (a nested list or key is walked, as the synthetic-examples skill asks)."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from strings_of(k)
            yield from strings_of(v)
    elif isinstance(node, (list, tuple)):
        for item in node:
            yield from strings_of(item)


def emitted_hits(node: Any, skip: Sequence[str] = ()) -> list[str]:
    """Lint every string a result can carry; return the verdict classes found (terms only, never the string). `skip` lists strings to leave out."""
    found: set[str] = set()
    for s in strings_of(node):
        if s in skip:
            continue
        for h in lint(s).hits:
            if not h.negated:
                found.add(h.term)
    return sorted(found)


__all__ = [
    "FALLBACK_TEXT",
    "GuardedText",
    "LintHit",
    "LintResult",
    "NEGATION_WINDOW",
    "PHRASES",
    "RegisterRow",
    "S05_TEMPLATE_EXACT",
    "TRIGGERS",
    "Trigger",
    "V21_REVIEW_IDS",
    "VCF_ASK",
    "WordingReview",
    "emitted_hits",
    "guard",
    "lint",
    "mapping_problems",
    "message_register",
    "quote_label",
    "render_next_evidence",
    "strings_of",
    "v21_assumed",
    "with_vcf_ask",
    "wording_review",
]
