"""5b next-best-test selection: rank further evidence of any kind by the expected drop in the uncertainty of S05's own ranking, and say when
nothing beats noise (SB5 sections 1, 4 and 5).

Two gains are computed per candidate with an outcome table: `eig_bits_s05` (the entropy drop of S05's posterior when each outcome adds its log
likelihood ratio against NOTA to the scores and the softmax is retaken) and `eig_bits_bayes` (mutual information under the posterior taken as
belief). They agree at T = 1. A candidate is ranked only if its S05 gain reaches the per-candidate noise floor. Candidates without a table are rule
items with the producer's own number passed through with its unit. Costs are ordinal classes, never prices. This is research planning, not a test order.
"""
from __future__ import annotations

import zlib
from collections.abc import Sequence
from typing import Optional

import numpy as np

from . import constants as C
from .models_sb5 import Candidate, Ledger, RankedItem, Removed, RuleItem, S5bInput, S5bOutput
from .reconcile import _slot, entropy_bits, softmax

MSG_NOISE = ("No candidate evidence is expected to change the ranking by more than noise. The best candidate, {id}, has an expected gain of {g} bits "
             "against a noise level of {eps} bits. Reanalysis after new knowledge is the remaining option. "
             "Research planning only, not a test order.")  # SB5 section 5
MSG_EMPTY = ("No candidate evidence was available to rank. Reanalysis after new knowledge is the remaining option. "
             "Research planning only, not a test order.")  # my wording


def table_problem(p: Sequence[Sequence[float]], n_columns: int, n_outcomes: int) -> Optional[str]:
    """Why an outcome table is unusable, or None (SB5 section 7: a malformed table is rejected and named)."""
    if len(p) != n_outcomes or n_outcomes < 2:
        return "the number of rows does not match the outcomes, or fewer than two outcomes"
    if any(len(row) != n_columns for row in p):
        return f"every row needs {n_columns} columns (hypotheses in rank order, then NOTA)"
    arr = np.asarray(p, float)
    if not np.isfinite(arr).all() or (arr < 0).any() or (arr > 1).any():
        return "entries must be probabilities"
    if not np.allclose(arr.sum(axis=0), 1.0, atol=1e-6):
        return "each column must sum to 1"
    return None


def _floor(p: np.ndarray) -> np.ndarray:
    return np.clip(np.asarray(p, float), C.LIKELIHOOD_FLOOR, 1.0)


def eig_s05(scores: Sequence[float], temperature: float, table: np.ndarray) -> float:
    """Expected drop (bits) in the entropy of S05's own posterior; outcome probabilities come from the current posterior mixture."""
    s = np.asarray(scores, float)
    a = _floor(table)
    pi = np.asarray(softmax(s, temperature))
    po = (a * pi[None, :]).sum(axis=1)
    after = 0.0
    for o in range(a.shape[0]):
        updated = s + np.log(a[o] / a[o, -1])
        after += po[o] * entropy_bits(softmax(updated, temperature))
    return entropy_bits(pi) - float(after)


def eig_bayes(scores: Sequence[float], temperature: float, table: np.ndarray) -> float:
    """Mutual information between hypothesis and outcome when the S05 posterior is taken as the belief."""
    a = _floor(table)
    pi = np.asarray(softmax(np.asarray(scores, float), temperature))
    po = (a * pi[None, :]).sum(axis=1)
    after = 0.0
    for o in range(a.shape[0]):
        post = pi * a[o]
        after += po[o] * entropy_bits(post / post.sum())
    return entropy_bits(pi) - float(after)


def noise_floor(scores: Sequence[float], temperature: float, table: np.ndarray, n_eff: int, draws: int, quantile: float, seed: int) -> float:
    """The q-quantile of the S05 gain when every hypothesis shares one outcome distribution (the posterior-weighted mean of the table) and each
    column is estimated from `n_eff` observations with add-one smoothing (SB5 section 4, 5b item 3)."""
    s = np.asarray(scores, float)
    a = _floor(table)
    pi = np.asarray(softmax(s, temperature))
    shared = (a * pi[None, :]).sum(axis=1)
    shared = shared / shared.sum()
    rng = np.random.default_rng(seed)
    n_cols = a.shape[1]
    counts = rng.multinomial(n_eff, shared, size=(draws, n_cols)) + 1.0  # draw-major, column-minor: the same stream as one call per column
    values = np.empty(draws)
    for b in range(draws):
        est = counts[b].T
        values[b] = eig_s05(s, temperature, est / est.sum(axis=0, keepdims=True))
    return float(np.quantile(values, quantile))


def _rule_item(c: Candidate, flags: Sequence[str] = (), detail: Optional[str] = None) -> RuleItem:
    return RuleItem(id=c.id, kind=c.kind, source=c.source, cost_class=c.cost_class, target_ranks=c.target_ranks, source_value=c.source_value,
                    detail=detail or c.detail, flags=list(flags))


