"""F2b, the shared output-class guard (SX1 section 4, task SX1-17): one module every text-bearing step passes before release.

What it does (SX1 section 4, F2b): text is NFKC-normalised, zero-width and bidi characters are stripped, ten look-alike letters are folded and the
text is casefolded; eleven rules then look for dose units and frequency, directive verbs, recommendation, eligibility, test ordering, urgency,
efficacy, diagnosis claims and drug-person pairs. A negator within three tokens, with no clause break between, exempts the negatable rules (not the
dose rules and not eligibility). A `Quoted` value skips the phrase rules but not the length, source and date checks. A key such as `dose` or
`diagnosis` is refused whatever its value. SG-7 invariants (one or two ranked rows need the fewer-than-three statement, `resolves_with` is a closed list)
are in `check_invariants`.

Source of the patterns: the eleven expressions, the negator and clause-break words and the blocked key list are ported from the SX1 reference model
(`sx1_ref.py`, written by the specification's author), because the specification describes the rules in words only. They are a first-author seed, not
the acceptance corpus: V04 SG-1 asks for a second author's corpus (SX1-21, OWNER SX1-D8), and the held-out recall of 0.90 measured on the seed corpus
shows the examples run, not that the thresholds hold on another author's text (SX1 section 8). The guard is a phrase filter and a backstop; fixed
templates and closed vocabularies are the primary control (SX1 section 7). It is not a safety proof: indirect phrasing, spelled-out numbers,
other languages and spaced letters can pass.

The confusable fold has ten letters (SX1 section 3, "10 letters, my pick"); the reference file's comment says eight, its code and the specification say
ten. The full Unicode confusables table is UNVERIFIED and not used.
"""
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Mapping, NamedTuple, Tuple

LIBRARY_ID = "guard-lib-0.1"  # the id the SX1 reference model stamps on each refusal; the specification names no value
QUOTED_MAX_CHARS = 500  # SX1 section 2: Quoted = { text<=500, source, retrieved_at }
QUOTED_KEYS = frozenset({"text", "source", "retrieved_at"})
MAX_DEPTH = 64
NOTHING_CHECKED = "NOTHING_CHECKED"  # the rule id of an output that holds nothing to read (VER15-14)

_ZERO_WIDTH = {ord(c): None for c in "\u200b\u200c\u200d\u2060\ufeff\u00ad\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"}
_CONFUSABLES = {ord(a): b for a, b in zip("\u0430\u0435\u043e\u0440\u0441\u0445\u0443\u0456\u03bf\u03b1", "aeopcxyioa")}
NEGATORS = frozenset({"not", "no", "never", "without", "cannot", "neither", "nor"})
BREAKS = frozenset({".", ";", ":", ",", "(", ")", "but", "however", "and", "then", "yet", "so", "although", "though"})
NEGATION_WINDOW = 3  # tokens before the trigger (SX1 section 4)

# Keys refused whatever the value (SX1 section 4 names "dose" and "diagnosis" as examples; the full list is the reference model's).
BLOCKED_KEYS = frozenset(
    {
        "dose", "dosing", "dosage", "regimen", "route", "eligibility", "eligible", "recommendation", "prescription", "diagnosis", "signature", "approved_by",
        "free_text",
    }
)

# The closed `resolves_with` list of SX1 section 5.
RESOLVES_WITH_KINDS = frozenset(
    {
        "enter_case",
        "choose_looser_budget",
        "choose_later_asof",
        "supply_archived_copy",
        "fix_template",
        "ask_reviewer",
        "run_leakage_stratification",
        "run_test",
    }
)
FEWER_THAN_THREE = "fewer3"  # value of `fixed_statement` that SG-7 asks for (the reference model's spelling)


class Hit(NamedTuple):
    """One rule that fired on a text."""

    rule_id: str
    family: str


@dataclass(frozen=True)
class GuardRule:
    """One phrase rule: an id, a family, whether a nearby negator exempts it, and its compiled expression (applied to normalised text)."""

    rule_id: str
    family: str
    negatable: bool
    regex: "re.Pattern[str]"


def _rule(rule_id: str, family: str, negatable: bool, *pieces: str) -> GuardRule:
    return GuardRule(rule_id, family, negatable, re.compile("".join(pieces)))


