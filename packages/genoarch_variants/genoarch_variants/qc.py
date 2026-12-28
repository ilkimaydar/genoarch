"""Sample QC from the VCF alone (S02 sections 4.6, 4.7 and 5, tasks T-08, T-09 and the tier part of T-11).

Eight gated checks per sample: Ti/Tv, indel ratio, variant count, mean depth and heterozygous allele balance (technical); het/hom ratio and F_ROH
(biology-sensitive: flagged as findings, never counted towards abstention); contamination (a hard cutoff as well). A check that cannot be computed is
`unassessable`, never `ok`. Each computed check gets a split-conformal outlier p-value against a reference cohort stratum (robust z score; p = (1 + number of
reference scores at least as large) / (n_ref + 1), Bates 2023 as S02 section 5 cites it) and the eight p-values go through Holm at alpha_QC. A stratum smaller
than the Holm minimum (159 at 0.05 for K = 8, 799 at 0.01) is `unreferenced`: shown, not gated.

Not built here: F_ROH (needs bcftools roh and an allele-frequency source), CHARR contamination (needs AD, hom-alt calls and frequencies), ancestry proximity,
and any real reference cohort (task T-09 is flagged OWNER for data). The cohort in `examples/` is synthetic.
"""

from __future__ import annotations

import json
import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Optional

from .models import Finding, QcRow, QcThresholds, S02Variant, SampleCall

TECHNICAL = ("titv", "indel_ratio", "variant_count", "mean_dp", "allele_balance_het")
BIOLOGY = ("het_hom_ratio", "f_roh")
METRICS = (
    "titv",
    "het_hom_ratio",
    "indel_ratio",
    "f_roh",
    "variant_count",
    "mean_dp",
    "allele_balance_het",
    "contamination",
)  # order of the S02 worked example
_TRANSITIONS = frozenset({("A", "G"), ("G", "A"), ("C", "T"), ("T", "C")})
MAD_SCALE = 1.4826  # makes the median absolute deviation comparable to a standard deviation for a normal sample

FINDING_TEXT = {
    "het_hom_ratio": "The heterozygous to homozygous-alternate ratio of {sample} lies outside the reference range for its stratum.",
    "f_roh": "The fraction of the genome in runs of homozygosity of {sample} lies outside the reference range for its stratum.",
}


def min_reference_size(alpha: float, k: int) -> int:
    """Smallest n_ref for which the smallest Holm threshold alpha/k can be reached: 1/(n_ref + 1) <= alpha/k. S02 section 5: 159 at 0.05 and 799 at
    0.01 for k = 8."""
    return math.ceil(round(k / alpha, 9)) - 1


def holm_reject(pvalues: dict[str, float], alpha: float, k: int) -> set[str]:
    """Holm step-down over `k` hypotheses. Fewer p-values than `k` keeps the thresholds of the full family, so it is conservative."""
    rejected: set[str] = set()
    for rank, (name, p) in enumerate(sorted(pvalues.items(), key=lambda item: (item[1], item[0])), start=1):
        if p <= alpha / (k - rank + 1):
            rejected.add(name)
        else:
            break
    return rejected


def conformal_p(value: float, reference: Sequence[float]) -> Optional[float]:
    """Outlier p-value of `value` against the reference values of its stratum, or None when the reference has no spread (a robust z is undefined)."""
    centre = statistics.median(reference)
    spread = MAD_SCALE * statistics.median(abs(r - centre) for r in reference)
    if spread == 0:
        return None
    score = abs(value - centre) / spread
    at_least = sum(1 for r in reference if abs(r - centre) / spread >= score)
    return (1 + at_least) / (len(reference) + 1)


@dataclass(frozen=True)
class QcReference:
    """A reference cohort: stratum -> metric -> values. Synthetic here; a real one is task T-09 (OWNER)."""

    version: str
    strata: dict[str, dict[str, list[float]]]

    @classmethod
    def from_text(cls, text: str) -> "QcReference":
        raw = json.loads(text)
        if raw.get("synthetic") is not True:
            raise ValueError("this release loads synthetic reference cohorts only")
        return cls(version=str(raw["version"]), strata={k: {m: [float(x) for x in v] for m, v in d.items()} for k, d in raw["strata"].items()})


def _carrier_calls(variants: Sequence[S02Variant], sample: str) -> list[tuple[S02Variant, SampleCall]]:
    out = []
    for variant in variants:
        call = variant.calls.get(sample)
        if call is not None and call.gt is not None and any(a == 1 for a in call.gt):
            out.append((variant, call))
    return out


