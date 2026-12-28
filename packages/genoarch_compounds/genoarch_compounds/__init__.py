"""genoarch_compounds: Step 11 compound and repurposing retrieval (S11) and the 11e treatment-report reading list (SB10). Research use only.

The package retrieves and displays existing published records. It designs no compound, gives no dose, makes no recommendation and ranks no
treatment: a tier is a
category of evidence, and the 11e list is ordered by study design and size, never by outcome. Everything is offline; a live service is reached only through an
injected transport that this package does not build.
"""

from .abstain import s11_abstention
from .actives import filter_rows, noise_floor, summarise
from .assemble import StageDenied, StageError, StageFailed, run_s11, run_target
from .documents import (
    collapse_copies,
    document_key,
    resolve_document_keys,
)
from .mechanism import action_direction, direction_match
from .models import (
    ActivityRow,
    ChemblTargetRecord,
    DocumentRef,
    DrugsFdaRecord,
    ImportedPrediction,
    LaneInputs,
    MechanismRow,
    PathPath,
    ResourcePin,
    S09Output,
    S11Input,
    S11Output,
    S11Params,
    S11Target,
    SignatureHit,
    SignatureIn,
)
from .scope import assert_clean, forbidden_keys, lint
from .split import SplitResult, no_leak, split_rows
from .targets import resolve_targets
from .tiers import finite_sample_term, tier_for

__version__ = "0.1.0"

__all__ = [
    "ActivityRow",
    "ChemblTargetRecord",
    "DocumentRef",
    "DrugsFdaRecord",
    "ImportedPrediction",
    "LaneInputs",
    "MechanismRow",
    "PathPath",
    "ResourcePin",
    "S09Output",
    "S11Input",
    "S11Output",
    "S11Params",
    "S11Target",
    "SignatureHit",
    "SignatureIn",
    "SplitResult",
    "StageDenied",
    "StageError",
    "StageFailed",
    "__version__",
    "action_direction",
    "assert_clean",
    "collapse_copies",
    "direction_match",
    "document_key",
    "filter_rows",
    "finite_sample_term",
    "forbidden_keys",
    "lint",
    "no_leak",
    "noise_floor",
    "resolve_document_keys",
    "resolve_targets",
    "run_s11",
    "run_target",
    "s11_abstention",
    "split_rows",
    "summarise",
    "tier_for",
]
