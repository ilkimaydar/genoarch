"""The ruleset `mtdna_mseqdr_2020` as SB3 section 4a describes it, and its deviation register (backlog SB3-01).

Transcribed from the SB3 text, not from the published specification [MC20], which was not read in this session. SB3 states that [MC20] encodes 19
specified criteria and 7 not applicable ones; it names the 7 and 15 of the 19. The other 4 are UNVERIFIED here, so `UNLISTED_SPECIFIED_COUNT` is
stated rather than guessed, and a person diffs this table against the paper before any release (SB3-01 says so). Nothing here is a clinical rule.
"""

from __future__ import annotations

from typing import Dict, FrozenSet, List, Optional, Tuple

from .common import digest_of

SPEC_ID = "mtdna_mseqdr_2020"
COMBINING_RULESET = "acmg2015_combining"  # SB3 section 4a: [MC20] left the 2015 combining rules unchanged, so S04 combines under this id
HOMOPLASMIC_ABOVE = 0.95  # gnomAD convention [LA22], SB3 section 4a
HETEROPLASMIC_FROM = 0.10  # below this the call is `below_floor`
PM2_BELOW = 0.00002  # PM2 Supporting needs a frequency below this (1 in 50,000), SB3 section 4a
BA1_ABOVE = 0.01
BS1_FROM = 0.005  # BS1 covers 0.5 to 0.99 percent; the sliver 0.99 to 1.0 percent is assigned to BS1 (reading in the SB3 example checks)
SPECIFIED_COUNT = 19
NOT_APPLICABLE_COUNT = 7
NOT_APPLICABLE: FrozenSet[str] = frozenset({"PM1", "PM3", "PP2", "PP5", "BP1", "BP3", "BP6"})
AUTOMATED: FrozenSet[str] = frozenset({"PVS1", "PM2", "BA1", "BS1"})
PERSON_ENTERED: FrozenSet[str] = frozenset({"PS2", "PM6", "PS3", "PS4", "PP1", "PP4", "BS2", "BS3", "BS4", "PP3", "BP4"})
FREQUENCY_CODES: Tuple[str, ...] = ("PM2", "BA1", "BS1")
UNLISTED_SPECIFIED_COUNT = SPECIFIED_COUNT - len(AUTOMATED) - len(PERSON_ENTERED)  # 4: named nowhere in SB3 (UNVERIFIED)
STRENGTHS = (
    "supporting",
    "moderate",
    "strong",
    "very_strong",
    "stand_alone",
)  # S04 section 4.5 words; stand_alone is the 2015 wording for BA1 (UNVERIFIED here)
AUTOMATED_STRENGTH: Dict[str, str] = {"PVS1": "very_strong", "PM2": "supporting", "BA1": "stand_alone", "BS1": "strong"}
SITE_FLAGS: Tuple[str, ...] = ("artifact_prone_site", "indel_stack", "common_low_heteroplasmy", "npg")  # gnomAD site filters shown as flags (SB3 section 4a QC)
IGNORED_FILTERS: Tuple[str, ...] = ("possible_numt",)  # not used: [LA22] found it unreliable (SB3 section 4a QC)
FREQ_SOURCES = ("gnomad_v3.1", "none")
LOCI = ("protein", "tRNA", "rRNA", "control", "deletion")
PREDICTOR_FOR_LOCUS: Dict[str, str] = {"protein": "APOGEE", "tRNA": "MitoTIP"}  # [MC20] via SB3 section 4a; no tool for rRNA

