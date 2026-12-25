"""Criterion code lists of S04 section 4.4, in one place so that the model, the evaluators and the person-entry screen cannot disagree.

* Automated (software rules, this release): PVS1, PM2, BA1, BS1, PM4, BP3, PP3, BP4. PS1 and PM5 are listed as automated by the specification but wait for a
  ClinVar codon index (it says v1), so they are neither produced nor accepted here.
* Person-entered (always with a citation; the software never asserts them): PS2, PM6, PM3, PP1, BS4, PS3, BS3, PS4, BS2. PM1 is not in the lists of 4.4;
  it is accepted as person-entered only because 4.2 caps "PP3 plus PM1" and a cap needs the item to exist (UNVERIFIED, owner to confirm).
* Withheld by design: PP2, BP1, PP4, PP5, BP6 (4.4: uncalibrated and correlated with PP3, phenotype belongs to Step 5, and the reasons in [BH18]).

The nominal strength of a code is the one its prefix names in the ACMG/AMP scheme (PVS very strong, PS strong, PM moderate, PP supporting, BS strong,
BP supporting); it is used only to list what could close a gap (module `vus`), never to score an item.
"""

from __future__ import annotations

from dataclasses import dataclass

AUTOMATED_CODES = ("PVS1", "PM2", "BA1", "BS1", "PM4", "BP3", "PP3", "BP4")
PLANNED_AUTOMATED_CODES = ("PS1", "PM5")
WITHHELD_BY_DESIGN = ("PP2", "BP1", "PP4", "PP5", "BP6")


@dataclass(frozen=True)
class EnteredCode:
    """A criterion that only a person can assert."""

    code: str
    direction: str  # "pathogenic" or "benign"
    nominal: str  # nominal strength by prefix
    group: str  # the test that yields it; one item per group and variant
    needs_key: str  # key into wording.NEEDS


ENTERED: tuple[EnteredCode, ...] = (
    EnteredCode("PS2", "pathogenic", "strong", "PS2/PM6", "PS2/PM6"),
    EnteredCode("PM6", "pathogenic", "moderate", "PS2/PM6", "PS2/PM6"),
    EnteredCode("PM3", "pathogenic", "moderate", "PM3", "PM3"),
    EnteredCode("PP1", "pathogenic", "supporting", "PP1/BS4", "PP1/BS4"),
    EnteredCode("BS4", "benign", "strong", "PP1/BS4", "PP1/BS4"),
    EnteredCode("PS3", "pathogenic", "strong", "PS3/BS3", "PS3/BS3"),
    EnteredCode("BS3", "benign", "strong", "PS3/BS3", "PS3/BS3"),
    EnteredCode("PS4", "pathogenic", "strong", "PS4", "PS4"),
    EnteredCode("BS2", "benign", "strong", "BS2", "BS2"),
    EnteredCode("PM1", "pathogenic", "moderate", "PM1", "PM1"),
)
ENTERED_BY_CODE = {entry.code: entry for entry in ENTERED}
ENTERED_CODES = tuple(entry.code for entry in ENTERED)
GROUPS = tuple(dict.fromkeys(entry.group for entry in ENTERED))
PERSON_ONLY = frozenset(ENTERED_CODES) | frozenset(WITHHELD_BY_DESIGN) | frozenset(PLANNED_AUTOMATED_CODES)
