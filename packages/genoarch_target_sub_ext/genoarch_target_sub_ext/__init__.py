"""genoarch_target_sub_ext: the Step 9 sub-step leftovers (SB9), built under the specs' recommended defaults. Research use only.

IMP39 (`genoarch_target`) built Step 9 and the sub-steps 9a to 9d offline. The tasks of SB9 that carry an OWNER or LICENCE flag were excluded there. This
package builds them on top of IMP39 by import (nothing is copied or edited), and labels every output block `DEFAULT_ASSUMED` with the decision id, because no
person has answered the decisions yet. It recommends no therapy, gives no dose, designs no compound and makes no clinical classification. Rows that need a
reviewer's signature stay unsigned and a `partner_share` view of them is refused. Every example is SYNTHETIC.
"""

__version__ = "0.1.0"

from .annotation import lookup_cds, parse_mane_tsv, reach_with_annotation  # noqa: E402
from .contract import check_catalogue, extend_input_schema, extend_output_schema, text_catalogue  # noqa: E402
from .f2b_hook import STAND_IN, TextRegister, apply_lint_refusal, hook_report  # noqa: E402
from .golden_hook import load_golden_set, run_hook  # noqa: E402
from .licence_gate import EgressGuard, gate_resources, load_readings, persistence_plan  # noqa: E402
from .mave import MaveDbCount, mave_panel_ext, synthetic_transport  # noqa: E402
from .reach_seeds import build_reviewer_pack, render_pack_markdown, seed_table  # noqa: E402
from .settings import DEFAULT_SETTINGS, DecisionSettings  # noqa: E402
from .signoff import effective_table, run_drill, share_gate  # noqa: E402
from .transcription import external_view, transcription_report  # noqa: E402
from .variant_mode import AssessorSession, variant_mode_gate  # noqa: E402
from .wording_pack import build_wording_pack, check_pack  # noqa: E402

__all__ = [
    "DEFAULT_SETTINGS",
    "STAND_IN",
    "AssessorSession",
    "DecisionSettings",
    "EgressGuard",
    "MaveDbCount",
    "TextRegister",
    "__version__",
    "apply_lint_refusal",
    "build_reviewer_pack",
    "build_wording_pack",
    "check_catalogue",
    "check_pack",
    "effective_table",
    "extend_input_schema",
    "extend_output_schema",
    "external_view",
    "gate_resources",
    "hook_report",
    "load_golden_set",
    "load_readings",
    "lookup_cds",
    "mave_panel_ext",
    "parse_mane_tsv",
    "persistence_plan",
    "reach_with_annotation",
    "render_pack_markdown",
    "run_drill",
    "run_hook",
    "seed_table",
    "share_gate",
    "synthetic_transport",
    "text_catalogue",
    "transcription_report",
    "variant_mode_gate",
]
