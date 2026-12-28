"""genoarch_compounds_ext: compound retrieval and review leftovers on top of `genoarch_compounds` (IMP69; S11 and SB10 pool tasks).

Research use only: published records and public label text shown with their sources and their gaps. No dose, no ranking of treatments, no prediction lane, no
recommendation. Every owner or licence choice is built under the spec's recommended default and labelled DEFAULT_ASSUMED with its decision id.
"""

from . import admission, audits, contract, defaults, events, exposure, gates, guard, licence, panel, profile, registry, sidecar, spine, vocab
from .defaults import DEFAULTS, Settings

__version__ = "0.1.0"
__all__ = [
    "DEFAULTS",
    "Settings",
    "__version__",
    "admission",
    "audits",
    "contract",
    "defaults",
    "events",
    "exposure",
    "gates",
    "guard",
    "licence",
    "panel",
    "profile",
    "registry",
    "sidecar",
    "spine",
    "vocab",
]
