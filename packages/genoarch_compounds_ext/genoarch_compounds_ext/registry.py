"""Fixed-string registry with digests for 12a, 12b and 14a (SB10-01), and the proposed A10 stage entries (SB10-01, S11 B1).

Every sentence that reaches a reader comes from this registry or from a join of values into one of its templates; nothing else writes prose. The strings
marked SPEC are copied from the spec text (SB10 section 5, S11 section 5) or from the SB10 example file `sb10_templates.json` (its own label says the real
strings belong to the registry of SB10-01, which this module is); strings marked PROPOSED are written for this build because the spec names the code but not
the wording. PROPOSED strings stay UNVERIFIED until the wording review of SB10-D9 (counsel and a patient-advocate reader).

The A10 entries are data rows, never registered here: the A10 registry is a shared file, so the change is written to `docs/impl/IMP69/PATCH_NOTES.md`.
"""

import hashlib
import string
from typing import Any, Dict, List, Optional, Tuple

from genoarch_compounds import templates as base_templates

from . import vocab
from .defaults import DEFAULTS, Settings, require_built

SPEC = "SPEC"
PROPOSED = "PROPOSED"

# (text, provenance). Keys follow the sections of `sb10_templates.json` (notices., messages., statements., gap_row, gap_sources.,
# gap_reasons., direction_text.).
_ENTRIES: Dict[str, Tuple[str, str]] = {
    "notices.compound_profile": (
        "Research use only; not a treatment recommendation. These are evidence records, not suggestions. "
        "A blank means nothing was found in the sources listed; it does not show that a compound is selective.",
        SPEC,
    ),
    "notices.compound_exposure_12a": (
        "Research use only; not a treatment recommendation. These are calculated or predicted values, labelled as such; "
        "they are not measurements and not suggestions.",
        SPEC,
    ),
    # S14's own string, kept unchanged; its source (the S14 spec) was not re-read here, so the text is the copy in sb10_templates.json (UNVERIFIED)
    "notices.s14": (
        "Research use only; not medical advice. A flag is a reason to look closer, not a prediction of harm to anyone. "
        "Finding no flag means nothing was found in the sources listed under coverage; it does not show safety. "
        "Spontaneous-report counts are not rates and do not show cause.",
        SPEC,
    ),
    "notices.compound_exposure_14a_addendum": (
        "Exposure statements come from labels, measured values or models. They do not show benefit or safety in any person, "
        "and not stated does not mean a compound cannot reach the tissue.",
        SPEC,
    ),
    "messages.NO_MEASURED_PROFILE": (
        "No measured activity of {compound} against a protein other than {symbol} was found in {sources} as of {date}. "
        "This does not show that it binds nothing else or that it is selective. Research use only.",
        SPEC,
    ),
    "messages.NOT_ASSESSED_LICENCE": (
        "Not assessed: ChEMBL-derived rows. The share-alike panel is off. This is a gap in what was checked, not a finding.",
        SPEC,
    ),
    "messages.ADMET_OUT_OF_DOMAIN": (
        "{compound} was not assessed for {endpoint}: its closest training compound has similarity {sim}, and for that range the audit {reason}. "
        "A number would be a guess. Research use only.",
        SPEC,
    ),
    "messages.ADMET_ENDPOINT_NOT_AUDITED": (
        "No predicted {endpoint} is shown: the model has not passed this platform's audit on unseen compounds ({status}). "
        "Label and measured sources come first. Research use only.",
        SPEC,
    ),
    "statements.FEWER_THAN_THREE": (
        "Fewer than three {items} were found. They are shown as records. They are not a ranking and not a treatment recommendation.",
        SPEC,
    ),
    "gap_row": ("Not assessed: {source}. {reason}. This is a gap in what was checked, not a finding.", SPEC),
    "gap_sources.label_pk": ("US label pharmacokinetics text", SPEC),
    "gap_sources.measured_exposure": ("ChEMBL measured exposure rows", SPEC),
    "gap_sources.calculated_properties": ("ChEMBL calculated properties", SPEC),
    "gap_sources.predicted_bbb": ("predicted blood-brain barrier class", SPEC),
    "gap_reasons.no_us_label": ("No US label was found for this compound", SPEC),
    "gap_reasons.no_historical_release": ("No version dated at or before the chosen date is available", SPEC),
    "gap_reasons.share_alike_panel_off": ("The share-alike panel is off", SPEC),
    "gap_reasons.no_measured_row": ("No measured brain-exposure row was found", SPEC),
    "gap_reasons.endpoint_not_audited": ("The model has not passed the platform audit", SPEC),
    "gap_reasons.out_of_domain": ("The compound is too far from the audited training range", SPEC),
    "gap_reasons.tissue_not_supported": ("Only brain is supported in this version", SPEC),
    "gap_reasons.lane_off": ("The prediction lane is off", SPEC),
    "gap_reasons.labels_disagree": ("US labels disagree on whether this compound reaches the brain", PROPOSED),
    "gap_reasons.lane_error": ("A source could not be read, which is not the same as nothing being found", PROPOSED),
    "direction_text.reach_stated": ("A US label states that this compound reaches the brain or cerebrospinal fluid.", SPEC),
    "direction_text.limited_stated": ("A US label states limited entry of this compound into the brain.", SPEC),
    "direction_text.mixed_stated": ("US labels disagree on whether this compound reaches the brain.", SPEC),
    "direction_text.measured_unclassified": ("A measured brain-exposure value exists in ChEMBL; this platform does not classify it.", SPEC),
    "direction_text.predicted_reach": ("A model predicts brain entry for this compound. This is a prediction, not a measurement.", SPEC),
    "direction_text.predicted_limited": ("A model predicts limited brain entry for this compound. This is a prediction, not a measurement.", SPEC),
    "direction_text.not_stated": ("No source checked states whether this compound reaches the brain.", SPEC),
    # 12b safety panel (SB10-13; R2 lane): the spec names the status and not the wording
    "panel.note": (
        "Rows marked not measured in sources come from a curated panel list. They mean that no measurement was found in the sources listed, "
        "not that a compound was tested and not that it is free of an interaction.",
        PROPOSED,
    ),
    "panel.link_out": ("Link-out only: this source is not read by the platform. Read its own terms before using it.", PROPOSED),
    # lay view of 14a (SB10 G11): fixed fragments only
    "lay.exposure_line": ("{compound}: {direction_text}", PROPOSED),
    # never-imply items 1 to 9 (SB10 section 5; sb10_templates.json never_imply). Documentation for the lint of rendered text; never rendered.
    "never_imply.1": ("No flag means the compound is safe or cleared.", SPEC),
    "never_imply.2": ("A flag predicts harm to a patient or tells anyone to do or avoid anything.", SPEC),
    "never_imply.3": ("Report counts are incidence, risk, cause or severity.", SPEC),
    "never_imply.4": ("One subject is safer than another, or any composite number.", SPEC),
    "never_imply.5": ("A population finding is the chance for this subject.", SPEC),
    "never_imply.6": ("A one-direction flag concerns the other direction.", SPEC),
    "never_imply.7": ("Not assessed means no liability.", SPEC),
    "never_imply.8": ("A label or measured statement about a tissue shows that the compound works there or is safe.", SPEC),
    "never_imply.9": ("Not stated means the compound cannot reach the tissue.", SPEC),
}

