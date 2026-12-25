"""Step 15: the translation package (S15 dossier assembler and the six data blocks of SB12, 15b to 15g).

Research use only. The package predicts, calibrates and recommends nothing. It builds six data blocks an expert can check against a source, assembles
one dated dossier with a complete abstention ledger and an UNVERIFIED register, renders it deterministically to JSON and Markdown, and refuses to export
it when any of twelve checks fails. It reads no network and no clock. See the README for the worked example and the list of integration shims.

Not built: sub-steps 15h to 15m (IMP42), live clients for ClinicalTrials.gov, Orphadata, Grants.gov and patent sources,
and production adapters for Steps 1 to 14.
"""

from __future__ import annotations

from ._version import __version__
from .assemble import ASSEMBLER_VERSION, DossierRefused, assemble, assemble_from_dict
from .builders import (
    AggregateOutputRefused,
    PlanRefused,
    UnsignedRowsRefused,
    build_s15b,
    build_s15c,
    build_s15d,
    build_s15e,
    build_s15f,
    build_s15g,
    handoff_block,
    issue_plan,
    route_person_question,
)
from .checks import CHECK_ORDER, Refusal, check_sources_and_dates, run_checks
from .dossier import Dossier, DossierInput
from .egress import Egress, NetworkRefusedError, OutboundRefused
from .inputs import BlockCase
from .ledger import adapt as build_abstention_ledger
from .ledger import check_ledger
from .lint import lint_tree
from .models import BlockOutput, Measured, Quoted
from .render import render_json, render_markdown

__all__ = [
    "__version__",
    "ASSEMBLER_VERSION",
    "CHECK_ORDER",
    "AggregateOutputRefused",
    "BlockCase",
    "BlockOutput",
    "Dossier",
    "DossierInput",
    "DossierRefused",
    "Egress",
    "Measured",
    "NetworkRefusedError",
    "OutboundRefused",
    "PlanRefused",
    "Quoted",
    "Refusal",
    "UnsignedRowsRefused",
    "assemble",
    "assemble_from_dict",
    "build_abstention_ledger",
    "build_s15b",
    "build_s15c",
    "build_s15d",
    "build_s15e",
    "build_s15f",
    "build_s15g",
    "check_ledger",
    "check_sources_and_dates",
    "handoff_block",
    "issue_plan",
    "lint_tree",
    "render_json",
    "render_markdown",
    "route_person_question",
    "run_checks",
]
