"""Names, labels and fixed texts shared by the modules, each with the place it comes from.

Source tags: `S20 §n` is a section of `S20 - Structural variant and copy-number analysis`; `SX3 §n` is a section of `SX3 - Case lookup, limits view and
hypothesis ledger 5c 17f 8i`; `DEC01` is the decision pack `DEC01_decision_pack.md` (file names only: no path is stored here); `PICK` is a choice of this
package where the specs are silent (UNVERIFIED as a decision); `UNVERIFIED` is a value or a wording that was not checked against a primary source.
"""

from __future__ import annotations

SYNTHETIC_NOTICE = "SYNTHETIC, not a real person"  # the exact first line of every text example and the value of `synthetic_notice` in every JSON example
LABEL = "research triage"
UNVERIFIED = "UNVERIFIED"
DEFAULT_ASSUMED = "DEFAULT_ASSUMED"  # brief item 9: an output built under a spec default carries this label and the decision id
NON_DEFAULT_ASSUMED = "NON_DEFAULT_ASSUMED"  # the setting differs from the default: still no owner record exists, so the output says so

TEXTS = {
    "ruo": (
        "Research use only. Research triage output from supplied tables and fixtures: "
        "not a diagnosis, not clinical advice, and not a treatment recommendation. "
        "Every table and example shipped here is synthetic."
    ),
    "default_assumed": "Built under the recommended default of an open owner decision; no owner has recorded this choice.",
    "unverified_shape": "The response shape of this source was not read in this build, so the fixture is a synthetic stand-in.",
}
RUO_NOTICE = TEXTS["ruo"]

# S20 §3 licence classes: A open, B attribution, C share-alike, D restricted or unverified
LICENCE_CLASSES = ("A", "B", "C", "D")

# S20 §4.5 and its worked example (S20 ex `repeats[0]`): statuses of an allele against the catalogue bounds. `within_normal` and `pathogenic_range`
# are the example's
# words; `intermediate_range` and `unassessable` are PICKs (UNVERIFIED), made for the same pattern.
REPEAT_STATUSES = ("within_normal", "intermediate_range", "pathogenic_range", "unassessable")

# S20 §3: "25 events at S03's budget" for the gnomAD query lane
GNOMAD_EVENT_BUDGET = 25

# S20 §6: "A T4 job stores a dated, hashed snapshot weekly (my pick)"
SNAPSHOT_INTERVAL_DAYS = 7
