"""genoarch_privacy_ext: the SF3 leftovers beside `genoarch_privacy` (research use only; every input here is synthetic).

What is added: the generalisation ladder inputs and proposal (F3-08), a pinned reference corpus with label expiry (F3-07), a pinned label table
(F3-03), the VCF header policy (F3-06), keyed case tokens (F3-11), the egress choke point `egress_send` (F3-10), the canary audit (F3-12), the recall
harness (F3-13), the acceptance suite and gate report (F3-14) and the cgr 1.1 proposal (F3-01). Nothing here labels a payload de-identified, and
nothing here sends anything: the default sender refuses.
"""

from ._version import __version__
from .canary import AuditResult, Sinks, make_canaries, run_canary_audit, scan_sinks
from .cgr_proposal import cgr_delta, projection_conflicts, reader_row
from .corpus_pin import CorpusPin, label_status, pin_of, select_as_of, verify_pin
from .egress import EgressDeps, EgressLedger, EgressRefused, EgressResult, RecordingSender, RefusingSender, egress_send
from .gate import GateReport, Row, cp_upper, run_acceptance
from .headers import HeaderPlan, plan_vcf_headers
from .label_pin import LabelPin, pin_label_table, verify_label_pin
from .ladder import GeneralisationProposal, ladder_views, propose_generalisation
from .terms import DEFAULT_TERMS, ProviderTerms, terms_for
from .tokens import case_tokens

__all__ = [
    "AuditResult",
    "CorpusPin",
    "DEFAULT_TERMS",
    "EgressDeps",
    "EgressLedger",
    "EgressRefused",
    "EgressResult",
    "GateReport",
    "GeneralisationProposal",
    "HeaderPlan",
    "LabelPin",
    "ProviderTerms",
    "RecordingSender",
    "RefusingSender",
    "Row",
    "Sinks",
    "__version__",
    "case_tokens",
    "cgr_delta",
    "cp_upper",
    "egress_send",
    "label_status",
    "ladder_views",
    "make_canaries",
    "pin_label_table",
    "pin_of",
    "plan_vcf_headers",
    "projection_conflicts",
    "propose_generalisation",
    "reader_row",
    "run_acceptance",
    "run_canary_audit",
    "scan_sinks",
    "select_as_of",
    "terms_for",
    "verify_label_pin",
    "verify_pin",
]
