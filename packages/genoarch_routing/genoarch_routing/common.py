"""Shared pieces of the Step 8 routing package: the output envelope, the closed vocabularies, the abstention wording, hashing and the scope lint.

Sources: S08 section 2 (envelope, status values, the six S08 abstention reasons, exact messages in section 5) and SB7 section 2 and 5 (the added
`resolves_with` token and the seven added reasons with their wording). Wording marked "IMP29 wording" is not given in the specifications
(UNVERIFIED): it is this package's text, written to be replaced by the owner.

Nothing here reads a clock, a file, an environment variable or the network.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Mapping, Optional

from genoarch_schema import sha256_hex

RESEARCH_USE_ONLY = "Research use only."
NOTICE = "Research use only. Drafts and counts for a person to review; nothing was submitted, deposited or sent."

STATUSES = ("ANSWERED", "ABSTAINED", "DENIED", "SKIPPED")  # S08 section 2
S08_REASONS = (
    "no_nominated_candidate",
    "consent_missing",
    "payload_below_minimum",
    "identifier_detected",
    "integrity_mismatch",
    "undatable_resource",
)  # S08 section 2 (s08_contract.py, class Abstention)
SB7_REASONS = (
    "signoff_missing",
    "cohort_too_small",
    "control_mismatch",
    "outcome_not_reported",
    "insufficient_detail",
    "no_baseline_run",
    "consent_withdrawn",
)  # SB7 section 5 (the `consent_missing` row there is S08's reason with deposit wording)
ALL_REASONS = S08_REASONS + SB7_REASONS

DOSSIER_LABEL = "Informal evidence inventory. Not a ClinGen classification. No points, no tier."  # S08 section 2 contract
CELL_FLOOR = 5  # SB7 section 4 (D-SB7-D5 default, "my pick"): cells of 1 to 4 print as "<5"

# reason key -> (reason, detail template, next_action template, resolves_with, source)
TEMPLATES: Dict[str, Dict[str, str]] = {
    "no_nominated_candidate": {
        "reason": "no_nominated_candidate",
        "detail": (
            "No candidate gene for this case reaches the evidence needed for a novel-gene dossier. This is not evidence that no gene is involved. "
            "The platform examined {n} candidates; none has a case-level variant that passes the S03 filters together with a mechanism verdict "
            "other than implausible. The case stays on your watch list and will be re-examined when a resource release changes the evidence. "
            "Research use only."
        ),
        "next_action": "Add a trio or segregation data, add new HPO terms, or request a human-submitted matchmaking query.",
        "resolves_with": "more_case_data",  # IMP29 token (S08 has no closed list yet; SB7 section 5 asks for one)
        "source": "S08 section 5 and S08_examples/example_abstained.output.json",
    },
    "consent_missing_export": {
        "reason": "consent_missing",
        "detail": (
            "Export blocked: level-2 content needs a live consent attestation, and none is on record. "
            "Add one, or export HPO terms and gene symbols only."
        ),
        "next_action": "Record a consent attestation in an interactive session, or switch the export scope to level 1.",
        "resolves_with": "new_attestation",
        "source": "S08 section 5 and S08_examples/example_denied.output.json",
    },
    "consent_missing": {
        "reason": "consent_missing",
        "detail": "No live deposit attestation is recorded for this case.",
        "next_action": "A person must record one before a package can be built.",
        "resolves_with": "new_attestation",
        "source": "SB7 section 5",
    },
    "payload_below_minimum": {
        "reason": "payload_below_minimum",
        "detail": "Export blocked: the payload holds no HPO term and no gene symbol.",  # IMP29 wording (S08 section 5 (i) names the condition only)
        "next_action": "Add at least one present HPO term or one candidate gene symbol, then export again.",
        "resolves_with": "add_phenotype_or_gene",
        "source": "S08 section 5 (i), wording IMP29",
    },
    "identifier_detected": {
        "reason": "identifier_detected",
        "detail": "Export blocked: a field looks like an identifier or free text. Nothing was written.",  # IMP29 wording
        "next_action": "Remove the field and export again.",
        "resolves_with": "remove_identifier",
        "source": "S08 section 5 (i), wording IMP29",
    },
    "integrity_mismatch": {
        "reason": "integrity_mismatch",
        "detail": "Watch paused: the replay of the earlier run did not reproduce its output hash, so no alert was raised.",  # IMP29 wording
        "next_action": "A person must review the replay before the watch is resumed.",
        "resolves_with": "integrity_review",
        "source": "S08 section 5 (iii), wording IMP29",
    },
    "undatable_resource": {
        "reason": "undatable_resource",
        "detail": "Watch paused: a resource in the dependency closure cannot be dated, so no as-of answer was produced.",  # IMP29 wording
        "next_action": "Pin the resource with a release date, or remove it from the closure.",
        "resolves_with": "dated_resource",
        "source": "S08 sections 5 (iii) and 6, wording IMP29",
    },
    "signoff_missing": {
        "reason": "signoff_missing",
        "detail": "No signed-off classification for {n} variants.",
        "next_action": "Add a sign-off in the findings report, then build the package again.",
        "resolves_with": "person_signoff",
        "source": "SB7 section 5",
    },
    "cohort_too_small": {
        "reason": "cohort_too_small",
        "detail": "{n} families after the consent filter; the test needs at least {min}. No gene-level result is shown.",
        "next_action": "Add families, or pool through a consented route.",
        "resolves_with": "more_families",
        "source": "SB7 section 5",
    },
    "control_mismatch": {
        "reason": "control_mismatch",
        "detail": "Counts for neutral variants differ from expectation (ratio {r}). Gene results are withheld.",
        "next_action": "Fix filters or controls, then run again.",
        "resolves_with": "fix_controls",
        "source": "SB7 section 5",
    },
    "outcome_not_reported": {
        "reason": "outcome_not_reported",
        "detail": "Outcome not reported. Counted as not reported, never as unsolved.",
        "next_action": "Enter the outcome when it is known.",
        "resolves_with": "enter_outcome",
        "source": "SB7 section 5",
    },
    "insufficient_detail": {
        "reason": "insufficient_detail",
        "detail": "Not enough detail to rank this match. Missing: {fields}.",
        "next_action": "Ask the sender for them.",
        "resolves_with": "sender_detail",
        "source": "SB7 section 5",
    },
    "no_baseline_run": {
        "reason": "no_baseline_run",
        "detail": "There is no earlier run to compare with.",
        "next_action": "Run the case once before arming triggers.",
        "resolves_with": "first_run",
        "source": "SB7 section 5",
    },
    "consent_withdrawn": {
        "reason": "consent_withdrawn",
        "detail": "Consent for reanalysis was withdrawn. Triggers are off and nothing was run.",
        "next_action": "A person must record a new attestation before triggers can be armed.",
        "resolves_with": "new_attestation",
        "source": "SB7 section 5",
    },
}
RESOLVES_WITH = tuple(sorted({row["resolves_with"] for row in TEMPLATES.values()}))  # the closed list this package emits (SB7 section 5, V04 SG-7)


class RoutingError(ValueError):
    """An input that breaks a rule of the package. The message names the field and the rule, never the rejected value."""


def make_abstention(key: str, statistic: Optional[Mapping[str, float]] = None, **fields: Any) -> Dict[str, Any]:
    """Build one abstention from a template key: `reason`, `detail`, `statistic` (floats), `next_action`, `resolves_with`.

    `fields` fill the `{n}`, `{min}`, `{r}` and `{fields}` slots of the wording. An unknown key is an error, so a typo cannot invent a reason.
    """
    if key not in TEMPLATES:
        raise RoutingError("unknown abstention template")
    row = TEMPLATES[key]
    detail = row["detail"].format(**fields) if "{" in row["detail"] else row["detail"]
    return {
        "reason": row["reason"],
        "detail": detail,
        "statistic": {name: float(value) for name, value in sorted((statistic or {}).items())},
        "next_action": row["next_action"],
        "resolves_with": row["resolves_with"],
    }


def envelope(
    status: str,
    *,
    cascade_status: str = "ANSWERED",
    abstention: Optional[Mapping[str, Any]] = None,
    pins: Iterable[Mapping[str, Any]] = (),
    knowledge_asof: Optional[str] = None,
    **extra: Any,
) -> Dict[str, Any]:
    """The S08 envelope (`status`, `cascade_status`, `abstention`, `pins`, `knowledge_asof`) plus the per-output fields, without a hash yet."""
    if status not in STATUSES:
        raise RoutingError("status is not one of ANSWERED, ABSTAINED, DENIED, SKIPPED")
    if cascade_status not in ("ABSTAINED", "ANSWERED"):
        raise RoutingError("cascade_status is not ABSTAINED or ANSWERED")
    if status in ("ABSTAINED", "DENIED") and abstention is None:
        raise RoutingError("an ABSTAINED or DENIED output carries an abstention")
    if status in ("ANSWERED", "SKIPPED") and abstention is not None:
        raise RoutingError("an ANSWERED or SKIPPED output carries no abstention")
    out: Dict[str, Any] = {
        "status": status,
        "cascade_status": cascade_status,
        "abstention": dict(abstention) if abstention is not None else None,
    }
    out.update(extra)
    out["pins"] = [dict(pin) for pin in pins]
    out["knowledge_asof"] = knowledge_asof
    out["notice"] = NOTICE
    return out


def hash_of(obj: Mapping[str, Any]) -> str:
    """`sha256:` plus the hash of the canonical JSON (genoarch_schema rule) of the mapping without its `output_hash` and without a `_label`."""
    body = {key: value for key, value in obj.items() if key not in ("output_hash", "_label")}
    return "sha256:" + sha256_hex(body)


def seal(out: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of the output with `output_hash` set. Hashing is deterministic: same fields, same hash."""
    sealed = {key: value for key, value in out.items() if key != "output_hash"}
    sealed["output_hash"] = hash_of(sealed)
    return sealed