TEMPLATES: Dict[str, str] = {key: value[0] for key, value in _ENTRIES.items()}
PROVENANCE: Dict[str, str] = {key: value[1] for key, value in _ENTRIES.items()}
NEVER_IMPLY_KEYS = tuple(f"never_imply.{n}" for n in range(1, vocab.NEVER_IMPLY_COUNT + 1))
DOCUMENTATION_ONLY = frozenset(NEVER_IMPLY_KEYS)  # listed for the lint of rendered text; the scope scan reads them as statements to avoid, never as output


def digest(text: str) -> str:
    """SHA-256 of one template, UTF-8 (the function of `genoarch_compounds.templates`, imported)."""
    return base_templates.digest(text)


def template_digests() -> Dict[str, str]:
    """The digest of every registered template, by key, in key order."""
    return {key: digest(TEMPLATES[key]) for key in sorted(TEMPLATES)}


def registry_digest() -> str:
    """One digest over the whole registry (sorted keys), for the golden file and the tests."""
    return digest("\n".join(f"{key}\t{TEMPLATES[key]}" for key in sorted(TEMPLATES)))


def placeholders(key: str) -> List[str]:
    """The placeholder names of a template, in order of first appearance."""
    names: List[str] = []
    for _text, field, _spec, _conv in string.Formatter().parse(TEMPLATES[key]):
        if field and field not in names:
            names.append(field)
    return names


def render(key: str, **values: object) -> str:
    """Fill a registered template. Every placeholder must be given and no extra value may be passed, so a typo cannot pass silently."""
    if key not in TEMPLATES:
        raise KeyError(f"unregistered template {key}")
    wanted = placeholders(key)
    if sorted(values) != sorted(wanted):
        raise ValueError(f"template {key} needs exactly {wanted}")
    return TEMPLATES[key].format(**values)


def gap_message(source: str, reason: str) -> str:
    """The fixed gap sentence of a coverage row: source and reason words come from the closed tables only (SB10 section 5)."""
    return render("gap_row", source=TEMPLATES[f"gap_sources.{source}"], reason=TEMPLATES[f"gap_reasons.{reason}"])


