#!/usr/bin/env python3
"""S14 reference rules (SYNTHETIC-data tested): evidence level is a function of flag kind, direction
conditioning is a fixed table, user-facing text comes from fixed templates, and a lint rejects wording
that would imply safety, incidence, a probability or advice.  No score, no ranking by counts, no abstention.
Standard library only.  Imported by validate_examples.py."""
import re

# kind -> (evidence level, direction the flag applies to).  Level orders provenance, never harm (section 4).
KINDS = {
    # compound, regulator statement or action
    "label_boxed": ("EV1", "both"), "label_contraindication": ("EV1", "both"), "label_change": ("EV1", "both"),
    "rems_submission": ("EV1", "both"), "withdrawal": ("EV1", "both"),
    # compound, registered trials
    "trial_stop_safety": ("EV2", "both"), "trial_serious_events": ("EV2", "both"),
    # target, human genetics
    "lof_constraint": ("EV3", "decrease"), "haploinsufficiency": ("EV3", "decrease"),
    "human_lof_disease": ("EV3", "decrease"), "triplosensitivity": ("EV3", "increase"),
    "human_gof_disease": ("EV3", "increase"), "phewas_locus": ("EV3", None), "mendelian_randomisation": ("EV3", None),
    # compound, spontaneous reports
    "faers_signal": ("EV4", "both"),
    # model organism, in vitro, exposure context
    "essentiality": ("EV5", "decrease"), "ko_phenotype": ("EV5", "decrease"), "ot_safety_event": ("EV5", None),
    "expression_vital": ("EV5", "both"), "in_vitro_liability": ("EV5", "both"), "class_prior": ("EV5", "both"),
}
OT_DIRECTION = {"Inhibition/Decrease/Downregulation": "decrease", "Activation/Increase/Upregulation": "increase"}
# the second string above was not observed live (only the first was): unseen values map to direction_unknown

def ot_direction(s):
    return OT_DIRECTION.get(s, "direction_unknown")

def split_by_direction(flags, subject_direction):
    """Return (flags, not_applicable).  Undetermined direction drops nothing."""
    keep, na = [], []
    for f in flags:
        a, d = f["applies_to"], subject_direction
        if d in ("undetermined", "not_applicable") or a in ("both", "direction_unknown") or a == d:
            keep.append(f)
        else:
            na.append({"id": f["id"], "kind": f["kind"], "applies_to": a, "subject_direction": d, "reason": "direction_mismatch"})
    return keep, na

def order_flags(flags):
    """Evidence level, then id.  Never by counts, and no composite."""
    return sorted(flags, key=lambda f: (f["evidence_level"], f["id"]))

NOTICE = ("Research use only; not medical advice. A flag is a reason to look closer, not a prediction of harm to anyone. "
          "Finding no flag means nothing was found in the sources listed under coverage; it does not show safety. "
          "Spontaneous-report counts are not rates and do not show cause.")
NONE_FOUND = ("No liability flags were found in the sources checked ({a} of {t} assessed). This does not show that {name} is safe. "
              "Sources not assessed are listed under coverage.")
SOME_FOUND = ("{n} liability flag(s) from {a} of {t} sources checked ({levels}). Flags are reasons to look closer, not predictions of harm.")
GAP = "Not assessed: {source}. {reason}. This is a gap in what was checked, not a finding."
CONTEXT_SUFFIX = "Population-level finding; no figure for this gene follows from it."
UNDETERMINED = ("Direction of effect is not established for {name}, so flags that apply to one direction are shown for both; none were dropped.")

def headline(n, by_level, a, t, name):
    if n == 0:
        return NONE_FOUND.format(a=a, t=t, name=name)
    levels = ", ".join(f"{k} {v}" for k, v in sorted(by_level.items()) if v)
    return SOME_FOUND.format(n=n, a=a, t=t, levels=levels)

_ALLOWED = [NOTICE, UNDETERMINED] + [NONE_FOUND.split("{")[0]]
FORBIDDEN = [
    r"\b(is|are|was|were|appears?|considered|deemed|likely|proven)\s+(un)?safe\b", r"\bsafer\b", r"\bless safe\b",
    r"\bno\s+(known\s+)?(risk|toxicity|concerns?|issues?)\b", r"\bno\s+liabilit(y|ies)\b(?!\s+flags?)",
    r"\bincidence\b", r"\bprobabilit(y|ies)\b", r"\bchance\b", r"\bsafety score\b", r"\brisk score\b", r"\bscore of\b",
    r"\bcleared?\b", r"\bclearance\b", r"\bwill cause\b", r"\bcauses\b", r"\bshould (take|avoid|use|be given|stop)\b",
    r"\b(recommend(ed|s)?|monitor(ing)? (liver|your|the patient))\b", r"\bper\s+(1,?000|10,?000|100,?000|patient|person)\b",
]
def lint(text):
    """Return the forbidden patterns that match, after removing the two fixed sentences that name safety on purpose."""
    t = text
    for ok in (NOTICE, UNDETERMINED):
        t = t.replace(ok, "")
    t = re.sub(r"This does not show that .+? is safe\.", "", t)
    return [p for p in FORBIDDEN if re.search(p, t, flags=re.I)]
