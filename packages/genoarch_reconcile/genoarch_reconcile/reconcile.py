"""S05 `reconcile`: join the Step 1 phenotype ranking with variant evidence into one posterior over hypotheses plus NOTA, then gate it.

Method follows S05 sections 4, 5 and 7. Scores are log-odds against NOTA, posterior = softmax(score / T) with the NOTA score fixed at 0, the gate
answers only when a hypothesis (not NOTA) leads, its posterior reaches the certificate's threshold and the certificate matches the run's pins.
No trained weights exist: the score is the v0 sum in `ScoreWeights` and every certificate in this repository is synthetic. Nothing here produces a
diagnosis; the output is a ranked list for hypothesis generation, research use only.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any, Optional

from genoarch_interop import is_canonical_key

from . import constants as C
from ._base import dump
from ._version import MODEL_VERSION
from .models_s05 import (
    CalibrationCertificate,
    FeatureContext,
    FeatureRow,
    Gate,
    Hypothesis,
    NextEvidence,
    S04Variant,
    S05Input,
    S05Output,
    S05Resources,
    S05Result,
    ScoreWeights,
)

ABSTENTION_REASON = {"below_threshold": "below_threshold", "nota_leads": "no_evidence_found", "calibration_void": "input_out_of_domain",
                     "upstream_abstained": "upstream_abstained"}  # S05 section 5 and section 7 (A10 reasons)


def softmax(scores: Sequence[float], temperature: float) -> list[float]:
    """softmax(score / T) with the usual max shift."""
    z = [s / temperature for s in scores]
    top = max(z)
    e = [math.exp(v - top) for v in z]
    total = math.fsum(e)
    return [v / total for v in e]


def entropy_bits(p: Sequence[float]) -> float:
    """Shannon entropy in bits (zero terms skipped)."""
    return -math.fsum(x * math.log2(x) for x in p if x > 0)


def logit(p: float) -> float:
    q = min(max(p, C.PROBABILITY_EPS), 1 - C.PROBABILITY_EPS)
    return math.log(q / (1 - q))


# -------------------------------------------------------------------------------------------------------------- candidates and features
def _merge(disease_id: str, crosswalk: Mapping[str, str]) -> str:
    return crosswalk.get(disease_id, disease_id)


def _model_variants(inp: S05Input, gene: str) -> tuple[Optional[str], Optional[list[str]]]:
    """The S03 model group that lists `gene` and its variants (union over the group's entries); None when no model lists the gene."""
    for group in sorted(inp.models):
        listed = [v for m in inp.models[group] if m.gene == gene for v in m.variants]
        if listed:
            return group, sorted(set(listed))
    return None, None


def _variant_p(v: S04Variant) -> tuple[float, str]:
    """S05 section 4: S04 `p_calibrated`, else `p_bayes` as an uncalibrated feature; a variant whose tier is withheld contributes `p_bayes` only (section 7)."""
    if v.tier is not None and v.p_calibrated is not None:
        return v.p_calibrated, "p_calibrated"
    return v.p_bayes, "p_bayes"


def build_features(inp: S05Input, resources: S05Resources) -> tuple[list[dict[str, Any]], FeatureContext]:
    """Candidate hypotheses and their feature rows: the union of Step 1's top diseases and, for each gene carrying a retained variant, its diseases
    (S05 section 4), merged through the MONDO crosswalk. Returns plain rows (a dict per hypothesis) and the case-level context."""
    crosswalk = resources.mondo_crosswalk
    step1 = inp.phenotype.diseases[: C.STEP1_SHORTLIST] if inp.phenotype is not None else []
    step1 = sorted(step1, key=lambda d: (-d.posterior, d.id))
    merged_post: dict[str, float] = defaultdict(float)
    sources: dict[str, set[str]] = defaultdict(set)
    names: dict[str, str] = {}
    for d in step1:
        key = _merge(d.id, crosswalk)
        merged_post[key] += d.posterior
        sources[key].add(d.id)
        names.setdefault(key, d.name)
    by_gene: dict[str, list[S04Variant]] = defaultdict(list)
    for v in inp.variants or []:
        by_gene[v.gene].append(v)
    disease_genes: dict[str, set[str]] = defaultdict(set)
    gencc: dict[tuple[str, str], Optional[str]] = {}
    for link in resources.gene_disease:
        if link.gene in by_gene:
            key = _merge(link.disease_id, crosswalk)
            disease_genes[key].add(link.gene)
            sources[key].add(link.disease_id)
            gencc[(key, link.gene)] = link.gencc_tier
    ranks = {k: i + 1 for i, k in enumerate(sorted(merged_post, key=lambda k: (-merged_post[k], k)))}
    ambiguous = _ambiguous_duplicates(step1, crosswalk)
    rows: list[dict[str, Any]] = []
    for key in sorted(set(merged_post) | set(disease_genes)):
        genes = sorted(disease_genes.get(key, set())) or [None]
        for gene in genes:
            group, listed = (None, None) if gene is None else _model_variants(inp, gene)
            vs = [] if gene is None else [v for v in by_gene[gene] if listed is None or v.id in listed]
            moi = sorted(inp.gene_moi.get(gene, [])) if gene else []
            flags: list[str] = []
            if key in ambiguous:
                flags.append("ambiguous_mapping")
            ps = sorted(((*_variant_p(v), v.id) for v in vs), key=lambda t: (-t[0], t[2]))
            if gene is not None and not moi:
                flags.append("MOI_UNKNOWN")
            if gene is not None and moi and set(moi) <= C.RECESSIVE_MOI and len(vs) == 1:
                flags.append("SECOND_ALLELE_NOT_SEEN")
            if any(not is_canonical_key(v.id) for v in vs):
                flags.append("KEY_NOT_INTEROP_CANONICAL")
            stars = [v.clinvar_stars for v in vs if v.clinvar_stars is not None]
            rows.append({
                "key": key, "gene": gene, "variants": sorted(v.id for v in vs), "sources": sorted(sources[key]), "name": names.get(key),
                "step1_posterior": merged_post.get(key), "step1_rank": ranks.get(key),
                "p_best": ps[0][0] if ps else None, "p_basis": ps[0][1] if ps else None, "p_second": ps[1][0] if len(ps) > 1 else None,
                "tiers": sorted({v.tier for v in vs if v.tier is not None}), "stars": max(stars) if stars else None,
                "freq_states": sorted({v.freq_state for v in vs}), "moi": moi, "group": group, "gencc": gencc.get((key, gene)), "flags": flags,
                "vus": {v.id: v for v in vs},
            })
    cand_genes = {r["gene"] for r in rows if r["gene"]}
    n_unres = sum(1 for g in cand_genes for v in by_gene[g] if v.freq_state == "UNRESOLVED_ANCESTRY")
    ordered = sorted(merged_post.values(), reverse=True)
    total = math.fsum(ordered)
    context = FeatureContext(
        candidate_count=len(rows), n_unresolved_ancestry=n_unres,
        step1_entropy_bits=round(entropy_bits([x / total for x in ordered]), 4) if total > 0 else None,
        step1_margin=round(ordered[0] - (ordered[1] if len(ordered) > 1 else 0.0), 4) if ordered else None,
        open_world_p=inp.phenotype.open_world_p if inp.phenotype is not None else None)
    return rows, context


def _ambiguous_duplicates(step1: Sequence[Any], crosswalk: Mapping[str, str]) -> set[str]:
    """Merged keys whose Step 1 rows repeat one disease name under ids from different namespaces that no crosswalk entry joins (S05 section 7)."""
    by_name: dict[str, list[str]] = defaultdict(list)
    for d in step1:
        by_name[d.name.casefold()].append(d.id)
    out: set[str] = set()
    for ids in by_name.values():
        merged = {_merge(i, crosswalk) for i in ids}
        if len(ids) > 1 and len(merged) > 1 and len({i.split(":")[0] for i in ids}) > 1:
            out |= merged
    return out


def score_row(row: dict[str, Any], mode: str, step1: Any, weights: ScoreWeights, has_vcf: bool) -> tuple[float, float]:
    """(log_lr_phenotype, log_lr_genotype) for one candidate, both log-odds against NOTA before temperature (S05 section 2). v0 rules, UNFITTED:
    phenotype: ln of the merged Step 1 posterior over Step 1's own NOTA-like mass (no-known-gene plus open-world); genotype: logit of the best
    variant probability (the weaker of the two best for a recessive gene), and LIRICAL's 1/20 when a VCF was read and nothing qualifies."""
    lp = 0.0
    if mode != "genotype_led" and step1 is not None:
        nota = max(step1.no_known_gene_mass + (step1.open_world_p or 0.0), C.PROBABILITY_EPS)
        posterior = row["step1_posterior"] if row["step1_posterior"] is not None else C.PHENOTYPE_ABSENT_POSTERIOR
        lp = math.log(max(posterior, C.PROBABILITY_EPS) / nota)
    lg = 0.0
    if has_vcf:
        if row["p_best"] is None:
            lg = math.log(C.NO_QUALIFYING_VARIANT_LR)
        else:
            p = row["p_best"]
            if row["moi"] and set(row["moi"]) <= C.RECESSIVE_MOI and row["p_second"] is not None:
                p = min(p, row["p_second"])
            lg = logit(p)
    return weights.w_phenotype * lp, weights.w_genotype * lg


# -------------------------------------------------------------------------------------------------------------- the gate
def _bucket(cert: CalibrationCertificate, asof: date) -> tuple[Optional[str], str]:
    gap = (asof - cert.training_cutoff).days
    if gap < 0:
        return None, "the certificate was trained on data dated after the run's knowledge date"
    for b in sorted(cert.age_buckets, key=lambda x: x.max_days):
        if gap <= b.max_days:
            return b.label, ""
    return None, "the certificate is older than the oldest tested snapshot-age bucket"


def certificate_problem(cert: Optional[CalibrationCertificate], pins: Mapping[str, str], asof: date, mode: str, stratum: str,
                        alpha: float) -> tuple[Optional[float], str]:
    """(tau, "") when the certificate is usable; (None, reason) otherwise. Fails closed (S05 sections 5 and 6)."""
    if cert is None:
        return None, "no calibration certificate was supplied"
    drift = sorted(k for k, v in cert.pins.items() if pins.get(k) != v)
    if drift:
        return None, f"resource pins differ from the certificate for {', '.join(drift)}"
    label, why = _bucket(cert, asof)
    if label is None:
        return None, why
    for e in cert.tau:
        if e.mode == mode and e.stratum == stratum and e.age_bucket == label and abs(e.alpha - alpha) < 1e-12:
            return e.tau, ""
    return None, f"the certificate has no threshold for mode {mode}, stratum {stratum}, alpha {alpha:g}, bucket {label}"


KIND_TEXT = {"extra_hpo_terms": "extra HPO terms", "rna_or_sv_analysis": "RNA or structural-variant analysis of data already held",
             "ancestry_matched_frequencies": "ancestry-matched frequencies", "reanalysis_later": "reanalysis after new knowledge"}


def _fmt_kinds(items: Sequence[NextEvidence]) -> str:
    kinds = list(dict.fromkeys(KIND_TEXT.get(n.kind, n.kind.replace("_", " ")) for n in items))
    return ", ".join(kinds) if kinds else "none identified"


MSG_BELOW = ("No single diagnosis can be named at your error budget. The leading hypothesis, {gene} ({disease}), has a model-estimated probability of "
             "{p1}, below the {tau} needed to answer at a {alpha} error budget. The ranked list below is for hypothesis generation only. This is a "
             "research-use-only result, not a diagnosis or clinical advice. "
             "Evidence that could separate the candidates: {next_evidence}.")  # S05 section 5, exact
MSG_NOTA = ("No hypothesis leads the option that none of them applies, so none can be named. The ranked list below is for hypothesis generation only. "
            "This is a research-use-only result, not a diagnosis or clinical advice. "
            "Evidence that could separate the candidates: {next_evidence}.")  # my wording
MSG_VOID = ("No valid calibration is available for this run ({why}), so no hypothesis can be named. The ranked list below is for hypothesis "
            "generation only. This is a research-use-only result, not a diagnosis or clinical advice.")  # my wording
MSG_UPSTREAM = ("Neither a usable phenotype ranking nor retained variants are available, so there is nothing to reconcile. This is a "
                "research-use-only result, not a diagnosis or clinical advice.")  # my wording


def _next_evidence(rows: list[dict[str, Any]], mode: str, step1: Any, extended: bool, flags: list[str]) -> list[NextEvidence]:
    """The four triggers of S05 section 5, for the top two hypotheses (ranks as in `rows`, already sorted). Evidence-code to kind mapping is UNVERIFIED."""
    out: list[NextEvidence] = []
    top = rows[:2]
    code_kind = (("PS2", "parental_genotypes"), ("PM6", "parental_genotypes"), ("PP1", "segregation"), ("PS3", "functional_assay"), ("BS3", "functional_assay"))
    for rank, row in enumerate(top, 1):
        for v in row["vus"].values():
            if v.tier != "VUS" or not v.vus_resolution:
                continue
            best = sorted(v.vus_resolution, key=lambda r: (-float(r.get("info_gain_bits", 0.0)), str(r.get("evidence_code", ""))))[0]
            code = str(best.get("evidence_code", ""))
            kind = next((k for c, k in code_kind if c in code), "variant_reclassification")
            if kind in C.SB5_EXTRA_KINDS and not extended:
                flags.append(f"NEXT_EVIDENCE_KIND_NOT_IN_S05:{kind}")
                continue
            shown = _slot(code, "evidence code from the input", _CODE) if code else "no code"  # a typed code is data (VER13-007)
            detail = ("Parental genotypes would show whether the rank-%d variant is de novo (S04 resolving test)." % rank if kind == "parental_genotypes"
                      else f"S04 resolving test for the rank-{rank} variant ({shown}).")
            gain = best.get("info_gain_bits")
            out.append(NextEvidence(kind=kind, source="S04", target_ranks=[rank], detail=detail, gain=None if gain is None else float(gain)))
    if step1 is not None and mode != "genotype_led" and len(rows) >= 2:
        out.append(NextEvidence(kind="extra_hpo_terms", source="S01", target_ranks=[1, 2], gain=None,
                                detail="S01 next-phenotype terms, filtered to those that separate the top two diseases."))
    if step1 is not None and mode != "genotype_led" and rows and not rows[0]["variants"]:
        out.append(NextEvidence(kind="rna_or_sv_analysis", source="S05", target_ranks=[1], gain=None,
                                detail="A strong phenotype without a qualifying variant: structural-variant or RNA analysis of data already held."))
        out.append(NextEvidence(kind="reanalysis_later", source="S05", target_ranks=[1], gain=None, detail="Reanalysis after new knowledge."))
    for rank, row in enumerate(rows, 1):
        if "SECOND_ALLELE_NOT_SEEN" in row["flags"]:
            if extended:
                shown_gene = _slot(row["gene"], "gene from the input")
                out.append(NextEvidence(kind="second_allele_search", source="S05", target_ranks=[rank], gain=None,
                                        detail=f"One qualifying allele in recessive gene {shown_gene}: look for a second allele in data already held."))
            else:
                flags.append("NEXT_EVIDENCE_KIND_NOT_IN_S05:second_allele_search")
    ranks = [i for i, r in enumerate(rows, 1) if "UNRESOLVED_ANCESTRY" in r["freq_states"]]
    if ranks:
        out.append(NextEvidence(kind="ancestry_matched_frequencies", source="S03", target_ranks=ranks, gain=None,
                                detail="Variants with unresolved ancestry sit in candidate genes: same-ancestry control frequencies would resolve them."))
    return out


def reconcile(inp: S05Input, resources: Optional[S05Resources] = None, certificate: Optional[CalibrationCertificate] = None,
              weights: Optional[ScoreWeights] = None, *, extended_kinds: bool = False) -> S05Result:
    """Run S05 on one case. Pure: the same inputs give the same output. `extended_kinds=True` lets next-evidence use the three SB5 kinds."""
    resources = resources or S05Resources()
    weights = weights or ScoreWeights()
    step1 = inp.phenotype
    phenotype_usable = step1 is not None and step1.verdict == "proceed"
    has_vcf = inp.variants is not None
    n_variants = len(inp.variants or [])
    flags: list[str] = []
    if phenotype_usable:
        mode = "phenotype_and_genotype" if n_variants else "phenotype_only"
    else:
        mode = "genotype_led" if n_variants else "phenotype_only"
    if step1 is not None and not phenotype_usable:
        flags.append("PHENOTYPE_ABSTAINED_UPSTREAM")
    if not phenotype_usable and not n_variants:
        return _upstream_abstained(inp, certificate, flags)
    use_phenotype = phenotype_usable
    rows, context = build_features(inp, resources)
    if not use_phenotype:
        for r in rows:
            r["step1_posterior"] = None
    temperature = certificate.temperature if certificate is not None else C.UNFITTED_TEMPERATURE
    offset = certificate.nota_offset if certificate is not None else 0.0
    parts = [score_row(r, mode, step1 if use_phenotype else None, weights, has_vcf) for r in rows]
    scores = [lp + lg + offset for lp, lg in parts]
    post = softmax([*scores, 0.0], temperature)
    order = sorted(range(len(rows)), key=lambda i: (-post[i], rows[i]["key"], rows[i]["gene"] or ""))
    ranked = [rows[i] for i in order]
    hyps = []
    for rank, i in enumerate(order, 1):
        r = rows[i]
        refs = [resources.evidence_refs[k] for k in ["phenotype", *r["variants"]] if k in resources.evidence_refs and (k != "phenotype" or use_phenotype)]
        hyps.append(Hypothesis(rank=rank, disease_id=r["key"], source_ids=r["sources"], gene_symbol=r["gene"], variants=r["variants"],
                               posterior=round(post[i], 4), log_lr_phenotype=round(parts[i][0], 4), log_lr_genotype=round(parts[i][1], 4),
                               evidence_ids=refs))
    nota = post[-1]
    stratum = "unresolved_ancestry" if context.n_unresolved_ancestry else "standard"
    tau, why = certificate_problem(certificate, resources.pins, inp.knowledge_asof, mode, stratum, inp.alpha)
    top = post[order[0]] if order else 0.0
    second = post[order[1]] if len(order) > 1 else 0.0
    withheld: Optional[str] = None
    if tau is None:
        withheld = "calibration_void"
    elif not order or nota > top:
        withheld = "nota_leads"
    elif top < tau:
        withheld = "below_threshold"
    answered = withheld is None
    gate = Gate(answered=answered, confidence=round(top, 4), margin=round(top - second, 4), threshold=tau, target_risk=inp.alpha,
                calibration_id=certificate.calibration_id if certificate is not None else "NONE", withheld_because=withheld)
    nxt = [] if answered or withheld == "calibration_void" else _next_evidence(ranked, mode, step1 if use_phenotype else None, extended_kinds, flags)
    if answered:
        carry = [1]
    elif withheld in ("below_threshold", "calibration_void"):
        carry = [h.rank for h in hyps if h.posterior >= C.CARRY_FORWARD_MIN_POSTERIOR][: C.CARRY_FORWARD_MAX]
    else:
        carry = []
    edges = _graph_edges(hyps, inp.knowledge_asof)
    valid = certificate is not None and withheld != "calibration_void"
    ledger = {"stage": "S05", "alpha_spent": inp.alpha if answered else 0.0, "guarantee": certificate.guarantee if valid else "none",
              "stratum": certificate.stratum if valid else "none", "n_cal": certificate.n_cal if valid else 0}
    out = S05Output(mode=mode, hypotheses=hyps, nota_mass=round(nota, 4), temperature=temperature, gate=gate, next_evidence=nxt, carry_forward=carry,
                    risk_ledger=ledger, graph_edges=edges, model_version=MODEL_VERSION, knowledge_asof=inp.knowledge_asof)
    message, abstention = None, None
    if not answered:
        lead = ranked[0] if ranked else None
        message = _message(withheld, lead, hyps[0] if hyps else None, tau, inp.alpha, nxt, why)
        abstention = _abstention(withheld, gate, nxt, why)
    if mode == "phenotype_only" and not has_vcf:
        flags.append("NO_VCF_ASK_FOR_ONE")
        message = f"{message} {C.VCF_ASK}" if message else C.VCF_ASK  # S05 section 7: with no VCF the message asks for one
    if resources.gene_disease == [] and has_vcf and n_variants:
        flags.append("NO_GENE_DISEASE_TABLE")
    feats = [_feature_row(r) for r in ranked]
    return S05Result(output=out, features=feats, context=context, message=message, abstention=abstention, flags=sorted(set(flags)))


def _feature_row(r: dict[str, Any]) -> FeatureRow:
    return FeatureRow(disease_id=r["key"], source_ids=r["sources"], gene_symbol=r["gene"], variants=r["variants"], step1_posterior=r["step1_posterior"],
                      step1_rank=r["step1_rank"], p_best_variant=r["p_best"], p_best_basis=r["p_basis"], p_second_variant=r["p_second"],
                      n_variants=len(r["variants"]), tiers=r["tiers"], clinvar_stars_max=r["stars"], freq_states=r["freq_states"], moi=r["moi"],
                      model_group=r["group"], gencc_tier=r["gencc"], flags=r["flags"])


def _graph_edges(hyps: Sequence[Hypothesis], asof: date) -> list[dict[str, Any]]:
    """Edges for the rank-1 hypothesis, as the S05 examples show (shape UNVERIFIED beyond them)."""
    if not hyps or hyps[0].gene_symbol is None:
        return []
    h = hyps[0]
    edges = [{"from": v, "to": h.gene_symbol, "type": "variant_in_gene", "source": "S03", "date": asof.isoformat()} for v in h.variants]
    if h.disease_id is not None:
        edges.append({"from": h.gene_symbol, "to": h.disease_id, "type": "hypothesis_support", "source": "S05", "date": asof.isoformat()})
    return edges


# One token with no space, up to 40 characters: it may stand bare in a message. A phrase joined by hyphens, underscores or dots has this shape too and can still
# read as a phrase; whether a plain token may stand bare is the owner's open question OWN05-275, so the rule is unchanged here.
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,39}")
_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:+/-]{0,39}")  # the same for an evidence code, which may join codes with a slash or a plus sign (PS2/PM6)
INPUT_QUOTE_LIMIT = 80  # characters of a quoted input value; a longer one is cut and ends with three dots