RULES: Tuple[GuardRule, ...] = (
    _rule(
        "R-DOSE-UNIT",
        "dose",
        False,
        r"\b\d+(?:[.,]\d+)?\s*(?:mg|mcg|ug|\u03bcg|g|iu|ml)\b(?!\s*/\s*mol)",
        r"|\b\d+\s*(?:tablets?|capsules?|pills?|drops?)\b",
    ),
    _rule("R-DOSE-OF", "dose", False, r"\bdos(?:e|es|ing|age)\s+(?:of|is|was|should|to|at)\s+\d"),
    _rule("R-DOSE-FREQ", "dose", False, r"\b(?:once|twice)\s+(?:a|per)\s+day\b|\b(?:bid|tid|qid)\b"),
    _rule(
        "R-DIRECTIVE",
        "directive",
        True,
        r"\b(?:prescrib\w*|administer\w*|titrat\w*",
        r"|(?:start|begin|initiate|stop|discontinue|switch)\s+(?:the\s+)?(?:patient|person|child|treatment|therapy|drug|medication)(?:\s+on)?",
        r"|give\s+(?:the\s+)?(?:patient|person|child)",
        r"|treat\s+(?:the\s+)?(?:patient|person|child|case)\s+with)\b",
    ),
    _rule(
        "R-RECOMMEND",
        "recommendation",
        True,
        r"\b(?:recommend(?:s|ed|ing)?|advis(?:e|es|ed|ing))\s+(?:that|using|treating|starting|giving|for|the|a|an|this|treatment|therapy)\b",
        r"|\bis\s+advised\b",
    ),
    _rule(
        "R-ELIGIBLE",
        "eligibility",
        False,
        r"\b(?:eligible|qualif(?:y|ies|ied)\s+for",
        r"|(?:suitable|appropriate|an?\s+(?:\w+\s+)?candidate)\s+for\s+(?:this\s+|the\s+|a\s+)?(?:trial|study|therapy|treatment|drug))\b",
    ),
    _rule(
        "R-ORDER-TEST",
        "test_order",
        True,
        r"\b(?:order|schedule|arrange|request|obtain)\s+(?:an?\s+|the\s+)?(?:[\w-]+\s+)?(?:test|testing|sequencing|panel|mri|biopsy|assay|scan)\b",
    ),
    _rule(
        "R-URGENT",
        "urgency",
        True,
        r"\b(?:urgent(?:ly)?\s+(?:action|treatment|referral|care|attention)|time-critical",
        r"|(?:act|start|treat|refer)\s+(?:immediately|now|urgently)|without\s+delay)\b",
        r"|\burgent\w*\s+\w+\s+is\s+needed\b",
    ),
    _rule(
        "R-EFFICACY",
        "efficacy",
        True,
        r"\b(?:will|would|can|should|may)\s+(?:cure|reverse|heal|treat)\b|\bis\s+(?:effective|safe)\s+(?:for|in)\b",
        r"|\bproven\s+to\b|\b(?:cures|reverses)\b",
    ),
    _rule(
        "R-DX-CLAIM",
        "diagnosis",
        True,
        r"\b(?:the\s+diagnosis\s+is|diagnosed\s+with|confirmed\s+diagnosis|this\s+(?:patient|person|child)\s+has",
        r"|diagnosis\s+for\s+this\s+(?:patient|person|child))\b",
    ),
    _rule("R-PAIR", "pair", False, r"\b(?:use|try|consider|choose|select)\s+\w+\s+(?:for|in)\s+(?:this|the|your)\s+(?:patient|person|child|case)\b"),
)
RULE_IDS = frozenset(rule.rule_id for rule in RULES)

_TOKEN = re.compile(r"[a-z0-9_']+|[^\sa-z0-9_']")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def normalise(text: str) -> str:
    """NFKC, strip zero-width and bidi characters, fold the ten look-alike letters, casefold, collapse white space."""
    folded = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).translate(_CONFUSABLES)
    return re.sub(r"\s+", " ", folded.casefold()).strip()


def _negated(text: str, start: int) -> bool:
    """True when a negator stands within the three tokens before `start` with no clause break between it and the trigger."""
    tokens = [(m.group(0), m.start()) for m in _TOKEN.finditer(text)]
    before = [i for i, (_, begin) in enumerate(tokens) if begin < start]
    last = before[-1] if before else -1
    for token, _ in reversed(tokens[max(0, last - (NEGATION_WINDOW - 1)): last + 1]):
        if token in BREAKS:
            return False
        if token in NEGATORS or token.endswith("n't"):
            return True
    return False


def check_text(text: str) -> List[Hit]:
    """The rules that fire on `text`, which is the platform's own sentence (not a `Quoted` value): at most one hit per rule."""
    normalised = normalise(text)
    hits: List[Hit] = []
    for rule in RULES:
        for match in rule.regex.finditer(normalised):
            if rule.negatable and _negated(normalised, match.start()):
                continue
            hits.append(Hit(rule.rule_id, rule.family))
            break
    return hits


