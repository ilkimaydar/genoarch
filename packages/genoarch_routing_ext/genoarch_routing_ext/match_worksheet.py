"""SB7-13: the 8g match worksheet fields on the match record (SB7 section 4 8g; backlog row 13; OWNER D6). Built under DEFAULT_ASSUMED SB7-D6.

`genoarch_routing.triage_matches` ranks pasted match replies when each reply already carries a `percentile`. This module computes the features behind it: the
shared genes with the released export, the variant and inheritance details, the HPO similarity as a percentile against a pinned null of random disease
profiles, and the completeness; then the missing list and the tier come from `genoarch_routing`. No learned score and no probability is produced; a
node score is
shown as the node sent it and marked node-specific.

Integration shim `S01Similarity`: the Step 1 package (`genoarch_phenotyping`) ships no pairwise similarity call, so the Resnik information-content
best-match average
is written here from injected tables (information content per term, ancestors per term). The symmetric form (mean of the two directions) is an IMP66
reading; the
specification names the measure without the formula (UNVERIFIED). The null size 2,000 and the tier lines are the specification's "my pick" values.

D6 default `fold`: import and triage states sit in ONE record per match (the SL08 task 15 `MatchRecord` is not in the repository, so its shape is
UNVERIFIED and the
record here is a shim). The other value keeps two lists, one of imported replies and one of worksheet rows, joined by `match_id`. Nothing is sent; no
contact data is held.
"""

from __future__ import annotations

from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence

from genoarch_routing.common import RoutingError
from genoarch_routing.matches import NODE_SCORE_NOTE, missing_fields, percentile_rank, shared_genes, triage_matches

from .common_ext import ext_abstention, ext_output
from .settings import DEFAULT_WORKSHEET, WorksheetPolicy
from .shims import SL08MatchRecord

NULL_SIZE = 2000  # SB7 section 4 8g, "my pick"
# IMP87 pick (VER22-032), not in the specification (UNVERIFIED): below this many profiles the percentile moves in steps coarser than one point, too coarse
# for the tier lines at 50 and 90, and a one-profile null puts most replies at percentile 100. The worksheet then abstains instead of ranking.
MIN_NULL_SIZE = 100
IMPORT_KEYS = ("match_id", "node", "genes", "hpo", "inheritance", "variant_same", "inheritance_consistent", "payload_sha256", "node_score")
CONTACT_KEYS = ("contact", "contact_name", "contact_href", "email", "phone", "name")  # third-party contact details stay local (SB7 section 7)


def _best_match(source: Sequence[str], other: Sequence[str], ic: Mapping[str, float], ancestors: Mapping[str, Sequence[str]]) -> float:
    total = 0.0
    for a in source:
        anc_a = set(ancestors.get(a, (a,)))
        total += max((max((ic.get(x, 0.0) for x in anc_a & set(ancestors.get(b, (b,)))), default=0.0) for b in other), default=0.0)
    return total / len(source)


def best_match_average(query: Sequence[str], profile: Sequence[str], ic: Mapping[str, float], ancestors: Mapping[str, Sequence[str]]) -> float:
    """Resnik best-match average of two HPO term lists: for each term the best information content of a shared
    ancestor, averaged in both directions, then averaged."""
    if not query or not profile:
        raise RoutingError("both profiles need at least one term")
    return (_best_match(query, profile, ic, ancestors) + _best_match(profile, query, ic, ancestors)) / 2.0


def _stream(seed: int) -> Iterator[int]:
    """A fixed linear congruential stream (the constants of Numerical Recipes), so the same seed gives the same numbers on every Python and library version."""
    state = seed & 0xFFFFFFFF
    while True:
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        yield state >> 8


def make_synthetic_null(terms: Sequence[str], *, size: int = NULL_SIZE, length: int = 3, seed: int = 20261225) -> List[List[str]]:
    """SYNTHETIC null profiles for tests and examples: `size` term lists of `length` distinct terms, from a fixed seed.

    The generator is written out here (a partial shuffle driven by a linear congruential stream) so the golden example does not depend on the random
    number code of
    any library version. The tiny modulo bias is irrelevant for a synthetic null. A real null holds disease annotations pinned from HPO; this makes
    no biological claim.
    """
    pool = sorted(terms)
    if length > len(pool):
        raise RoutingError("the term pool is smaller than the profile length")
    stream = _stream(seed)
    profiles: List[List[str]] = []
    for _ in range(size):
        order = list(range(len(pool)))
        for i in range(length):
            j = i + next(stream) % (len(order) - i)
            order[i], order[j] = order[j], order[i]
        profiles.append(sorted(pool[k] for k in order[:length]))
    return profiles


def null_scores(query: Sequence[str], profiles: Sequence[Sequence[str]], ic: Mapping[str, float], ancestors: Mapping[str, Sequence[str]]) -> List[float]:
    """The similarity of the query to every null profile (the pinned null of check G1)."""
    return [best_match_average(query, profile, ic, ancestors) for profile in profiles]


def completeness(match: Mapping[str, Any]) -> int:
    """How many of the three detail fields the reply gives (phenotype, inheritance, variant): 0 to 3. An IMP66 reading of "completeness" (UNVERIFIED)."""
    unknown = ("unknown", None)
    return (
        int(bool(match.get("hpo")))
        + int(match.get("inheritance") not in unknown or match.get("inheritance_consistent") not in unknown)
        + int(match.get("variant_same") not in unknown)
    )