def metric_values(variants: Sequence[S02Variant], sample: str, *, attested_contamination: Optional[float]) -> dict[str, tuple[Optional[float], Optional[str]]]:
    """metric -> (value, why-unassessable). Definitions follow bcftools stats as S02 section 4.6 says; the exact ones are UNVERIFIED (bcftools was not read)."""
    carriers = _carrier_calls(variants, sample)
    ti = tv = ins = dele = het = hom = 0
    depths: list[int] = []
    balances: list[float] = []
    for variant, call in carriers:
        if variant.variant_class == "snv":
            if (variant.ref, variant.alt) in _TRANSITIONS:
                ti += 1
            else:
                tv += 1
        elif variant.variant_class == "insertion":
            ins += 1
        elif variant.variant_class == "deletion":
            dele += 1
        if call.gt is not None and len(call.gt) == 2 and None not in call.gt:
            if call.gt[0] != call.gt[1]:
                het += 1
                if call.ad is not None and sum(call.ad) > 0:
                    balances.append(call.ad[1] / sum(call.ad))
            else:
                hom += 1
        if call.dp is not None:
            depths.append(call.dp)
    out: dict[str, tuple[Optional[float], Optional[str]]] = {
        "titv": (ti / tv, None) if tv else (None, "no transversions"),
        "het_hom_ratio": (het / hom, None) if hom else (None, "no homozygous-alternate calls"),
        "indel_ratio": (ins / dele, None) if dele else (None, "no deletions"),
        "f_roh": (None, "ROH module not built (needs bcftools roh and an allele-frequency source)"),
        "variant_count": (float(len(carriers)), None) if carriers else (None, "no carrier calls"),
        "mean_dp": (sum(depths) / len(depths), None) if depths else (None, "no DP field"),
        "allele_balance_het": (sum(balances) / len(balances), None) if balances else (None, "no AD field"),
        "contamination": (attested_contamination, None) if attested_contamination is not None else (None, "needs AD and hom-alt calls"),
    }
    return out


def qc_rows_for_sample(
    variants: Sequence[S02Variant],
    sample: str,
    *,
    stratum: str,
    reference: Optional[QcReference],
    th: QcThresholds,
    multi: bool,
    attested_contamination: Optional[float],
) -> list[QcRow]:
    """The eight rows of one sample with p-values, Holm decisions and states."""
    values = metric_values(variants, sample, attested_contamination=attested_contamination)
    label = sample if multi else None
    need = min_reference_size(th.alpha_qc, th.holm_k)
    ref_stratum = reference.strata.get(stratum) if reference else None
    rows: dict[str, QcRow] = {}
    pvalues: dict[str, float] = {}
    for metric in METRICS:
        value, why = values[metric]
        if value is None:
            rows[metric] = QcRow(metric=metric, value=None, gated=True, state="unassessable", why=why, sample=label)
            continue
        value = round(value, 4)
        ref_values = ref_stratum.get(metric) if ref_stratum else None
        if metric == "contamination":
            state = "flagged" if value > th.contamination_cutoff else "ok"
            rows[metric] = QcRow(
                metric=metric, value=value, stratum="attested", gated=True, state=state, why="attested by the lab, never verified here", sample=label
            )
            continue
        if not ref_values or len(ref_values) < need:
            n_ref = len(ref_values) if ref_values else 0
            rows[metric] = QcRow(
                metric=metric,
                value=value,
                stratum=stratum,
                n_ref=n_ref,
                gated=True,
                state="unreferenced",
                why=f"reference stratum has {n_ref} values, at least {need} are needed",
                sample=label,
            )
            continue
        p = conformal_p(value, ref_values)
        if p is None:
            rows[metric] = QcRow(
                metric=metric,
                value=value,
                stratum=stratum,
                n_ref=len(ref_values),
                gated=True,
                state="unreferenced",
                why="reference has no spread",
                sample=label,
            )
            continue
        p = round(p, 4)
        pvalues[metric] = p
        rows[metric] = QcRow(metric=metric, value=value, stratum=stratum, n_ref=len(ref_values), p=p, gated=True, state="ok", sample=label)
    for metric in holm_reject(pvalues, th.alpha_qc, th.holm_k):
        rows[metric] = rows[metric].model_copy(update={"state": "flagged"})
    return [rows[m] for m in METRICS]


def tier_of_rows(rows: Sequence[QcRow], *, build_verified: bool, capped: bool) -> Optional[str]:
    """S02 section 5 tiers for one sample: None means abstain (two or more technical checks rejected), then C, A and B as the section defines them.

    Contamination is not read here (VER11-024): it is a hard cutoff that the pipeline applies on its own, before the tier, so a row set whose only flag is
    contamination returns a tier from this function while the run abstains with CONTAMINATION (at 0.03 the run passes, above it the run abstains).
    """
    flagged_technical = sum(1 for r in rows if r.metric in TECHNICAL and r.state == "flagged")
    if flagged_technical >= 2:
        return None
    if flagged_technical == 1:
        return "C"
    assessed = all(r.state in ("ok", "flagged") for r in rows)
    return "A" if (build_verified and assessed and not capped) else "B"


def findings_from_rows(rows: Sequence[QcRow]) -> list[Finding]:
    """Biology-sensitive checks that Holm rejected become findings and never gate (S02 section 4.7)."""
    out = []
    for row in rows:
        if row.metric in BIOLOGY and row.state == "flagged":
            who = row.sample or "the sample"
            out.append(
                Finding(
                    code=f"{row.metric.upper()}_OUTLIER",
                    text=FINDING_TEXT[row.metric].format(sample=who) + " This is a biological signal and does not block analysis.",
                )
            )
    return out


def worst_tier(tiers: Sequence[Optional[str]]) -> Optional[str]:
    """The least favourable tier over samples; any abstention wins. Package decision (UNVERIFIED): the spec has one tier per file."""
    if any(t is None for t in tiers):
        return None
    order = {"A": 0, "B": 1, "C": 2}
    return max(tiers, key=lambda t: order[t]) if tiers else "B"  # type: ignore[index]
