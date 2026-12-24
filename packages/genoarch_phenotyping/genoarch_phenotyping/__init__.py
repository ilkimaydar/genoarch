"""Step 1 deterministic parts: 1a lexical text-to-HPO proposer, 1b normalisation, 1d specificity gate (S01, release R1.0).

Lexical and rule-based. No clinical accuracy claim is made for any of it: every metric in the repository is on a synthetic corpus and says
nothing about real clinical text. When ranking accuracy is mentioned anywhere, state the strict pair with the headline: disease top-1 0.232
(95% interval 0.175 to 0.284) with the case's own paper withheld (E0b, provisional AI-agent run), against 0.613 with it in the index.
"""
from ._version import LEXICAL_RULES_VERSION, __version__
from .aspects import AspectTable, load_aspects
from .chains import ReplacedBy, load_replaced_by
from .lexicon import Lexicon
from .models import Abstain, S1aResult, S1aTerm, S1bResult, S1dResult, Step1Result
from .normalise import Finding, Normaliser, findings_from_phenotype_terms, findings_from_s1a
from .proposer import LexicalProposer

__all__ = [
    "Abstain", "AspectTable", "Finding", "LEXICAL_RULES_VERSION", "LexicalProposer", "Lexicon", "Normaliser", "ReplacedBy", "S1aResult", "S1aTerm",
    "S1bResult", "S1dResult", "Step1Result", "__version__", "findings_from_phenotype_terms", "findings_from_s1a", "load_aspects", "load_replaced_by",
]
