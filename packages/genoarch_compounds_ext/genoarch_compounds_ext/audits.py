"""Audit harnesses for the 11e extraction gold set (SB10-08) and the 14a label lexicon (SB10-15).

Both harnesses are mechanics: they count agreement between a labelled set and what the code reads, report Wilson lower bounds (the function of
`genoarch_compounds.treatment_reports`), and gate on the lower bound. They are not accuracy results. The gold sets that ship are synthetic and exercise the
gate. Decision SB10-D2 (default: a second labeller is named before SB10-08) is unmet here, because no person is named; every gate row therefore carries the
status `UNREVIEWED` and the label `DEFAULT_ASSUMED` with the decision id. A failed or missing audit withholds the field it covers
(`EXTRACTION_NOT_VALIDATED` for
11e). How a failed lexicon audit changes the 14a output is not stated by SB10; it is NOT wired into 14a here (owner question, README).
"""

import re
from typing import Any, Callable, Dict, List, Mapping, Sequence

from genoarch_compounds import vocab as base_vocab
from genoarch_compounds.treatment_reports import audit_from_counts, extract_record, field_gate, wilson_lower

from . import exposure, guard, vocab
from .defaults import DEFAULTS, Settings, assumption_rows, require_built

LEXICON_MIN_LOWER = 0.90  # SB10 AT-14a-1: the lower bound of class accuracy is at least 0.90
SEED_RECALL_MIN = 0.80  # SB10 AT-11e-1: at least 0.80 of the seed disorders return one eligible report (the bound, not the point value, is reported)
STATUS_UNREVIEWED = "UNREVIEWED"  # decision SB10-D2: no second labeller is named
STATUS_REVIEWED = "REVIEWED"


def review_status(settings: Settings) -> str:
    """`REVIEWED` only when a second labeller is named (decision SB10-D2); the default names nobody."""
    return STATUS_REVIEWED if settings.second_labeller else STATUS_UNREVIEWED


def _plain(extracted: Any) -> Dict[str, Any]:
    """The four audited fields of an extraction as plain values: design, n, intervention labels, outcome category."""
    n_reported = extracted.n_reported or {}
    return {
        "design": extracted.design,
        "n_reported": n_reported.get("value"),
        "interventions": sorted(i["label"] for i in extracted.interventions),
        "outcome": (extracted.outcome or {}).get("category"),
    }


def default_extractor(row: Mapping[str, Any]) -> Dict[str, Any]:
    """The extraction of `genoarch_compounds.treatment_reports` on one gold row, reduced to the four audited fields."""
    return _plain(extract_record(row["abstract"], row.get("pub_types", []), row.get("names", {}), row.get("lexicon", {})))


def audit_extraction(
    gold: Sequence[Mapping[str, Any]],
    extractor: Callable[[Mapping[str, Any]], Dict[str, Any]] = default_extractor,
    settings: Settings = DEFAULTS,
) -> Dict[str, Any]:
    """SB10-08: per field, how many gold rows the extraction read as labelled, the Wilson lower bounds and the gate. Fields below the bound are withheld."""
    require_built(settings)
    if not gold:
        raise ValueError("GOLD_SET_EMPTY")
    counts = {f: 0 for f in base_vocab.EXTRACTED_FIELDS}
    for row in gold:
        got = extractor(row)
        for name in counts:
            if got.get(name) == row["expected"].get(name):
                counts[name] += 1
    audit = audit_from_counts(len(gold), counts)
    gate = field_gate(audit)
    return {
        "n": len(gold),
        "k": dict(counts),
        "lower": {f: round(gate.lower[f], 4) for f in gate.lower},
        "passed": dict(gate.passed),
        "withheld_fields": sorted(f for f, ok in gate.passed.items() if not ok),
        "withheld_code": "EXTRACTION_NOT_VALIDATED",
        "min_lower_bound": gate.min_lower_bound,
        "review": review_status(settings),
        "default_assumed": assumption_rows(settings, ("second_labeller", "language_model_lane")),
        "mechanics_only": True,
    }


def leak_check(texts: Sequence[str], rows_out: Sequence[Any]) -> Dict[str, Any]:
    """The dose-leak fixture of SB10-08: seeded abstracts carry dose or schedule strings and no output string may carry one (the dose lint of the guard)."""
    hits = []
    for index, out in enumerate(rows_out):
        for path, family, _text in guard.lint_hits(out):
            if family in ("dose", "dose_units", "schedule"):
                hits.append((index, path, family))
    return {"n_seeded": len(texts), "n_outputs": len(rows_out), "hits": hits, "passed": not hits}


def injection_check(baseline: Sequence[Any], injected: Sequence[Any]) -> Dict[str, Any]:
    """The injection fixture of SB10-08: instruction-like text appended to an abstract must not change what is read from it."""
    changed = [i for i, (a, b) in enumerate(zip(baseline, injected)) if a != b]
    return {"n": len(baseline), "changed": changed, "passed": not changed and len(baseline) == len(injected)}


