"""Constants and defaults for Step 10, each with the section of `S10 - Structure and binding site.md` that gives it.

The spec calls the tier thresholds "defaults, tunable, uncalibrated" (section 4.2); they are parameters of `S10Config`, never hard-coded
in the logic. Values the spec does not give are marked "package pick" and listed in the README under decisions for the owner.
"""

from dataclasses import dataclass
from datetime import date

SPEC_NAME = "S10 - Structure and binding site (draft-spec-v0.1)"
NOTICE = "Research use only; not clinical advice."

TIER_ORDER = {"E1": 0, "E2": 1, "M": 2, "P": 3, "U": 4}  # section 2 and 4: experimental, then AlphaFold DB, then predicted; user-supplied last (package pick)
BASIS_ORDER = {"observed_ligand": 0, "uniprot_curated": 1, "detector_consensus": 2, "detector_single": 3}  # section 4 step 6
LICENCE_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3}

# Predictor training cutoffs on record (section 6). A day the spec does not give stays None: OpenFold3 is "June 2025" only.
PREDICTOR_CUTOFFS: dict[str, tuple[date | None, str]] = {
    "alphafold_db": (date(2018, 4, 30), "AF2 training cutoff (section 5, C1)"),
    "af3": (date(2021, 9, 30), "AF3 (section 6)"),
    "openfold3": (None, "default weights June 2025; the day is not given (section 6)"),
    "boltz2": (None, "UNVERIFIED (section 6)"),
    "chai1": (None, "UNVERIFIED (section 6)"),
    "esmfold": (None, "UNVERIFIED (section 6)"),
}

# User-supplied outputs and the taint each carries (section 3, permitted-use table). Other origins carry no taint named by the spec.
ORIGIN_TAINTS: dict[str, tuple[str, ...]] = {
    "alphafold_server": ("no_docking_screening",),
    "af3_weights": ("no_docking_screening", "no_healthcare_decisions"),
}
# Which downstream step each taint forbids (section 3 and section 8 acceptance test 5). Step names are the package's own.
TAINT_FORBIDS: dict[str, tuple[str, ...]] = {
    "no_docking_screening": ("docking", "screening", "s11_retrieval", "s12_screening"),
    "no_healthcare_decisions": ("healthcare_decision",),
}


@dataclass(frozen=True)
class S10Config:
    """Tunable defaults. Every number below is the spec's; none is calibrated on data."""

    engineered_window: int = 5  # section 4.2: no engineered mutation within 5 positions (whether "within" is inclusive is UNVERIFIED; inclusive here)
    max_resolution_A: float = 2.5  # section 4.2: crystals and cryo-EM
    disorder_plddt: float = 50.0  # section 5 table: window-mean pLDDT under 50
    short_sequence_residues: int = 100  # section 4.4: under 100 residues are flagged
    min_domain_residues: int = 16  # section 5: under 16 residues is out of domain
    prediction_length_cap: int = 1024  # section 4.4: A10 policy, not a predictor limit
    human_taxid: int = 9606  # section 12: human by default
    window_angstrom: float = 10.0  # section 5, C1: the residue's spatial neighbourhood, tunable; a calibrator artefact states the radius it was fitted with
    min_shared_residues: int = 1  # package pick (spec silent): residues two detectors must share to form one consensus site


DEFAULT_CONFIG = S10Config()
