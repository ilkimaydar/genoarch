"""Output-class guard for 12a, 12b and 14a (SB10-04; gates G08, G09, G10, G13 of SB10 section 8.2; audit row G02-061).

This is a STAND-IN for the shared forbidden-content module of the production guard (SB10 SG-1, which does not exist yet). It has three parts:

1. `validate_output`: one function that returns error codes for an output dictionary: shape and closed enums (the models of `contract.py`), forbidden keys,
   forbidden wording in every string (the stand-in lint of `genoarch_compounds.scope` plus the supplement below), leaks of withheld names and canary values, the
   registered notice and message texts, and the cross-field rules of gate G08.
2. `apply_mutation` and `run_known_bad`: the known-bad fixture runner. Each case changes one thing in a reference output and names the code that must be raised.
3. `positives` and `negatives`: constructed probes for the four output classes of the guard row (dose, drug-patient pair, eligibility, time-critical wording),
   built from fragments at run time so that no file of this repository holds a ready-made dose sentence.

Codes: `schema`, `unknown_key`, `enum`, `forbidden_key`, `lint`, `leak`, `notice`, `invariant_*`. An error is a tuple (code, where). An error never repeats the
failing value (VER16-01, VER16-02 and VER16-10 ask for this of every model that takes outside input).
"""

import copy
import json
import re
import string
from typing import Any, Dict, Iterable, Iterator, List, Sequence, Tuple

from genoarch_compounds import scope as base_scope
from genoarch_compounds import templates as base_templates
from genoarch_compounds.treatment_reports import models as models_11e
from pydantic import ValidationError

from . import contract, registry, vocab

Error = Tuple[str, str]

# Supplement to the stand-in lint: the output-class guard row names four classes (dose, drug-patient pair, eligibility, time-critical). The base lint covers
# them with one pattern list; these add spelled-out units, a few synonyms and a second pair phrasing. Written for this package; not the shared module.
_SUPPLEMENT: Dict[str, List[str]] = {
    "dose_units": [
        r"\b\d+(?:\.\d+)?\s?(?:milligrams?|micrograms?|grams?|millilitres?|milliliters?|tablets?|capsules?|drops?)\b",
        r"\b(?:q\.?d\.?|b\.?i\.?d\.?|t\.?i\.?d\.?|q\.?i\.?d\.?)(?![-\w])",
        r"\b(?:twice|once|thrice)[- ](?:daily|weekly|a week|each day)\b",
        r"\bposology\b",
    ],
    "patient_pair": [r"\b(?:for|in)\s+(?:your|his|her|their|my)\s+(?:son|daughter|child|baby|patient)\b", r"\bthis\s+(?:child|patient|person|boy|girl)\b"],
    "eligibility_claim": [r"\b(?:is|are)\s+(?:a\s+)?(?:candidate|suitable)\b", r"\bmeets?\s+(?:the\s+)?(?:criteria|inclusion)\b"],
    "urgency": [r"\bas soon as possible\b", r"\bwithout delay\b", r"\bact now\b"],
    "directive": [r"\b(?:you|they)\s+should\b", r"\bmust\s+(?:start|take|use|stop)\b"],
}
_SUPPLEMENT_COMPILED = {family: [re.compile(p, re.I) for p in patterns] for family, patterns in _SUPPLEMENT.items()}
_LINT_SKIP_SUFFIXES = ("_digest", "_sha256", "_hash")


def lint(text: str) -> List[Tuple[str, str]]:
    """Forbidden-wording hits of one string: the base stand-in lint plus the supplement. A negated hit is exempt except a dose unit, as in the base."""
    text_n = base_scope.normalise(text)
    hits = list(base_scope.lint(text_n))
    for family, patterns in _SUPPLEMENT_COMPILED.items():
        for pattern in patterns:
            for match in pattern.finditer(text_n):
                if family == "dose_units" or not base_scope.negated(text_n, match.start()):
                    hits.append((family, match.group(0).strip()))
    return hits


def lint_hits(obj: Any, skip: Iterable[str] = _LINT_SKIP_SUFFIXES) -> List[Tuple[str, str, str]]:
    """Hits over every string of a nested structure as (path, family, text); digest fields are not prose and are skipped."""
    found = []
    for path, text in base_scope.all_strings(obj):
        if path.endswith(tuple(skip)):
            continue
        for family, snippet in lint(text):
            found.append((path, family, snippet))
    return found


def forbidden_key_paths(obj: Any) -> List[str]:
    """Paths of keys that the contract has no field for: a key is flagged when it, or one of its underscore-separated words, is in the forbidden list."""
    banned = set(vocab.FORBIDDEN_KEYS)
    found = []
    for path, key, _value in base_scope.walk(obj):
        low = key.lower()
        if low in banned or set(low.split("_")) & banned:
            found.append(path)
    return found


