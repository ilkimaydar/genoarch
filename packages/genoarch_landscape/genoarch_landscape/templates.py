"""Fixed user-facing text (task B13). No generated text reaches a user: every sentence an output shows is one of these templates, filled with ids, labels,
counts and dates (spec section 5, 8 test T5). Texts marked SPEC are copied from the spec section 5 or from `S21_examples/s21_rules.py`; texts marked OWN are
this package's own wording where the spec asks for a message but gives none, and they are listed for the A9 review that backlog task B13 names.

`lint` is a stand-in for the production wording guard (a small phrase list for treatment-advice drift, spec section 12, G02-061). The tests also run every
template through the Step 17 dossier wording guard (`genoarch_dossier.wording.find_violations`) and record what it says.
"""

from __future__ import annotations

import re
from typing import Optional

from .vocab import RUO

# SPEC: spec section 5, exact message for ambiguous_mapping.
T_AMBIGUOUS = (
    "Disease mapping is ambiguous for {label}: {n} candidate identifiers fit ({ids}). This platform has not chosen between them, "
    "so disease-level counts, designations and therapy lookup are not shown. Pick one identifier to continue; the evidence that "
    "would resolve this is listed below. Research use only; not a treatment recommendation."
)
# SPEC: spec section 5, fixed statement for NO_THERAPY_FOUND_IN_SCOPE.
T_NO_THERAPY = (
    "No disease-specific therapy was found for {label} in the sources searched on {date} ({sources}). This does not show that none "
    "exists: supportive care, off-label use, manifestation-directed treatments and therapies outside these sources are not covered. "
    "Research use only; not a treatment recommendation."
)
# SPEC: s21_rules.py T_THERAPY, T_FRAME, T_FRAME_NA.
T_THERAPY = (
    "{n} record(s) naming a therapy for {label} were found in {sources} (match levels: {levels}). They are listed with sources and dates, "
    "not as advice; whether any applies to a person is outside this platform's scope. Research use only; not a treatment recommendation."
)
T_FRAME = (
    "Frame label: {label} (rule {rule_id}). Lower-bound count of independent reported observations for the {group}: {n} in {sources} "
    "on {date}. Absence from these sources does not show that no one else carries it. Research use only; not a treatment recommendation."
)
T_FRAME_NA = (
    "Frame label: not_assessable (rule F0.no_count). No group definition could be set, either because Step 9 offered no supported "
    "modality or because no count was returned. Research use only; not a treatment recommendation."
)
GROUP_PHRASE = {
    "variant": "exact variant",
    "mechanism_group": "mechanism group (distinct pathogenic or likely pathogenic variants with the same predicted consequence)",
}
# OWN: the spec names these messages (spec 4.1, 4.7, 5, 7, 12) without giving their text.
T_OUT_OF_DOMAIN = (
    "No rare-disease entry was found for {label} in the sources searched on {date} ({sources}). This platform has not mapped it to a "
    "disease identifier, so disease-level counts, designations and therapy lookup are not shown. Supply an identifier that has a "
    "rare-disease entry to continue. Research use only; not a treatment recommendation."
)
T_MAPPING_NOT_EXACT = (
    "The identifier for {label} maps to a {relation} disease entry ({ids}), not to one exact entry, so the counts and records shown may "
    "describe a wider or narrower disease than {label}. Research use only; not a treatment recommendation."
)
BANNER_NODE1_FAILED = (
    "The indication landscape could not be built for this run. Step 9 continues without it. Research use only; not a treatment recommendation."
)
ORPHADATA_STATEMENT = (
    "Epidemiology and gene associations come from Orphadata (CC BY 4.0). Orphadata is not responsible for the quality of this output. "
    "Research use only; not a treatment recommendation."
)
CTGOV_STATEMENT = (
    "Trial counts come from ClinicalTrials.gov records processed on {date}; this platform de-duplicated them by registry id and shows lower "
    "bounds. Research use only; not a treatment recommendation."
)
BANNER_US_ONLY = "US designations only"  # SPEC: section 7 quotes the banner text; no sentence around it is given.
# OWN: fixed limit sentences for the rendered section (spec 4.6, 12: a stratum is not diagnostic certainty and never ranks or gates a disease).
T_STRATUM_LIMIT = (
    "A knowledge-maturity stratum describes how well a disease is documented in the sources searched. It is not diagnostic certainty, is not "
    "evidence about any person, and does not rank or exclude a disease. Research use only; not a treatment recommendation."
)
T_COUNTS_LIMIT = "Counts are lower bounds from the sources, versions and dates shown beside each number. Research use only; not a treatment recommendation."
T_FLOOR = "At least one source was not available, so the stratum shown is a floor and may be higher. Research use only; not a treatment recommendation."
T_OFF_SEQUENCE = (
    "A higher rung is present while a lower rung is absent, so this disease is flagged as off sequence and kept. "
    "Research use only; not a treatment recommendation."
)

