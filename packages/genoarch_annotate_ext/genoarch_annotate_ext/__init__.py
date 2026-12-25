"""genoarch_annotate_ext: the Step 3 leftovers (S3-04, S3-10, SB2-03, SB2-08, SB2-09, SB2-13, SB2-14, SB2-15, SB2-17) built on `genoarch_annotate` by
import.

Every task here is built under the recommended default of the decision that governs it, and each output says so: a `default_assumed` block with the
decision id, the question, the recommended default, the value used and the source. Sources under a LICENCE flag are read from replay fixtures only and stay
UNVERIFIED. Research use only. Nothing here is a diagnosis or clinical advice. Every example and fixture is SYNTHETIC. No network, no clock, no randomness.
"""

from ._version import __version__
from .ancestry import (
    AncestryError,
    AncestryResult,
    Projection,
    RepresentationMap,
    declare_labels,
    declare_weights,
    infer,
    representation_gate,
    required_groups,
    resolve_ancestry,
)
from .asset import AssetRefused, check_asset, load_reference, shift_changes_with_window
from .consumer import ALL_CODES, bundle, consumer_edits, si1_rows, sl11_cards, to_tsv
from .decisions import (
    ALL_DECISIONS,
    LABEL,
    AncestryPolicy,
    AssetTermsPolicy,
    ConsumerEditPolicy,
    DecisionError,
    GnomadTermsPolicy,
    PanelSelectionPolicy,
    PanelSourcePolicy,
    RegistryPolicy,
    ServicePolicy,
    TierRulePolicy,
    stamps,
)
from .egress import Egress, EgressRefused, ReplayStore, gate_from_gov
from .events import Emitter
from .gnomad import DerivedTableRefused, GnomadClient, RateQueue, SchemaMismatch, build_query, schema_missing
from .lanes import RegistryReader, RegistryWriteRefused, ServiceRefused, run_3b_lanes
from .panelapp import PanelAppAdapter, PanelHeld, fetch_panel, to_snapshot
from .tiering import confirm_panels, retier, run_tiering, run_with_confirmation, suggest_panels, version_drift

__all__ = [
    "ALL_CODES",
    "ALL_DECISIONS",
    "AncestryError",
    "AncestryPolicy",
    "AncestryResult",
    "AssetRefused",
    "AssetTermsPolicy",
    "ConsumerEditPolicy",
    "DecisionError",
    "DerivedTableRefused",
    "Egress",
    "EgressRefused",
    "Emitter",
    "GnomadClient",
    "GnomadTermsPolicy",
    "LABEL",
    "PanelAppAdapter",
    "PanelHeld",
    "PanelSelectionPolicy",
    "PanelSourcePolicy",
    "Projection",
    "RateQueue",
    "RegistryPolicy",
    "RegistryReader",
    "RegistryWriteRefused",
    "ReplayStore",
    "RepresentationMap",
    "SchemaMismatch",
    "ServicePolicy",
    "ServiceRefused",
    "TierRulePolicy",
    "__version__",
    "build_query",
    "bundle",
    "check_asset",
    "confirm_panels",
    "consumer_edits",
    "declare_labels",
    "declare_weights",
    "fetch_panel",
    "gate_from_gov",
    "infer",
    "load_reference",
    "representation_gate",
    "required_groups",
    "resolve_ancestry",
    "retier",
    "run_3b_lanes",
    "run_tiering",
    "run_with_confirmation",
    "schema_missing",
    "shift_changes_with_window",
    "si1_rows",
    "sl11_cards",
    "stamps",
    "suggest_panels",
    "to_snapshot",
    "to_tsv",
    "version_drift",
]