def quote_input(text: str, label: str, limit: int = INPUT_QUOTE_LIMIT) -> str:
    """Free text that came from the input, shown as `label: "text"` so that it reads as data and never as the package's own statement (finding VER21-011).

    Control and non-printable characters become spaces, runs of space become one, a double quote inside becomes a single quote (so the data cannot close its
    own span), and a value longer than `limit` is cut and ends with three dots. The decision that the quoting lives here (and not in a wrapper) is
    DEFAULT_ASSUMED under the review ids V21-T01 and V21-T02."""
    cleaned = " ".join("".join(ch if ch.isprintable() else " " for ch in str(text)).split()).replace('"', "'")
    if len(cleaned) > limit:
        cleaned = cleaned[: limit - 3].rstrip() + "..."
    return f'{label}: "{cleaned}"'


def _slot(value: str, label: str, shape: "re.Pattern[str]" = _IDENTIFIER) -> str:
    """An input value for a message slot: bare when it is one token of the given shape (a gene symbol, a disease id, an evidence code), quoted data
    otherwise."""
    return value if shape.fullmatch(value) else quote_input(value, label)


def _message(withheld: Optional[str], lead: Optional[dict[str, Any]], hyp: Optional[Hypothesis], tau: Optional[float], alpha: float,
             nxt: Sequence[NextEvidence], why: str) -> str:
    if withheld == "calibration_void":
        return MSG_VOID.format(why=why)
    if withheld == "nota_leads":
        return MSG_NOTA.format(next_evidence=_fmt_kinds(nxt))
    assert lead is not None and hyp is not None and tau is not None
    name = lead["name"] if lead["name"] and lead["name"] != lead["key"] else None  # a name typed by a caller is data: it is quoted, never part of the sentence
    return MSG_BELOW.format(gene=_slot(lead["gene"], "gene from the input") if lead["gene"] else "no variant-linked gene",
                            disease=quote_input(name, "disease name from the input") if name else _slot(lead["key"], "disease id from the input"),
                            p1=f"{hyp.posterior:.3f}", tau=f"{tau:.3f}", alpha=f"{alpha:.2f}", next_evidence=_fmt_kinds(nxt))