def rank_candidates(inp: S5bInput) -> S5bOutput:
    """Rank the candidates of one case. Pure and deterministic: the noise floor is seeded from `seed` and the candidate id."""
    hyps = sorted(inp.s05.hypotheses, key=lambda h: h.rank)
    scores = [h.score for h in hyps] + [inp.s05.nota_score]
    temperature = inp.s05.temperature
    prior = softmax(scores, temperature)
    done = set(inp.ledger.tests_done) if inp.ledger is not None else set()
    flags = ["LEDGER_MISSING"] if inp.ledger is None else []
    removed: list[Removed] = []
    ranked: list[RankedItem] = []
    below: list[RankedItem] = []
    rules: list[RuleItem] = []
    unranked: list[RuleItem] = []
    for c in inp.candidates:
        if c.tests_done_key and c.tests_done_key in done:
            removed.append(Removed(id=c.id, reason="ALREADY_DONE"))
            continue
        if inp.ledger is None and c.kind in C.LEDGER_DEPENDENT_KINDS:
            unranked.append(_rule_item(c, ["LEDGER_MISSING"]))
            continue
        if c.likelihood is None:
            rules.append(_rule_item(c))
            continue
        why = table_problem(c.likelihood.p, len(scores), len(c.likelihood.outcomes))
        if why is not None:
            rules.append(_rule_item(c, ["TABLE_REJECTED"], f"{c.detail} (outcome table from {_slot(c.source, 'source from the input')} rejected: {why})"))
            continue
        table = np.asarray(c.likelihood.p, float)
        item_flags: list[str] = []
        if (table < C.LIKELIHOOD_FLOOR).any():
            item_flags.append("LIKELIHOOD_FLOORED")
        g_s05 = eig_s05(scores, temperature, table)
        g_bayes = eig_bayes(scores, temperature, table)
        if g_s05 < 0:
            item_flags.append("NEGATIVE_GAIN_CLIPPED")
            g_s05 = 0.0
        if abs(temperature - 1.0) > 1e-9 and abs(g_s05 - g_bayes) > C.TEMPERATURE_SENSITIVE_RATIO * max(g_bayes, 1e-9):
            item_flags.append("TEMPERATURE_SENSITIVE")
        eps: Optional[float] = None
        above = False
        if c.likelihood.n_eff is None:
            item_flags.append("NO_N_EFF")
        else:
            eps = noise_floor(scores, temperature, table, c.likelihood.n_eff, inp.null_draws, inp.null_quantile,
                              inp.seed + zlib.crc32(c.id.encode("utf-8")) % 1_000_000)
            above = g_s05 >= eps
        per_cost = None
        if inp.cost_weights and c.cost_class in inp.cost_weights:
            per_cost = round(g_s05 / inp.cost_weights[c.cost_class], 4)
        item = RankedItem(order=0, id=c.id, kind=c.kind, source=c.source, cost_class=c.cost_class, target_ranks=c.target_ranks,
                          eig_bits_s05=round(g_s05, 4) + 0.0, eig_bits_bayes=round(g_bayes, 4) + 0.0, eps_null_bits=None if eps is None else round(eps, 4),
                          above_noise=bool(above), gain_per_cost=per_cost, flags=item_flags, detail=c.detail)
        (ranked if above else below).append(item)
    if inp.ordering == "gain_per_cost" and inp.cost_weights:
        def key(i: RankedItem) -> tuple:
            return (-(i.gain_per_cost or 0.0), i.id)
    else:
        def key(i: RankedItem) -> tuple:
            return (C.COST_ORDER[i.cost_class], -i.eig_bits_s05, i.id)
    ranked.sort(key=key)
    below.sort(key=key)
    ranked = [i.model_copy(update={"order": n}) for n, i in enumerate(ranked, 1)]
    rules.sort(key=lambda r: (C.COST_ORDER[r.cost_class], r.id))
    unranked.sort(key=lambda r: (C.COST_ORDER[r.cost_class], r.id))
    base = dict(prior=[round(x, 4) for x in prior], prior_entropy_bits=round(entropy_bits(prior), 4), temperature=temperature, ranked=ranked,
                below_noise=below, rule_items=rules, removed=removed, unranked=unranked, flags=flags, ordering=inp.ordering)
    if not ranked and not rules and not unranked:
        best = max(below, key=lambda i: i.eig_bits_s05) if below else None
        if best is None:
            message = MSG_EMPTY
        else:
            eps_text = "n/a" if best.eps_null_bits is None else f"{best.eps_null_bits:.3f}"
            message = MSG_NOISE.format(id=_slot(best.id, "candidate id from the input"), g=f"{best.eig_bits_s05:.3f}", eps=eps_text)
        return S5bOutput(abstained=True, code="NO_ITEM_ABOVE_NOISE", message=message,
                         resolves_with=[{"action": "reanalysis_later", "source": "S08"}], **base)
    return S5bOutput(abstained=False, **base)


def second_allele_candidates(rows: Sequence[object], ledger: Optional[Ledger] = None) -> list[Candidate]:
    """The new 5b trigger (SB5 section 4, 5b item 5, audit G01-017): one qualifying allele in a recessive gene gives `second_allele_search`.
    `rows` are S05 `FeatureRow`s in rank order. The cost class C1 (computation on held data) and the ledger key are this package's picks (UNVERIFIED)."""
    out = []
    for rank, row in enumerate(rows, 1):
        if "SECOND_ALLELE_NOT_SEEN" in getattr(row, "flags", ()):
            gene = getattr(row, "gene_symbol")
            shown = _slot(gene, "gene from the input")
            out.append(Candidate(id=f"second-allele-{gene}", kind="second_allele_search", source="5b", cost_class="C1", target_ranks=[rank],
                                 detail=f"One qualifying allele in recessive gene {shown}: look for a second allele in data already held.",
                                 tests_done_key=f"second_allele_search:{gene}"))
    return out

