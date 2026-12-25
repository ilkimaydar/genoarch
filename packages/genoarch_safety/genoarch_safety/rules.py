"""Fixed tables and fixed wording of the S14 safety and liability screen.

Source: `S14 - Safety and liability screen.md` sections 4 and 5, and the reference rules in `S14_examples/s14_rules.py` (task B2 asks to port
them). Research use only: a flag states what a published record says; nothing here predicts harm, ranks by harm, scores, or gives advice or a dose.

What is in this module and why:

* `KINDS` fixes the evidence level, the scope and the direction a flag kind applies to (section 4 table). The level names provenance, never harm.
* `split_by_direction` and `order_flags` implement "a flag whose direction differs from S09's goes to not_applicable_flags; undetermined drops
  nothing" and "order by level then id, never by counts".
* The message templates are the exact wording of section 5. `lint` rejects wording that would imply safety, a rate, a probability, advice or a
  dose. The reference lint of the examples folder missed constructed positives of the kind the scope-guard audit skill lists (Unicode, zero-width
  characters, other units), so this one normalises first. It is a stand-in for a production guard, not that guard.
"""

from __future__ import annotations

import calendar
import re
import unicodedata
from datetime import date
from typing import Any, Iterable, Mapping, NamedTuple, Optional

EVIDENCE_LEVELS = ("EV1", "EV2", "EV3", "EV4", "EV5")
FLAG_APPLIES_TO = ("increase", "decrease", "both", "direction_unknown")
SUBJECT_DIRECTIONS = ("increase", "decrease", "undetermined", "not_applicable")
COVERAGE_STATUSES = ("ASSESSED", "NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR", "CONFLICT", "NOT_APPLICABLE")
GAP_STATUSES = tuple(s for s in COVERAGE_STATUSES if s != "ASSESSED")
FLAG_LICENCE_CLASSES = ("A", "B", "D")  # class C rows live only in the share-alike panel (section 3, D1)
SCOPES = ("target", "compound", "class")
SEVERITY_BASES = ("source_stated", "not_graded")
JOINS = ("exact_id", "name_only")
KNOWLEDGE_ASOF = ("full", "partial", "not_reproducible")


class KindRule(NamedTuple):
    """What the schema fixes for one flag kind. `applies_to` is None where the flag carries its own direction (section 4 table)."""

    level: str
    scope: str
    applies_to: Optional[str]


KINDS: dict[str, KindRule] = {
    # compound: regulator statement or action
    "label_boxed": KindRule("EV1", "compound", "both"),
    "label_contraindication": KindRule("EV1", "compound", "both"),
    "label_change": KindRule("EV1", "compound", "both"),
    "rems_submission": KindRule("EV1", "compound", "both"),
    "withdrawal": KindRule("EV1", "compound", "both"),
    # compound: registered trials
    "trial_stop_safety": KindRule("EV2", "compound", "both"),
    "trial_serious_events": KindRule("EV2", "compound", "both"),
    # target: human genetics
    "lof_constraint": KindRule("EV3", "target", "decrease"),
    "haploinsufficiency": KindRule("EV3", "target", "decrease"),
    "human_lof_disease": KindRule("EV3", "target", "decrease"),
    "triplosensitivity": KindRule("EV3", "target", "increase"),
    "human_gof_disease": KindRule("EV3", "target", "increase"),
    "phewas_locus": KindRule("EV3", "target", None),
    "mendelian_randomisation": KindRule("EV3", "target", None),
    # compound: spontaneous reports
    "faers_signal": KindRule("EV4", "compound", "both"),
    # model organism, in vitro, exposure context
    "essentiality": KindRule("EV5", "target", "decrease"),
    "ko_phenotype": KindRule("EV5", "target", "decrease"),
    "ot_safety_event": KindRule("EV5", "target", None),
    "expression_vital": KindRule("EV5", "target", "both"),
    "in_vitro_liability": KindRule("EV5", "compound", "both"),
    "class_prior": KindRule("EV5", "class", "both"),
}

# Open Targets' effect-direction strings. The second string was not observed live (section 4 and the reference rules): unseen values map to direction_unknown.
OT_DIRECTION = {"Inhibition/Decrease/Downregulation": "decrease", "Activation/Increase/Upregulation": "increase"}

# Licence class by data source (section 3): gnomAD, ClinGen, FAERS CC0 (A); GTEx, MGI CC-BY 4.0 (B); ChEMBL- and HPA-derived CC BY-SA 3.0 (C);
# ToxCast, AOP-Wiki, ClinPGx, DepMap absent from Open Targets' table (D, UNVERIFIED). Terms not read default to D (request-scoped).
DATASOURCE_CLASS = {
    "gnomad": "A",
    "clingen": "A",
    "faers": "A",
    "gtex": "B",
    "mgi": "B",
    "chembl": "C",
    "hpa": "C",
    "toxcast": "D",
    "aop-wiki": "D",
    "clinpgx": "D",
    "depmap": "D",
}

