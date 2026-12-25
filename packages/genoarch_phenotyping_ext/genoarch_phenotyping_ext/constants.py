"""Every number and fixed word this package decides by, with where it comes from.

`SPEC` values are quoted from `S01 - Deep phenotyping and candidate ranking.md` (the section is in the comment). `PICK` values are choices of the
implementing agent where the specification leaves the value open; each is listed in `OPEN_CONSTANTS` for the report. `DEFAULT_ASSUMED` marks a
choice that the specification leaves to the owner and that this package builds under the recommended default (R13 brief, item 9). Nothing here was
tuned on real data: no calibration run, no benchmark and no real case was available to this task.
"""
from __future__ import annotations

from typing import Any

STAGE = "S01"
STAGE_TOKEN = "s01"  # stage name in provenance events (the genoarch_prov pattern is lower case)

# ---------------------------------------------------------------------------------------------------------------------------------- 1c (S01-12)
DEFAULT_DRAWS = 50  # SPEC S01 section 4, 1c: "50 draws"
DRAW_NULL_SAMPLES = 0  # PICK: the open-world test runs once on the full profile, not inside each draw (it is the slow part of one analysis)
S1C_TOP_N = 20  # PICK: how many diseases and genes the s1c block lists; the gate always sees the whole ranked universe
NEXT_PHENOTYPES_N = 3  # SPEC S01 section 5: the 1d message names three next findings
RANK_STABILITY_RULE = "share of usable draws whose top-1 disease is the top-1 disease of the averaged posteriors"  # PICK: section 4 names no definition
OUTPUT_DECIMALS = 6  # PICK: numbers in the s1c block are rounded to six decimals; the gate decides on the unrounded values
DEFAULT_SEED = 0  # PICK: root seed of the draws; the draw seed is derived from it, the case id and the stage name (genoarch_dag.derive_seed)
SEED_ATTEMPT_GROUP = "marginalisation"  # PICK: the attempt-group part of the derived seed

# ---------------------------------------------------------------------------------------------------------------------------------- provenance (S01-03)
ASOF_RULE = "on_or_before"  # SPEC S01 section 6 (1): "the newest HPO release published on or before D" (genoarch_resources.asof rule name)
PROVENANCE_FLAGS = ("calibration_borrowed", "approximate_as_of")  # SPEC S01 section 6: the two flag names it gives
NO_CALIBRATION = "none"  # PICK: the calibration_run_id handed to S05, whose model needs a string, when no calibration run is used
EXTRACTOR_LEXICAL = "lexical_matcher"  # the key the S01 worked example uses for the dictionary matcher under provenance.models

# ---------------------------------------------------------------------------------------------------------------------------------- export (S01-14)
L1_GUARANTEES = ("stratum", "marginal", "none")  # SPEC S02 section 2 (risk_ledger.guarantee)
DEFAULT_GUARANTEE = "none"  # PICK: S01 section 4 says the marginal conformal guarantee does not hold given proceed; selection-conditional check UNVERIFIED
L4_KIND = "extra_hpo_terms"  # SPEC S05 section 2 (NextEvidence.kind) for a phenotype to examine or more text to read
L4_SOURCE = "S01"  # SPEC S05 section 2 (NextEvidence.source)
DEFAULT_TARGET_RANKS = (1, 2)  # PICK: the ranks genoarch_reconcile uses for S01 items; S01's gain is not tied to ranks (UNVERIFIED)

# ---------------------------------------------------------------------------------------------------------------------------------- evaluation (S01-15, S01-17)
LABEL_DEFAULT_ASSUMED = "DEFAULT_ASSUMED"
DECISION_PUBLISH = "D38"  # tracker/decisions_needed.tsv row D38: publish the as-of evaluation numbers (S01 flags "owner: publish numbers")
PUBLISH_POLICIES = ("as_of_only", "internal_only")
DEFAULT_PUBLISH_POLICY = "as_of_only"  # D38 recommended default (a): publish only numbers from as-of evaluation (S01 section 12)
SUBSETS = ("all", "overlap_absent")  # S01 section 8 (A6) and section 6: the overlap-absent subset is reported beside the full set
CONDITIONS = ("as_of", "latest")  # A6: as-of indexes beside latest-HPO numbers
TERTILES = ("low", "mid", "high")
DISPARITY_NOTE = (  # AUTHOR WORDING from S01 section 12 (Equity): a higher abstention rate on thinly annotated diseases is a coverage gap
    "A higher abstention rate on thinly annotated diseases is a gap in coverage to report and to work on; it is not evidence of caution."
)

# ---------------------------------------------------------------------------------------------------------------------------------- words
NOTICE = (  # AUTHOR WORDING: S01 section 12 asks every result to carry the research-use statement and to say the verdict gates computation only
    "Research use only. This verdict only gates further computation; it does not name a disease, and a disease that is not in the index cannot be excluded."
)
MSG_NO_RANKABLE = (  # AUTHOR WORDING, not in S01: the profile has no finding that the ranker can use
    "None of the findings can be used for ranking: metadata terms, held terms and unresolved ids are set aside. Add phenotypic findings to continue."
)
REASON_NO_RANKABLE = "UPSTREAM_ABSTAINED"  # reuses the genoarch_phenotyping reason code for a block that stopped the run

# Open constants: the list the report prints under "owner decisions". (name, value, source, owner step)
OPEN_CONSTANTS: tuple[tuple[str, Any, str, str], ...] = (
    ("RANK_STABILITY_RULE", RANK_STABILITY_RULE, "PICK (S01 section 4 names rank_stability, no definition)", "confirm the definition or give another"),
    ("DRAW_NULL_SAMPLES", DRAW_NULL_SAMPLES, "PICK", "confirm that the open-world test runs once on the full profile"),
    ("S1C_TOP_N", S1C_TOP_N, "PICK", "confirm how many rows the s1c block lists"),
    (
        "DEFAULT_GUARANTEE",
        DEFAULT_GUARANTEE,
        "PICK (S01 section 4: guarantee given proceed UNVERIFIED)",
        "S01-13 sets it when the selection-conditional check exists",
    ),
    ("DEFAULT_TARGET_RANKS", DEFAULT_TARGET_RANKS, "PICK (mirrors genoarch_reconcile; UNVERIFIED)", "S05 and L4 owners confirm"),
    ("NO_CALIBRATION", NO_CALIBRATION, "PICK", "S05 owner confirms the value for 'no calibration run'"),
    ("DEFAULT_PUBLISH_POLICY", DEFAULT_PUBLISH_POLICY, "DEFAULT_ASSUMED, decision D38 recommended default (a)", "owner decides D38"),
    ("NOTICE, MSG_NO_RANKABLE, DISPARITY_NOTE", "author wording", "PICK", "replace with SL11 catalogue text"),
)