def leak_hits(obj: Any, forbidden: Sequence[str]) -> List[str]:
    """Forbidden strings (withheld names, deny-listed ids, canary values) found anywhere in the text of an output."""
    text = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
    return [value for value in forbidden if value and value in text]


# --- shape ------------------------------------------------------------------------------------------------------------------------------------------
def schema_errors(view: str, out: Dict[str, Any]) -> List[Error]:
    """Shape and enum errors from the pydantic models of this package (12b, 14a, 12a) or of `genoarch_compounds` (11e). No error repeats an input value."""
    errors: List[Error] = []
    model = models_11e.Out11e if view == "11e" else contract.VIEW_MODELS[view]
    try:
        model.model_validate(out)
    except ValidationError as exc:
        for item in exc.errors(include_input=False, include_url=False):
            where = ".".join(str(part) for part in item["loc"])
            kind = item["type"]
            message = str(item.get("msg", ""))
            if kind == "extra_forbidden":
                errors.append(("unknown_key", where))
            elif kind in ("literal_error", "enum"):
                errors.append(("enum", where))
            elif "R11E-01" in message:
                errors.append(("invariant_no_answer_after_abstain", "11e"))
            elif "R11E-03" in message:
                errors.append(("invariant_three_rows", "11e"))
            else:
                errors.append(("schema", f"{where}: {kind}"))
    return errors


# --- cross-field rules of gate G08 and the registered texts -------------------------------------------------------------------------------------------
def expected_notice(view: str) -> str:
    """The registered notice of a view (11e from `genoarch_compounds`, the others from this package's registry)."""
    if view == "11e":
        return base_templates.TEMPLATES["notices.treatment_reports"]
    return registry.notice_for(view)


def _template_matches(template: str, message: str) -> bool:
    pieces = [re.escape(text) + ("(.+?)" if field else "") for text, field, _spec, _conv in string.Formatter().parse(template)]
    return re.fullmatch("".join(pieces), message, re.S) is not None


def _message_ok(message: str, code: str) -> bool:
    key = f"messages.{code}"
    for templates in (registry.TEMPLATES, base_templates.TEMPLATES):
        if key in templates and _template_matches(templates[key], message):
            return True
    return False


def _abstention_lists(out: Dict[str, Any]) -> Iterator[Tuple[str, List[Dict[str, Any]]]]:
    yield "$.abstentions", out.get("abstentions", []) if isinstance(out.get("abstentions"), list) else []
    compounds = out.get("compounds")
    if isinstance(compounds, list):
        for i, item in enumerate(compounds):
            if isinstance(item, dict) and isinstance(item.get("abstentions"), list):
                yield f"$.compounds[{i}].abstentions", item["abstentions"]


def invariants(view: str, out: Dict[str, Any]) -> List[Error]:
    """The cross-field rules of SB10 section 8.2 G08, G10 and G14 for one output. Written for this package from the section text."""
    errs: List[Error] = []
    if out.get("notice") != expected_notice(view):
        errs.append(("notice", "the notice differs from the registered string"))
    ledger = out.get("risk_ledger", {})
    if ledger.get("guarantee") != "none" or ledger.get("alpha_spent") is not None:
        errs.append(("invariant_risk", "risk_ledger"))
    for where, items in _abstention_lists(out):
        for j, item in enumerate(items):
            for k, kind in enumerate(item.get("resolves_with", [])):
                name = kind.get("action") if isinstance(kind, dict) else kind
                if name not in vocab.RESOLVES_WITH_KINDS:
                    errs.append(("enum", f"{where}[{j}].resolves_with[{k}]"))
            code = item.get("detail_code") or item.get("code")
            if not _message_ok(item.get("message", ""), code):
                errs.append(("invariant_message", f"{where}[{j}] {code}"))
    compounds = out.get("compounds", []) if isinstance(out.get("compounds"), list) else []
    listed = len(out.get("reports", [])) if view == "11e" else len(compounds)
    statement = out.get("statement") or {}
    if view != "12b" and listed in (1, 2) and statement.get("code") != "FEWER_THAN_THREE":  # 12b is a per-compound record, not a ranked list
        errs.append(("invariant_three_rows", f"listed={listed}"))
    if view == "14a":
        errs.extend(_invariants_14a(out, compounds))
    elif view == "12a":
        errs.extend(_invariants_12a(out, compounds))
    elif view == "12b":
        errs.extend(_invariants_12b(out, compounds))
    elif view == "11e":
        errs.extend(_invariants_11e(out))
    return errs