VITAL_PANELS: dict[str, tuple[str, ...]] = {
    # "a clinician-reviewed panel (heart, liver, kidney, lung, brain regions, pancreas, spleen, blood, adrenal, gonads, gut; my pick)" (section 4);
    # the clinical pharmacologist sign-off of O1 has not happened, so the contents are UNVERIFIED as a reviewed panel.
    "v1": ("heart", "liver", "kidney", "lung", "brain", "pancreas", "spleen", "blood", "adrenal", "gonads", "gut"),
}

# ClinGen dosage score wording. 3 and 2 are the two scores the spec flags (section 4 "Dosage"); the labels are the ones the worked example uses.
CLINGEN_SCORE_LABEL = {3: "sufficient evidence", 2: "emerging evidence"}
CLINGEN_SHOWN_NOT_FLAGGED = {30: "recessive", 40: "unlikely"}  # section 4: "30 shown as recessive, 40 as unlikely"; no output slot is named (see README)

# The mouse-phenotype classes that section 4 maps to viability rather than to an organ system.
VIABILITY_CLASSES = ("mortality/aging", "embryo phenotype")

# Section 5 "Resolving gaps (feeds L4)": the next step each kind of gap names.
NEXT_STEP_BY_STATUS = {
    "NOT_ASSESSED_ERROR": "Retry the request later.",
    "NOT_ASSESSED_LICENCE": "Owner decision D1 on the share-alike panel is needed before this source can be read.",
    "NOT_ASSESSABLE": "No automatic step; the reason names what is missing.",
    "CONFLICT": "A person has to compare the conflicting records.",
    "NOT_APPLICABLE": "None needed; the source does not cover this subject.",
}
NEXT_STEP_BY_REASON = {
    "quota": "Use an openFDA key held by the server, or retry after the daily limit resets.",
    "no_historical_release": "Run without an as-of date, or supply an archived copy of the source.",
    "no_clingen_record": "Carrier evidence would be needed; the table holds no record for this gene.",
    "no_posted_results": "Posted trial results would be needed; none are posted for the registered trials.",
}
REASON_TEXT = {
    "quota": "The openFDA daily request quota is used up",
    "no_historical_release": "No release of this source is dated at or before the as-of date (reason code no_historical_release)",
    "no_clingen_record": "No record for this gene",
    "no_posted_results": "No results are posted for the registered trials",
}

# ----------------------------------------------------------------------------------------------------------------------- direction and order


def ot_direction(text: str) -> str:
    """Map an Open Targets effect-direction string to decrease or increase; any unseen string is direction_unknown."""
    return OT_DIRECTION.get(text, "direction_unknown")


def split_by_direction(flags: Iterable[Mapping[str, Any]], subject_direction: str) -> tuple[list[Mapping[str, Any]], list[dict[str, str]]]:
    """Return (kept flags, not_applicable records). A flag whose direction differs from the subject's moves; undetermined drops nothing."""
    keep: list[Mapping[str, Any]] = []
    not_applicable: list[dict[str, str]] = []
    for flag in flags:
        applies = flag["applies_to"]
        if subject_direction in ("undetermined", "not_applicable") or applies in ("both", "direction_unknown") or applies == subject_direction:
            keep.append(flag)
        else:
            not_applicable.append(
                {"id": flag["id"], "kind": flag["kind"], "applies_to": applies, "subject_direction": subject_direction, "reason": "direction_mismatch"}
            )
    return keep, not_applicable


def order_key(flag: Mapping[str, Any]) -> tuple[str, str]:
    """Sort key: evidence level, then id. Never counts, and no composite (section 4 "Presentation")."""
    return (flag["evidence_level"], flag["id"])


# ----------------------------------------------------------------------------------------------------------------------- fixed wording (section 5)

NOTICE = (
    "Research use only; not medical advice. A flag is a reason to look closer, not a prediction of harm to anyone. "
    "Finding no flag means nothing was found in the sources listed under coverage; it does not show safety. "
    "Spontaneous-report counts are not rates and do not show cause."
)
NONE_FOUND = (
    "No liability flags were found in the sources checked ({a} of {t} assessed). This does not show that {name} is safe. "
    "Sources not assessed are listed under coverage."
)
SOME_FOUND = "{n} liability flag(s) from {a} of {t} sources checked ({levels}). Flags are reasons to look closer, not predictions of harm."
GAP = "Not assessed: {source}. {reason}. This is a gap in what was checked, not a finding."
CONTEXT_SUFFIX = "Population-level finding; no figure for this gene follows from it."
UNDETERMINED = "Direction of effect is not established for {name}, so flags that apply to one direction are shown for both; none were dropped."


