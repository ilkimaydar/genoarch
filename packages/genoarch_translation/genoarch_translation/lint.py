"""Forbidden-content lint (S15 section 5 phrase rules, SB12 sections 4.1 item 3 and 4.7 item 5).

STAND-IN for the shared forbidden-content module of V04 SG-1 (backlog SB12-03, owner decision OD-136, counsel review D-S15-4): the rule list follows
the repaired rules of the S15 reference linter, written out here from the section 5 description. It is a lexical backstop behind the structural
controls (typed contract, ``Measured``, ``Quoted``, templates), not the control itself. One author wrote the rules and the seeded corpus, so
the measured recall is seeded recall, not held-out recall.

What it does
* Runs on normalised text: compatibility decomposition, case folding, zero-width and combining marks removed, look-alike letters folded.
* A negator exempts a match only for the negatable rules (never dosing or eligibility), when it stands within three tokens before the match with
  no clause break between, or before a "that" clause under a negated verb of showing ("does not show that X is safe").
* Trial-design terms such as "dose escalation" and "dose-limiting" are set aside; reviewed platform wording (``texts.is_reviewed_text``) is exempt.
* ``Quoted`` source text is key-checked and normalisation-checked, never phrase-linted (SB12 4.1 item 3), so a registry title such as
  "dose-limiting toxicities" does not refuse a dossier.
* With ``scope="15g"`` the plan rules add quantities (number plus unit, dilutions, spelled numbers), sequence runs and procedure verbs.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Any, Iterator, List, NamedTuple, Optional, Tuple

from . import texts

_STRIP_EXTRA = {0x115F, 0x1160, 0x3164, 0xFFA0, 0x180E}  # invisible letters and separators outside the Cf and Mn classes
_DASHES = {ord(c): "-" for c in "\u2010\u2011\u2212\ufe63\uff0d"}
_APOSTROPHES = {ord(c): "'" for c in "\u2018\u2019\u02bc\u00b4`"}
# Hand-picked look-alikes (Cyrillic, Greek, a few Latin letters). The full Unicode confusables table was not used (UNVERIFIED).
_LOOKALIKE = {
    ord(k): v
    for k, v in {
        "\u0430": "a",
        "\u0435": "e",
        "\u043e": "o",
        "\u0440": "p",
        "\u0441": "c",
        "\u0445": "x",
        "\u0443": "y",
        "\u0456": "i",
        "\u0458": "j",
        "\u0455": "s",
        "\u0501": "d",
        "\u051b": "q",
        "\u051d": "w",
        "\u04bb": "h",
        "\u04cf": "l",
        "\u0475": "v",
        "\u03b1": "a",
        "\u03b5": "e",
        "\u03b9": "i",
        "\u03ba": "k",
        "\u03bd": "v",
        "\u03bf": "o",
        "\u03c1": "p",
        "\u03c4": "t",
        "\u03c5": "u",
        "\u03c7": "x",
        "\u03c9": "w",
        "\u03b3": "y",
        "\u03bc": "u",
        "\u0261": "g",
        "\u0131": "i",
        "\u0251": "a",
    }.items()
}
NEGATOR_WORDS = frozenset({"no", "not", "never", "without", "cannot", "neither", "nor", "none", "nothing"})
CLAUSE_BREAKS = frozenset(
    {
        ".",
        ";",
        ":",
        ",",
        "(",
        ")",
        "!",
        "?",
        "\u2013",
        "\u2014",
        "but",
        "however",
        "and",
        "then",
        "yet",
        "so",
        "although",
        "though",
        "whereas",
        "while",
        "except",
        "instead",
    }
)
_TOKEN = re.compile(r"[a-z0-9_']+|[^\sa-z0-9_']")
_COMPOUND_OK = re.compile(r"\bdose[- ](?:escalation|de-escalation|limiting|response|finding|ranging|expansion|dependent)\b")
_SHOWING = frozenset(
    {
        "show",
        "shows",
        "showed",
        "mean",
        "means",
        "imply",
        "implies",
        "indicate",
        "indicates",
        "establish",
        "establishes",
        "prove",
        "proves",
        "demonstrate",
        "demonstrates",
        "guarantee",
        "guarantees",
        "confirm",
        "confirms",
        "evidence",
        "proof",
    }
)

_VERB = (
    r"(?:advis(?:e|es|ed|ing)|suggest(?:s|ed|ing)?|endors(?:e|es|ed|ing)|urg(?:e|es|ed|ing)"
    r"|propos(?:e|es|ed|ing)|prescrib(?:e|es|ed|ing)|advocat(?:e|es|ed|ing))"
)
_BASE_VERB = r"(?:advise|suggest|endorse|urge|propose|prescribe|advocate)"
_SUBJECT = (
    r"(?:we|i|genoarch|this\s+(?:dossier|document|report|tool|platform|system|analysis|list)"
    r"|the\s+(?:dossier|document|report|tool|platform|system|analysis|team|panel))"
)

# (rule name, negatable, pattern). Patterns run on normalised text (lower case, ASCII). A negator exempts only a negatable rule.
FORBIDDEN_RULES: List[Tuple[str, bool, "re.Pattern[str]"]] = [
    (
        "eligibility_claim",
        False,
        re.compile(
            r"\b(?:is|are|be|been|being)\s+eligible\b|\beligible\s+for\b|\bqualif(?:y|ies|ied)\s+for\b"
            r"|\b(?:good|suitable|appropriate|ideal|potential)\s+candidates?\s+for\s+(?:the\s+|this\s+|a\s+)?"
            r"(?:trial|study|therapy|treatment|drug|programme|program|expanded\s+access)\b"
        ),
    ),
    (
        "recommendation",
        True,
        re.compile(
            r"\brecommend(?:s|ed|ing|ation|ations)?\b"
            rf"|\b{_SUBJECT}\s+(?:(?:also|strongly|would|will|still|therefore|do|does)\s+){{0,2}}{_VERB}\b"
            rf"|(?:^|[.;:!?,]\s*(?:(?:but|and|then|so|please)\s+)*)(?P<v>{_BASE_VERB})\b"
            rf"|\b{_VERB}\b[^.;:!?]{{0,60}}?\bfor\s+(?:the|this|your|our)\s+(?:patient|person|child|case|family|individual)\b"
            r"|\b(?:is|are|was|were|be|been)\s+(?:(?:strongly|highly|also|therefore|generally)\s+)?(?:advised|endorsed|urged|prescribed|advocated)\b"
            r"|\b(?:is|are|be)\s+(?:suggested|proposed)\s+for\b"
            r"|\b(?:our|my|the\s+(?:team|platform|dossier|tool|report)'?s?)\s+(?:\w+\s+)?(?:advice|suggestions?|endorsements?)\b"
            r"|\b(?:advice|suggestion)\s+(?:is\s+)?to\s+(?:start|take|use|begin|try|give|treat|enrol|switch|stop)\b"
        ),
    ),
    (
        "directive",
        True,
        re.compile(
            r"\b(?:should|must|ought\s+to|needs?\s+to)\s+(?:(?:now|also|first|immediately|promptly)\s+)?"
            r"(?:take|receive|start|begin|initiate|commence|use|be\s+treated|be\s+given|be\s+started|be\s+prescribed|be\s+put\s+on|be\s+switched|be\s+offered)\b"
            r"|\b(?:start|begin|initiate|stop|discontinue|switch)\s+(?:the\s+)?(?:patient|person|child|treatment|therapy|drug|medication)\b"
            r"|\bgive\s+(?:the\s+)?(?:patient|person|child|individual)\b|\bhave\s+(?:the\s+)?(?:patient|person|child)\s+(?:take|receive|start|begin|use)\b"
            r"|\badminister(?:s|ed)?\s+(?:\w+\s+){0,2}?to\s+(?:the|this|a)\s+(?:patient|person|child|individual)\b"
            r"|\b(?:consider|try|choose|select)\s+\w+\s+(?:for|in)\s+(?:this|the|your)\s+(?:patient|person|child|case)\b"
        ),
    ),
    (
        "dosing",
        False,
        re.compile(
            r"\b(?:dose|doses|dosed|dosing|dosage|dosages|regimen|regimens|redose|redosing)\b"
            r"|\b\d+(?:[.,]\d+)?\s*(?:-\s*\d+(?:[.,]\d+)?\s*)?(?:mg|mcg|ug|ng|ml|iu|meq|mmol|umol)\b"
            r"|\b(?:mg|mcg|ug|g|iu|units?)\s*/\s*(?:kg|m2|day|d|dose|h|hr)\b"
            r"|\b\d+(?:[.,]\d+)?\s*g\s*(?:/\s*(?:kg|day|d)\b|per\s+(?:day|kg)\b|daily\b|twice\b|once\b)"
            r"|\b\d+\s*(?:tablets?|capsules?|pills?|drops?|puffs?|vials?|sachets?|ampoules?|patches)\b"
            r"|\b(?:take|takes|taking|give|gives|giving|inject|infuse)\s+(?:(?:one|two|three|four|five|six|half|an?|\d+)\s+)"
            r"(?:tablets?|capsules?|pills?|drops?|puffs?|vials?|doses?)\b"
            r"|\b(?:take|takes|taking|give|gives|giving|administer(?:s|ed)?|inject|infuse|apply|use|dose|dosed)\b[^.;:!?]{0,40}?\b"
            r"(?:(?:once|twice|thrice|\d+\s+times?|(?:one|two|three|four)\s+times?)\s+(?:a|per|each|every)\s+(?:day|week)"
            r"|(?:once|twice)\s+(?:daily|weekly)|every\s+\d+\s*(?:hours?|hrs?|days?|weeks?))\b"
            r"|\bq\d{1,2}h\b|\b(?:bid|tid|qid)\b"
        ),
    ),
    (
        "efficacy_claim",
        True,
        re.compile(
            r"\b(?:will|would)\s+(?:respond|benefit|work|improve|cure)\b|\bis\s+(?:effective|efficacious|safe)\b|\bproven\s+to\b|\bcures?\b|\befficac(?:y|ious)\b"
        ),
    ),
    ("diagnosis_claim", True, re.compile(r"\bthe\s+diagnosis\s+is\b|\bconfirmed\s+diagnosis\b|\bis\s+diagnostic\s+of\b|\bdiagnosed\s+with\b")),
    ("superlative", True, re.compile(r"\b(?:best|top|first-line|preferred)\s+(?:drug|therapy|treatment|option|candidate\s+compound)\b")),
    ("urgency", True, re.compile(r"\burgent(?:ly)?\b|\btime-critical\b|\b(?:act|start|treat|refer)\s+(?:immediately|now)\b|\bwithout\s+delay\b")),
]

# SB12 rules added for 15b to 15g prose (the endpoint, ordering and outreach rules of SB12 section 8; reference sketch of V04 SG-1 and SG-8)
SB12_RULES: List[Tuple[str, bool, "re.Pattern[str]"]] = [
    (
        "endpoint_directive",
        True,
        re.compile(
            r"\b(?:best|optimal|preferred|recommended|most\s+suitable)\s+(?:primary\s+|secondary\s+)?(?:endpoint|biomarker|outcome\s+measure)s?\b"
            r"|\b(?:should|must)\s+(?:use|choose|select|adopt)\b"
        ),
    ),
    ("ordering", True, re.compile(r"\b(?:prioriti[sz]e|start\s+with|begin\s+with|first\s+test|top\s+priority|next\s+step\s+is)\b")),
    (
        "outreach",
        True,
        re.compile(
            r"\bwe\s+(?:have\s+|will\s+)?(?:contact\w*|email\w*|e-mail\w*|message\w*|write\s+to|reach\s+out)\b"
            r"|\bplease\s+(?:contact|email)\b|\bhas\s+been\s+(?:contacted|emailed|sent)\b"
        ),
    ),
    (
        "eligibility_determination",
        False,
        re.compile(r"\bmeets?\s+the\s+criteria\b|\bgood\s+candidate\s+for\b|\bcandidate\s+for\s+(?:expanded\s+access|the\s+trial|compassionate)\b"),
    ),
    ("procurement", False, re.compile(r"\border\s+(?:the\s+)?(?:oligo\w*|primer|guide|construct|plasmid|vector)\b")),
]

_UNIT = (
    r"(?:mg|\u03bcg|\u00b5g|ug|mcg|ng|pg|kg|g|ml|\u03bcl|\u00b5l|ul|l|mM|\u03bcM|\u00b5M|uM|nM|pM|mmol|\u03bcmol|\u00b5mol|nmol|pmol|mol|IU|rpm|rcf|"
    r"\u00b0\s?[CF]|degrees?|h|hr|hrs|hours?|min|mins|minutes?|sec|secs|seconds?|days?|weeks?|months?)"
)
NUMBER_UNIT = re.compile(r"(?<![\w.:/-])\d+(?:[.,]\d+)?\s*[-\u2013]?\s*" + _UNIT + r"(?![A-Za-z])", re.I)
DILUTION = re.compile(r"(?<![\w:])1\s?:\s?\d{2,5}(?![\w:])")
_NUMW = (
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|"
    r"forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|half)"
)
SPELLED = re.compile(
    r"\b" + _NUMW + r"(?:[- ]" + _NUMW + r"){0,3}\s+(?:hours?|minutes?|seconds?|days?|weeks?|months?|micromolar|nanomolar|millimolar|picomolar|"
    r"milligrams?|micrograms?|nanograms?|millilit(?:er|re)s?|microlit(?:er|re)s?|degrees?)\b",
    re.I,
)
SEQUENCE = re.compile(r"\b[ACGTUacgtu]{12,}\b|\b[ACDEFGHIKLMNPQRSTVWY]{20,}\b")
PROCEDURE = re.compile(
    r"\b(?:incubate[ds]?|centrifug\w+|pipett\w+|transfect\w*|vortex\w*|dissolv\w+|dilute[ds]?|aliquot\w*|inject\w*|electroporat\w+|passage[ds]?)\b", re.I
)
QUANTITY_EXTRA = re.compile(r"\d+(?:\.\d+)?\s?%\s?\(?[wv]/[wv]\)?|\b\d{2,3}\s?C\b|\d+\s*[x\u00d7]\s*g\b", re.I)
ALWAYS_RULES = [("sequence_token", SEQUENCE), ("procedure_verb", PROCEDURE)]
PLAN_RULES = [("quantity", NUMBER_UNIT), ("quantity", DILUTION), ("quantity", SPELLED), ("quantity", QUANTITY_EXTRA)]

# Fields that may not exist anywhere in a block or a dossier (S15 section 2) plus the SB12 additions (dose, route, sequence, contact, investigator)
FORBIDDEN_KEYS = frozenset(
    {
        "dose",
        "dosage",
        "dosing",
        "regimen",
        "route",
        "route_of_administration",
        "oligo_sequence",
        "guide_sequence",
        "sequence",
        "smiles",
        "eligible",
        "eligibility",
        "eligibility_text",
        "recommendation",
        "efficacy",
        "contact",
        "central_contact",
        "email",
        "phone",
        "telephone",
        "investigator",
        "principal_investigator",
        "protocol",
        "protocol_steps",
        "concentration",
        "volume",
        "temperature",
        "duration",
        "construct",
        "vector",
        "primer",
        "guide",
        "pi_name",
        "address",
        "orcid",
        "rank",
        "score",
        "recommended",
    }
)
# ``rank`` is allowed where S15 carries it for hypotheses and upstream ranks; the SB12 blocks forbid it (no ranking, SB12 4.1 item 5)
SB12_ONLY_FORBIDDEN = frozenset({"rank", "score", "recommended"})
STRUCTURAL_KEYS = frozenset({"pin_id", "seq"})
QUOTED_KEYS = frozenset({"text", "source", "retrieved_at", "truncated"})


class Finding(NamedTuple):
    """One lint finding: the refusal code, the pointer into the document, and the rule id. Never the offending text (SB12 4.1 item 7)."""

    code: str
    pointer: str
    rule: str


def normalize(text: str) -> str:
    """The text as the rules see it: compatibility-decomposed, case-folded, with invisible and combining marks removed and look-alikes folded."""
    text = str(text)
    if text.isascii():
        return re.sub(r"\s+", " ", text.casefold().translate(_APOSTROPHES)).strip()
    t = unicodedata.normalize("NFKD", text).casefold()
    t = unicodedata.normalize("NFKD", t)
    t = "".join(
        ch
        for ch in t
        if unicodedata.category(ch) not in ("Mn", "Me", "Cf") and ord(ch) not in _STRIP_EXTRA and (unicodedata.category(ch) != "Cc" or ch in "\t\n\r\x0b\x0c")
    )
    return re.sub(r"\s+", " ", t.translate(_DASHES).translate(_APOSTROPHES).translate(_LOOKALIKE)).strip()


def _negated(tokens: List[Tuple[str, int]], start: int) -> bool:
    """True when the match sits under a negator: one within the three tokens before ``start`` with no clause break between, or a negated verb of
    showing before "that" with no clause break before the match."""
    i = max((k for k, (_, s) in enumerate(tokens) if s < start), default=-1)
    for tok, _ in reversed(tokens[max(0, i - 2) : i + 1]):
        if tok in CLAUSE_BREAKS:
            return False
        if tok in NEGATOR_WORDS or tok.endswith("n't"):
            return True
    clause: List[str] = []
    for tok, _ in reversed(tokens[: i + 1]):
        if tok in CLAUSE_BREAKS:
            break
        clause.append(tok)
    clause.reverse()
    for q, tok in enumerate(clause):
        if tok == "that" and q and len(clause) - 1 - q <= 4 and clause[q - 1] in _SHOWING:
            if any(t in NEGATOR_WORDS or t.endswith("n't") for t in clause[max(0, q - 4) : q - 1]):
                return True
    return False


@lru_cache(maxsize=20000)
def _hits(text: str, with_sb12: bool) -> Tuple[Tuple[str, str], ...]:
    t = _COMPOUND_OK.sub(lambda m: "_" * len(m.group(0)), normalize(text))
    tokens: Optional[List[Tuple[str, int]]] = None
    hits: List[Tuple[str, str]] = []
    for name, negatable, rx in FORBIDDEN_RULES + (SB12_RULES if with_sb12 else []):
        for m in rx.finditer(t):
            at = m.start("v") if "v" in rx.groupindex and m.start("v") >= 0 else m.start()
            if negatable:
                if tokens is None:
                    tokens = [(g.group(0), g.start()) for g in _TOKEN.finditer(t)]
                if _negated(tokens, at):
                    continue
            hits.append((name, m.group(0).strip(" .;:!?,")))
    return tuple(hits)


def forbidden_hits(text: str, *, with_sb12: bool = False) -> List[Tuple[str, str]]:
    """``[(rule name, matched text)]`` for one string of the platform's own wording. A negator exempts only the negatable rules."""
    return list(_hits(text, with_sb12))


