"""Plain-language message stems, `resolves_with` hints and condition phrases.

Stems come from `genoarch_schema.governance` (the SF1 section 5 texts); they are not retyped here. `resolves_with` text exists in the specs for
four codes only (IMP01 holds them); for the other codes the hint below is the wording of this package, derived from SF1 sections 4 and 5 and
not taken from any spec text (UNVERIFIED as owner-approved wording). `HINT_SOURCE` says which is which, so a reader can tell.

Nothing here echoes a value the caller supplied: a message names rules, enum values and numbers the gate computed, never a reference, id or
free text.
"""
from __future__ import annotations

import re
from typing import Iterable

from genoarch_schema.governance import GovCode, gov_code_info

# SF1 section 5 has no stem for GOV_UNKNOWN_ACTION (the reference gate returns it, the table does not list it): this sentence is this package's own.
UNKNOWN_ACTION_STEM = "This request is not one the governance gate recognises. Nothing was run."
NEEDS_HUMAN_STEM = gov_code_info(GovCode.GOV_AI_USE).message_stem  # the single stem of the needs_human row of SF1 section 5
if not NEEDS_HUMAN_STEM:  # pragma: no cover - import-time guard: IMP01 must hold the stem
    raise ImportError("genoarch_schema holds no message stem for the needs_human row")

_OWN_HINTS: dict[GovCode, str] = {
    GovCode.GOV_NO_RECORD: "create the case governance record in Step 0 (a person attests in an interactive session), or correct the record so that it loads",
    GovCode.GOV_HASH_MISMATCH: (
        "the stored record changed after it was sealed; restore the last verified version or have the case owner create a new version in Step 0"
    ),
    GovCode.GOV_NOT_ACTIVE: "a person must activate the record or create a new version in Step 0; no run is allowed while the record is not active",
    GovCode.GOV_NOT_YET_VALID: "wait until the ethics determination or consent window starts, or correct the dates in a new attested version",
    GovCode.GOV_EXPIRED: "renew the ethics determination, consent window or time limit and record a new attested version",
    GovCode.GOV_ACCESS_EXPIRED: "renew or re-record the controlled-access approval; every run stays blocked until each approval is active today",
    GovCode.GOV_USE_NOT_PERMITTED: "the case owner can enable this purpose in a new version; widening needs a fresh attestation in an interactive session",
    GovCode.GOV_DUO_NO_PERMISSION: "the use limits need a research permission term; a person must review them with the data provider",
    GovCode.GOV_DUO_NO_ANCESTRY: "the use limits exclude ancestry research; leave ancestry stratification off for this case",
    GovCode.GOV_DUO_NO_METHODS: "the use limits exclude methods development; leave it off for this case",
    GovCode.GOV_DUO_GENETIC_ONLY: "the use limits cover genetic studies only; add genotype data or use another case",
    GovCode.GOV_DUO_NONCOMMERCIAL: "this operator is commercial or charges; run on a non-commercial, non-charging deployment or ask the data provider",
    GovCode.GOV_DUO_NONPROFIT: "the use sector is commercial but the use limits allow not-for-profit use only",
    GovCode.GOV_DUO_IRB: "record an ethics approval reference in a new attested version, or have a person review the exemption",
    GovCode.GOV_DUO_PARTY: "the person, project or institution must be on the approved list; ask the case owner to update the use limits",
    GovCode.GOV_DUO_REGION: "process in an approved region, or ask the case owner to update the approved regions",
    GovCode.GOV_LICENCE_CLASS_C: "the case owner can opt in to share-alike evidence in a new version; results then carry a share-alike licence",
    GovCode.GOV_LICENCE_MODE: "set the case licence mode to academic_nc or byo in a new version, or skip this source",
    GovCode.GOV_LICENCE_NONCOMMERCIAL: "this source bars commercial use; skip it, or run on a non-commercial, non-charging deployment",
    GovCode.GOV_LICENCE_UNKNOWN: "the licence class of the source is not known to the gate; correct the licence register entry before use",
    GovCode.GOV_ATTESTATION_REQUIRED: "a person must attest in an interactive session; a script or a key cannot attest",
    GovCode.GOV_CONSENT: "the consent element or ethics decision does not allow onward sharing; do not export, or record a new decision",
    GovCode.GOV_SHARING_LEVEL: "export at or below the sharing level the case allows, or have the case owner raise it with a fresh attestation",
    GovCode.GOV_CONTROLLED_ACCESS: "keep the data local; controlled-access data are never sent out or exported by this platform",
    GovCode.GOV_CLASS_DOWNGRADE: "lowering the data class needs a fresh attestation from a person in an interactive session",
    GovCode.GOV_DUO_DISEASE: "a person must confirm that the case's disease matches the permitted disease, or record the matching disease id",
    GovCode.GOV_DUO_AMBIGUOUS: "a person must read the use limits and decide whether ancestry stratification is permitted",
    GovCode.GOV_DUO_SECTOR: "a person must record the use sector in a new attested version",
    GovCode.GOV_DUO_TIME_LIMIT: "a person must record the end date of the time limit in a new attested version",
    GovCode.GOV_DUO_RESEARCH_TYPE: "a person must read the research-type restriction and decide",
    GovCode.GOV_DUO_UNMAPPED: "a person must read this use-limit term (or release); the gate table does not cover it",
    GovCode.GOV_AI_USE: "a person must confirm that the data access approval permits AI use",
    GovCode.GOV_LICENCE_ACCEPTANCE: "a person must read and accept the terms of the source in an interactive session",
    GovCode.GOV_UNKNOWN_ACTION: "check the request: the action or a context field is not one the gate defines",
    GovCode.GOV_MODEL_BLOCKED: "leave generative models off for this case, or ask the case owner to enable that kind of model in a new attested version",
}
_MISSING_HINTS = sorted(code.value for code in GovCode if not gov_code_info(code).resolves_with and code not in _OWN_HINTS)
if _MISSING_HINTS:  # pragma: no cover - import-time guard: every code the gate can return needs a hint
    raise ImportError("no resolves_with hint for: " + ", ".join(_MISSING_HINTS))

