"""genoarch_dossier_blocks_ext: the leftovers of SB12 (translation sub-blocks 15b to 15g) built around ``genoarch_translation``.

Research use only. Every output is a draft for a person to read; nothing is sent and no live service is called. Modules (SB12 task ids):

- ``defaults`` the recommended-default machinery: one settings object, DEFAULT_ASSUMED or OWNER_SETTING labels with decision ids (SB12-D3 to D10, OD-136)
- ``lint_gate`` SB12-03: extension rules over the sibling lint list, corpus measurement, the AT-15G gate (open until a second author's corpus)
- ``cards`` SB12-04: the 23 text cards of SB12 section 5 with their gates
- ``outcomes_client`` SB12-05: the ClinicalTrials.gov study client (replay-tested, spaced, with back-off)
- ``classify`` SB12-08, ``at15b`` SB12-09, ``directory`` SB12-10/11/12, ``programmes_ext`` SB12-16/17, ``patents_ext`` SB12-18,
  ``grants_client`` SB12-19, ``resources_ext`` SB12-23
- ``acceptance`` the machine-checkable part of AT-15B to AT-15F and two checks of AT-15G
- ``example`` the worked example (``python -m genoarch_dossier_blocks_ext --out DIR``)
"""

from ._version import __version__
from .acceptance import Check, ExampleData, render_checks, run_all
from .base import SYNTHETIC_NOTICE, Ext, fixed_clock, unverified
from .defaults import DECISIONS, DEFAULT_SETTINGS, LICENCE_ASSUMPTIONS, DefaultLabel, DefaultSettings, label, labels, licence_label
from .grants_client import GrantsSearchAdapter, fetch_grants
from .lint_gate import CorpusReport, LintGate, measure_corpus
from .outcomes_client import CtgovStudyAdapter, OutcomeRun, fetch_outcomes, outcome_block
from .patents_ext import SourceNotEnabled, build_patents
from .terms import TermsLedger, TermsRecord

__all__ = [
    "DECISIONS",
    "DEFAULT_SETTINGS",
    "LICENCE_ASSUMPTIONS",
    "SYNTHETIC_NOTICE",
    "Check",
    "CorpusReport",
    "CtgovStudyAdapter",
    "DefaultLabel",
    "DefaultSettings",
    "ExampleData",
    "Ext",
    "GrantsSearchAdapter",
    "LintGate",
    "OutcomeRun",
    "SourceNotEnabled",
    "TermsLedger",
    "TermsRecord",
    "__version__",
    "build_patents",
    "fetch_grants",
    "fetch_outcomes",
    "fixed_clock",
    "label",
    "labels",
    "licence_label",
    "measure_corpus",
    "outcome_block",
    "render_checks",
    "run_all",
    "unverified",
]
