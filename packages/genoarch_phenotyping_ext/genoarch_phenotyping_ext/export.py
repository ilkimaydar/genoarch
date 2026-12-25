"""S01-14: export what Step 1 leaves for the cascade (L1) and for next-evidence recommendation (L4), and for S05.

* L1 (risk ledger): `selection_record` becomes a ledger row in the shape S02 section 2 gives (`stage`, `alpha_spent`, `guarantee`, `stratum`,
  `n_cal`; `q_hat` is added because the S01 record carries it). The guarantee is `none` unless the caller names the run that supports a stronger
  one: S01 section 4 says the marginal conformal guarantee does not hold given a proceed verdict, and whether the rule meets the selection-conditional
  conditions is UNVERIFIED (task S01-13). An abstention spends no budget.
* L4: each `next_evidence` item becomes a genoarch_reconcile `NextEvidence` (S05 section 2: kind `extra_hpo_terms`, source `S01`).
* S05: `to_step1_evidence` builds the `S01Evidence` that genoarch_reconcile reads, through its own adapter, from the run's ranking and provenance.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_phenotyping.models import S1dResult
from genoarch_reconcile import NextEvidence as L4NextEvidence
from genoarch_reconcile import S01Evidence
from genoarch_reconcile.adapters import s01_evidence_from_step1

from . import constants as C
from .step1 import Step1Run


@dataclass(frozen=True)
class SelectionExport:
    """The two exports of one result."""

    l1_row: dict[str, Any]
    l4_items: tuple[L4NextEvidence, ...]


def risk_ledger_row(s1d: S1dResult, *, guarantee: str = C.DEFAULT_GUARANTEE, evidence_id: Optional[str] = None) -> dict[str, Any]:
    """The L1 ledger row for one 1d result. A guarantee other than `none` needs `evidence_id`, the id of the run that supports it."""
    if guarantee not in C.L1_GUARANTEES:
        raise ValueError(f"guarantee must be one of {', '.join(C.L1_GUARANTEES)}")
    if guarantee != "none" and not evidence_id:
        raise ValueError("a guarantee other than 'none' needs the id of the run that supports it")
    record = s1d.selection_record
    if record is None:
        return {"stage": C.STAGE, "alpha_spent": 0.0, "guarantee": "none", "stratum": "none", "n_cal": 0}
    row: dict[str, Any] = {
        "stage": C.STAGE, "alpha_spent": record.alpha_spent, "guarantee": guarantee, "stratum": record.stratum, "n_cal": record.n_cal, "q_hat": record.q_hat,
    }
    if evidence_id:
        row["guarantee_evidence"] = evidence_id
    return row


def next_evidence_items(
    s1d: S1dResult, *, labels: Optional[Mapping[str, str]] = None, target_ranks: Sequence[int] = C.DEFAULT_TARGET_RANKS,
) -> tuple[L4NextEvidence, ...]:
    """The L4 items of one 1d result, in the order 1d gave them. `labels` names the HPO ids in the detail text."""
    labels = labels or {}
    items: list[L4NextEvidence] = []
    for item in s1d.next_evidence:
        if item.type == "phenotype" and item.id is not None:
            detail = f"Whether {item.id} ({labels.get(item.id, item.id)}) is present in the person."
        elif item.type == "text":
            detail = "Fuller case text, so that more findings can be read from it."
        else:
            raise ValueError("a phenotype item needs an HPO id")
        items.append(L4NextEvidence(kind=C.L4_KIND, source=C.L4_SOURCE, target_ranks=list(target_ranks), detail=detail, gain=item.gain))
    return tuple(items)


def export_selection(run: Step1Run, *, guarantee: str = C.DEFAULT_GUARANTEE, evidence_id: Optional[str] = None) -> SelectionExport:
    """Both exports of one run; the labels of the next findings come from the run's own `s1c`."""
    s1c = run.output.s1c
    labels = {n.id: n.label for n in s1c.next_phenotypes} if s1c is not None else {}
    return SelectionExport(
        l1_row=risk_ledger_row(run.output.s1d, guarantee=guarantee, evidence_id=evidence_id),
        l4_items=next_evidence_items(run.output.s1d, labels=labels),
    )


def to_step1_evidence(run: Step1Run, *, names: Optional[Mapping[str, str]] = None) -> S01Evidence:
    """S05's phenotype input from a run (S05 section 2, `Step1Evidence`). Raises when ranking did not run: S05 then works genotype-led."""
    s1c = run.output.s1c
    if run.ranking is None or s1c is None:
        raise ValueError("ranking did not run, so there is no phenotype evidence for S05 (it runs genotype-led)")
    known = {d.id: d.name for d in s1c.diseases}
    known.update(names or {})
    stamp = run.output.provenance
    return s01_evidence_from_step1(
        run.ranking, run.output.s1d, names=known, ontology_release=stamp.ontology_release, annotation_release=stamp.annotation_release,
        calibration_run_id=stamp.calibration_run_id or C.NO_CALIBRATION, no_known_gene_mass=s1c.uncertainty.no_known_gene_mass, open_world_p=s1c.open_world.p,
    )
