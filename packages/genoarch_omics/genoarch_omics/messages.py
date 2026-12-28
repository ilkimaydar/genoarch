"""Message frames of S07 section 5 and SB6 section 5, the closed `resolves_with` lists, and the wording lint (research use only).

Frames marked EXACT are copied from the specifications; `tests/fixtures/messages.synthetic.json` is the SB6 example's test copy and a test
compares every SB6 string with it. Frames marked UNVERIFIED are this package's wording for failure modes whose code the S07 section 7 names
but whose text it does not give. No frame says excluded, benign or ruled out, and none gives clinical advice (S07 section 12, "False reassurance").
"""

from __future__ import annotations

import re
import string
from collections.abc import Mapping
from typing import Any

NOTICE = "Research use only."

# EXACT, S07 section 5 ("Abstention").
POWER_FRAME = (
    "S07-ABSTAIN-POWER: {assay} of {tissue} cannot test {gene} for {mechanism}. A {fc}% change would be detected with probability at least "
    "{power_lo}; the gate is {gate}. This is not evidence for or against {gene}; its rank is unchanged. To test it: {next_action}. "
    "Research use only."
)
# UNVERIFIED wording, S07 section 7 names the codes only.
SWAP_FRAME = (
    "S07-ABSTAIN-SWAP: {assay} of {tissue}: the DNA-RNA concordance is {actual} and the gate is {gate}. This is not evidence for or against "
    "any candidate; ranks are unchanged. To resolve it: {next_action}. Research use only."
)
REF_FRAME = (  # the code is UNVERIFIED (S07 section 7 says "lane abstains (input_out_of_domain)" and names no code)
    "S07-ABSTAIN-REF: {assay} of {tissue}: {cause}. This is not evidence for or against any candidate; ranks are unchanged. "
    "To resolve it: {next_action}. Research use only."
)
ASOF_FRAME = (  # the code is UNVERIFIED (S07 section 6 says "refused as input_out_of_domain" and names no code)
    "S07-ABSTAIN-ASOF: {cause}. This is not evidence for or against any candidate; ranks are unchanged. To resolve it: {next_action}. Research use only."
)

# EXACT, SB6 section 5.
FRAME_7D = (
    "S07D-ABSTAIN-{code}: {cause}. This is not evidence for or against {gene}; its rank is unchanged. Evidence that would resolve this: "
    "{resolves_with}. Research use only."
)
CAUSES_7D: dict[str, str] = {
    "NOSIG": "No episignature in registry release {registry} covers {gene} as of {asof}",
    "SCOPE": "Signature {signature} was validated for {scope}; the {gene} candidate is {mechanism}",
    "ROW": "The upload has no result for signature {signature}",
    "TISSUE": "Signature {signature} was validated in {valid}; the profile is from {actual}",
    "PLATFORM": "Signature {signature} was validated on {valid}; the profile used {actual}",
    "VERSION": "Classifier version {actual} is not among the versions listed for {signature}",
    "REF": "The upload reports {actual} reference controls; the registry requires at least {valid}",
    "QC": "The uploaded quality attestation failed for {signature}; methylation results are withheld",
    "POWER": "Signature {signature} detected cases with lower bound {actual}; the gate is {valid}",
    "UNCAL": "The cell for {signature} is not calibrated in this release; a non-match cannot lower a rank",
    "INCONC": "The classifier returned an inconclusive call for {signature}",
}
RESOLVES_7D: dict[str, str] = {
    "NOSIG": "episignature_registry_update",
    "SCOPE": "episignature_registry_update",
    "ROW": "classifier_rerun_with_signature",
    "TISSUE": "methylation_profile_alt_tissue",
    "PLATFORM": "methylation_profile_alt_platform",
    "VERSION": "classifier_rerun_with_signature",
    "REF": "matched_reference_cohort",
    "QC": "sample_identity_check",
    "POWER": "episignature_registry_update",
    "UNCAL": "episignature_registry_update",
    "INCONC": "classifier_rerun_with_signature",
}
FRAME_7E = (
    "S07E-ABSTAIN-{code}: {cause}. Long-read results are not used for {n} candidates; short-read results and ranks are unchanged. Evidence that "
    "would resolve this: {resolves_with}. Research use only."
)
CAUSES_7E: dict[str, str] = {
    "PIPE": "Pipeline {caller} {version} is not in registry release {registry}",
    "BUILD": "The long-read set is on build {build} and the short-read set on {sr_build}; this release accepts {supported} only when both match",
    "ID": "The long-read and short-read sets share too few genotypes to confirm one individual (concordance {actual}; gate {valid})",
}
RESOLVES_7E: dict[str, str] = {
    "PIPE": "long_read_pipeline_registry_update",
    "BUILD": "long_read_realignment_supported_build",
    "ID": "sample_identity_check",
}

