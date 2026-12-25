"""genoarch_safety_ext: the leftovers of Step 14 (R13-21), built around `genoarch_safety` by import (research use only).

`genoarch_safety` (IMP45) builds the safety and liability screen: flags from published-source records, a typed could-not-check list, no verdict. This
package adds the tasks that R12 left open because they wait on an owner decision (flag OWNER) or on a licence reading (flag LICENCE). Each is built under
the recommended default and says so in every output: a decision id and the label DEFAULT_ASSUMED. A source whose terms are unread is read from SYNTHETIC
fixtures only and stays UNVERIFIED. Nothing here predicts harm, ranks by harm, gives advice, or turns the absence of a record into a statement about safety.
"""

from __future__ import annotations

from .clingen import ClinGenRecord, ClinGenTable, ClinGenTableReader, ColumnMap, TableError, parse_table, shown_not_flagged
from .defaults import ASSUMED_LABEL, DECISIONS, DEFAULTS, SET_LABEL, Decision, Settings, SignOff, assumption_rows
from .labelhistory import DailyMedHistoryAdapter, HistoryOutcome, HistoryReader, LabelHistory, LabelVersion, apply_label_history, case_asof_fields
from .licence import LicenceWiredReader, WiringRow, build_wiring, relabel, taint_violations
from .openfda import LIMITS, OpenFdaLimits, QuotaPlan, RawSearchReader, make_quota, plan_quota, window_query
from .phewas import OrganTable, OrganTableReader, locus_context
from .pipeline import ExtResult, ExtSubject, WiringError, render_ext_text, screen_ext
from .table import REVIEWED_KIND_TABLE, KindRow, compare_with_engine, invariants, panel_label, review_state, table_digest
from .trials import StopLedger, review_sample, stop_reason_ledger, summarise_review
from .wording import WordingRefused, check_text, check_tree, lint_ext, safe_term_ext

__version__ = "0.1.0"

__all__ = [
    "ASSUMED_LABEL",
    "DECISIONS",
    "DEFAULTS",
    "LIMITS",
    "REVIEWED_KIND_TABLE",
    "SET_LABEL",
    "ClinGenRecord",
    "ClinGenTable",
    "ClinGenTableReader",
    "ColumnMap",
    "DailyMedHistoryAdapter",
    "Decision",
    "ExtResult",
    "ExtSubject",
    "HistoryOutcome",
    "HistoryReader",
    "KindRow",
    "LabelHistory",
    "LabelVersion",
    "LicenceWiredReader",
    "OpenFdaLimits",
    "OrganTable",
    "OrganTableReader",
    "QuotaPlan",
    "RawSearchReader",
    "Settings",
    "SignOff",
    "StopLedger",
    "TableError",
    "WiringError",
    "WiringRow",
    "WordingRefused",
    "__version__",
    "apply_label_history",
    "assumption_rows",
    "build_wiring",
    "case_asof_fields",
    "check_text",
    "check_tree",
    "compare_with_engine",
    "invariants",
    "lint_ext",
    "locus_context",
    "make_quota",
    "panel_label",
    "parse_table",
    "plan_quota",
    "relabel",
    "render_ext_text",
    "review_sample",
    "review_state",
    "safe_term_ext",
    "screen_ext",
    "shown_not_flagged",
    "stop_reason_ledger",
    "summarise_review",
    "table_digest",
    "taint_violations",
    "window_query",
]
