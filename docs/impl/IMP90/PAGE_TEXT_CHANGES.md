# IMP90: visible text that is new or changed

No existing page sentence or label changed. One sentence is new. It can appear in the 14a coverage rows of the compound exposure output when a compound is
named in the request but has no entry in the inputs of the run (VER22-020). It is PROPOSED text (not SPEC), registry key `gap_reasons.compound_not_in_input`
in `packages/genoarch_compounds_ext/genoarch_compounds_ext/registry.py`; its wording stays UNVERIFIED until the SB10-D9 review. That review is owner register row OWN05-130
(SB10-D8 / D9 stages, credits and wording review; open): it asks who reviews the PROPOSED strings of `registry.py`, and until the owner answers it the sentence stays PROPOSED.

| Place | Old text | New text |
| --- | --- | --- |
| 14a coverage row, reason `compound_not_in_input` | (none: the stage stopped with a `KeyError`) | This compound has no entry in the inputs of this run |

The sentence says nothing about the compound itself: it states only that the run held no input for it, and a missing input is not a finding of absence.