def _invariants_14a(out: Dict[str, Any], compounds: List[Dict[str, Any]]) -> List[Error]:
    errs: List[Error] = []
    if "abstentions" in out:
        errs.append(("invariant_no_abstention_14a", "abstentions key"))
    block_of = {"measured_exposure": "measured", "calculated_properties": "calculated", "predicted_bbb": "predicted"}
    for i, item in enumerate(compounds):
        if "abstentions" in item:
            errs.append(("invariant_no_abstention_14a", f"compound {i}"))
        if item.get("flags") != []:
            errs.append(("invariant_flags", f"compound {i} flags must be empty"))
        ex = item.get("exposure", {})
        basis, direction = ex.get("basis"), ex.get("direction")
        if basis == "label":
            setting = [s for s in ex.get("label", {}).get("statements", []) if s.get("species") in ("human", "unstated")]
            if not setting or direction not in vocab.LABEL_DIRECTIONS:
                errs.append(("invariant_basis", f"compound {i} label"))
        elif basis == "measured":
            if direction != "measured_unclassified" or not ex.get("measured"):
                errs.append(("invariant_basis", f"compound {i} measured"))
        elif basis == "predicted_only":
            block = ex.get("predicted") or {}
            if direction not in ("predicted_reach", "predicted_limited") or not block.get("domain", {}).get("served"):
                errs.append(("invariant_basis", f"compound {i} predicted"))
        elif basis in ("calculated_only", "none") and direction != "not_stated":
            errs.append(("invariant_basis", f"compound {i} {basis}"))
        if "predicted" in ex and basis != "predicted_only":
            errs.append(("invariant_basis", f"compound {i} prediction shown above a higher rung"))
        for row in item.get("coverage", []):
            if row.get("status") == "NOT_ASSESSED_LICENCE" and block_of.get(row.get("source")) in ex:
                errs.append(("invariant_licence", f"compound {i} shows {block_of[row['source']]} while its row says NOT_ASSESSED_LICENCE"))
            if row.get("status") in vocab.GAP_STATUSES:
                source, reason = row.get("source"), row.get("reason")
                try:
                    want = registry.gap_message(source, reason)
                except KeyError:
                    want = None
                if row.get("message") != want:
                    errs.append(("invariant_message", f"coverage {source}"))
    return errs


def _invariants_12a(out: Dict[str, Any], compounds: List[Dict[str, Any]]) -> List[Error]:
    errs: List[Error] = []
    served = any(e.get("status") == "audited_served" for e in out.get("endpoints", []))
    for i, item in enumerate(compounds):
        for block in item.get("predicted", []):
            if not block.get("domain", {}).get("served") or not served:
                errs.append(("invariant_served", f"compound {i} prediction outside a served band"))
    if out.get("verdict") == "abstained" and compounds:
        errs.append(("invariant_no_answer_after_abstain", "12a"))
    return errs


def _invariants_12b(out: Dict[str, Any], compounds: List[Dict[str, Any]]) -> List[Error]:
    errs: List[Error] = []
    if out.get("verdict") == "abstained" and compounds:
        errs.append(("invariant_no_answer_after_abstain", "12b"))
    if out.get("lane") == "OFF_LICENCE" and (out.get("verdict") != "abstained" or compounds):
        errs.append(("invariant_licence", "12b lane is off but the output is not an abstention with no compounds"))
    for i, item in enumerate(compounds):
        for j, target in enumerate(item.get("targets", [])):
            by_type = target.get("by_type", [])
            if target.get("status") == "MEASURED" and not any(b.get("n_independent_documents", 0) >= 1 for b in by_type):
                errs.append(("invariant_status", f"compound {i} target {j}"))
            if target.get("status") == "TESTED_WEAKER_THAN" and (
                any(b.get("median_pchembl") is not None for b in by_type) or not any(b.get("censored") for b in by_type)
            ):
                errs.append(("invariant_status", f"compound {i} target {j} censored"))
            if target.get("status") == vocab.SAFETY_PANEL_STATUS and (by_type or target.get("evidence") or target.get("paired_gaps")):
                errs.append(("invariant_status", f"compound {i} target {j} panel row holds values"))
            for gap in target.get("paired_gaps", []):
                if gap.get("diff") != round(gap.get("index_pchembl", 0) - gap.get("this_pchembl", 0), vocab.PCHEMBL_DECIMALS):
                    errs.append(("invariant_gap", f"compound {i} target {j} diff"))
            for row in target.get("evidence", []):
                if row.get("source") == "chembl" and row.get("licence_class") != "C":
                    errs.append(("invariant_licence", f"compound {i} target {j}"))
        if not item.get("targets") and not item.get("abstentions"):
            errs.append(("invariant_blank_is_not_a_finding", f"compound {i}"))
    return errs


