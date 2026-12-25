"""Every sentence this package can show a person, and the lint that keeps the research-use-only line (skill udp-scope-guard-audit).

Rules kept here:

* Every message is a template with named holes, kept in `TEMPLATES`. A hole is filled only with a number or a short string from a small closed alphabet, so
  text that a person typed never reaches a message.
* The output is research triage of evidence items. No sentence here is worded as a result for any person's care. The lint below refuses the words of the
  scope guard (the R13 list plus the classes of the sibling package `genoarch_evidence`), and it refuses them even inside a negation: this package does not
  use them at all, so its notice says what the output is rather than what it is not.
* The lint is a stand-in for the production forbidden-content module (guard SG-1). It normalises (NFKC, zero-width characters removed, case folded) and
  matches word patterns. The patterns are joined from fragments at import time so that no literal in this file is one of the refused words.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Mapping, Optional, Sequence

from genoarch_evidence.wording import find_forbidden as _sibling_find_forbidden

RUO_NOTICE = "Research use only. This is research triage of evidence items. It is not a result for any person's care and gives no advice about any person."

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)


def _frag(*parts: str) -> str:
    return "".join(parts)


FORBIDDEN_PATTERNS: Mapping[str, "re.Pattern[str]"] = {
    "X01_dx": re.compile(_frag(r"\bdi", "ag", r"nos", r"\w*")),
    "X02_ready": re.compile(_frag(r"\bpatient", r"[\s_-]*", "ready")),
    "X03_care_call": re.compile(_frag("pathogenic", r"[\s_-]+", "call", r"[\s_-]+", "for", r"[\s_-]+", "care")),
    "X04_clin": re.compile(_frag(r"\bcl", "in", r"ical\b")),
    "X05_tx": re.compile(_frag(r"\btre", "at", r"\w*")),
    "X06_dose": re.compile(_frag(r"\bdo", r"s(?:e|es|ed|ing|age|ages)\b")),
    "X07_safe": re.compile(_frag(r"\b(?:un)?sa", "fe", r"(?:ly|ty|r|st|guard\w*)?\b")),
    "X08_cure": re.compile(_frag(r"\bcu", "re", r"(?:s|d|ing|able)?\b")),
    "X09_therapy": re.compile(_frag(r"\bthe", "rap", r"\w*")),
    "X10_actionable": re.compile(_frag(r"\bac", "tion", r"able\b")),
    "X11_prescribe": re.compile(_frag(r"\bpre", "scri", r"\w*")),
}


class WordingError(ValueError):
    """Raised when a sentence holds a refused word or a template hole is filled with something that is not allowed. The message holds no input text."""


def normalise_for_lint(text: str) -> str:
    """NFKC, zero-width characters removed, case folded, runs of white space collapsed."""
    folded = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).casefold()
    return re.sub(r"\s+", " ", folded)


def find_forbidden(text: str) -> list[str]:
    """Names of the refused word classes found in `text` (this package's list and the sibling package's list); empty when it is clean."""
    flat = normalise_for_lint(text)
    own = [name for name, pattern in FORBIDDEN_PATTERNS.items() if pattern.search(flat)]
    return sorted(set(own) | set(_sibling_find_forbidden(text)))


def ensure_clean(text: str) -> str:
    """Return `text` unchanged, or raise `WordingError` naming the classes (never the text)."""
    found = find_forbidden(text)
    if found:
        raise WordingError("refused wording class: " + ", ".join(found))
    return text


TEMPLATES: Mapping[str, str] = {
    # licence gate (S4-04)
    "LICENCE_DENIED": "{predictor} was not used: its licence allows non-commercial use only and this run is {mode}.",
    "CREDITS_ON_NC_RUN": (
        "{predictor} was not used: this run charges credits and its licence allows non-commercial use only, so no credits can be charged on a {mode} run."
    ),
    "UNREGISTERED_RESOURCE": "{predictor} was not used: no row of the resource register describes it, so its terms are unknown.",
    "UNKNOWN_MODE": "The licence mode of this run is not one of the known modes, so {predictor} was not used.",
    "NO_DATED_VERSION": "No version of {predictor} with a known publication date was available by {as_of}, so it was not used.",
    "UNRESOLVED_CLASS": "{predictor} was not used: its licence class is unresolved in the resource register, so a person must read its terms first.",
    "REGISTER_DISAGREES": (
        "The predictor table and the resource register give different licence classes for {predictor} ({a} and {b}); "
        "both are shown and the stricter one was applied."
    ),
    "DERIVED_POINTS_NOT_STORED": "Points derived from {predictor} were not stored: values from a restricted predictor are not persisted under this setting.",
    # constraint context (S4-09)
    "ASOF_BEFORE_FIRST_RELEASE": "No {source} release was published by {as_of}, so no context was returned for this run.",
    "NO_RELEASE_LISTED": "No dated {source} release is listed for this run, so no context was returned.",
    "NO_ROW_FOR_GENE": "No row for {gene} was found in {release}, so no value is shown.",
    "CONTRADICTORY_ROWS": "Two rows for {gene} in {release} give different values, so no value is shown.",
    "NO_CUTOFF_FOR_RELEASE": "The specification states no constraint cut-off for {release}, so the value is shown without a reading.",
    "NO_CONSTRAINT_IN_RELEASE": "The release {release} carries no constraint values, so none are shown.",
    "RELEASE_NOT_DATABLE": "No publication date is known for {release}, so a dated run cannot use it.",
    "CONTEXT_ONLY": "Constraint and haploinsufficiency values are context for a person; they add no points.",
    # CSpec (S4-11)
    "SPEC_FOUND_BANNER": (
        "A gene-specific specification ({spec_id}, version {version}) is listed for {gene}; this release shows a banner only and changes no threshold."
    ),
    "SPEC_NOT_YET_PUBLISHED": "The specification listed for {gene} was published after {as_of}, so it is not shown for this run.",
    "NO_SPEC_FOR_GENE": "No gene-specific specification is listed for {gene} in the replayed list.",
    "CSPEC_UNVERIFIED": "The access path and terms of the specification registry have not been read; this list comes from a recorded fixture only.",
    # forms and conflict rules (S4-12)
    "OPPOSED_STRONG": "Strong evidence in opposite directions was entered ({codes}); a reviewer decides which one stands.",
    "DENOVO_PP1_OVERLAP": "PS2 or PM6 and PP1 were both entered for this variant; a de novo candidate gets no PP1, so a person decides which one stands.",
    "WORDING_DRAFT": "This wording is a draft that the owner has not reviewed.",
    "FORM_CRITERION": "Criterion code",
    "FORM_STRENGTH": "Strength: supporting, moderate, strong or very_strong",
    "FORM_CITATION": "Public citation: a DOI, a PubMed identifier or a PubMed Central identifier",
    "FORM_AS_OF": "Date of the evidence (a day or a month)",
    "FORM_REVIEWER": "Pseudonymous reviewer reference",
    "FORM_VARIANT": "Variant key (chromosome-position-reference-alternate)",
    "FORM_NEEDS": "A person must supply: {needs}.",
    # score retrieval (SB4-03)
    "SOURCE_NOT_ADMITTED": "{source} was not requested: its licence lane does not admit it for this run ({mode}).",
    "EGRESS_GATE_NOT_PASSED": "No request was sent: variant strings leave the platform only after the consent check has passed.",
    "NO_SCORE_FIELD": "The replayed response holds no splice score for this variant.",
    # G2P snapshot reader (SB4-07)
    "SOURCE_NOT_SELECTED": "{source} rows were not read: this run reads the source that decision {decision_id} selects.",
    "TERMS_NOT_READ": "The terms of {source} have not been read by a person, so rows come from a recorded fixture only.",
    "PIN_MISMATCH": "The snapshot file does not match its pin, so it was not read.",
    "BAD_ROW": "A row of the snapshot file could not be read, so the snapshot was not promoted.",
    # SVI transcription and banding (SB4-11)
    "TRANSCRIPTION_NOT_CONFIRMED": "The two transcriptions of the point table differ in {n} entries, so no table was confirmed.",
    "TRANSCRIBERS_NOT_DISTINCT": "A table is confirmed only when two different people transcribed it.",
    "TRANSCRIPTION_INCOMPLETE": "A transcription needs a source citation, a date and a reference for the person who made it.",
    "TRANSCRIPTION_EMPTY": "A transcription needs at least one table entry; two empty copies confirm no table.",
    "BAND_CUTOFFS_NOT_SUPPLIED": "No cut-offs were supplied for banding the phenotype score, so no level was derived.",
    "LEVEL_FROM_UNCALIBRATED_BAND": "The phenotype-match level was banded from an uncalibrated score and is shown as such.",
    # review wiring (SB4-15)
    "SETTING_NOT_BUILT": "This option of decision {decision_id} is not built in this release.",
    "TWO_PERSON_REQUIRED": "The reviewer policy of this workspace needs a second person for every item.",
    # sidecar and export stubs (SB4-18)
    "CITATION_NOT_ACCEPTED": (
        "The citation reference of {item_id} has no public form (a DOI, a PubMed identifier or a PubMed Central identifier) "
        "that the evidence step accepts, so the item was not passed on."
    ),
    "POINTS_NOT_A_STRENGTH": "The points of {item_id} match no single strength level, so the item was not passed on; a person picks the level.",
    "SIDECAR_SHAPE_ONLY": "Shape only: the format behind this file has not been read and no conformance is claimed. Research use only.",
    "EXPORT_FORMAT_NOT_READ": "The {target} export format has not been read by a person, so no file was written.",
    "EXPORT_STUB_ONLY": "This {target} stub lists item identifiers and hashes only; it is not a valid file of that format.",
    "NO_ACCEPTED_ITEMS": "No evidence item was accepted at {as_of}, so the sidecar holds no statement.",
}

SAMPLE_VALUES: Mapping[str, Any] = {
    "predictor": "revel",
    "mode": "open_only",
    "a": "D",
    "b": "A",
    "source": "gnomad",
    "as_of": "2024-01-04",
    "gene": "GENE_A",
    "release": "v4.1.1",
    "spec_id": "SYN-SPEC-0001",
    "version": "1.0.0",
    "codes": "PS3, BS3",
    "needs": "parental genotypes",
    "n": 2,
    "item_id": "ITEM_1",
    "decision_id": "SB4:D7",
    "target": "seqr",
}

_HOLE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_SAFE_VALUE = re.compile(r"^[A-Za-z0-9_.:/+<>=,; ()\-]{0,200}$")


def is_safe_value(text: str) -> bool:
    """True when `text` may fill a message hole."""
    return bool(_SAFE_VALUE.match(text))


def render(name: str, **values: Any) -> str:
    """Fill the holes of the named template and lint the result. Every hole must be given; a value is a number or a string of the closed alphabet."""
    template = TEMPLATES[name]
    if set(_HOLE.findall(template)) != set(values):
        raise WordingError("template holes and values differ")
    safe: dict[str, str] = {}
    for key, value in values.items():
        text = str(value)
        if not _SAFE_VALUE.match(text):
            raise WordingError("a value is outside the closed alphabet")
        safe[key] = text
    return ensure_clean(_HOLE.sub(lambda match: safe[match.group(1)], template))


def emittable_strings() -> list[str]:
    """Every sentence of `TEMPLATES` with sample values in the holes, and the notice. The lint test scans all of them."""
    out = [RUO_NOTICE]
    for template in TEMPLATES.values():
        out.append(render_template_with_samples(template))
    return out


def render_template_with_samples(template: str) -> str:
    """Fill a template with the sample values (every hole it names must have one) and lint it."""
    return ensure_clean(_HOLE.sub(lambda match: str(SAMPLE_VALUES[match.group(1)]), template))


_ACTION_TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")


def abstention(code: str, resolves_with: Sequence[str], template: Optional[str] = None, **values: Any) -> dict[str, Any]:
    """An abstention record `{code, message, resolves_with}` (interface theme TH12): `resolves_with` holds action tokens only and the message is a filled
    template (named by `template`, else by the code). Nothing a person typed reaches the message."""
    for token in resolves_with:
        if not _ACTION_TOKEN.match(token):
            raise WordingError("a resolves_with entry is an action token")
    return {"code": code, "message": render(template or code, **values), "resolves_with": list(resolves_with)}


def walk_strings(node: Any) -> list[str]:
    """Every string (keys and values) of a nested structure of dicts, lists and tuples; used by the scope-guard tests and by `ensure_tree_clean`."""
    found: list[str] = []
    if isinstance(node, str):
        found.append(node)
    elif isinstance(node, Mapping):
        for key, value in node.items():
            found.extend(walk_strings(key))
            found.extend(walk_strings(value))
    elif isinstance(node, (list, tuple, set, frozenset)):
        for value in node:
            found.extend(walk_strings(value))
    return found


def ensure_tree_clean(node: Any) -> Any:
    """Return `node` unchanged, or raise `WordingError` when any string in it holds a refused word."""
    for text in walk_strings(node):
        ensure_clean(text)
    return node
