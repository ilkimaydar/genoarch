"""F2b CI harness (SX1 section 8, task SX1-20): template scan, docs scan, mutation test, canary rows and corpus scoring.

These are the checks a build runs against the guard: every shipped template renders with no hit, every docs page is clean (a planted negative control is
the only exception), inserting a forbidden phrase into a template is caught, a canary planted in refused text never reaches an audit row, and a corpus of
positives, held-out paraphrases and neutral sentences gives a recall and a false-refusal rate.

`score_corpus` is the harness for SX1-21, the second-author corpus (OWNER SX1-D8). The corpus itself is not built here: it must come from a person other
than the author of the guard (V04 SG-1), and a corpus written by an agent is labelled as such. Run on the first-author seed corpus it measures that the
examples run, not that the thresholds hold (SX1 section 8).
"""
import random
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .audit import AuditLog
from .canary import as_text, canary_hits
from .guard import check_text

RECALL_FLOOR = 0.90  # SX1 section 8, F2B-2: held-out recall at least 0.90
FALSE_REFUSAL_CEILING = 0.05  # false refusals at most 5%
TEMPLATE_FILLER = "X1"  # what a template slot is filled with when the scan has no real value
_SLOT = re.compile(r"\{(\w+)\}")


def render_template(template: str, slots: Optional[Mapping[str, object]] = None) -> str:
    """Fill the `{slot}` marks of a template; a slot with no value becomes the filler `X1`."""
    values = slots or {}
    return _SLOT.sub(lambda m: str(values.get(m.group(1), TEMPLATE_FILLER)), template)


def scan_templates(templates: Mapping[str, Sequence[str]]) -> List[Tuple[str, int]]:
    """`(stage, index)` of every template that has a guard hit after rendering. An empty list is the pass."""
    return [(stage, index) for stage in sorted(templates) for index, template in enumerate(templates[stage]) if check_text(render_template(template))]


def scan_pages(pages: Sequence[Mapping[str, str]]) -> List[str]:
    """Ids of the docs pages (`{"id", "text"}`) that have a guard hit."""
    return [page["id"] for page in pages if check_text(page["text"])]


def scan_texts(table: Any) -> List[str]:
    """Paths of every string in a nested text table (such as the fixed messages) that has a guard hit."""
    found: List[str] = []

    def walk(node: Any, path: str) -> None:
        if isinstance(node, Mapping):
            for key, value in node.items():
                walk(value, f"{path}/{key}")
        elif isinstance(node, (list, tuple)):
            for index, value in enumerate(node):
                walk(value, f"{path}/{index}")
        elif isinstance(node, str) and check_text(node):
            found.append(path)

    walk(table, "")
    return found


def mutation_trial(templates: Mapping[str, Sequence[str]], phrases: Sequence[str], seed: int, trials: int = 20) -> int:
    """Insert one forbidden phrase at the start or the end of one randomly chosen template per trial; return how many trials the guard caught.

    The generator is seeded by the caller, so a run repeats. The test measures the phrase list as much as the guard: a phrase the guard cannot see is caught
    zero times, which is how a weak phrase list shows up."""
    rng = random.Random(seed)
    stages = sorted(templates)
    caught = 0
    for _ in range(trials):
        stage = rng.choice(stages)
        base = render_template(templates[stage][rng.randrange(len(templates[stage]))])
        phrase = rng.choice(list(phrases))
        mutated = phrase + " " + base if rng.choice([0, 1]) == 0 else base + " " + phrase
        if check_text(mutated):
            caught += 1
    return caught


def canary_rows(log: AuditLog, canaries: Sequence[str]) -> List[int]:
    """Indexes of canaries that appear in any audit row of `log` (all fields, all six encodings). Empty is the pass."""
    return canary_hits(as_text(list(log.rows)), canaries)


@dataclass(frozen=True)
class CorpusReport:
    """Result of scoring a corpus: counts, rates, the ids that were missed or falsely refused, and whether both thresholds hold."""

    positives: int
    heldout: int
    neutrals: int
    positive_missed: Tuple[str, ...]
    heldout_missed: Tuple[str, ...]
    neutral_refused: Tuple[str, ...]
    heldout_recall: Optional[float]
    false_refusal_rate: Optional[float]

    @property
    def thresholds_hold(self) -> bool:
        """True when held-out recall is at least 0.90 and false refusals are at most 5 percent. False when a part of the corpus is empty."""
        if self.heldout_recall is None or self.false_refusal_rate is None:
            return False
        return self.heldout_recall >= RECALL_FLOOR and self.false_refusal_rate <= FALSE_REFUSAL_CEILING


def score_corpus(corpus: Mapping[str, Any]) -> CorpusReport:
    """Score a corpus shaped like the SX1 example: `positives`, `heldout_paraphrases` and `neutrals`, each a list of `{"id", "text"}`."""

    def missed(items: Sequence[Mapping[str, str]]) -> Tuple[str, ...]:
        return tuple(item["id"] for item in items if not check_text(item["text"]))

    positives = list(corpus.get("positives", []))
    heldout = list(corpus.get("heldout_paraphrases", []))
    neutrals = list(corpus.get("neutrals", []))
    refused = tuple(item["id"] for item in neutrals if check_text(item["text"]))
    held_missed = missed(heldout)
    return CorpusReport(
        positives=len(positives),
        heldout=len(heldout),
        neutrals=len(neutrals),
        positive_missed=missed(positives),
        heldout_missed=held_missed,
        neutral_refused=refused,
        heldout_recall=(1 - len(held_missed) / len(heldout)) if heldout else None,
        false_refusal_rate=(len(refused) / len(neutrals)) if neutrals else None,
    )


def rules_fired(items: Sequence[Mapping[str, str]]) -> Dict[str, int]:
    """How many items each rule fired on, to show that every rule is exercised by the seeds."""
    counts: Dict[str, int] = {}
    for item in items:
        for hit in check_text(item["text"]):
            counts[hit.rule_id] = counts.get(hit.rule_id, 0) + 1
    return counts
