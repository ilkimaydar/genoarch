"""genoarch_handoff_report: hand-off adapters between pipeline stages (S05 to S08, S06 to S07, S07 and S08 to the report, SX1, SX3, SL08, SL11), their
reasoning tables,
routing words and the report envelope. Research use only. Every adapter is a pure function on the public models of the sibling packages; nothing reads a
clock, a file or a network,
and a value that cannot be converted raises `HandoffRefusal` with a fixed message that never repeats the input.

Choices that a specification leaves to the owner sit in one settings object (`Picks`, `DEFAULT_PICKS`); a result that depends on one is labelled
`DEFAULT_ASSUMED` with its theme id
(`DECISIONS`). The report-model choice (theme TH22) is an owner item and is not defaulted (`report_model_choice`).
"""

from ._version import VERSION as __version__
from .abstentions import MAX_DETAIL, convert_abstention, convert_s06_abstention, fit_detail, fix_denied, resolve_with, template_overruns
from .chain import build_report_input, input_digest, s06_envelope
from .codes import REFUSALS, HandoffRefusal
from .demo import case_view, demo_case_view, demo_label_to_case_id
from .disease import disease_fields, s17_accepts_missing_disease
from .envelope import abstention_for_report, make_envelope
from .hashes import bare, canonical_hash, check_hex, policy_hash, prefixed, rename_digest_fields
from .ids import hgvsg_to_key, id_problems, key_to_display_hgvsg, keys_for_display, variant_id_to_key, variant_text_to_key
from .next_evidence import KINDS, unify_next_evidence
from .pending import OPEN_ITEMS, PendingDecision, decision, pending_register, report_model_choice
from .picks import DECISIONS, DEFAULT_ASSUMED, DEFAULT_PICKS, OWNER_ITEM, REGISTRY, Picks, labels_of
from .pins import pinref_to_report_pin, s07_pin_ids, s08_pin_to_pinref, to_pinref
from .provenance import AuditSink, audit_line, prov_seq, prov_seqs
from .report import measured, s05_posterior
from .review_gate import can, destination_for, evidence_digest, sharing_level, signoff_from_decision, wording_digest
from .s05_s08 import S08Candidate, from_routing_candidate, s08_candidates_from_s05, to_routing_candidate
from .s05_s17 import s05_envelope
from .s06_s07 import S07Plan, asof_args, candidates_for_s07, licence_letter, mechanism_for_s07
from .s07_s17 import rank_link, s07_envelope
from .s08_s17 import s08_envelope
from .status import composed_status, list_gaps, replay_verdict, require_cascade_agreement, s06_stage_word, s17_to_dossier_status, to_skip_code
from .sx_records import run_policy_hash, split_run_request, stage_tokens

__all__ = [
    "DECISIONS",
    "DEFAULT_ASSUMED",
    "DEFAULT_PICKS",
    "KINDS",
    "MAX_DETAIL",
    "OPEN_ITEMS",
    "OWNER_ITEM",
    "REFUSALS",
    "REGISTRY",
    "AuditSink",
    "HandoffRefusal",
    "PendingDecision",
    "Picks",
    "S07Plan",
    "S08Candidate",
    "__version__",
    "abstention_for_report",
    "asof_args",
    "audit_line",
    "bare",
    "build_report_input",
    "can",
    "candidates_for_s07",
    "canonical_hash",
    "case_view",
    "check_hex",
    "composed_status",
    "convert_abstention",
    "convert_s06_abstention",
    "decision",
    "demo_case_view",
    "demo_label_to_case_id",
    "destination_for",
    "disease_fields",
    "evidence_digest",
    "fit_detail",
    "fix_denied",
    "from_routing_candidate",
    "hgvsg_to_key",
    "id_problems",
    "input_digest",
    "key_to_display_hgvsg",
    "keys_for_display",
    "labels_of",
    "licence_letter",
    "list_gaps",
    "make_envelope",
    "measured",
    "mechanism_for_s07",
    "pending_register",
    "pinref_to_report_pin",
    "policy_hash",
    "prefixed",
    "prov_seq",
    "prov_seqs",
    "rank_link",
    "rename_digest_fields",
    "replay_verdict",
    "report_model_choice",
    "require_cascade_agreement",
    "resolve_with",
    "run_policy_hash",
    "s05_envelope",
    "s05_posterior",
    "s06_envelope",
    "s06_stage_word",
    "s07_envelope",
    "s07_pin_ids",
    "s08_candidates_from_s05",
    "s08_envelope",
    "s08_pin_to_pinref",
    "s17_accepts_missing_disease",
    "s17_to_dossier_status",
    "sharing_level",
    "signoff_from_decision",
    "split_run_request",
    "stage_tokens",
    "template_overruns",
    "to_pinref",
    "to_routing_candidate",
    "to_skip_code",
    "unify_next_evidence",
    "variant_id_to_key",
    "variant_text_to_key",
    "wording_digest",
]