# Deviation register: every place this package departs from, or adds to, what SB3 says [MC20] does.
DEVIATIONS: Tuple[Dict[str, str], ...] = (
    {
        "id": "FREQ_SOURCE_DEVIATION",
        "kind": "deviation_from_mc20",
        "text": "Frequencies come from gnomAD v3.1 mtDNA; [MC20] used MITOMAP and GenBank because gnomAD had none. Every use carries the flag.",
        "source": "SB3 section 4a Criteria",
    },
    {
        "id": "PM2_WITHHELD_BELOW_FLOOR",
        "kind": "package_rule",
        "text": "PM2 is withheld under 10 percent heteroplasmy: gnomAD v3.1 lists heteroplasmic variants only from 10 percent.",
        "source": "SB3 section 4a Criteria",
    },
    {
        "id": "HAPLOCHECK_GATE",
        "kind": "my_pick",
        "text": "An imported haplocheck status of suspected contamination stops the assessment of heteroplasmic calls.",
        "source": "SB3 section 4a QC",
    },
    {
        "id": "NUMT_FILTER_NOT_USED",
        "kind": "package_rule",
        "text": "The possible_numt site filter is not shown or used; [LA22] found it unreliable.",
        "source": "SB3 section 4a QC",
    },
    {
        "id": "BS1_BOUNDARY_SLIVER",
        "kind": "my_pick",
        "text": "A frequency from 0.99 up to and including 1.0 percent is assigned to BS1, above 1.0 percent to BA1.",
        "source": "SB3 example checks",
    },
    {
        "id": "INNER_INTERVAL_ONLY",
        "kind": "my_pick",
        "text": "For a deletion with imprecise breakpoints PVS1 needs the gene inside the inner interval.",
        "source": "SB3 section 7",
    },
    {
        "id": "HOMOPLASMIC_DELETION_NO_PVS1",
        "kind": "package_rule",
        "text": "A deletion above 95 percent gets no PVS1 and the flag HOMOPLASMIC_DELETION_CHECK_CALL; PVS1 is for heteroplasmic deletions.",
        "source": "SB3 section 4a Criteria, example checks",
    },
    {
        "id": "FREQUENCY_PERSON_ENTERED_UNTIL_O3",
        "kind": "owner_default",
        "text": "With freq_source none, PM2, BA1 and BS1 are person-entered for chrM until the gnomAD licence question O3 is settled.",
        "source": "SB3-D2",
    },
    {
        "id": "HF_UNKNOWN_PM2_WITHHELD",
        "kind": "package_rule",
        "text": "A call with no heteroplasmy value is hf_unknown and PM2 is withheld.",
        "source": "SB3 section 7",
    },
)


def route(code: str) -> str:
    """`not_applicable`, `automated` or `human_entered` for a criterion code (a suffix such as `_Supporting` is ignored); the rule of the SB3 example checks."""
    base = code.split("_")[0]
    if base in NOT_APPLICABLE:
        return "not_applicable"
    return "automated" if base in AUTOMATED else "human_entered"


def rule_table() -> List[Dict[str, Optional[str]]]:
    """One row per criterion that SB3 names, sorted by code: route and the fixed strength (None where a person chooses it)."""
    rows: List[Dict[str, Optional[str]]] = []
    for code in sorted(NOT_APPLICABLE | AUTOMATED | PERSON_ENTERED):
        kind = "not_applicable" if code in NOT_APPLICABLE else ("automated" if code in AUTOMATED else "person_entered")
        rows.append({"code": code, "route": kind, "strength": AUTOMATED_STRENGTH.get(code)})
    return rows


def thresholds() -> Dict[str, float]:
    """The numeric cut-offs of the ruleset, by name."""
    return {
        "homoplasmic_above": HOMOPLASMIC_ABOVE,
        "heteroplasmic_from": HETEROPLASMIC_FROM,
        "pm2_below": PM2_BELOW,
        "ba1_above": BA1_ABOVE,
        "bs1_from": BS1_FROM,
    }


def ruleset_digest() -> str:
    """SHA-256 of the rule table, thresholds, site flags and deviation register: one id for 'this transcription of the specification'."""
    body = {"spec_id": SPEC_ID, "rules": rule_table(), "thresholds": thresholds(), "site_flags": list(SITE_FLAGS), "deviations": list(DEVIATIONS)}
    return digest_of(body)
