"""genoarch_target: Step 9 of the Genoarch platform, target assessment (S09) with the sub-steps 9a to 9d (SB9). Research use only.

For each gene and disease pair the package infers which way a therapy would have to move the gene's function (a calibrated set over loss of function,
gain of function and dominant negative), maps that set through an auditable modality-fit table, and attaches evidence slots (tractability,
essentiality, constraint,
expression, structure) with typed negative evidence. It informs research questions only: it recommends no therapy, gives no dose and designs no compound. When
the mechanism is unknown or conflicting it abstains, and missing evidence is reported as missing, never as negative.
"""

__version__ = "0.1.0"

from .assess import TargetAssessment, assess_bundle, assess_case, assess_target  # noqa: E402
from .contract import ContractViolation, assert_valid, check_output  # noqa: E402
from .modality import check_invariants, fit  # noqa: E402
from .models import CaseBundle, OpenTargetsSlice, S09Input, SubstepInputs, Target, Tier3Input  # noqa: E402

__all__ = [
    "CaseBundle",
    "ContractViolation",
    "OpenTargetsSlice",
    "S09Input",
    "SubstepInputs",
    "Target",
    "TargetAssessment",
    "Tier3Input",
    "__version__",
    "assert_valid",
    "assess_bundle",
    "assess_case",
    "assess_target",
    "check_invariants",
    "check_output",
    "fit",
]
