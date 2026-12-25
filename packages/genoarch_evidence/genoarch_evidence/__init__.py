"""genoarch_evidence: Step 4 research triage of variant evidence (S04, IMP25). Research use only.

* `models`: the evidence item (code, direction, strength, points, source, as-of date, who asserted it) and the input contract of S04 section 2.
* `points`, `tables`, `licences`, `combiners`: the arithmetic, the calibration table with its as-of rule, the predictor licence gate, and the combiners.
* `criteria`, `entered`, `codes`: the automated criteria, the person-entered items (which the software never asserts), and the code lists of section 4.4.
* `calibration`: Clopper-Pearson bounds, a fixed-sequence validation, isotonic regression and the calibration gate.
* `vus`, `engine`: the deterministic next-evidence list and the rule engine with abstention.
* `envelope`: composition with `genoarch_schema`, `genoarch_interop` and `genoarch_prov`.
* `wording`: every sentence the package can show, and the lint that keeps it research triage.

Nothing here reads the network, the clock or the environment. A tier is a label for a range of points, not a statement about a person.
"""

from ._version import __version__
from .calibration import CalibrationTable, ReferenceCase, cp_lower, cp_upper, fit_table, max_errors, mondrian_class, n_zero_error
from .engine import InputRefused, assess, parse_ruleset
from .entered import Refusal, ScreenResult, screen_user_evidence
from .envelope import provenance_events, to_abstention_objects, to_stage_result
from .models import Direction, EvidenceItem, S04Input, Strength
from .points import posterior, tier_from_points, tier_from_posterior
from .wording import RUO_NOTICE, WordingError, emittable_strings, ensure_clean, find_forbidden

__all__ = [
    "RUO_NOTICE",
    "CalibrationTable",
    "Direction",
    "EvidenceItem",
    "InputRefused",
    "Refusal",
    "ReferenceCase",
    "S04Input",
    "ScreenResult",
    "Strength",
    "WordingError",
    "__version__",
    "assess",
    "cp_lower",
    "cp_upper",
    "emittable_strings",
    "ensure_clean",
    "find_forbidden",
    "fit_table",
    "max_errors",
    "mondrian_class",
    "n_zero_error",
    "parse_ruleset",
    "posterior",
    "provenance_events",
    "screen_user_evidence",
    "tier_from_points",
    "tier_from_posterior",
    "to_abstention_objects",
    "to_stage_result",
]
