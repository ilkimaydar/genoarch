"""Where each S07 acceptance test (section 8) and SB6 acceptance test (section 8) stands in this package (research use only).

Status words: BUILT (a test here checks it on SYNTHETIC data), PARTIAL (the offline part is checked), BLOCKED (needs real public matrices, labelled
cases or a calibration run that this package must not fabricate). `tests/test_acceptance_map.py` checks that the S07 ids equal the criteria that
`genoarch_qa` registers for S07, so a change in the registry shows up here.
"""

from __future__ import annotations

S07_ACCEPTANCE: dict[str, tuple[str, str]] = {
    "S07-AT1": ("BLOCKED", "needs the 26 known splicing cases of a real cohort and a FRASER run; case labels are not available here"),
    "S07-AT2": ("BLOCKED", "needs real count matrices and a leave-one-sample-out refit; the researcher-side pipeline is not part of this package"),
    "S07-AT3": ("PARTIAL", "the model-power functions are checked against the printed S07 values; calibrated-versus-empirical power needs real injections"),
    "S07-AT4": ("PARTIAL", "the Clopper-Pearson bounds and the cell rules are checked; the held-out DNA-first pairs are not available"),
    "S07-AT5": ("BLOCKED", "needs a semi-synthetic benchmark on real matrices with decoys; not built"),
    "S07-AT6": ("BUILT", "tests/test_engine_s07.py and tests/test_properties.py: GoF_DN and unknown return LR 1 and uninformative"),
    "S07-AT7": (
        "PARTIAL",
        "swap, reference, as-of, power and bundle failures return their code and an unchanged LR of 1 with a next-evidence entry; "
        "timeouts and credits are managed-mode",
    ),
    "S07-AT8": ("BUILT", "tests/test_governance.py: class D content persistence is denied with licence_forbids"),
    "S07-AT9": ("BUILT", "tests/test_engine_s07.py: identical input gives an identical output hash (no randomness is used, so no seed exists)"),
    "S07-AT10": ("BUILT", "tests/test_engine_s07.py: as of 2021-01-01 the 2021-03-30 reference is refused and cells dated later are uncalibrated"),
}
SB6_ACCEPTANCE: dict[str, tuple[str, str]] = {
    "AT-7d-1": ("BUILT", "tests/test_methylation.py: the engine equals expected_7d in both modes"),
    "AT-7d-2": ("BUILT", "tests/test_methylation.py: v1 never down-ranks and caps at 4.3"),
    "AT-7d-3": ("BUILT", "tests/test_methylation.py: a signature under 40 percent sensitivity never contradicts (grid, both modes)"),
    "AT-7d-4": ("BUILT", "tests/test_methylation.py: as-of replay"),
    "AT-7d-5": ("BUILT", "tests/test_methylation.py: wording lint and closed resolves_with"),
    "AT-7d-6": ("BLOCKED", "needs SB6-03 (registry v0 from the cited series) and the ten Husson 2024 genes"),
    "AT-7e-1": ("BUILT", "tests/test_longread.py: the engine equals expected_7e"),
    "AT-7e-2": ("BUILT", "tests/test_longread.py: trans_confirmed only for het, phased, same phase set, opposite haplotypes"),
    "AT-7e-3": ("BUILT", "tests/test_longread.py: the abstentions"),
    "AT-7e-4": ("BUILT", "tests/test_longread.py: closed concordance labels, no calibration claim"),
    "AT-7e-5": ("BLOCKED", "needs SB6-18 (an open long-read trio set)"),
}