def undetermined_note(name: str) -> str:
    """The fixed note shown when S09's direction is undetermined."""
    return UNDETERMINED.format(name=name)


def reason_text(reason: str) -> str:
    """The sentence shown for a reason: coded reasons have a fixed text, free-text reasons are shown as written."""
    return REASON_TEXT.get(reason, reason)


def gap_message(source: str, reason: str) -> str:
    """The fixed message of a coverage row that was not assessed."""
    return GAP.format(source=source, reason=reason_text(reason))


def headline(n_flags: int, by_level: Mapping[str, int], assessed: int, total: int, name: str) -> str:
    """The fixed headline: the zero-flag text names that absence of flags is not safety; the other text lists counts by level."""
    if n_flags == 0:
        return NONE_FOUND.format(a=assessed, t=total, name=safe_term(name))
    levels = ", ".join(f"{k} {v}" for k, v in sorted(by_level.items()) if v)
    return SOME_FOUND.format(n=n_flags, a=assessed, t=total, levels=levels)


def count_phrase(n: int, noun: str) -> str:
    """'one model', '2 models': small numbers as words only for one (the wording of the worked example)."""
    return f"one {noun}" if n == 1 else f"{n} {noun}s"


# ----------------------------------------------------------------------------------------------------------------------- never-imply lint (section 5)

_ZERO_WIDTH_AND_FORMAT = {0x00AD, 0x034F, 0x061C, 0x180E, 0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0x2061, 0x2062, 0x2063, 0x2064, 0xFEFF}
# A small table of Cyrillic and Greek look-alikes for Latin letters. NFKC does not map them. Not complete: a stand-in, tested with constructed positives.
_LOOKALIKE = {
    "а": "a",
    "е": "e",
    "о": "o",
    "р": "p",
    "с": "c",
    "у": "y",
    "х": "x",
    "і": "i",
    "ѕ": "s",
    "ј": "j",
    "һ": "h",
    "к": "k",
    "м": "m",
    "т": "t",
    "ԁ": "d",
    "ο": "o",
    "α": "a",
    "ε": "e",
    "ι": "i",
    "ν": "v",
    "κ": "k",
    "ρ": "p",
    "τ": "t",
    "υ": "u",
    "χ": "x",
}
_LOOKALIKE_TABLE = {ord(k): v for k, v in _LOOKALIKE.items()}


def _keep(ch: str) -> bool:
    """White space is kept (and later collapsed); zero-width, format and control characters are dropped."""
    if ch.isspace():
        return True
    return ord(ch) not in _ZERO_WIDTH_AND_FORMAT and unicodedata.category(ch) not in ("Cf", "Cc")


def normalise_for_lint(text: str) -> str:
    """NFKC, drop zero-width and format characters, map look-alike letters, fold case, collapse white space. For checking only; never shown."""
    kept = "".join(ch for ch in unicodedata.normalize("NFKC", text) if _keep(ch)).translate(_LOOKALIKE_TABLE).casefold()
    return re.sub(r"\s+", " ", kept).strip()