SOURCE_SPEC = "genoarch_schema (SF6 placement examples, via IMP01)"
SOURCE_OWN = "genoarch_gov own wording (UNVERIFIED as owner-approved)"


def hint_for(code: GovCode) -> str:
    """The `resolves_with` text for a code: the spec text IMP01 holds, else this package's own wording."""
    spec_text = gov_code_info(code).resolves_with
    return spec_text if spec_text else _OWN_HINTS[code]


HINT_SOURCE: dict[GovCode, str] = {code: (SOURCE_SPEC if gov_code_info(code).resolves_with else SOURCE_OWN) for code in GovCode}


def stem_for(code: GovCode) -> str:
    """The SF1 section 5 stem of the code's group, or this package's own sentence for the one code the table does not list."""
    return gov_code_info(code).message_stem or UNKNOWN_ACTION_STEM


def sentence(reason: str) -> str:
    """A reason as one sentence for a person: underscores read as spaces, first letter capitalised, one closing full stop."""
    text = reason.strip().replace("_", " ")
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text.endswith(".") else text + "."


_CONDITION_PHRASES: dict[str, str] = {
    "obligation:publication_required": "publication required",
    "obligation:collaboration_required": "collaboration required",
    "obligation:return_derived_data": "derived data must be returned",
    "audit_rows_hold_no_case_content": "audit rows hold no case content",
    "attribution_string_required": "attribution string required",
    "licence_taint:share_alike": "share-alike licence taint",
    "request_scoped_only": "use within the request only",
    "never_persist": "never stored",
    "new_record_version": "a new record version is required",
    "schema_revalidate": "the new version must pass schema validation",
    "narrowing_takes_effect_immediately": "narrowing takes effect immediately",
}
_PREFIX_PHRASES: tuple[tuple[str, str], ...] = (
    ("obligation:publication_moratorium_until=", "publication moratorium until "),
    ("limits_tighten_to_", "limits tighten to class "),
    ("widened:", "widened: "),
)
_SAFE_TAG = re.compile(r"^[A-Za-z0-9_:=,.-]{1,120}\Z")


def describe_condition(tag: str) -> str:
    """A condition tag in plain words. A tag the table does not know is returned as it is (tags are closed tokens, never free text)."""
    if tag in _CONDITION_PHRASES:
        return _CONDITION_PHRASES[tag]
    if tag.startswith("purge_after_days=") and tag[len("purge_after_days="):].isdigit():
        return "purge after " + tag[len("purge_after_days="):] + " days"
    for prefix, phrase in _PREFIX_PHRASES:
        if tag.startswith(prefix):
            return phrase + tag[len(prefix):]
    return tag if _SAFE_TAG.match(tag) else "condition"


def describe_conditions(tags: Iterable[str]) -> str:
    return "; ".join(describe_condition(tag) for tag in tags)
