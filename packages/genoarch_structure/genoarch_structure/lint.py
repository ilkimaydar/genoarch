"""A stand-in wording lint for Step 10 messages (research use only).

This is NOT the production scope guard (the forbidden-content module proposed in the scope-guard audit is not built). It is a small, honest
check for the example outputs: a message may not use clinical or design wording, and every stop message must end with the research-use notice.
Known limits: a plain word list with a single-window match, no Unicode normalisation, no negation handling, no synonyms.
"""

import re

from .config import NOTICE

# Word stems that would turn a research hypothesis into clinical or design wording. The spec's own messages never use them.
FORBIDDEN_STEMS = (
    "diagnos",
    "pathogenic",
    "patient-ready",
    "prescri",
    "dosage",
    "dose ",
    "therapy",
    "treatment",
    "cure",
    "synthes",
    "lead compound",
    "design a",
)
_PATTERN = re.compile("|".join(re.escape(s) for s in FORBIDDEN_STEMS), re.IGNORECASE)


def lint_message(text: str) -> list[str]:
    """Problems found in one message: forbidden wording, or a missing research-use notice. An empty list means the stand-in lint found none."""
    problems = [f"forbidden wording: {m.group(0).strip()!r}" for m in _PATTERN.finditer(text)]
    if not text.rstrip().endswith(NOTICE):
        problems.append("message does not end with the research-use notice")
    return problems
