"""Genoarch S19 intake leftovers (research use only).

Built on `genoarch_schema` (the shipped intake contracts) and `genoarch_intake` (the rule engine, ledger, restart plan, prior-variant order, hand-off
contract and onset helper), imported and never edited. Adds the consumer adapters (S01, S02 and 2b, S03, S04, S08), the layer-L4 items for S05, the c. to g.
mapper over the annotation step's reference, the UDPINT code system, the gene allow-list guard, the validator job plan and the assessment glue object.
Nothing here reads the network, the clock or the environment.
"""
from ._version import __version__
from .allowlist import GeneAllowList, guarded_triage, screen_genes
from .assessment import IntakeAssessment, assess, assess_document, assessment_digest, assessment_text
from .l4 import S19NextEvidence, merge_before_assays, to_next_evidence
from .mapper import AnnotateTranscriptMapper, snapshot_for
from .policy import DEFAULT_ASSUMED, DEFAULT_POLICY, AdapterAbstention, AdapterPolicy
from .s01 import to_s01
from .s02 import to_s02
from .s03 import to_s03
from .s04 import to_s04
from .s08 import to_s08, trigger_events

__all__ = [
    "AdapterAbstention", "AdapterPolicy", "AnnotateTranscriptMapper", "DEFAULT_ASSUMED", "DEFAULT_POLICY", "GeneAllowList", "IntakeAssessment",
    "S19NextEvidence", "__version__", "assess", "assess_document", "assessment_digest", "assessment_text", "guarded_triage", "merge_before_assays",
    "screen_genes", "snapshot_for", "to_next_evidence", "to_s01", "to_s02", "to_s03", "to_s04", "to_s08", "trigger_events",
]
