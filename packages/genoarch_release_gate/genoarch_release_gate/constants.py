"""Decisions that SL10 leaves to the owner, each built as the spec's recommended default and labelled DEFAULT_ASSUMED, and the constants copied from the
spec.

Every default sits in the one `GateSettings` object below. A caller passes another `GateSettings` to change a decision; nothing else in the package
holds a copy of these values. The owner has not decided any of them (SL10 section 10, "OWNER DECISION D-SL10-n").
"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_ASSUMED = "DEFAULT_ASSUMED"

# SL10 section 8.1 (S08 row) and S08 section 8 (a): the A10 task 36 cohort of solved phenopacket cases replayed as of their dates.
T3_COHORT_SIZE = 20
# SL10 section 5, section 8.2 and the E0 audit: the E0 calibration table reports ECE with 15 bins (the repository's own definition).
ECE_BINS = 15
# SL10 section 4.4: the registry's aliases.
ALIASES = ("candidate", "current", "deprecated")
# The three outcomes of asking to change a golden value (`approval.py`).
APPROVAL_STATUSES = ("APPROVED", "SNAPSHOT_UNAPPROVED", "REFUSED")

ACCURACY_POLICIES = ("allow_labelled", "block")
REFERENCE_DATE_RULES = ("earliest", "print_date", "first_release")
R1_NO_TEST_POLICIES = ("no_row_without_test", "accept_without_test")


@dataclass(frozen=True)
class GateSettings:
    """The owner decisions this package builds under their recommended default (SL10 section 10). Every field says which decision it is."""

    # D-SL10-3: who may change a golden value or a gate threshold. Default: owner plus a second reviewer with a logged reason, never in the commit under test.
    min_approvers: int = 2
    # D-SL10-4: quoting Step 1 accuracy before E0b and S01 A6 report. Default: allow only with the overlap label ("latest-release, N% own-source overlap").
    accuracy_before_e0b: str = "allow_labelled"
    # D-SL10-2: reference-date rule for as-of labels. Default: the earliest of four PubMed date fields (E1).
    reference_date_rule: str = "earliest"
    # D-SL10-8: R1 scope for rows without an acceptance test. Default: no row enters R1 without a test; the tracker owner moves rows.
    r1_without_test: str = "no_row_without_test"

    def __post_init__(self) -> None:
        # VER20-17: a bool is an int in Python (True would mean one approver), and a float or text is not a count of people either.
        if isinstance(self.min_approvers, bool) or not isinstance(self.min_approvers, int) or self.min_approvers < 1:
            raise ValueError("min_approvers must be a whole number of at least 1")
        if self.accuracy_before_e0b not in ACCURACY_POLICIES:
            raise ValueError("accuracy_before_e0b is one of: " + ", ".join(ACCURACY_POLICIES))
        if self.reference_date_rule not in REFERENCE_DATE_RULES:
            raise ValueError("reference_date_rule is one of: " + ", ".join(REFERENCE_DATE_RULES))
        if self.r1_without_test not in R1_NO_TEST_POLICIES:
            raise ValueError("r1_without_test is one of: " + ", ".join(R1_NO_TEST_POLICIES))


DEFAULT_SETTINGS = GateSettings()

# (decision id, topic, the default as built, the spec's wording of the default, tasks that use it). Printed by the README table and the worked example.
DECISIONS: tuple[tuple[str, str, str, str, str], ...] = (
    ("D-SL10-2", "reference-date rule for as-of labels", "earliest", "Default: earliest.", "8"),
    (
        "D-SL10-3",
        "who may change a golden value or gate threshold",
        "2 approvers, never in the commit under test",
        "Default: owner plus second reviewer, never in the commit under test.",
        "1, 2, 10",
    ),
    (
        "D-SL10-4",
        "quoting Step 1 accuracy before E0b and S01 A6 report",
        "allow_labelled",
        'Default: allow only as "latest-release, 79.5% own-source overlap".',
        "8",
    ),
    (
        "D-SL10-8",
        "R1 scope for rows without acceptance tests",
        "no_row_without_test",
        "Default: no row enters R1 without a test; the tracker owner moves rows.",
        "1",
    ),
)