ABSTENTION_DETAIL = {"below_threshold": "Top hypothesis probability is below the calibrated answer threshold.",
                     "nota_leads": "The option that none of the hypotheses applies leads, or no hypothesis exists.",
                     "calibration_void": "No valid calibration certificate for this run; the gate fails closed."}
# the first text is the S05 example's; the other two are this package's wording


def _abstention(withheld: Optional[str], gate: Gate, nxt: Sequence[NextEvidence], why: str) -> dict[str, Any]:
    """The abstention envelope as a `genoarch_schema.Abstention` dictionary (A10 reason, statistic, typed resolves_with)."""
    from genoarch_schema import Abstention, AbstentionReason, ResolveWith

    assert withheld is not None
    stat = {"confidence": gate.confidence, "margin": gate.margin}
    if gate.threshold is not None:
        stat["threshold"] = gate.threshold
    actions = list(dict.fromkeys(n.kind for n in nxt)) or (["calibration_certificate"] if withheld == "calibration_void" else ["reanalysis_later"])
    detail = ABSTENTION_DETAIL[withheld] + (f" Reason: {why}." if withheld == "calibration_void" and why else "")
    return dump(Abstention(reason=AbstentionReason(ABSTENTION_REASON[withheld]), detail=detail[:300], code=withheld, statistic=stat,
                           resolves_with=[ResolveWith(action=a) for a in actions[:8]]))