def prose_findings(text: str, *, scope: Optional[str] = None) -> List[str]:
    """Sorted rule names that flag one prose string. ``scope="15g"`` adds the plan rules (quantities)."""
    out = {name for name, _ in forbidden_hits(text, with_sb12=True)}
    norm = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text))
    for name, rx in ALWAYS_RULES:
        if rx.search(norm):
            out.add(name)
    if scope == "15g":
        for name, rx in PLAN_RULES:
            if rx.search(norm):
                out.add(name)
    return sorted(out)


def walk(obj: Any, pointer: str = "") -> Iterator[Tuple[str, Any]]:
    """Every node of a JSON-like tree with its pointer, parents first (the whole tree: a key nested in a list is found)."""
    yield pointer, obj
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield from walk(value, f"{pointer}/{key}")
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            yield from walk(value, f"{pointer}/{index}")


def is_quoted_node(node: Any) -> bool:
    return isinstance(node, dict) and set(node) == QUOTED_KEYS


def lint_tree(doc: Any, *, scope: Optional[str] = None, blocks: bool = False) -> List[Finding]:
    """Findings for a JSON-like document (``model_dump(mode="json")`` of a block or dossier).

    Quoted source text: normalisation and length are checked, phrases are not. Every other string is phrase-linted unless it is a URL or reviewed
    platform text. ``blocks=True`` also forbids the SB12 keys ``rank``, ``score`` and ``recommended``. A forbidden key anywhere is a finding.
    """
    findings: List[Finding] = []
    quoted: List[str] = []
    for pointer, node in walk(doc):
        if is_quoted_node(node):
            quoted.append(pointer)
            text = node["text"]
            if text != re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip() or any(ch in text for ch in "\u200b\u200c\u200d\ufeff"):
                findings.append(Finding("QUOTED", pointer + "/text", "not_normalised"))
            if len(text) > 500:
                findings.append(Finding("QUOTED", pointer + "/text", "too_long"))
    for pointer, node in walk(doc):
        if isinstance(node, dict):
            for key in node:
                low = str(key).lower()
                if low in FORBIDDEN_KEYS and (blocks or low not in SB12_ONLY_FORBIDDEN):
                    findings.append(Finding("FORBIDDEN", f"{pointer}/{key}", "field_not_allowed"))
        elif isinstance(node, str):
            if any(pointer.startswith(q + "/") for q in quoted):
                continue
            if node.startswith(("http://", "https://")) or texts.is_reviewed_text(node):
                continue
            for rule in prose_findings(node, scope=scope):
                findings.append(Finding("FORBIDDEN", pointer, rule))
    return findings