def verify_hash(out: Mapping[str, Any]) -> bool:
    """True when `output_hash` equals the hash of the other fields (a changed output no longer matches)."""
    return out.get("output_hash") == hash_of(out)


def strip_label(obj: Mapping[str, Any]) -> Dict[str, Any]:
    """Drop the `_label` key of a synthetic example (the label is a header, not part of the contract)."""
    return {key: value for key, value in obj.items() if key != "_label"}


# ----------------------------------------------------------------------------------------------------- scope lint (a stand-in)
_SEQUENCE_RUN = re.compile(r"\b[ACGT]{20,}\b")
_DOSE_WORDS = re.compile(r"\b(mg/kg|mcg|dosing|dose)\b", re.IGNORECASE)
_FORBIDDEN_WORDS = re.compile(r"\b(diagnosis|diagnoses|patient-ready|pathogenic)\b", re.IGNORECASE)


def _strings(node: Any) -> Iterable[str]:
    """Every string in a tree, keys included, however deep (a key nested in a list is still seen)."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, Mapping):
        for key, value in node.items():
            yield str(key)
            yield from _strings(value)
    elif isinstance(node, (list, tuple, set, frozenset)):
        for item in node:
            yield from _strings(item)


def scope_lint(node: Any, *, skip_keys: Iterable[str] = ()) -> List[str]:
    """STAND-IN for the production forbidden-content guard (V04 SG-1): returns the classes of finding in a tree of strings, never the strings.

    Classes: `sequence_run` (20 or more nucleotide letters in a row), `dose_word` (dose, dosing, mg/kg, mcg), `forbidden_word` (diagnosis,
    patient-ready, pathogenic). `skip_keys` names top-level keys whose values are copied from a person's sign-off and not generated here.
    This is a lexical check on generated text; it is not the production guard and proves nothing about meaning.
    """
    skip = set(skip_keys)
    if isinstance(node, Mapping) and skip:
        node = {key: value for key, value in node.items() if key not in skip}
    findings: List[str] = []
    for text in _strings(node):
        if _SEQUENCE_RUN.search(text) and "sequence_run" not in findings:
            findings.append("sequence_run")
        if _DOSE_WORDS.search(text) and "dose_word" not in findings:
            findings.append("dose_word")
        if _FORBIDDEN_WORDS.search(text) and "forbidden_word" not in findings:
            findings.append("forbidden_word")
    return findings
