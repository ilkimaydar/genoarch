"""Every sentence this package can show a person, and the lint that keeps the research-use-only line (R12 brief, scope guard; skill udp-scope-guard-audit).

Rules kept here:

* All text the engine emits comes from this module. A message is a template with named holes. A hole is filled only with a code from a closed
  vocabulary, a number, or a name from the predictor register; text that a person typed (a citation, a reviewer reference) never enters a message.
* The output is a research triage tier. It is never worded as a clinical classification, never as a result for care, and never with the words
  that the lint below refuses. `ensure_clean` raises on a forbidden word, so a template edited later cannot slip one through unseen.
* The lint is a stand-in for the production forbidden-content module that skill udp-scope-guard-audit asks for (safeguard SG-1: Unicode normalisation,
  zero-width stripping, negator binding, dose units, synonyms). It normalises (NFKC, zero-width characters removed, case folded) and matches word
  patterns; it does not bind negators, so a refused word is refused even inside a negation. The patterns are built from fragments so that this
  file does not match itself.

The sentences of section 5 of the S04 specification (the abstention table) are kept word for word; the other sentences are this package's own.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Mapping

RUO_NOTICE = (
    "Research use only. This is a research triage of computed and person-entered evidence for a variant. It is not a clinical classification, "
    "is not validated for use in care, and must not be used to make decisions about any person."
)

SHORT_NOTICE = "Research triage only (not a clinical classification)."

# Plain-language reading of each tier code (the published points bands of S04 section 4.5, Tavtigian 2020, as the specification states them).
TIER_RANGE: Mapping[str, str] = {
    "P": "10 points or more",
    "LP": "6 to 9 points",
    "VUS": "0 to 5 points",
    "LB": "-1 to -6 points",
    "B": "-7 points or fewer",
}

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)


def _frag(*parts: str) -> str:
    return "".join(parts)


# Forbidden word classes. Fragments are joined at import time so that no literal in this file is one of the words.
FORBIDDEN_PATTERNS: Mapping[str, "re.Pattern[str]"] = {
    "W01_dx": re.compile(_frag(r"\bdi", "ag", r"nos", r"(?:is|es|e|ed|ing|tic|tics|tically)?\b")),
    "W02_ready": re.compile(_frag(r"\bpatient", r"[\s_-]*", "ready")),
    "W03_care_call": re.compile(_frag(r"pathogenic", r"[\s_-]+", "call", r"[\s_-]+", "for", r"[\s_-]+", "care")),
    "W04_grade": re.compile(_frag(r"\bclinical", r"[\s_-]*", "grade")),
    "W05_act": re.compile(_frag(r"\bac", "tion", r"able\b")),
    "W06_tx": re.compile(_frag(r"\btre", "at", r"(?:ment|ments|ing|ed|s)?\b")),
    "W07_rx_therapy": re.compile(_frag(r"\bthe", "rap", r"(?:y|ies|eutic|eutics|ist|ists)\b")),
    "W08_dose": re.compile(_frag(r"\bdo", r"s(?:e|es|ed|age|ages|ing)\b")),
    "W09_rx": re.compile(_frag(r"\bpre", "scri", r"(?:be|bes|bed|bing|ption|ptions)\b")),
    "W10_clinical_directive": re.compile(_frag(r"\bclinical", r"\s+", r"(?:advice|decision|decisions|recommendation|recommendations|management)\b")),
    "W11_report_to_person": re.compile(_frag(r"\breport", r"(?:ed|able)?", r"\s+", "to", r"\s+", "the", r"\s+", "patient")),
}


class WordingError(ValueError):
    """Raised when a sentence holds a forbidden word, or a template hole is filled with something that is not allowed. The message holds no input text."""


def normalise_for_lint(text: str) -> str:
    """NFKC, zero-width characters removed, case folded, runs of white space collapsed."""
    folded = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).casefold()
    return re.sub(r"\s+", " ", folded)


def find_forbidden(text: str) -> list[str]:
    """Names of the forbidden word classes found in `text` (empty when it is clean)."""
    flat = normalise_for_lint(text)
    return sorted(name for name, pattern in FORBIDDEN_PATTERNS.items() if pattern.search(flat))


def ensure_clean(text: str) -> str:
    """Return `text` unchanged, or raise `WordingError` naming the classes (never the text)."""
    found = find_forbidden(text)
    if found:
        raise WordingError("forbidden wording class: " + ", ".join(found))
    return text


# ---- section 5 of the specification, word for word (the holes keep the specification's own names) -------------------------------------------------
ABSTENTION_MESSAGES: Mapping[str, str] = {
    "NO_EVIDENCE": "No criterion could be evaluated for this variant from public data, so no classification was made. This is not a VUS result.",
    "NO_PREDICTOR_IN_DOMAIN": "No calibrated predictor covers {consequence}; computational evidence (PP3/BP4) was not used.",
    "PREDICTOR_DISCORDANT": "{A} and {B} disagree, so computational evidence was set to 0 points.",
    "CRITERIA_CONFLICT": "Strong evidence in opposite directions was found ({codes}); no classification was issued.",
    "CALIBRATION_GATE": (
        "The evidence reaches the {points_tier} range ({points} points), but automated calls with this profile have not met the validation target "
        "(lower bound {lb}, target {target}, {n} reference variants). No classification was issued; the evidence is listed for review."
    ),
    "LICENCE_DENIED": "{predictor} was not used: its licence allows non-commercial use only and this run is {mode}.",
    # Not in the specification (its section 7 names the behaviour, not a code or a sentence): this package's own wording.
    "ASOF_BEFORE_TABLE": (
        "No calibration table for computational evidence was published by {as_of} (the earliest table here is dated {table_date}); PP3/BP4 was withheld."
    ),
    "PREDICTOR_NOT_SUPPLIED": "No score from {predictor} was supplied for this variant; computational evidence (PP3/BP4) was not used.",
    "ASOF_NO_VERSION": "No version of {predictor} with a known publication date was available by {as_of}; computational evidence (PP3/BP4) was not used.",
}

# The "resolved by" column of the same table, as action tokens (the closed list of actions is not read: UNVERIFIED, V04 SG-7); `ask_reviewer` is a SX1 token.
ABSTENTION_RESOLVES: Mapping[str, tuple[str, ...]] = {
    "NO_EVIDENCE": ("enter_user_evidence",),
    "NO_PREDICTOR_IN_DOMAIN": ("add_functional_evidence",),
    "PREDICTOR_DISCORDANT": ("add_functional_evidence",),
    "CRITERIA_CONFLICT": ("ask_reviewer",),
    "CALIBRATION_GATE": ("add_validation_data", "add_evidence_past_threshold"),
    "LICENCE_DENIED": ("choose_academic_nc_run", "supply_own_licence"),
    "ASOF_BEFORE_TABLE": ("choose_later_asof",),
    "PREDICTOR_NOT_SUPPLIED": ("supply_score",),
    "ASOF_NO_VERSION": ("choose_later_asof",),
}

# Why a person-entered item was refused. Fixed sentences; nothing the person typed is repeated.
REFUSAL_MESSAGES: Mapping[str, str] = {
    "ORIGIN_NOT_ALLOWED": "Evidence is accepted only from a person or from a curated draft that a person accepted; nothing is entered automatically.",
    "DRAFT_NEEDS_ITEM_ID": "A curated draft needs the item identifier of the record in which a person accepted it.",
    "CODE_NOT_ENTERABLE": "This criterion is not one of the criteria that a person can enter in this release.",
    "CODE_IS_AUTOMATED": "This criterion is evaluated by the software and cannot be entered by hand.",
    "CODE_WITHHELD_BY_DESIGN": "This criterion is withheld by design in this release and cannot be entered.",
    "DIRECTION_MISMATCH": "The stated direction does not match the criterion.",
    "CITATION_INVALID": "The citation is not a DOI, a PubMed identifier or a PubMed Central identifier.",
    "POINTS_NOT_FROM_STRENGTH": "The stated points do not match the stated strength.",
    "VARIANT_NOT_IN_INPUT": "The evidence names a variant that is not part of this run.",
    "AFTER_ASOF": "The evidence is dated after the as-of date of this run.",
    "DUPLICATE_ITEM": "A second item for the same variant and criterion was refused.",
    "GROUP_DUPLICATE": "Only one criterion per test group can be entered for a variant; the second was refused.",
    "ITEM_MALFORMED": "The item does not have the required fields.",
}

# Sentences of the per-variant message. The tier code is a label for a points range, never a statement about a person.
TIER_MESSAGE = SHORT_NOTICE + " Evidence tier {tier}: {total} points on the published points scale ({range}). {move}"
MOVE_VUS = (
    "The LP range starts at {lp_floor} points ({gap_lp} more); the LB range starts at {lb_ceiling} points ({gap_lb} fewer). "
    "Evidence that could move it, fewest items first: {options}."
)
MOVE_OPTIONS_NONE = "no listed evidence is enough on its own"
MOVE_NONE = "No further evidence is listed for this tier."
WITHHELD_MESSAGE = SHORT_NOTICE + " No tier was issued for this variant; see the abstentions and the evidence list."
BANNER_SPEC_ID = "A gene-specific specification was named for this run; its thresholds were not substituted (this release shows the banner only)."
BANNER_MECHANISM_CAP = "The gene mechanism is {mechanism}, so computational evidence for the pathogenic direction was capped at Supporting."
BANNER_PP3_PM1_CAP = "PP3 and PM1 together were capped at Strong (4 points)."
BANNER_PP3_CAP = "The mechanism source set a Supporting cap on computational evidence for the pathogenic direction."

NEEDS: Mapping[str, str] = {
    "PS2/PM6": "parental genotypes",
    "PM3": "phase and second-variant data",
    "PP1/BS4": "segregation data",
    "PS3/BS3": "calibrated functional assay",
    "PS4": "case counts",
    "BS2": "observations in unaffected adults",
    "PM1": "hotspot or functional-domain evidence",
    "PVS1": "an established loss-of-function mechanism and a predicted NMD consequence",
    "PM4/BP3": "repeat-region annotation for the in-frame change",
    "PS1/PM5": "ClinVar codon index (planned for a later release)",
    "BA1/BS1": "ancestry-resolved frequency from the upstream step",
}

_HOLE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_SAFE_VALUE = re.compile(r"^[A-Za-z0-9_.:/+<>=,; ()\-]{0,400}$")


def is_safe_value(text: str) -> bool:
    """True when `text` may fill a message hole."""
    return bool(_SAFE_VALUE.match(text))


def render(template: str, **values: Any) -> str:
    """Fill the holes of a template and lint the result.

    Every hole must be given; a value may only be a number or a string drawn from a small safe alphabet (letters, digits, and `_.:/+<>=,; ()-`), so free text
    cannot reach a message. Raises `WordingError` otherwise, or when the result holds a forbidden word.
    """
    names = set(_HOLE.findall(template))
    if names != set(values):
        raise WordingError("template holes and values differ")
    safe: dict[str, str] = {}
    for key, value in values.items():
        text = str(value)
        if not _SAFE_VALUE.match(text):
            raise WordingError("a value is outside the safe alphabet")
        safe[key] = text
    return ensure_clean(_HOLE.sub(lambda match: safe[match.group(1)], template))


def abstention_message(code: str, **values: Any) -> str:
    """The message of one abstention code, from `ABSTENTION_MESSAGES`."""
    return render(ABSTENTION_MESSAGES[code], **values)


# Representative values for every hole, so that the lint test can fill each template without running the engine.
SAMPLE_VALUES: Mapping[str, Any] = {
    "consequence": "synonymous_variant",
    "A": "alphamissense",
    "B": "esm1b",
    "codes": "PVS1, BS1",
    "points_tier": "LP",
    "points": 6,
    "lb": "0.81",
    "target": "0.90",
    "n": 40,
    "predictor": "revel",
    "mode": "open_only",
    "as_of": "2024-01-04",
    "table_date": "2025-06-30",
    "tier": "VUS",
    "total": 3,
    "range": "0 to 5 points",
    "move": "x",
    "lp_floor": 6,
    "gap_lp": 3,
    "lb_ceiling": -1,
    "gap_lb": 4,
    "options": "PS2; PS3",
    "mechanism": "GoF",
}


def emittable_strings() -> list[str]:
    """Every sentence this module can produce, with sample values in the holes. The lint test scans all of them."""
    out: list[str] = [RUO_NOTICE, SHORT_NOTICE, MOVE_OPTIONS_NONE, MOVE_NONE, WITHHELD_MESSAGE, BANNER_SPEC_ID, BANNER_PP3_PM1_CAP, BANNER_PP3_CAP]
    out += list(TIER_RANGE.values()) + list(NEEDS.values()) + list(REFUSAL_MESSAGES.values())
    for template in list(ABSTENTION_MESSAGES.values()) + [TIER_MESSAGE, MOVE_VUS, BANNER_MECHANISM_CAP]:
        out.append(render(template, **{name: SAMPLE_VALUES[name] for name in _HOLE.findall(template)}))
    return out
