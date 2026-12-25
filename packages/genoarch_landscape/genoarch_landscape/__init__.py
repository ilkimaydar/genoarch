"""Genoarch Step 21 (S21): indication and unmet-need landscape and addressable population. Research use only; nothing here recommends a therapy or estimates a
benefit.

Node 1 `indication_landscape` returns, per candidate disease, a prevalence band, dated counts, a direction-independent treatability triage, a knowledge-maturity
stratum and a stop rule for Step 9. Node 2 `addressable_population` labels how many reported observations exist for a gene-disease target, as a lower bound.
Every number carries a source, a version and an as-of date; a source that cannot answer gives a typed status and a lower stratum floor,
never a zero. See README.md.
"""

from ._version import __version__
from .dated import DatedNumber, UndatedKnowledgeError, dated_numbers
from .engine import EngineConfig, LandscapeRun, NodeOutcome, PopulationRun, run_landscape, run_landscape_guarded, run_population
from .epidemiology import band, discordant
from .frame import classify as classify_frame
from .frame import group_definition, join_gene_list
from .maturity import MaturityFacts, merge_sparse_strata, min_cases
from .maturity import assess as assess_maturity
from .models import LandscapeInput, LandscapeOutput, PopulationInput, PopulationOutput
from .render import render_markdown, section
from .resolver import Alignment, resolve
from .sources import ReplaySources, SourceError, Sources
from .stoprule import stop_rule
from .triage import RouteResult
from .triage import triage as triage_routes

__all__ = [
    "Alignment",
    "DatedNumber",
    "EngineConfig",
    "LandscapeInput",
    "LandscapeOutput",
    "LandscapeRun",
    "MaturityFacts",
    "NodeOutcome",
    "PopulationInput",
    "PopulationOutput",
    "PopulationRun",
    "ReplaySources",
    "RouteResult",
    "SourceError",
    "Sources",
    "UndatedKnowledgeError",
    "__version__",
    "assess_maturity",
    "band",
    "classify_frame",
    "dated_numbers",
    "discordant",
    "group_definition",
    "join_gene_list",
    "merge_sparse_strata",
    "min_cases",
    "render_markdown",
    "resolve",
    "run_landscape",
    "run_landscape_guarded",
    "run_population",
    "section",
    "stop_rule",
    "triage_routes",
]
