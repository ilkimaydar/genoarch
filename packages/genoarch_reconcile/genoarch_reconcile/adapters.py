"""Adapters to the packages that feed or consume this one, composed by import (nothing is copied or edited there).

* S01 (`genoarch_phenotyping`): `s01_evidence_from_step1` turns the Step 1 ranking and gate result into the `S01Evidence` that S05 reads, and
  `gene_links_from_ranking` reads the gene lists that `RankedDisease` carries (S05 request R1 notes that S01 disease rows have none in the spec).
* S19 (`genoarch_schema`): `ledger_from_case` turns the prior-testing ledger of a `CaseSpec` into the 5b ledger; an unknown status is a missing
  ledger, not an empty one.
* 5b producers: S01 `next_phenotypes` and S04 `vus_resolution` become 5b candidates with the producer's own number passed through with its unit.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Optional

from genoarch_phenotyping import NextPhenotype, Ranking, S1dResult
from genoarch_schema import CaseSpec

from .models_s05 import CalibrationCertificate, GeneDiseaseLink, S01Disease, S01Evidence, S04Variant, S05Result
from .models_sb5 import Candidate, Hyp5b, Ledger, S05Ref

S04_CODE_KIND = (("PS2", "parental_genotypes", "C2"), ("PM6", "parental_genotypes", "C2"), ("PP1", "segregation", "C2"),
                 ("PS3", "functional_assay", "C3"), ("BS3", "functional_assay", "C3"))  # evidence code -> kind and cost class: this package's picks, UNVERIFIED


def s01_evidence_from_step1(ranking: Ranking, s1d: S1dResult, *, names: Optional[Mapping[str, str]] = None, ontology_release: str, annotation_release: str,
                            calibration_run_id: str, no_known_gene_mass: float, open_world_p: Optional[float] = None) -> S01Evidence:
    """S05's phenotype input from Step 1's ranking and its 1d verdict. The three release and mass arguments are not on `Ranking`; the caller supplies them."""
    names = names or {}
    diseases = [S01Disease(id=d.id, name=names.get(d.id, d.id), posterior=d.posterior) for d in ranking.diseases]
    return S01Evidence(ontology_release=ontology_release, annotation_release=annotation_release, calibration_run_id=calibration_run_id, diseases=diseases,
                       no_known_gene_mass=no_known_gene_mass, open_world_p=open_world_p, verdict=s1d.verdict)


def gene_links_from_ranking(ranking: Ranking) -> list[GeneDiseaseLink]:
    """One gene-disease link per gene listed on a ranked disease."""
    return [GeneDiseaseLink(gene=g, disease_id=d.id) for d in ranking.diseases for g in d.genes]


def ledger_from_case(case: CaseSpec) -> Optional[Ledger]:
    """The 5b ledger from the S19 prior-testing ledger: None when the status is UNKNOWN (unknown is not 'none done'), an empty ledger for NONE_DONE,
    otherwise one lower-case key per listed method (for example `exome`, `rna_seq`). The key convention is this package's own (UNVERIFIED)."""
    if case.prior_tests_status == "UNKNOWN":
        return None
    return Ledger(tests_done=sorted({t.method.lower() for t in case.prior_tests}))


def s05_ref_from_result(result: S05Result, certificate: Optional[CalibrationCertificate] = None) -> S05Ref:
    """The 5b view of an S05 result: score = log_lr_phenotype + log_lr_genotype per hypothesis (SB5 section 2). A fitted NOTA offset shifts every
    hypothesis score, which the softmax cannot tell from a NOTA score of minus the offset, so that is how it is carried."""
    out = result.output
    offset = certificate.nota_offset if certificate is not None else 0.0
    return S05Ref(hypotheses=[Hyp5b(rank=h.rank, score=h.log_lr_phenotype + h.log_lr_genotype) for h in out.hypotheses], nota_score=-offset,
                  temperature=out.temperature)


def candidates_from_s01_next(next_phenotypes: Sequence[NextPhenotype], target_ranks: Sequence[int] = (1, 2)) -> list[Candidate]:
    """Rule items from Step 1's `next_phenotypes`: S01's gain is under S01's own prior, so it is passed through with that unit, never as S05 bits."""
    return [Candidate(id=f"s01-next-{n.id}", kind="extra_hpo_terms", source="S01", cost_class="C1", target_ranks=list(target_ranks),
                      detail=f"Whether {n.id} ({n.label}) is present in the person.",
                      source_value={"name": "eig_bits", "value": n.gain, "unit": "S01 bits under S01's own prior, not S05's rule"}) for n in next_phenotypes]


def candidates_from_s04(variants: Sequence[S04Variant], rank_of_variant: Mapping[str, int]) -> list[Candidate]:
    """Rule items from S04 `vus_resolution` rows: each row's number is passed through unchanged with the unit 'S04 units, not bits' (SB5 section 4)."""
    out = []
    for v in variants:
        for i, row in enumerate(v.vus_resolution):
            code = str(row.get("evidence_code", ""))
            kind, cost = next(((k, c) for key, k, c in S04_CODE_KIND if key in code), ("variant_reclassification", "C1"))
            gain = row.get("info_gain_bits", row.get("gain_per_cost"))
            name = "info_gain_bits" if "info_gain_bits" in row else "gain_per_cost"
            ranks = [rank_of_variant[v.id]] if v.id in rank_of_variant else []
            out.append(Candidate(id=f"s04-{v.id}-{i}", kind=kind, source="S04", cost_class=cost, target_ranks=ranks,
                                 detail=f"S04 resolving test ({code or 'no code'}) for variant {v.id}.",
                                 source_value=None if gain is None else {"name": name, "value": gain, "unit": "S04 units, not bits"}))
    return out
