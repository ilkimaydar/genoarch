"""Hand-off adapters for the target to translation chain of the Genoarch platform (research use only).

Pure functions on the public models of the sibling packages: S05 to S09, S09 to S10, S09 to S11, S09 to S14, S11 to S14, S09 to S18,
S09, S11, S14 and S18 to S15, S15 to S17, plus NOT_BUILT stub envelopes for the stages S12 and S13, which have no package.
Nothing here screens, simulates, scores or decides: an adapter renames, re-types, maps a closed vocabulary or refuses with a reason.
"""

from .errors import HandoffRefused, Refusal
from .settings import DEFAULT_ASSUMED_LABELS, Settings

__version__ = "0.1.0"
__all__ = ["DEFAULT_ASSUMED_LABELS", "HandoffRefused", "Refusal", "Settings", "__version__"]
