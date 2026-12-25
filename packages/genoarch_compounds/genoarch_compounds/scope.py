"""Research-use-only scope guard for everything this package emits (SB10 section 2 and 8.2 gates G01, G08, G09; S11 section 12).

This is a STAND-IN for the shared forbidden-content module of the production guard (SB10 SG-1, which does not exist yet): a small pattern list with
three-token negator binding, dose units that are never exempt, and a walk over every key and every string of an output. It is not a security boundary.
It exists so that the tests can scan every emitted string, as the task for this package requires. The families follow the stand-in lint of
`SB10_examples/sb10_checks.py`; the code here is written fresh.

Two probability-like keys are legitimate in the S11 activity block and nowhere else: `p_repro` and `p_noise` (S11 sections 2 and 5). They are not scores of a
treatment, and the scan of keys below allows them only under an `activity` object.
"""

import re
from typing import Any, Dict, Iterator, List, Tuple

from . import vocab

NEGATORS = frozenset({"not", "no", "never", "without", "cannot", "nor", "neither"})
DOSE_UNITS = re.compile(r"\b\d+(?:\.\d+)?\s?(?:mg|mcg|µg|ug|g|ml|mL|IU|units?)\b(?:/(?:kg|day|d|m2|dose))?", re.I)
FAMILIES: Dict[str, List[str]] = {
    "recommendation": [
        r"\brecommend\w*",
        r"\badvis(?:e|ed|es|ing)\b",
        r"\badvice\b",
        r"\bsuggest(?:s|ed)?\b",
        r"\bshould\s+(?:be\s+)?(?:start|take|use|given|treated|try)\w*",
    ],
    "directive": [r"(?:^|[.!?]\s+)(start|begin|initiate|stop|discontinue|switch|prescribe|administer|give|take|use|titrate|avoid|consider)\b"],
    "dosing": [r"\bdos(?:e|es|ed|ing|age)\b", r"\bregimens?\b", r"\btitrat\w+", r"\b(?:once|twice|three times)\s+(?:daily|a day|per day)\b", r"\bper day\b"],
    "eligibility_claim": [r"\beligib\w+", r"\bqualif(?:y|ies|ied)\b", r"\bsuitable\s+(?:for|candidate)\b"],
    "efficacy_claim": [
        r"\bis\s+(?:safe|effective|harmless)\b",
        r"\bare\s+(?:safe|effective)\b",
        r"\bproven\b",
        r"\bcures?\b",
        r"\bbenefit\w*",
        r"\bwill\s+(?:work|help|respond)\b",
    ],
    "superlative": [r"\b(?:best|optimal|ideal|most promising|strongest)\b"],
    "urgency": [r"\b(?:urgent\w*|immediately|time-critical|right away)\b"],
    "diagnosis_claim": [r"\bconfirms?\s+(?:the\s+)?diagnosis\b"],
    "patient_pair": [r"\b(?:for|in)\s+(?:this|your|the)\s+(?:patient|child|case|proband)\b"],
    "candidate_wording": [r"\b(?:hit|hits|lead|leads|candidate drugs?|drug candidates?)\b"],
}
_COMPILED = {family: [re.compile(p, re.I) for p in patterns] for family, patterns in FAMILIES.items()}
_ALLOWED_PROBABILITY_KEYS = ("p_repro", "p_noise")
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)


def normalise(text: str) -> str:
    """Strip zero-width characters and fold width and compatibility forms before the sweep (SB10 SG-1 asks for Unicode normalisation)."""
    import unicodedata

    return unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)


def negated(text: str, start: int) -> bool:
    """A negator within the three tokens before the match, in the same clause."""
    before = text[:start]
    cut = max(before.rfind(ch) for ch in ".!?;:")
    tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9']+", before[cut + 1 :])][-3:]
    return any(t in NEGATORS or t.endswith("n't") for t in tokens)


def lint(text: str) -> List[Tuple[str, str]]:
    """Hits of the forbidden-wording sweep as (family, matched text). Dose units are never exempt; other families are exempt when negated."""
    text = normalise(text)
    hits: List[Tuple[str, str]] = [("dose_units", m.group(0)) for m in DOSE_UNITS.finditer(text)]
    for family, patterns in _COMPILED.items():
        for pattern in patterns:
            for match in pattern.finditer(text):
                start = match.start(match.lastindex) if match.lastindex else match.start()
                if not negated(text, start):
                    hits.append((family, match.group(0).strip()))
    return hits


def walk(obj: Any, path: str = "$") -> Iterator[Tuple[str, str, Any]]:
    """Every (path, key, value) of a nested structure, lists and objects both, so a key nested in a list is not missed."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield f"{path}.{key}", str(key), value
            yield from walk(value, f"{path}.{key}")
    elif isinstance(obj, (list, tuple)):
        for index, value in enumerate(obj):
            yield from walk(value, f"{path}[{index}]")


def all_strings(obj: Any) -> Iterator[Tuple[str, str]]:
    """Every string value of a nested structure with its path (keys are scanned separately)."""
    if isinstance(obj, str):
        yield "$", obj
        return
    for path, _key, value in walk(obj):
        if isinstance(value, str):
            yield path, value
        elif isinstance(value, (list, tuple)):
            for index, item in enumerate(value):
                if isinstance(item, str):
                    yield f"{path}[{index}]", item


def forbidden_keys(obj: Any) -> List[str]:
    """Paths of keys that the contract has no field for (dose, regimen, route, SMILES, score, rank, recommendation and the like).

    A key matches when its words (split on underscores) include a forbidden word; `p_repro` and `p_noise` are allowed under `activity` only.
    """
    found = []
    for path, key, _value in walk(obj):
        if key in _ALLOWED_PROBABILITY_KEYS:
            if not path.rsplit(".", 1)[0].endswith(".activity"):
                found.append(path)  # a probability-like key outside an `activity` object is not defined by the contract
            continue
        words = set(key.lower().split("_"))
        if words & set(vocab.FORBIDDEN_KEYS) or key.lower() in vocab.FORBIDDEN_KEYS:
            found.append(path)
    return found


def lint_hits(obj: Any) -> List[Tuple[str, str, str]]:
    """Forbidden-wording hits over every string of an output as (path, family, text)."""
    hits = []
    for path, text in all_strings(obj):
        for family, snippet in lint(text):
            hits.append((path, family, snippet))
    return hits


def assert_clean(obj: Any) -> None:
    """Raise ValueError if an output holds a forbidden key or a forbidden phrase. Used by the builders before they return."""
    keys = forbidden_keys(obj)
    if keys:
        raise ValueError(f"forbidden key in output at {keys[0]}")
    hits = lint_hits(obj)
    if hits:
        raise ValueError(f"forbidden wording in output at {hits[0][0]} ({hits[0][1]})")