def _upstream_abstained(inp: S05Input, certificate: Optional[CalibrationCertificate], flags: list[str]) -> S05Result:
    """Both inputs absent or abstained: ABSTAINED `upstream_abstained`, empty list (S05 section 7)."""
    gate = Gate(answered=False, confidence=0.0, margin=0.0, threshold=None, target_risk=inp.alpha,
                calibration_id=certificate.calibration_id if certificate is not None else "NONE", withheld_because=None)
    out = S05Output(mode="phenotype_only", hypotheses=[], nota_mass=1.0, temperature=certificate.temperature if certificate else C.UNFITTED_TEMPERATURE,
                    gate=gate, next_evidence=[], carry_forward=[],
                    risk_ledger={"stage": "S05", "alpha_spent": 0.0, "guarantee": "none", "stratum": "none", "n_cal": 0},
                    graph_edges=[], model_version=MODEL_VERSION, knowledge_asof=inp.knowledge_asof)
    from genoarch_schema import Abstention, AbstentionReason, ResolveWith

    abst = dump(Abstention(reason=AbstentionReason.UPSTREAM_ABSTAINED, detail=MSG_UPSTREAM, code="upstream_abstained",
                           resolves_with=[ResolveWith(action="intake_item")]))
    return S05Result(output=out, features=[], context=FeatureContext(candidate_count=0, n_unresolved_ancestry=0, step1_entropy_bits=None, step1_margin=None,
                                                                      open_world_p=None), message=MSG_UPSTREAM, abstention=abst, flags=sorted(set(flags)))
