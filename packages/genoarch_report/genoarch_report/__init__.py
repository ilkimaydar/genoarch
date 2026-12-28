"""genoarch_report: the S17 research findings report and the SX1 17e method cards.

Research use only. The report states no diagnosis, no treatment, dose or recommendation, and no end-to-end error guarantee. It composes stage results by a
monotone rule (a report never claims more than the S05 gate allowed), prints every abstention, and refuses to build unless every claim resolves to an
evidence id and a provenance record.

Public API (see README.md):

    build_report / assemble_or_refuse      input (dict) -> Report, or the refusals (S17-REFUSE-*)
    verify_report                          stored report + its input -> refusals (empty when every check passes)
    render_json / render_markdown / render_html / render
    build_cards / build_card / cards_bundle / coverage_gate    17e method cards, three surfaces, the coverage gate
    replay / replay_case                   counts over a set of cases: built, deterministic, monotone, verified (S17 task 14)
    report_schema / input_schema           the JSON Schema of the contract (generated from the typed models)
    get_template_set / template_digest     versioned wording
"""

from ._version import __version__
from .assemble import assemble_or_refuse, build_report
from .cards import (
    MethodCard,
    build_card,
    build_cards,
    built_cards,
    card_gaps,
    card_hash,
    card_refs,
    cards_bundle,
    coverage_gate,
    extract_block,
    leakage_summary_from_qa,
    parse_card_inputs,
    surface_methods_text,
    surface_report_appendix,
    surface_step_view,
    verify_surface,
)
from .constants import REFUSAL_CODES, RULE_ID, RUO_NOTICE, SECTION_ORDER
from .errors import Refusal, ReportRefused
from .hashing import sha_obj, sha_text
from .lint import scan_text
from .model import Report, S17Input
from .render import FORMATS, build_sections, render, render_html, render_json, render_markdown
from .replay import CaseOutcome, replay, replay_case
from .schema import input_schema, report_schema
from .templates import TEMPLATE_VERSION, TemplateSet, get_template_set, template_digest
from .verify import content_hash, verify_report

__all__ = [
    "CaseOutcome",
    "FORMATS",
    "MethodCard",
    "REFUSAL_CODES",
    "RULE_ID",
    "RUO_NOTICE",
    "Refusal",
    "Report",
    "ReportRefused",
    "S17Input",
    "SECTION_ORDER",
    "TEMPLATE_VERSION",
    "TemplateSet",
    "__version__",
    "assemble_or_refuse",
    "build_card",
    "build_cards",
    "build_report",
    "build_sections",
    "built_cards",
    "card_gaps",
    "card_hash",
    "card_refs",
    "cards_bundle",
    "content_hash",
    "coverage_gate",
    "extract_block",
    "get_template_set",
    "input_schema",
    "leakage_summary_from_qa",
    "parse_card_inputs",
    "render",
    "render_html",
    "render_json",
    "render_markdown",
    "replay",
    "replay_case",
    "report_schema",
    "scan_text",
    "sha_obj",
    "sha_text",
    "surface_methods_text",
    "surface_report_appendix",
    "surface_step_view",
    "template_digest",
    "verify_report",
    "verify_surface",
]