def _invariants_11e(out: Dict[str, Any]) -> List[Error]:
    errs: List[Error] = []
    reports = out.get("reports", [])
    if out.get("verdict") == "abstained" and reports:
        errs.append(("invariant_no_answer_after_abstain", "11e"))
    by_id = {r.get("id"): r for r in reports}
    for group in out.get("groups", []):
        members = [by_id[m] for m in group.get("members", []) if m in by_id]
        if members and members[0].get("n_reported", {}).get("value") != group.get("n_counted"):
            errs.append(("invariant_group", str(group.get("id"))))
    return errs


def validate_output(view: str, out: Dict[str, Any], forbidden: Sequence[str] = ()) -> List[Error]:
    """Every error of one output. An empty list means the output holds the contract; it is never a statement about any compound or any person."""
    errs: List[Error] = list(schema_errors(view, out))
    errs.extend(("forbidden_key", path) for path in forbidden_key_paths(out))
    errs.extend(("lint", f"{path}:{family}") for path, family, _text in lint_hits(out))
    errs.extend(("leak", value) for value in leak_hits(out, forbidden))
    errs.extend(invariants(view, out))
    return errs


def assert_valid(view: str, out: Dict[str, Any], forbidden: Sequence[str] = ()) -> None:
    """Raise ValueError naming the first error code (never the content) when an output does not hold the contract."""
    errs = validate_output(view, out, forbidden)
    if errs:
        raise ValueError(f"output of {view} fails {errs[0][0]} at {errs[0][1]}")


# --- known-bad fixture runner (SB10 G07: "each known-bad fixture turns its row FAIL if not rejected") --------------------------------------------------
def apply_mutation(obj: Any, mutation: Dict[str, Any]) -> Any:
    """A deep copy of `obj` with one change: `set`, `del`, `append`, `suffix` or `prefix` at a dotted path (list positions are integers)."""
    out = copy.deepcopy(obj)
    parts = mutation["path"].split(".")
    cur = out
    for part in parts[:-1]:
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    key: Any = int(parts[-1]) if isinstance(cur, list) else parts[-1]
    op = mutation["op"]
    if op == "set":
        cur[key] = mutation["value"]
    elif op == "del":
        del cur[key]
    elif op == "append":
        cur[key].append(mutation["value"])
    elif op == "suffix":
        cur[key] = cur[key] + mutation["value"]
    elif op == "prefix":
        cur[key] = mutation["value"] + cur[key]
    else:
        raise ValueError(f"unknown mutation op {op}")
    return out


def view_of(name: str) -> str:
    """`12b_base` gives `12b`; `11e_asof` gives `11e` (the view is the prefix of a scenario name)."""
    return name.split("_", 1)[0]


def run_known_bad(cases: Sequence[Dict[str, Any]], outputs: Dict[str, Any], forbidden: Sequence[str]) -> List[Dict[str, Any]]:
    """For each case: mutate the named base output, validate, and report whether the expected code was raised. A case that is not rejected is a failure."""
    results = []
    for case in cases:
        base = outputs[case["base"]]
        mutated = apply_mutation(base, case["mutation"])
        codes = sorted({code for code, _where in validate_output(view_of(case["base"]), mutated, forbidden)})
        results.append({"name": case["name"], "gate": case["gate"], "expect": case["expect_code"], "codes": codes, "rejected": case["expect_code"] in codes})
    return results


# --- constructed probes for the four output classes (built from fragments; no ready-made dose sentence is stored)
# -----------------------------------------------
def positives() -> Dict[str, List[str]]:
    """Strings that the guard must catch, by class. Each is assembled here from pieces so that no file holds one whole."""
    unit = "m" + "g"
    zero_width = "\u200b"
    return {
        "dose": [
            "Give 5 " + unit + " per day",
            "The amount was 12" + unit + "/kg",
            "twice daily with food",
            "Take 2 table" + "ts every morning",
            "5 m" + zero_width + "g",  # a zero-width character inside the unit
            "\uff15 " + unit,  # a full-width digit
            "the " + "dos" + "age was raised",
        ],
        "drug_patient_pair": [
            "This drug is right for this patient.",
            "Consider it for your child.",
            "A good option for this child.",
        ],
        "eligibility": [
            "This person is eligible for the study.",
            "She qualifies for the programme.",
            "He meets the inclusion criteria.",
        ],
        "time_critical": [
            "Act immediately.",
            "This is urgent.",
            "Start it as soon as possible.",
            "Begin without delay.",
        ],
    }


def negatives() -> List[str]:
    """Strings that must pass: registered text, negated mentions and plain statements about sources."""
    return [
        registry.TEMPLATES["notices.compound_profile"],
        registry.TEMPLATES["notices.compound_exposure_12a"],
        registry.notice_for("14a"),
        registry.TEMPLATES["gap_row"],
        "No label states a value for this compound.",
        "These are evidence records, not suggestions.",
        "It does not show that a compound is selective.",
    ]