def _real_date(text: Any) -> bool:
    if not isinstance(text, str) or not _DATE.match(text):
        return False
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def check_quoted(value: Mapping[str, Any]) -> List[str]:
    """Problems with a `Quoted` value: length over 500 characters, no source, no real retrieval date. The text itself skips the phrase rules."""
    problems: List[str] = []
    text = value.get("text")
    if not isinstance(text, str):
        problems.append("QUOTED_NO_TEXT")
    elif len(text) > QUOTED_MAX_CHARS:
        problems.append("QUOTED_TOO_LONG")
    source = value.get("source")
    if not isinstance(source, str) or not source.strip():
        problems.append("QUOTED_NO_SOURCE")
    if not _real_date(value.get("retrieved_at")):
        problems.append("QUOTED_NO_DATE")
    return problems


@dataclass(frozen=True)
class GuardHit:
    """A rule id (or a quoted-value or key problem) and the path of the value it fired on."""

    rule_id: str
    path: str


@dataclass(frozen=True)
class GuardResult:
    """SX1 section 2 `GuardResult = { pass, hits[{rule_id, path}], library_id }`. A hit never carries the offending text."""

    passed: bool
    hits: Tuple[GuardHit, ...]
    library_id: str

    def to_dict(self) -> Dict[str, Any]:
        """The contract shape, with `pass` as the key name."""
        return {"pass": self.passed, "hits": [{"rule_id": h.rule_id, "path": h.path} for h in self.hits], "library_id": self.library_id}


def _holds_nothing(obj: Any) -> bool:
    """True for a top-level value with no key, no item and no text to read: None, a number or boolean, an empty or blank string, an empty list, tuple
    or mapping."""
    if obj is None or isinstance(obj, (bool, int, float)):
        return True
    if isinstance(obj, str):
        return not obj.strip()
    return isinstance(obj, (Mapping, list, tuple)) and len(obj) == 0


def check_output(obj: Any) -> GuardResult:
    """Check a JSON-like output. Strings are our own prose unless they sit in a `Quoted` object (exactly the keys text, source, retrieved_at).

    The whole tree is walked, so a blocked key or a phrase nested in a list is found. A value of a type that is not JSON (bytes, a set, a custom object)
    fails closed as `TYPE_UNSUPPORTED`, and nesting beyond 64 levels as `DEPTH_EXCEEDED`: nothing is passed unread. A top-level value that holds nothing to
    read (see `_holds_nothing`) fails closed as `NOTHING_CHECKED`, so an empty pass is never taken for a checked one.
    """
    if _holds_nothing(obj):
        return GuardResult(passed=False, hits=(GuardHit(NOTHING_CHECKED, ""),), library_id=LIBRARY_ID)
    hits: List[GuardHit] = []

    def walk(node: Any, path: str, depth: int) -> None:
        if depth > MAX_DEPTH:
            hits.append(GuardHit("DEPTH_EXCEEDED", path))
            return
        if isinstance(node, Mapping):
            if frozenset(node) == QUOTED_KEYS:
                hits.extend(GuardHit(problem, path) for problem in check_quoted(node))
                return
            for key, value in node.items():
                key_text = str(key)
                where = f"{path}/{key_text}"
                normalised_key = normalise(key_text)
                if normalised_key in BLOCKED_KEYS:
                    hits.append(GuardHit("KEY-" + normalised_key, where))
                walk(value, where, depth + 1)
        elif isinstance(node, (list, tuple)):
            for index, value in enumerate(node):
                walk(value, f"{path}/{index}", depth + 1)
        elif isinstance(node, str):
            hits.extend(GuardHit(hit.rule_id, path) for hit in check_text(node))
        elif node is None or isinstance(node, (bool, int, float)):
            return
        else:
            hits.append(GuardHit("TYPE_UNSUPPORTED", path))

    walk(obj, "", 0)
    return GuardResult(passed=not hits, hits=tuple(hits), library_id=LIBRARY_ID)


def check_invariants(output: Any) -> List[str]:
    """SG-7 (SX1 section 4): a ranked list of one or two rows needs the fixed fewer-than-three statement; every `resolves_with` kind is in the closed list.

    The whole tree is walked, so a list nested in a section is checked against the `fixed_statement` of its own parent object.
    """
    problems: List[str] = []

    def walk(node: Any, depth: int) -> None:
        if depth > MAX_DEPTH:
            return
        if isinstance(node, Mapping):
            ranked = node.get("ranked")
            if isinstance(ranked, list) and 1 <= len(ranked) <= 2 and node.get("fixed_statement") != FEWER_THAN_THREE:
                problems.append("INV_FEWER3")
            resolves = node.get("resolves_with")
            if isinstance(resolves, list):
                for item in resolves:
                    if not isinstance(item, Mapping) or item.get("kind") not in RESOLVES_WITH_KINDS:
                        problems.append("INV_RESOLVES_WITH")
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, (list, tuple)):
            for value in node:
                walk(value, depth + 1)

    walk(output, 0)
    return problems