def notice_for(view: str) -> str:
    """The registered notice of a view: `12b`, `12a` or `14a` (14a is S14's string unchanged plus one sentence, SB10 section 5)."""
    if view == "12b":
        return TEMPLATES["notices.compound_profile"]
    if view == "12a":
        return TEMPLATES["notices.compound_exposure_12a"]
    if view == "14a":
        return TEMPLATES["notices.s14"] + " " + TEMPLATES["notices.compound_exposure_14a_addendum"]
    raise KeyError(view)


def message_matches(message: str, code: str) -> bool:
    """True when `message` is the registered message of `code` with its placeholders filled by any text (a reworded message fails)."""
    key = f"messages.{code}"
    if key not in TEMPLATES:
        return False
    import re

    pieces = [re.escape(text) + ("(.+?)" if field else "") for text, field, _spec, _conv in string.Formatter().parse(TEMPLATES[key])]
    return re.fullmatch("".join(pieces), message, re.S) is not None


def statement(items: str) -> Dict[str, str]:
    """The fixed statement for one or two listed rows (SB10 section 5): `items` is `reports` or `compounds`."""
    return {"code": "FEWER_THAN_THREE", "text": render("statements.FEWER_THAN_THREE", items=items)}


def abstention12(code: str, scope: str, **values: object) -> Dict[str, Any]:
    """An S12-shaped abstention (`code`, `scope`, `message`, `resolves_with: [{action}]`) from the registry (SB10 section 2 and 5)."""
    if code not in vocab.CODES_12:
        raise KeyError(code)
    return {
        "code": code,
        "scope": scope,
        "message": render(f"messages.{code}", **values) if placeholders(f"messages.{code}") else TEMPLATES[f"messages.{code}"],
        "resolves_with": [{"action": kind} for kind in vocab.RESOLVES_WITH_12[code]],
    }


# --- proposed A10 stage entries (SB10-01, S11 B1). Data rows, never registered by this package. -----------------------------------------------------
DROPPED_RESOURCES = {vocab.STAGE_S11_A10: ("ctgov",)}  # S11 B1: "drop its ctgov resource"; the Step 15 trial lane owns trial retrieval (S11 section 1)


def a10_stage_entries(prices: Optional[Dict[str, str]] = None, settings: Settings = DEFAULTS) -> List[Dict[str, Any]]:
    """The proposed A10 registry rows for stage 11 and the three SB10 stages. They stay proposals: owner decisions SB10-D8 and D53 (A10 contract changes).

    Stage 11 keeps A10's name and price (3 credits per gene, A10 stage table row 11) and loses `ctgov`. The prices of the three SB10 stages are the spec's own
    picks (SB10-D8): 11e and 12b free, 14a inside S14's two credits per compound with the prediction lane one more, 12a one per compound.
    Resource ids other than those A10 already uses are UNVERIFIED spellings.
    """
    require_built(settings)
    cost = {
        vocab.STAGE_REPORTS: "free (inside S11's 3 credits per gene)",
        vocab.STAGE_PROFILE: "free",
        vocab.STAGE_EXPOSURE: "14a inside S14's 2 credits per compound, prediction lane +1; 12a 1 credit per compound",
    }
    if prices:
        cost.update(prices)
    return [
        {
            "stage": vocab.STAGE_S11_A10,
            "tier": "t1_cpu",
            "resources": ["open_targets", "chembl", "bindingdb", "drugs_fda"],
            "optional_resources": ["pubchem"],
            "dropped_resources": list(DROPPED_RESOURCES[vocab.STAGE_S11_A10]),
            "cost": "3 credits / gene",
            "status": "PROPOSED",
            "decision": "S11-B1; A10 change, owner sign-off",
        },
        {
            "stage": vocab.STAGE_REPORTS,
            "tier": "t1_cpu",
            "resources": ["europe_pmc", "pubmed", "crossref"],
            "optional_resources": [],
            "dropped_resources": [],
            "cost": cost[vocab.STAGE_REPORTS],
            "status": "PROPOSED",
            "decision": "SB10-D8",
        },
        {
            "stage": vocab.STAGE_PROFILE,
            "tier": "t1_cpu",
            "resources": ["chembl"],
            "optional_resources": [],
            "dropped_resources": [],
            "cost": cost[vocab.STAGE_PROFILE],
            "status": "PROPOSED",
            "decision": "SB10-D8",
        },
        {
            "stage": vocab.STAGE_EXPOSURE,
            "tier": "t1_cpu",
            "resources": ["openfda_label", "chembl"],
            "optional_resources": ["admet_model"],
            "dropped_resources": [],
            "cost": cost[vocab.STAGE_EXPOSURE],
            "status": "PROPOSED",
            "decision": "SB10-D8",
        },
    ]


def sha256_text(text: str) -> str:
    """SHA-256 of a text (the digest of a query or of a lay line)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