def _unranked(unreadable: Sequence[Mapping[str, str]]) -> List[Dict[str, str]]:
    return [{"match_id": item["match_id"], "node": item["node"], "triage_state": "unreadable"} for item in unreadable]


def _null_too_small(size: int, unreadable: Sequence[Mapping[str, str]], policy: WorksheetPolicy) -> Dict[str, Any]:
    """The abstention for a null below `MIN_NULL_SIZE`: a percentile against so few profiles is a coarse rank, so no reply is ranked (VER22-032)."""
    stop = ext_abstention(
        "null_too_small",
        "The null of random disease profiles holds fewer profiles than the worksheet needs, so a percentile against it would be a coarse rank. "
        "No reply is ranked.",
        "Supply the pinned null of random disease profiles with at least the minimum number of profiles, then build the worksheet again.",
        "larger_null",
        {"null_size": size, "minimum": MIN_NULL_SIZE},
    )
    extra: Dict[str, Any] = {"unreadable": _unranked(unreadable), "outbound_calls": 0, "null": {"size": size, "pinned_size": NULL_SIZE, "pinned": False}}
    extra.update({"records": []} if policy.model == "fold" else {"imports": [], "rows": []})
    return ext_output("ABSTAINED", [policy.note("SB7-13")], cascade_status="ABSTAINED", abstention=stop, **extra)


def worksheet(
    export: Mapping[str, Any],
    matches: Sequence[SL08MatchRecord],
    *,
    query_hpo: Sequence[str],
    ic: Mapping[str, float],
    ancestors: Mapping[str, Sequence[str]],
    null_profiles: Sequence[Sequence[str]],
    unreadable: Sequence[Mapping[str, str]] = (),
    policy: WorksheetPolicy = DEFAULT_WORKSHEET,
) -> Dict[str, Any]:
    """The worksheet for pasted replies: features, tier, percentile, missing list and duplicates, as a sealed output.

    A reply with a contact key is refused (contact details stay local). A reply that could not be parsed (`unreadable`: `match_id`, `node`) is listed unranked.
    A null with fewer than `MIN_NULL_SIZE` profiles gives an ABSTAINED output (`null_too_small`) and ranks nothing (VER22-032).
    Under `fold` the output holds `records` (one per reply, import and triage fields together); under `two_models` it holds `imports` and `rows`
    joined by `match_id`.
    """
    for match in matches:
        if any(key in match for key in CONTACT_KEYS):
            raise RoutingError("a reply holds contact data; third-party contact details stay out of the worksheet")
        if set(match) - set(IMPORT_KEYS):
            raise RoutingError("a reply holds a field outside the import shape")
    if len(null_profiles) < MIN_NULL_SIZE:
        return _null_too_small(len(null_profiles), unreadable, policy)
    null = null_scores(query_hpo, null_profiles, ic, ancestors)
    pinned = len(null_profiles) == NULL_SIZE
    prepared: List[Dict[str, Any]] = []
    similarity: Dict[str, Optional[float]] = {}
    for match in matches:
        score = best_match_average(query_hpo, match["hpo"], ic, ancestors) if match.get("hpo") else None
        similarity[match["match_id"]] = score
        prepared.append({**match, "percentile": None if score is None else percentile_rank(score, null)})
    triaged = triage_matches(export, prepared)["output"]
    payload = export["payload"]
    by_id = {m["match_id"]: m for m in prepared}
    rows: List[Dict[str, Any]] = []
    for row in triaged["rows"]:
        match = by_id[row["match_id"]]
        rows.append(
            {
                **row,
                "features": {
                    "shared_genes": shared_genes(match, payload),
                    "variant_same": match.get("variant_same"),
                    "inheritance_consistent": match.get("inheritance_consistent"),
                    "hpo_similarity": {
                        "score": None if similarity[row["match_id"]] is None else float(f"{similarity[row['match_id']]:.6g}"),
                        "null_size": len(null),
                        "null_pinned": pinned,
                    },
                    "completeness": completeness(match),
                },
                "node_score": {"value": match.get("node_score"), "note": NODE_SCORE_NOTE},
                "missing": missing_fields(match, payload),
            }
        )
    imports = [{key: match[key] for key in IMPORT_KEYS if key in match} for match in matches]
    extra: Dict[str, Any] = {"unreadable": _unranked(unreadable), "outbound_calls": 0, "null": {"size": len(null), "pinned_size": NULL_SIZE, "pinned": pinned}}
    if policy.model == "fold":
        by_row = {row["match_id"]: row for row in rows}
        order = [row["match_id"] for row in rows]
        records = []
        for imp in imports:
            base = {key: value for key, value in imp.items() if key != "node_score"}
            records.append({**base, "import_state": "imported", "triage_state": "ranked", **by_row[imp["match_id"]]})
        extra["records"] = sorted(records, key=lambda rec: order.index(rec["match_id"]))
    else:
        extra["imports"] = imports
        extra["rows"] = rows
    return ext_output("ANSWERED", [policy.note("SB7-13")], **extra)
