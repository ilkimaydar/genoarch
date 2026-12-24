"""Genoarch S19 intake and completeness engine (research use only).

Built on the shipped contracts in `genoarch_schema` (`CaseSpec`, `CaseIntake`, `completeness_triage`, `TriageResult`), which this package imports and
never edits. Modules: `expr` (safe expression language), `table` (YAML rule table and its validating loader), `engine` (table-driven rule engine),
`equivalence` (engine against the shipped triage), `synth` (synthetic case generator and golden files), `bridge` and `corpus` (the browser page's case file
to the shipped models, and the 177-case run), `ledger` (answers, declines, restart plan, technology-era table), `priors` (prior-variant order),
`handoff` (the c. to g. contract with S04 and F4) and `onset` (age to HPO onset class). Nothing here reads the network, the clock or the environment;
only `onset` reads files outside the package, and only when it is handed a local Phenopacket Store folder to scan.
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
