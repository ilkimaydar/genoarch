"""Step 8g: the match triage worksheet (SB7 section 4 8g, tasks SB7-13 to SB7-15, offline parts). A person pastes the replies of a matchmaking node;
this module ranks them with stated reasons, flags duplicates, drafts follow-up text from fixed templates and keeps an outcome log by gene.

No learned score and no probability: the tier is a rule, the percentile is a rank against a pinned null, and a node's own score is shown as sent with the
note "node-specific, not a probability". Tier thresholds (90 and 50) and the null size are SB7's "my pick" values, UNVERIFIED. Nothing is sent: the
module makes no call (`outbound_calls` is always 0) and a draft that mentions an HPO id or a case gene outside the released export is refused.

Integration shims: the percentile is an input (S01's similarity call against a pinned null of 2,000 random disease profiles needs the HPO annotation
files, which this package does not read), and the match records are the SB7 section 2 `S8gInput.matches` fields as the SYNTHETIC example writes them.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .common import RoutingError, envelope, make_abstention, seal

EXPORT_STATES = ("prepared_not_sent", "user_says_sent")  # SB7 check G4
NODE_SCORE_NOTE = "node-specific, not a probability"
TIER_1_PERCENTILE = 90  # SB7 section 4 8g, "my pick"
TIER_2_PERCENTILE = 50  # SB7 section 4 8g, "my pick"
UNKNOWN = ("unknown", None)
TEMPLATES = {  # SYNTHETIC placeholder wording from the SB7 example; the owner replaces them (SB7-14)
    "t_followup_basic": "Thank you for the match on {gene}. We shared {hpo_terms}. Could you tell us inheritance, zygosity and age at onset?",
    "t_ask_phenotype": "Thank you for the match on {gene}. Could you share the phenotype terms for your patient?",
}
_HPO = re.compile(r"HP:\d{7}")


def percentile_rank(score: float, null_scores: Sequence[float]) -> float:
    """The share of the pinned null scores that lie strictly below `score`, as a percent from 0 to 100 (IMP29 pick: SB7 says only "percentile")."""
    if not null_scores:
        raise RoutingError("the null score list is empty")
    below = sum(1 for value in null_scores if value < score)
    return 100.0 * below / len(null_scores)


def shared_genes(match: Mapping[str, Any], payload: Mapping[str, Any]) -> List[str]:
    return sorted(set(match.get("genes", ())) & set(payload.get("genes", ())))


def tier(match: Mapping[str, Any], payload: Mapping[str, Any]) -> int:
    """Tier 1: shared gene, percentile 90 or more, and the same variant or a consistent inheritance. Tier 2: shared gene, percentile 50 or more.
    Tier 3: shared gene otherwise. Tier 4: no shared gene (SB7 section 4 8g)."""
    if not shared_genes(match, payload):
        return 4
    p = match.get("percentile")
    if p is not None and p >= TIER_1_PERCENTILE and (match.get("variant_same") is True or match.get("inheritance_consistent") is True):
        return 1
    return 2 if (p is not None and p >= TIER_2_PERCENTILE) else 3


def missing_fields(match: Mapping[str, Any], payload: Mapping[str, Any]) -> List[str]:
    """`["phenotype", "inheritance", "variant"]` when the match shares a gene but has no phenotype, no inheritance and no variant detail, else `[]`.

    This reproduces the SYNTHETIC example (a match with some detail lists nothing missing); SB7 section 5 fires `insufficient_detail` on exactly that case.
    """
    if not shared_genes(match, payload):
        return []
    no_phenotype = not match.get("hpo")
    no_inheritance = match.get("inheritance") in UNKNOWN and match.get("inheritance_consistent") in UNKNOWN
    no_variant = match.get("variant_same") in UNKNOWN
    return ["phenotype", "inheritance", "variant"] if (no_phenotype and no_inheritance and no_variant) else []


def beyond_export(text: str, universe_genes: Sequence[str], payload: Mapping[str, Any]) -> List[str]:
    """HPO ids and case-universe gene symbols that a text mentions and the released export did not hold (check G3), sorted."""
    hpo = set(_HPO.findall(text)) - set(payload.get("hpo_terms", ()))
    genes = {g for g in universe_genes if re.search(r"\b" + re.escape(g) + r"\b", text)} - set(payload.get("genes", ()))
    return sorted(hpo | genes)


def join_terms(terms: Sequence[str]) -> str:
    """`a`, `a and b`, `a, b and c`."""
    items = list(terms)
    return items[0] if len(items) == 1 else (", ".join(items[:-1]) + " and " + items[-1] if items else "")


def render_draft(template_id: str, match: Mapping[str, Any], payload: Mapping[str, Any]) -> str:
    """Fill a fixed template from the released export only: the gene is the first shared gene, the terms are the released HPO terms."""
    if template_id not in TEMPLATES:
        raise RoutingError("unknown reply template")
    genes = shared_genes(match, payload)
    if not genes:
        raise RoutingError("a reply draft needs a gene shared with the released export")
    return TEMPLATES[template_id].format(gene=genes[0], hpo_terms=join_terms(payload.get("hpo_terms", ())))


def triage_matches(
    export: Mapping[str, Any],
    matches: Sequence[Mapping[str, Any]],
    *,
    draft_requests: Sequence[Mapping[str, str]] = (),
    universe_genes: Sequence[str] = (),
    collaboration: Optional[Mapping[str, int]] = None,
    egress_log: Sequence[Any] = (),
    pins: Sequence[Mapping[str, Any]] = (),
) -> Dict[str, Any]:
    """Rank pasted match replies and build drafts and the outcome log. Returns `{"output": <sealed>, "draft_texts": {match_id: text}}`.

    Order is tier, then percentile (high first, none last), then match id. A payload hash seen twice is flagged on the later match only. A row with a shared
    gene and no detail gets the exact `insufficient_detail` row message. `collaboration` is the person's own count per gene; it defaults to 0.
    """
    if export.get("state") not in EXPORT_STATES:
        raise RoutingError("the export state must be prepared_not_sent or user_says_sent")
    if list(egress_log):
        raise RoutingError("an outbound call was logged; this worksheet only reads pasted replies")
    payload = export["payload"]
    first_seen: Dict[str, str] = {}
    duplicate_of: Dict[str, str] = {}
    for match in matches:
        digest = match.get("payload_sha256")
        if digest in first_seen:
            duplicate_of[match["match_id"]] = first_seen[digest]
        elif digest is not None:
            first_seen[digest] = match["match_id"]
    ordered = sorted(matches, key=lambda m: (tier(m, payload), -(m["percentile"] if m.get("percentile") is not None else -1), m["match_id"]))
    rows: List[Dict[str, Any]] = []
    row_abstentions: Dict[str, Dict[str, Any]] = {}
    for match in ordered:
        missing = missing_fields(match, payload)
        rows.append(
            {
                "match_id": match["match_id"],
                "node": match["node"],
                "tier": tier(match, payload),
                "percentile": match.get("percentile"),
                "node_score": {"value": match.get("node_score"), "note": NODE_SCORE_NOTE},
                "missing": missing,
                "duplicate_of": duplicate_of.get(match["match_id"]),
            }
        )
        if missing:
            row_abstentions[match["match_id"]] = make_abstention("insufficient_detail", {"missing_fields": len(missing)}, fields=", ".join(missing))
    by_id = {m["match_id"]: m for m in matches}
    drafts: List[Dict[str, Any]] = []
    texts: Dict[str, str] = {}
    for request in draft_requests:
        match = by_id.get(request.get("match_id"))
        if match is None:
            raise RoutingError("a draft was requested for a match that is not in the list")
        text = render_draft(request["template_id"], match, payload)
        extra = beyond_export(text, universe_genes, payload)
        if extra:
            raise RoutingError("the draft mentions " + str(len(extra)) + " item(s) outside the released export; it was refused")
        drafts.append({"match_id": match["match_id"], "template_id": request["template_id"], "beyond_export": extra})
        texts[match["match_id"]] = text
    log: Dict[str, Dict[str, int]] = {}
    for row in rows:
        match = by_id[row["match_id"]]
        for gene in shared_genes(match, payload):
            entry = log.setdefault(gene, {"matches": 0, "followed_up": 0})
            entry["matches"] += 1
            entry["followed_up"] += sum(1 for d in drafts if d["match_id"] == row["match_id"])
    outcome_log = [
        {"gene_symbol": g, "matches": log[g]["matches"], "followed_up": log[g]["followed_up"], "collaboration": int((collaboration or {}).get(g, 0))}
        for g in sorted(log)
    ]
    out = envelope(
        "ANSWERED",
        pins=pins,
        rows=rows,
        row_abstentions=row_abstentions,
        drafts=drafts,
        outcome_log=outcome_log,
        outbound_calls=0,
    )
    return {"output": seal(out), "draft_texts": texts}
