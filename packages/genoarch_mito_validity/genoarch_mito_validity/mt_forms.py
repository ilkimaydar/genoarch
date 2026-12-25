"""Entry forms for person-entered mtDNA criteria (SB3 section 4a Criteria; backlog SB3-05).

SB3 names the facts each form collects (maternity and tissues for PS2 and PM6, cybrid or single fibre for PS3, unrelated probands in different top-level
haplogroups for PS4, maternal relatives for PP1) but not the thresholds [MC20] sets, which were not read, so a form checks that the facts are present and
well formed and never decides a strength: the person chooses it and cites the source. No heteroplasmy threshold is inferred (SB3 section 4a).
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

from .mt_spec import PERSON_ENTERED, PREDICTOR_FOR_LOCUS, route

# field name -> (kind, allowed values or None). kinds: bool, count (int >= 0), count1 (int >= 1), names (non-empty list of short strings), choice.
FORM_FIELDS: Dict[str, Dict[str, Tuple[str, Optional[Tuple[str, ...]]]]] = {
    "PS2": {"maternity_confirmed": ("bool", None), "tissues": ("names", None)},
    "PM6": {"maternity_confirmed": ("bool", None), "tissues": ("names", None)},
    "PS3": {"assay": ("choice", ("cybrid", "single_fibre"))},
    "PS4": {"unrelated_probands": ("count1", None), "top_level_haplogroups": ("names", None)},
    "PP1": {"maternal_relatives_affected": ("count", None), "maternal_relatives_tested": ("count1", None)},
    "PP4": {},
    "BS2": {},
    "BS3": {},
    "BS4": {},
    "PP3": {"predictor": ("choice", tuple(sorted(set(PREDICTOR_FOR_LOCUS.values()))))},
    "BP4": {"predictor": ("choice", tuple(sorted(set(PREDICTOR_FOR_LOCUS.values()))))},
}


def form_fields(code: str) -> Dict[str, Tuple[str, Optional[Tuple[str, ...]]]]:
    """The fields of the form for a person-entered code; KeyError for a code that has no form (automated, not applicable or unnamed in SB3)."""
    return FORM_FIELDS[code]


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_value(name: str, kind: str, allowed: Optional[Tuple[str, ...]], value: Any) -> Optional[str]:
    if kind == "bool":
        return None if isinstance(value, bool) else f"{name} must be true or false"
    if kind == "count":
        return None if _is_int(value) and value >= 0 else f"{name} must be a whole number of 0 or more"
    if kind == "count1":
        return None if _is_int(value) and value >= 1 else f"{name} must be a whole number of 1 or more"
    if kind == "names":
        ok = isinstance(value, (list, tuple)) and len(value) > 0 and all(isinstance(v, str) and 0 < len(v) <= 64 and v.isascii() for v in value)
        return None if ok else f"{name} must be a non-empty list of short names"
    if kind == "choice":
        return None if value in (allowed or ()) else f"{name} must be one of " + ", ".join(allowed or ())
    return f"{name} has an unknown field kind"


def validate_form(code: str, form: Mapping[str, Any], locus: Optional[str] = None) -> List[str]:
    """Problems with a person-entered criterion form, as plain sentences; an empty list means the form is complete and well formed.

    PP3 and BP4 also need a predictor that exists for the locus: APOGEE for protein-coding, MitoTIP for tRNA, none for rRNA, control or deletion.
    """
    if code not in PERSON_ENTERED:
        kind = route(code)
        if kind == "not_applicable":
            return [f"{code} is judged not applicable in the mtDNA specification"]
        if kind == "automated":
            return [f"{code} is computed by the package and cannot be entered by hand when it is automated"]
        return [f"{code} is not one of the criteria SB3 names for person entry (UNVERIFIED against the specification)"]
    spec = FORM_FIELDS[code]
    problems: List[str] = []
    for name in sorted(form):
        if name not in spec:
            problems.append(f"{name} is not a field of the {code} form")
    for name in sorted(spec):
        kind, allowed = spec[name]
        if name not in form:
            problems.append(f"{name} is required for {code}")
            continue
        issue = _check_value(name, kind, allowed, form[name])
        if issue:
            problems.append(issue)
    if code in ("PP3", "BP4") and "predictor" in form and not problems:
        wanted = PREDICTOR_FOR_LOCUS.get(locus or "")
        if wanted is None:
            problems.append(f"no predictor is recommended for locus {locus or 'unknown'} ({code} stays unscored)")
        elif form["predictor"] != wanted:
            problems.append(f"the recommended predictor for a {locus} variant is {wanted}")
    if code == "PP1" and not problems and form["maternal_relatives_affected"] > form["maternal_relatives_tested"]:
        problems.append("maternal_relatives_affected cannot exceed maternal_relatives_tested")
    return problems