TEMPLATES = {
    "ambiguous_mapping": T_AMBIGUOUS,
    "no_therapy": T_NO_THERAPY,
    "therapy": T_THERAPY,
    "frame": T_FRAME,
    "frame_not_assessable": T_FRAME_NA,
    "out_of_domain": T_OUT_OF_DOMAIN,
    "mapping_not_exact": T_MAPPING_NOT_EXACT,
    "node1_failed": BANNER_NODE1_FAILED,
    "orphadata_statement": ORPHADATA_STATEMENT,
    "ctgov_statement": CTGOV_STATEMENT,
    "us_only": BANNER_US_ONLY,
    "stratum_limit": T_STRATUM_LIMIT,
    "counts_limit": T_COUNTS_LIMIT,
    "floor": T_FLOOR,
    "off_sequence": T_OFF_SEQUENCE,
}
SPEC_TEXTS = frozenset({"ambiguous_mapping", "no_therapy", "therapy", "frame", "frame_not_assessable", "us_only"})
OWN_TEXTS = frozenset(TEMPLATES) - SPEC_TEXTS  # these need the A9 wording review of task B13

_FIELD = re.compile(r"\{[a-z_]+\}")


def _pattern(template: str) -> "re.Pattern[str]":
    parts = _FIELD.split(template)
    return re.compile(r".+?".join(re.escape(part) for part in parts), re.DOTALL)


_PATTERNS = {name: _pattern(text) for name, text in TEMPLATES.items()}


def fill(name: str, **values: object) -> str:
    """Fill one template. A missing or extra field is an error, so a text cannot drift from its template."""
    template = TEMPLATES[name]
    wanted = set(_FIELD.findall(template))
    given = {"{" + key + "}" for key in values}
    if wanted != given:
        raise KeyError(f"template '{name}' needs {sorted(wanted)}, got {sorted(given)}")
    return template.format(**values)


def which_template(text: str) -> Optional[str]:
    """The name of the template that `text` equals (every field filled), or None. A user-facing string must have one (test T5)."""
    for name, pattern in _PATTERNS.items():
        if pattern.fullmatch(text):
            return name
    return None


# ----- stand-in wording lint ---------------------------------------------------------------------------------------------------------------------
_NEGATORS = ("no", "not", "never", "without", "nothing", "cannot", "neither", "nor")
_FORBIDDEN = {
    "diagnosis_word": re.compile(r"\bdiagnos(?:is|es|e|ed|ing|tic)\b", re.I),
    "recommend_word": re.compile(r"\brecommend(?:s|ed|ation|ations|ing)?\b", re.I),
    "directive": re.compile(r"\b(?:should|must|ought to|need to)\s+(?:take|use|start|receive|be treated|be given|try)\b", re.I),
    "dosing": re.compile(r"\b[0-9]+(?:\.[0-9]+)?\s?(?:mg|mcg|ug|ml|iu|units?)\b|\bdos(?:e|es|ing|age)\b", re.I),
    "efficacy": re.compile(r"\b(?:effective|effectiveness|efficacy|cures?|cured|curative|will benefit|works for)\b", re.I),
    "eligibility": re.compile(r"\beligib(?:le|ility)\b", re.I),
    "second_person": re.compile(r"\b(?:you|your|yours|the patient|your child)\b", re.I),
    "superlative": re.compile(r"\b(?:best|optimal|first-line|treatment of choice|gold standard)\b", re.I),
}
_WORD = re.compile(r"[A-Za-z']+")


def _negated(text: str, start: int) -> bool:
    before = _WORD.findall(text[:start])[-3:]
    return any(word.lower() in _NEGATORS for word in before)


def lint(text: str) -> list[str]:
    """Rule ids of forbidden phrases in `text` that no negator sits in front of (within three words). An empty list means clean.

    A stand-in for the production guard: it knows eight phrase families and one negation rule, and it was tested on the templates and on constructed
    positives only. It is not a clinical-claim detector.
    """
    hits = []
    for rule, pattern in _FORBIDDEN.items():
        for match in pattern.finditer(text):
            if not _negated(text, match.start()):
                hits.append(rule)
                break
    return hits


def ruo_present(text: str) -> bool:
    """True when the research-use-only sentence ends the text."""
    return text.rstrip().endswith(RUO)
