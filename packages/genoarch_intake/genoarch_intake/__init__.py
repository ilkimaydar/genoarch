"""Genoarch S19 intake and completeness engine (research use only).

Built on the shipped contracts in `genoarch_schema` (`CaseSpec`, `CaseIntake`, `completeness_triage`, `TriageResult`), which this package imports and
never edits. Parts: a safe expression language (`expr`), the YAML rule table with its validating loader (`table`), the table-driven rule engine
(`engine`), the synthetic case generator (`synth`). The ledger and restart logic, the prior-variant hand-off, the onset helper and the browser-file
bridge are added in their own modules. Nothing here reads the network, the clock or the environment, except `onset` when asked to read a local
Phenopacket Store sample.
"""
from ._version import __version__
from .bridge import BridgeResult, convert, convert_text, triage_file
from .engine import RuleEngine, triage, triage_raw
from .expr import ExprError, evaluate, parse
from .onset import OnsetResolution, classify_age, classify_gestational_age, not_yet_expected, resolve_onset
from .table import RuleTable, TableError, compile_table, default_table, load_table

__all__ = [
    "BridgeResult", "ExprError", "OnsetResolution", "RuleEngine", "RuleTable", "TableError", "__version__", "classify_age", "classify_gestational_age",
    "compile_table", "convert", "convert_text", "default_table", "evaluate", "load_table", "not_yet_expected", "parse", "resolve_onset", "triage",
    "triage_file", "triage_raw",
]
