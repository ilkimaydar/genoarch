"""The owner decisions this package builds under, each at the specification's recommended default.

Every task of this package that the R12 wave left out because the specification flags it OWNER or LICENCE is built here under the default the
specification recommends, and every output of such a task carries the label ``DEFAULT_ASSUMED`` with the decision id (``_BRIEF_impl_r13.md`` item 9).
The owner has not decided any of these. Nothing here reads a default as a decision: a caller can pass another value to each setting, and each module
has a test that shows the other value changing the output.

Where the specifications give an option letter, ``option`` holds it. Where a decision is only named (its text was not read), ``option`` is ``None`` and
``default`` says so with UNVERIFIED.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

STATUS = "DEFAULT_ASSUMED"


@dataclass(frozen=True)
class Decision:
    """One decision: its id, topic, the recommended default (in the specification's words), where that is stated and the tasks that rest on it."""

    id: str
    topic: str
    default: str
    option: Optional[str]
    source: str
    tasks: Tuple[str, ...]

    def label(self) -> str:
        """The label printed beside every output built under this default, for example ``DEFAULT_ASSUMED SX1-D3(a)``."""
        return "%s %s%s" % (STATUS, self.id, "(%s)" % self.option if self.option else "")


def _d(id_: str, topic: str, default: str, option: Optional[str], source: str, *tasks: str) -> Decision:
    return Decision(id_, topic, default, option, source, tuple(tasks))


DECISIONS: Dict[str, Decision] = {
    d.id: d
    for d in (
        _d(
            "TH25",
            "audit rows: where they are written and how the action names are registered (SX1-01 flag: OWNER SF2 registry)",
            "an audit sink outside the provenance chain with one merged registry; audit actions never enter the chain",
            "a",
            "IFC04_themes.tsv TH25, option a",
            "SX1-01",
        ),
        _d("SX1-D3", "question attestation", "one click per run, in a human session", "a", "SX1 section 10, SX1-D3", "SX1-02"),
        _d(
            "SX1-09/counsel",
            "purge receipts and the 7-day window including backups (flag: counsel, no decision id in the specification)",
            "the 7-day window and 'including backups' are the specification's; counsel review is pending and nothing here is a legal reading",
            None,
            "SX1 section 4 F1c and section 10 row SX1-09",
            "SX1-09",
        ),
        _d(
            "OD-142",
            "error-budget presets or a free alpha",
            "presets only: 0.05, 0.10, 0.20 or the stage default",
            "a",
            "SX1 section 4 F6a, OD-142 (a)",
            "SX1-13",
        ),
        _d("SX1-D6", "source of the settings-tried counter", "the audit chain, so deleting runs cannot lower it", "a", "SX1 section 10, SX1-D6", "SX1-15"),
        _d(
            "SX1-D7",
            "review thresholds for compound and screening steps",
            "V04 picks: 3 scope_guard.deny in 24 hours or 5 lint.refuse in 7 days",
            "a",
            "SX1 section 10, SX1-D7",
            "SX1-18",
        ),
        _d(
            "SX1-D8",
            "who writes the second-author corpus and the card content",
            "a human before outside use; an agent draft stays a draft",
            "a",
            "SX1 section 10, SX1-D8",
            "SX1-21",
            "SX1-24",
        ),
        _d(
            "OD-063",
            "how a validation figure is printed on a method card",
            "a headline prints only beside its strict sibling, with its overlap label (D-130); provisional",
            None,
            "SX1 section 4 17e (the option letters of OD-063 were not read: UNVERIFIED)",
            "SX1-23",
        ),
        _d("SX2-D1", "R1 slices of the run seal", "seal and advisory lookup (12 h)", "b", "SX2 section 10, SX2-D1", "SX2-06", "SX2-08"),
        _d(
            "SX2-D2",
            "cohort size",
            "cohort_max_cases per tier (Free 0, Researcher 50, Lab 500: the specification's picks)",
            "b",
            "SX2 section 10, SX2-D2",
            "SX2-02",
        ),
        _d("SX2-D3", "credit holds of a cohort", "one hold per child run", "b", "SX2 section 10, SX2-D3", "SX2-03"),
        _d(
            "SX2-D4",
            "reviewer replay",
            "own free account, public or synthetic input, five a day, the author may donate; donation waits for an SL06 transfer kind",
            "b",
            "SX2 section 10, SX2-D4",
            "SX2-09",
            "SX2-11",
        ),
        _d(
            "OD-108",
            "teams and workspaces (named by SX2-11, SX2-19 and SX2-20)",
            "UNVERIFIED: the option list was not read; SU1 says teams are dormant at R1 (OD-108 c)",
            None,
            "SX2 section 10 rows SX2-11 and SX2-19; SU1 persona gap closure",
            "SX2-11",
        ),
        _d(
            "OD-053",
            "the container of the local profile",
            "UNVERIFIED: the decision text was not read; S02 T-15 is the base; no container is built or started here",
            None,
            "SX2 section 10 row SX2-13",
            "SX2-13",
        ),
        _d(
            "SX2-D5",
            "bundle distribution",
            "site-built from publisher files only, until OD-018 and the class U terms are read",
            "b",
            "SX2 section 10, SX2-D5",
            "SX2-14",
        ),
        _d(
            "OD-018",
            "gnomAD terms",
            "class C until a human reads the policies page and counsel agrees; redistribute no derived tables",
            "A",
            "DEC02_decision_map.tsv, row OD-018",
            "SX2-14",
        ),
        _d("SX2-D6", "per-member rows of the usage rollup", "admins only", "a", "SX2 section 10, SX2-D6", "SX2-20"),
    )
}


def label(decision_id: str) -> str:
    """The ``DEFAULT_ASSUMED`` label of one decision. An unknown id raises KeyError (a label is never made up)."""
    return DECISIONS[decision_id].label()


def labels(*decision_ids: str) -> List[str]:
    """Labels for several decisions, in the order given."""
    return [label(i) for i in decision_ids]


def decision_table() -> str:
    """The decisions as a Markdown table (id, option, default, tasks), for the README and the report."""
    lines = ["| id | option | default built | tasks |", "|---|---|---|---|"]
    for d in DECISIONS.values():
        lines.append("| %s | %s | %s | %s |" % (d.id, d.option or "-", d.default, ", ".join(d.tasks)))
    return "\n".join(lines)