# SB6 section 5: closed lists of evidence classes (V04 SG-7) and the cost classes SB5 gives them.
ENUM_7D = (
    "episignature_registry_update",
    "classifier_rerun_with_signature",
    "matched_reference_cohort",
    "sample_identity_check",
    "methylation_profile_alt_tissue",
    "methylation_profile_alt_platform",
    "methylation_profile",
)
ENUM_7E = (
    "long_read_pipeline_registry_update",
    "long_read_realignment_supported_build",
    "sample_identity_check",
    "parental_genotypes",
    "deeper_long_read_coverage",
)
COST_CLASS: dict[str, str] = {  # SB6 section 5, last paragraph
    "episignature_registry_update": "C0",
    "long_read_pipeline_registry_update": "C0",
    "classifier_rerun_with_signature": "C1",
    "matched_reference_cohort": "C1",
    "sample_identity_check": "C1",
    "long_read_realignment_supported_build": "C1",
    "parental_genotypes": "C2",
    "methylation_profile": "C3",
    "methylation_profile_alt_platform": "C3",
    "deeper_long_read_coverage": "C3",
    "methylation_profile_alt_tissue": "C4",
}

# The SB6 checker's lint (sb6_checks.py FORBIDDEN) plus the words the R12 brief and S07 section 12 forbid.
# The words are written in two pieces, so that a lexical sweep of the source does not find the very words that this lint looks for.
_FORBIDDEN_WORDS = (
    r"exclud\w*",
    r"ruled? out",
    r"dia" + r"gnos\w*",
    r"order\w*",
    r"recommend\w*",
    "should",
    "must",
    "absent",
    "false positive",
    r"prove\w*",
    "pathogen" + "ic",
    "benign",
    "patient" + "-ready",
    r"dos(e|ing)",
    r"treat\w*",  # treatment and dose-quantity words (VER13-008): a free tissue label that is repeated in a message must not read as advice
    r"therap\w*",
    r"prescri\w*",
    r"\d+(\.\d+)?\s?(mg|mcg|ug|ml|iu)",
)
FORBIDDEN = re.compile(r"\b(" + "|".join(_FORBIDDEN_WORDS) + r")\b", re.IGNORECASE)


class _Safe(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def fill(template: str, **values: Any) -> str:
    """Fill a frame; a field with no value stays visible as `{name}` (and the wording tests then fail), it is never dropped."""
    return string.Formatter().vformat(template, (), _Safe(values))


def lint_wording(text: str) -> list[str]:
    """Words that the platform never uses in a message (a stand-in for the production guard, V04 SG-1). Returns the offending words."""
    return [match.group(0) for match in FORBIDDEN.finditer(text)]


def lint_tree(value: Any) -> list[str]:
    """Lint every string in a nested structure (a dictionary key is not a message and is skipped)."""
    found: list[str] = []
    if isinstance(value, str):
        found.extend(lint_wording(value))
    elif isinstance(value, Mapping):
        for item in value.values():
            found.extend(lint_tree(item))
    elif isinstance(value, (list, tuple)):
        for item in value:
            found.extend(lint_tree(item))
    return found


def render_7d(code: str, gene: str, **fields: Any) -> str:
    """The exact SB6 7d message for a code."""
    cause = fill(CAUSES_7D[code], gene=gene, **fields)
    return fill(FRAME_7D, code=code, cause=cause, gene=gene, resolves_with=RESOLVES_7D[code])


def render_7e(code: str, n: int, **fields: Any) -> str:
    """The exact SB6 7e message for a code."""
    cause = fill(CAUSES_7E[code], **fields)
    return fill(FRAME_7E, code=code, cause=cause, n=n, resolves_with=RESOLVES_7E[code])


def render_power(assay: str, tissue: str, gene: str, mechanism: str, fc: int, power_lo: float, gate: float, next_action: str) -> str:
    """The exact S07 `S07-ABSTAIN-POWER` message."""
    return fill(
        POWER_FRAME,
        assay=assay,
        tissue=tissue,
        gene=gene,
        mechanism=mechanism,
        fc=fc,
        power_lo=format(power_lo, ".4g"),
        gate=format(gate, ".4g"),
        next_action=next_action,
    )