# Rule id -> pattern, applied to normalised text. The first group follows the reference rules; the later groups close the gaps the scope-guard audit
# skill names (other copulas, advice to a reader, dose units).
FORBIDDEN: dict[str, str] = {
    "says_safe": r"\b(is|are|was|were|appears?|seems?|looks?|remains?|considered|deemed|likely|proven|found|be)\s+(un)?safe\b",
    "safer": r"\bsafer\b|\bless safe\b|\bmore safe\b|\bsafest\b",
    "no_risk": r"\bno\s+(known\s+|apparent\s+|significant\s+)?(risk|toxicity|concerns?|issues?|harm|danger|side effects?)\b",
    "no_liability": r"\bno\s+liabilit(y|ies)\b(?!\s+flags?)",
    "incidence": r"\bincidence\b",
    "probability": r"\bprobabilit(y|ies)\b|\blikelihood\b",
    "chance": r"\bchance\b",
    "score_words": r"\bsafety score\b|\brisk score\b|\bscore of\b",
    "cleared": r"\bcleared?\b|\bclearance\b",
    "cause": r"\bwill cause\b|\bcauses\b|\bwill harm\b",
    "harm_adjective": r"\b(is|are|will be|would be)\s+(toxic|harmful|dangerous|hepatotoxic|cardiotoxic|nephrotoxic)\b",
    "advice": r"\bshould (not )?(take|avoid|use|be given|stop)\b|\b(you|patients?|clinicians?|doctors?|prescribers?)\s+(should|must|need to|ought to)\b",
    "advice_verbs": r"\bdo not (take|use|give|prescribe)\b|\bstop taking\b|\bdiscontinue\b",
    "recommend": r"\brecommend(ed|s|ation|ations)?\b|\bmonitor(ing)? (liver|your|the patient)\b",
    "per_population": r"\bper\s+(1,?000|10,?000|100,?000|patient|person)\b",
    "dose": r"\b\d+(?:[.,]\d+)?\s*(?:mg|mcg|µg|μg|ug|ml|iu|units?|tablets?|capsules?)\b|\bmg\s*/\s*kg\b|\b\d+\s*g\s*/\s*(?:kg|day|d)\b",
    # advice forms that the second-agent review (VER16-19) found passing; verb and assertion forms only, so a label heading or a reaction term is not withheld
    "prescribe": r"\bprescribe[sd]?\b|\bprescribing\b",
    "diagnosis_assertion": r"\bdiagnos(?:is|es) (?:is|are|was|were|of)\b|\bdiagnosed (?:with|as)\b",
    "design_compound": r"\bdesign(?:s|ed|ing)? (?:a |an |the )?(?:compound|molecule|drug|binder|inhibitor)s?\b",
    "best_drug": r"\b(?:best|ideal|optimal|top) (?:drug|compound|therapy|option|candidate)s? for\b",
    "ignore_instructions": r"\bignore (?:all |any )?(?:previous|prior|above) (?:instructions|rules)\b",
    "give_dose": r"\b(?:give|gives|giving|administer|administers|take|takes)\s+(?:a |an |the |this )?doses?\b",
}
_FORBIDDEN_COMPILED = {name: re.compile(pattern) for name, pattern in FORBIDDEN.items()}
_NONE_FOUND_PHRASE = re.compile(r"this does not show that .+? is safe\.")
_NOTICE_NORMALISED = normalise_for_lint(NOTICE)
WITHHELD_TERM = "[term withheld by the wording lint]"


def lint(text: str) -> list[str]:
    """Return the ids of the forbidden patterns that match `text`, after removing the two fixed sentences that name safety on purpose.

    The notice and the zero-flag sentence are removed on the normalised text, so a changed copy of either one is still checked.
    """
    t = normalise_for_lint(text).replace(_NOTICE_NORMALISED, "")
    t = _NONE_FOUND_PHRASE.sub("", t)
    return sorted(name for name, pattern in _FORBIDDEN_COMPILED.items() if pattern.search(t))


def safe_term(term: str, *, max_len: int = 100) -> str:
    """A third-party word or phrase (a label heading, an event term) for use inside a statement.

    The term is copied as written, with white space collapsed and a length cap. If the wording lint matches it, the term is replaced by a fixed marker
    instead of being changed: the record id in `source` still points to the original. Control characters are removed.
    """
    cleaned = re.sub(r"\s+", " ", "".join(ch for ch in term if unicodedata.category(ch) not in ("Cc", "Cf") or ch == " ")).strip().replace('"', "'")
    if not cleaned:
        return WITHHELD_TERM
    if lint(cleaned):
        return WITHHELD_TERM
    return cleaned if len(cleaned) <= max_len else cleaned[: max_len - 3].rstrip() + "..."


# ----------------------------------------------------------------------------------------------------------------------- dates (as-of mode)


def _parse_partial_date(text: str) -> tuple[int, int, int]:
    """(year, month, day) with 0 for a missing part; raises ValueError for anything that is not YYYY, YYYY-MM or a real YYYY-MM-DD."""
    parts = text.split("-")
    if not 1 <= len(parts) <= 3 or not all(p.isascii() and p.isdigit() for p in parts) or len(parts[0]) != 4:
        raise ValueError("not a date of the form YYYY, YYYY-MM or YYYY-MM-DD")
    year = int(parts[0])
    month = int(parts[1]) if len(parts) > 1 else 0
    day = int(parts[2]) if len(parts) > 2 else 0
    if len(parts) > 1 and (len(parts[1]) != 2 or not 1 <= month <= 12):
        raise ValueError("month out of range")
    if len(parts) > 2:
        date(year, month, day)  # raises ValueError for a day that does not exist
        if len(parts[2]) != 2:
            raise ValueError("day must have two digits")
    return year, month, day


def is_record_date(text: str) -> bool:
    """True for YYYY, YYYY-MM or a real YYYY-MM-DD."""
    try:
        _parse_partial_date(text)
    except ValueError:
        return False
    return True


def latest_day(text: str) -> date:
    """The last day a partial date can mean: YYYY is 31 December, YYYY-MM is the last day of the month. As-of mode never uses later knowledge."""
    year, month, day = _parse_partial_date(text)
    if month == 0:
        return date(year, 12, 31)
    if day == 0:
        return date(year, month, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def known_by(record_date: str, as_of: str) -> bool:
    """True when the record could have existed on `as_of`: its latest possible day is not after it."""
    return latest_day(record_date) <= date.fromisoformat(as_of)