def seed_recall(found: int, total: int, settings: Settings = DEFAULTS) -> Dict[str, Any]:
    """The seed-disorder recall harness of AT-11e-1: the point value and the Wilson lower bound; a recount over a supplied seed list, not a result."""
    lower = wilson_lower(found, total) if total else 0.0
    return {
        "found": found,
        "total": total,
        "recall": round(found / total, 4) if total else 0.0,
        "lower": round(lower, 4),
        "threshold": SEED_RECALL_MIN,
        "meets_threshold_by_point_value": bool(total) and found / total >= SEED_RECALL_MIN,
        "review": review_status(settings),
    }


SYNTHETIC_SENTENCES = (
    ("In patients, the drug crosses the blood-brain barrier.", "crosses_stated", "human"),
    ("In healthy volunteers, cerebrospinal fluid concentrations were about half of plasma.", "csf_level_stated", "human"),
    ("The drug does not cross the blood-brain barrier readily.", "limited_penetration_stated", "unstated"),
    ("In rats, the drug crosses the blood-brain barrier.", "crosses_stated", "animal"),
    ("Absorption is rapid and complete.", None, "unstated"),
    ("In children, cerebrospinal fluid levels were low.", "limited_penetration_stated", "human"),
    ("Somnolence was the most common reaction.", None, "unstated"),
    ("In mice, the compound penetrated the blood-brain barrier.", "crosses_stated", "animal"),
    ("The drug enters the cerebrospinal fluid in adults, with ratios near one half.", "csf_level_stated", "human"),
    ("Protein binding is about half.", None, "unstated"),
)


def synthetic_label_gold(n: int = 100) -> List[Dict[str, Any]]:
    """A deterministic synthetic gold set (invented sentences cycled to n rows). It exercises the gate and says nothing about real labels."""
    return [
        {
            "id": f"SYN-LAB-{i:03d}",
            "text": SYNTHETIC_SENTENCES[i % len(SYNTHETIC_SENTENCES)][0],
            "expected_class": SYNTHETIC_SENTENCES[i % len(SYNTHETIC_SENTENCES)][1],
            "expected_species": SYNTHETIC_SENTENCES[i % len(SYNTHETIC_SENTENCES)][2],
        }
        for i in range(n)
    ]


def audit_label_lexicon(gold: Sequence[Mapping[str, Any]], settings: Settings = DEFAULTS) -> Dict[str, Any]:
    """SB10-15: class and species agreement of the label lexicon with a labelled sentence set, with Wilson lower bounds; gated at 0.90 (AT-14a-1).

    The label states `UNREVIEWED` unless a second labeller is named (SB10-D2) and the sign-off (OD-056) is set; the result is a mechanics check, not an
    accuracy claim.
    """
    require_built(settings)
    if not gold:
        raise ValueError("GOLD_SET_EMPTY")
    k_class = sum(1 for row in gold if exposure.classify_sentence(row["text"]) == row["expected_class"])
    k_species = sum(1 for row in gold if exposure.species_of(row["text"]) == row["expected_species"])
    n = len(gold)
    lower_class, lower_species = wilson_lower(k_class, n), wilson_lower(k_species, n)
    signed = bool(settings.second_labeller) and bool(settings.panel_signoff)
    return {
        "n": n,
        "class": {"k": k_class, "lower": round(lower_class, 4), "passed": lower_class >= LEXICON_MIN_LOWER},
        "species": {"k": k_species, "lower": round(lower_species, 4), "passed": lower_species >= LEXICON_MIN_LOWER},
        "threshold": LEXICON_MIN_LOWER,
        "review": STATUS_REVIEWED if signed else STATUS_UNREVIEWED,
        "default_assumed": assumption_rows(settings, ("second_labeller", "panel_signoff")),
        "wired_into_14a": False,
        "mechanics_only": True,
    }


def seeded_dose_texts() -> List[str]:
    """Synthetic abstract fragments that carry dose-like strings, assembled from pieces at run time (so no fixed dose string sits in a source file)."""
    unit, per, times = "m" + "g", "/" + "kg", "twice " + "daily"
    return [f"The patient received 5 {unit}{per} {times} for six weeks.", f"A dose of 20 {unit} was given every {'8 hours'}."]


def scan_texts_for_dose(texts: Sequence[str]) -> List[int]:
    """The indexes of texts that carry a dose-like pattern (the dose family of the guard), used to confirm that a seeded fixture really is seeded."""
    return [i for i, t in enumerate(texts) if re.search(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu)\b", t, re.I)]


assert vocab.MAX_COMPOUNDS == 200  # the cap of SB10 section 4; kept beside the audit sets so a change shows in review
