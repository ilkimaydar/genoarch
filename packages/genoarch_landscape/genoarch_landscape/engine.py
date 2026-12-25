"""Engine of S21: node 1 `indication_landscape` and node 2 `addressable_population` over an injected `Sources` (tasks B3, B5, B7 to B11).

`run_landscape` and `run_population` are pure functions of their arguments: the same input and the same source answers give the same bytes. They read
no clock, no
environment variable and no network. Every answer comes through the `Sources` object, every question is recorded first by a `Gateway` (so
`outbound_queries` is what
was asked, in a canonical order), and every failure becomes a typed component status, never a zero. Nothing here recommends a therapy or estimates a benefit.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Union

from . import asof as asof_mod
from .epidemiology import band, discordant
from .frame import classify, group_definition, join_gene_list
from .matching import QueueItem, map_text, match_level, normalise_text
from .maturity import MaturityFacts, assess
from .models import LandscapeInput, LandscapeOutput, PopulationInput, PopulationOutput, Resource
from .resolver import resolve, system_of
from .sources import SourceError, Sources
from .stoprule import stop_rule
from .templates import BANNER_NODE1_FAILED, BANNER_US_ONLY, GROUP_PHRASE, fill
from .triage import RouteResult, therapy_row, triage
from .vocab import HAPLOSPECIFIC_HINT, HAPLOSPECIFIC_REFS, QUERY_ORDER, RESOURCE_ORDER, RUO


@dataclass(frozen=True)
class EngineConfig:
    """Switches that are not part of the S21 input contract. `openfda_label_text` is the optional label-text route of spec 4.5 (off by default)."""

    openfda_label_text: bool = False


class Gateway:
    """Records every question before it is asked, so `outbound_queries` lists exactly what a source was asked, with a closed set of key kinds."""

    def __init__(self) -> None:
        self._queries: list[dict[str, str]] = []

    def ask(self, resource: str, key_kind: str, value: str) -> None:
        entry = {"resource": resource, "key_kind": key_kind, "value": value}
        if entry not in self._queries:
            self._queries.append(entry)

    def ordered(self) -> list[dict[str, str]]:
        """Grouped by resource in `QUERY_ORDER`; the call order is kept inside a resource (the sort is stable)."""
        rank = {name: index for index, name in enumerate(QUERY_ORDER)}
        return sorted(self._queries, key=lambda q: rank.get(q["resource"], len(rank)))


@dataclass(frozen=True)
class LandscapeRun:
    """The result of node 1: one output per processed candidate, the designation texts that wait for a person, and the banners to show."""

    outputs: tuple[LandscapeOutput, ...]
    skipped: bool = False
    skip_reason: Optional[str] = None
    human_queue: tuple[QueueItem, ...] = ()
    not_processed_ranks: tuple[int, ...] = ()
    banners: tuple[str, ...] = ()


@dataclass(frozen=True)
class PopulationRun:
    outputs: tuple[PopulationOutput, ...]


@dataclass(frozen=True)
class NodeOutcome:
    """What the runner sees from the optional node 1: its run, or a banner when it failed (spec section 2: Step 9 still runs)."""

    status: str  # SUCCEEDED, SKIPPED or FAILED_OPTIONAL
    run: Optional[LandscapeRun] = None
    banner: Optional[str] = None
    error_class: Optional[str] = None  # the class of the failure only, never its message (a message could carry input text)


def _pin(sources: Sources, name: str) -> Optional[Resource]:
    try:
        return sources.pin(name)
    except SourceError:
        return None


def _ot_key(ids: tuple[str, ...], fallback: str) -> str:
    mondo = [i for i in ids if system_of(i) == "mondo"]
    return mondo[0] if mondo else (ids[0] if ids else fallback)


# ================================================ components ===================================================================================
def _epidemiology(sources: Sources, orpha_ids: tuple[str, ...], as_of: str, mode: str) -> tuple[dict[str, Any], Optional[bool], Optional[dict[str, str]]]:
    """(epidemiology block, Orphanet gene association, release pin fields). Replay picks the newest release not later than D; live the newest."""
    empty = {"rows": [], "band_per_100k": None}
    try:
        releases = sources.orphadata_releases()
    except SourceError as err:
        return {"status": err.status, "release": "none", **empty}, None, None
    release = asof_mod.select_release(releases, as_of) if mode == "replay" else (max(releases, key=lambda r: r["released"]) if releases else None)
    if release is None:
        return {"status": "NOT_ASSESSABLE", "release": "none", **empty}, None, None
    rows = [dict(row) for oid in orpha_ids for row in release.get("epidemiology", {}).get(oid, [])]
    gene = any(bool(release.get("gene_association", {}).get(oid)) for oid in orpha_ids)
    block = {"status": "ASSESSED" if rows else "NOT_ASSESSABLE", "release": release["version"], "rows": rows, "band_per_100k": band(rows) if rows else None}
    return block, gene, {"version": release["version"], "released": release["released"]}


def _literature(gw: Gateway, sources: Sources, label: str, ot_key: str, as_of: str, mode: str) -> dict[str, Any]:
    query = f'"{label.lower()}"[tiab]'
    pubmed_pin = _pin(sources, "pubmed_eutils")
    n_pubmed: Optional[int] = None
    status = "NOT_ASSESSED_ERROR"
    if pubmed_pin is not None:
        gw.ask("pubmed_eutils", "disease_term", label)
        try:
            answer = sources.pubmed_count(query)
            n_pubmed = int(answer["n"]) if mode == "live" else asof_mod.literature_as_of(answer.get("by_year"), as_of)
            status = "ASSESSED" if n_pubmed is not None else "NOT_ASSESSABLE"
        except SourceError as err:
            status = err.status
    n_ot: Optional[int] = None
    ot_pin = _pin(sources, "open_targets_platform")
    if ot_pin is not None and (mode == "live" or asof_mod.release_month_ok(ot_pin.released, as_of)):
        gw.ask("open_targets_platform", "disease_id", ot_key)
        try:
            n_ot = sources.open_targets_literature(ot_key)
        except SourceError:
            n_ot = None
    return {"status": status, "n_pubmed_tiab": n_pubmed, "n_open_targets": n_ot, "discordant": discordant(n_pubmed, n_ot), "query": query}


def _trials(gw: Gateway, sources: Sources, label: str, symbols: list[str], as_of: str, mode: str) -> dict[str, Any]:
    existence_only = mode == "replay"
    failed = {"status": "NOT_ASSESSED_ERROR", "by_key": [], "union_n": None, "lower_bound": True, "existence_only": existence_only}
    if _pin(sources, "clinicaltrials_gov_api_v2") is None:
        return failed
    keys = [("disease_terms", "condition", label, "disease_term")] + [("gene_symbol", "all_fields", s, "gene_symbol") for s in symbols]
    by_key: list[dict[str, Any]] = []
    union: dict[str, dict[str, Any]] = {}
    try:
        for kind, area, query, key_kind in keys:
            gw.ask("clinicaltrials_gov_api_v2", key_kind, query)
            rows = sources.trials(area, query)
            if mode == "replay":
                rows = asof_mod.filter_trials(rows, as_of)
            unique = {row["nct_id"]: row for row in rows}
            by_key.append(
                {
                    "kind": kind,
                    "query_area": area,
                    "query": query,
                    "n_total": len(unique),
                    "n_interventional": sum(1 for row in unique.values() if row.get("interventional")),
                }
            )
            for nct_id, row in unique.items():
                union.setdefault(nct_id, row)
    except SourceError as err:
        return dict(failed, status=err.status)
    block: dict[str, Any] = {
        "status": "ASSESSED",
        "by_key": by_key,
        "union_n": len(union),
        "lower_bound": True,
        "existence_only": existence_only,
        "nct_ids": sorted(union),
    }
    if not existence_only:  # status and enrolment at D cannot be recovered in replay, so replay counts are existence only
        block["status_counts"] = dict(Counter(row["status"] for row in union.values()))
        block["phase_counts"] = dict(Counter(row["phase"] for row in union.values()))
    return block


_NOT_APPLICABLE_PART = {"status": "NOT_APPLICABLE", "n_designations": None, "n_with_approved_product": None, "match_level_counts": None}
_EU_PART = {"status": "NOT_ASSESSED_LICENCE", "n_designations": None, "n_with_approved_product": None, "match_level_counts": None}


def _designations(
    sources: Sources, ids: set[str], as_of: str, mode: str, requested: bool
) -> tuple[dict[str, Any], list[tuple[dict[str, Any], str]], list[QueueItem]]:
    """(US part, matched rows with their level, human queue). The EU part is never assessed in v1 (spec section 3: no verified route)."""
    if not requested:
        return dict(_NOT_APPLICABLE_PART), [], []
    if _pin(sources, "fda_oopd_snapshot") is None:
        return dict(_NOT_APPLICABLE_PART, status="NOT_ASSESSED_ERROR"), [], []
    try:
        snapshot = sources.oopd()
    except SourceError as err:
        return dict(_NOT_APPLICABLE_PART, status=err.status), [], []
    rows = asof_mod.filter_designations(snapshot["rows"], as_of) if mode == "replay" else [dict(r) for r in snapshot["rows"]]
    onto, synonyms = sources.ontology(), {k: tuple(v) for k, v in snapshot.get("synonyms", {}).items()}
    counts = {"M1": 0, "M2": 0, "M3": 0}
    matched: list[tuple[dict[str, Any], str]] = []
    queue: list[QueueItem] = []

    for row in rows:
        disease_id, reason = map_text(row["text"], synonyms)
        if disease_id is None:
            queue.append(QueueItem(row["row_id"], normalise_text(row["text"]), reason or "unmapped_text"))
            continue
        level = match_level(disease_id, ids, onto)
        if level is not None:
            counts[level] += 1
            matched.append((row, level))
    part = {
        "status": "ASSESSED",
        "n_designations": sum(counts.values()),
        "n_with_approved_product": sum(1 for row, _ in matched if row.get("approved")),
        "match_level_counts": counts,
        "snapshot": {"exported": snapshot["exported"], "sha256": snapshot["sha256"]},
    }
    return part, matched, queue


def _routes(
    gw: Gateway,
    sources: Sources,
    params: Any,
    config: EngineConfig,
    ids: set[str],
    ot_key: str,
    label: str,
    as_of: str,
    mode: str,
    matched: list[tuple[dict[str, Any], str]],
    oopd_status: str,
) -> list[RouteResult]:
    onto = sources.ontology()
    routes: list[RouteResult] = []
    # route 1: approved-product rows of the OOPD export (the same snapshot as the designations)
    if not params.us_designations:
        routes.append(RouteResult("oopd_approved", "NOT_APPLICABLE"))
    elif oopd_status != "ASSESSED":
        routes.append(RouteResult("oopd_approved", oopd_status))
    else:
        rows = tuple(
            therapy_row("oopd_approved", level, row["row_id"], source_date=row["approved"])
            for row, level in matched
            if row.get("approved") and level in ("M1", "M2")
        )
        routes.append(RouteResult("oopd_approved", "ASSESSED", rows))
    # route 2: Open Targets drug rows at approval stage; the jurisdiction is not known, and the row says so
    ot_pin = _pin(sources, "open_targets_platform")
    if ot_pin is None or (mode == "replay" and not asof_mod.release_month_ok(ot_pin.released, as_of)):
        routes.append(RouteResult("open_targets_drugs", "NOT_ASSESSABLE" if ot_pin is not None else "NOT_ASSESSED_ERROR"))
    else:
        try:
            gw.ask("open_targets_platform", "disease_id", ot_key)
            ot_rows = tuple(
                therapy_row("open_targets_drugs", level, row["row_id"], scope_text="jurisdiction unknown")
                for row in sources.open_targets_drug_rows(ot_key)
                if row.get("stage") == "APPROVAL"
                for level in [match_level(row["disease_id"], ids, onto)]
                if level in ("M1", "M2")
            )
            routes.append(RouteResult("open_targets_drugs", "ASSESSED", ot_rows))
        except SourceError as err:
            routes.append(RouteResult("open_targets_drugs", err.status))
    # route 3: optional openFDA label text
    if config.openfda_label_text:
        if _pin(sources, "openfda") is None:
            routes.append(RouteResult("openfda_label", "NOT_ASSESSED_ERROR"))
        else:
            try:
                gw.ask("openfda", "disease_term", label)
                label_rows = tuple(
                    therapy_row("openfda_label", level, row["row_id"])
                    for row in sources.openfda_label(label)
                    for level in [match_level(row["disease_id"], ids, onto)]
                    if level in ("M1", "M2")
                )
                routes.append(RouteResult("openfda_label", "ASSESSED", label_rows))
            except SourceError as err:
                routes.append(RouteResult("openfda_label", err.status))
    # route 4: the treatable seed, for diet, vitamin and cofactor therapy that approved-product routes miss
    if not params.treatable_seed:
        routes.append(RouteResult("treatable_seed", "NOT_APPLICABLE"))
    elif mode == "replay" and not asof_mod.seed_allowed(as_of):
        routes.append(RouteResult("treatable_seed", "NOT_ASSESSABLE"))
    elif _pin(sources, "treatable_seed") is None:
        routes.append(RouteResult("treatable_seed", "NOT_ASSESSED_ERROR"))
    else:
        try:
            seed = sources.seed()
            seed_rows = tuple(
                therapy_row(
                    "treatable_seed",
                    level,
                    row["row_id"],
                    source_level=row["source_level"],
                    scope_text=f"seed literature search ended {seed['literature_end']}",
                    source_date=seed["literature_end"],
                )
                for row in seed["rows"]
                for level in [match_level(row["orpha_id"], ids, onto)]
                if level in ("M1", "M2")
            )
            routes.append(RouteResult("treatable_seed", "ASSESSED", seed_rows))
        except SourceError as err:
            routes.append(RouteResult("treatable_seed", err.status))
    if params.drugcentral:  # class C, owner decision D-S21-3 is open: requested, not assessed
        routes.append(RouteResult("drugcentral", "NOT_ASSESSED_LICENCE"))
    return routes


def _statement(label: str, block: dict[str, Any]) -> Optional[str]:
    if block["status"] == "THERAPY_FOUND":
        rows = block["rows"]
        return fill(
            "therapy",
            n=len(rows),
            label=label,
            sources=", ".join(sorted({r["source"] for r in rows})),
            levels=", ".join(sorted({r["match_level"] for r in rows})),
        )
    if block["status"] == "NO_THERAPY_FOUND_IN_SCOPE":
        return fill("no_therapy", label=label, date=block["scope"]["searched_on"], sources=", ".join(block["scope"]["sources"]))
    return None


def _resources(sources: Sources, used: set[str], release_pin: Optional[dict[str, str]]) -> list[dict[str, Any]]:
    out = []
    for name in RESOURCE_ORDER:
        if name not in used:
            continue
        pin = _pin(sources, name)
        if pin is None:
            continue
        if name == "orphadata_science" and release_pin is not None:
            pin = pin.model_copy(update=release_pin)
        out.append(pin.to_plain())
    return out


def _abstained(cand: Any, label: str, as_of: str, mode: str, sources: Sources, gw: Gateway, res: Any) -> dict[str, Any]:
    """Node 1 abstains only when the disease cannot be fixed (spec section 5)."""
    gw.ask("open_targets_platform", "disease_term", label)
    try:
        sources.open_targets_xrefs(label)  # consulted by term while the id is not fixed; its answer does not decide anything
    except SourceError:
        pass
    ids = res.ids
    searched = ", ".join(n for n in ("orphadata_science", "open_targets_platform") if _pin(sources, n) is not None)
    if res.status == "ambiguous":
        reason, code = "ambiguous_mapping", "MAPPING_AMBIGUOUS"
        message = fill("ambiguous_mapping", label=label, n=len(ids), ids=", ".join(ids))
        resolves = [
            {"action": "researcher chooses one identifier from the candidate list"},
            {"action": "subtype-defining evidence named by the source (gene-level or phenotype-level distinction)", "quantity": "one confirmed subtype"},
        ]
    else:
        reason, code = "input_out_of_domain", "NO_RARE_DISEASE_ENTRY"
        message = fill("out_of_domain", label=label, date=as_of, sources=searched)
        resolves = [{"action": "researcher supplies an identifier that has a rare-disease entry"}]
    outcome, reasons = stop_rule(res.status, None)
    return {
        "node": "indication_landscape",
        "status": "ABSTAINED",
        "as_of": as_of,
        "asof_mode": mode,
        "candidate": _candidate_echo(cand, label),
        "mapping": {"status": res.status, "orpha": list(res.orpha), "mondo": list(res.mondo), "via": list(res.via)},
        "stop_rule": {"outcome": outcome, "reasons": reasons},
        "coverage": [{"component": "disease_mapping", "status": "NOT_ASSESSABLE"}],
        "abstentions": [{"reason": reason, "code": code, "message": message, "resolves_with": resolves}],
        "resources": _resources(sources, {"orphadata_science", "open_targets_platform"}, None),
        "outbound_queries": gw.ordered(),
        "risk_ledger": {"stage": "S21", "guarantee": "none", "stratum": None, "n_cal": None, "alpha_spent": None},
        "handoff": {"s09": {"stratum": None, "stop_outcome": outcome}},
        "ruo": RUO,
    }


def _candidate_echo(cand: Any, label: str) -> dict[str, Any]:
    return {"rank": cand.rank, "disease": {"id": cand.disease.id, "label": label}, "genes": [g.symbol for g in cand.genes if g.symbol]}


def _assess_candidate(cand: Any, params: Any, as_of: str, mode: str, sources: Sources, config: EngineConfig, queue: list[QueueItem]) -> LandscapeOutput:
    gw = Gateway()
    label = cand.disease.label or cand.disease.id
    res = resolve(cand.disease.id, sources.alignments(), sources.known_ids())
    if res.status in ("ambiguous", "none"):
        return LandscapeOutput.model_validate(_abstained(cand, label, as_of, mode, sources, gw, res))
    ids = set(res.ids) | {cand.disease.id}
    symbols = [g.symbol for g in cand.genes if g.symbol]
    ot_key = _ot_key(res.ids, cand.disease.id)
    used = {"orphadata_science", "pubmed_eutils", "open_targets_platform", "clinicaltrials_gov_api_v2"}
    epi, gene_assoc, release_pin = _epidemiology(sources, res.orpha or tuple(i for i in res.ids if system_of(i) == "orpha"), as_of, mode)
    literature = _literature(gw, sources, label, ot_key, as_of, mode)
    trials = _trials(gw, sources, label, symbols, as_of, mode)
    us, matched, new_queue = _designations(sources, ids, as_of, mode, params.us_designations)
    queue.extend(new_queue)
    if params.us_designations:
        used.add("fda_oopd_snapshot")
    routes = _routes(gw, sources, params, config, ids, ot_key, label, as_of, mode, matched, us["status"] if params.us_designations else "NOT_APPLICABLE")
    if any(r.route == "treatable_seed" and r.status == "ASSESSED" for r in routes):
        used.add("treatable_seed")
    if any(r.route == "openfda_label" and r.status == "ASSESSED" for r in routes):
        used.add("openfda")
    therapy = triage(routes, as_of)
    facts = MaturityFacts(
        literature["n_pubmed_tiab"] or 0,
        gene_assoc,
        sum(k["n_interventional"] for k in trials["by_key"] if k["kind"] == "disease_terms"),
        (us["match_level_counts"]["M1"] + us["match_level_counts"]["M2"]) if us["status"] == "ASSESSED" else 0,
        sum(1 for row in therapy["rows"] if row["match_level"] in ("M1", "M2")),
        (literature["status"], trials["status"], us["status"], therapy["status"]),
    )
    stratum = assess(facts)
    outcome, reasons = stop_rule(res.status, therapy["status"])
    coverage = [
        {"component": "epidemiology", "status": epi["status"]},
        {"component": "literature", "status": literature["status"]},
        {"component": "trials", "status": trials["status"]},
        {"component": "designations_us", "status": us["status"]},
        {"component": "therapy_triage", "status": "ASSESSED" if therapy["status"] in ("THERAPY_FOUND", "NO_THERAPY_FOUND_IN_SCOPE") else therapy["status"]},
        {"component": "designations_eu", "status": _EU_PART["status"]},
    ]
    coverage += [{"component": f"therapy_route_{r.route}", "status": r.status} for r in routes if r.status not in ("ASSESSED", "NOT_APPLICABLE")]
    if new_queue:
        coverage.append({"component": "designations_us_unmapped_text", "status": "NOT_ASSESSABLE"})
    handoff: dict[str, Any] = {"s09": {"stratum": stratum["stratum"], "stop_outcome": outcome}}
    snapshot_id = sources.snapshot_id(cand.disease.id)
    if snapshot_id is not None:
        handoff["s15"] = {"snapshot_id": snapshot_id, "therapy_rows": len(therapy["rows"])}
    handoff["l1"] = {"knowledge_maturity_stratum": stratum["stratum"]}
    out = {
        "node": "indication_landscape",
        "status": "SUCCEEDED",
        "as_of": as_of,
        "asof_mode": mode,
        "candidate": _candidate_echo(cand, label),
        "mapping": {"status": res.status, "orpha": list(res.orpha), "mondo": list(res.mondo), "via": list(res.via)},
        "epidemiology": epi,
        "literature": literature,
        "trials": trials,
        "designations": {"us": us, "eu": dict(_EU_PART)},
        "therapy_triage": therapy,
        "maturity": {
            "inputs": {"orphanet_gene_association": gene_assoc},
            "stratum": stratum["stratum"],
            "rule_id": stratum["rule_id"],
            "off_sequence": stratum["off_sequence"],
            "floor_only": stratum["floor_only"],
            "rungs": stratum["rungs"],
        },
        "coverage": coverage,
        "abstentions": [],
        "resources": _resources(sources, used, release_pin),
        "outbound_queries": gw.ordered(),
        "risk_ledger": {"stage": "S21", "guarantee": "none", "stratum": stratum["stratum"], "n_cal": None, "alpha_spent": None},
        "ruo": RUO,
        "unmet_need_statement": _statement(label, therapy),
        "stop_rule": {"outcome": outcome, "reasons": reasons},
        "handoff": handoff,
    }
    return LandscapeOutput.model_validate(out)


def run_landscape(raw: Union[Mapping[str, Any], LandscapeInput, None], sources: Sources, config: EngineConfig = EngineConfig()) -> LandscapeRun:
    """Node 1. With no candidates the runner skips the node (spec section 2); otherwise one output per candidate, up to `max_candidates` in rank order."""
    if raw is None or (isinstance(raw, Mapping) and not raw.get("candidates")):
        return LandscapeRun((), skipped=True, skip_reason="no_candidates")
    inp = raw if isinstance(raw, LandscapeInput) else LandscapeInput.model_validate(raw)
    retrieved = sources.retrieved_date()
    as_of = inp.as_of or retrieved
    mode = asof_mod.asof_mode(as_of, retrieved)
    ordered = sorted(enumerate(inp.candidates), key=lambda pair: (pair[1].rank, pair[0]))
    chosen, rest = ordered[: inp.params.max_candidates], ordered[inp.params.max_candidates :]
    queue: list[QueueItem] = []
    outputs = tuple(_assess_candidate(cand, inp.params, as_of, mode, sources, config, queue) for _, cand in chosen)
    banners = (
        (BANNER_US_ONLY,) if any(o.status == "SUCCEEDED" and o.designations is not None and o.designations.us.status == "ASSESSED" for o in outputs) else ()
    )
    return LandscapeRun(outputs, human_queue=tuple(dict.fromkeys(queue)), not_processed_ranks=tuple(c.rank for _, c in rest), banners=banners)


def run_landscape_guarded(raw: Union[Mapping[str, Any], LandscapeInput, None], sources: Sources, config: EngineConfig = EngineConfig()) -> NodeOutcome:
    """The runner guard of task B9. Node 1 is registered optional: a failure becomes a banner and Step 9 still runs."""
    try:
        run = run_landscape(raw, sources, config)
    except Exception as exc:  # noqa: BLE001 - an optional node must never stop Step 9; only the class of the failure is kept
        return NodeOutcome("FAILED_OPTIONAL", None, BANNER_NODE1_FAILED, type(exc).__name__)
    return NodeOutcome("SKIPPED" if run.skipped else "SUCCEEDED", run)


# ================================================ node 2 =======================================================================================
def _population_target(target: Any, as_of: str, mode: str, sources: Sources) -> PopulationOutput:
    gw = Gateway()
    gd = group_definition(target.s09.modalities_supported)
    symbol = target.gene.symbol
    pin = _pin(sources, "clinvar_eutils")
    n_variant: Optional[int] = None
    n_group: Optional[int] = None
    list_status, join_status, fetched = "NOT_APPLICABLE", "NOT_APPLICABLE", False
    if gd is not None:
        if pin is None or symbol is None:
            list_status, join_status = ("NOT_ASSESSED_ERROR" if pin is None else "NOT_ASSESSABLE"), "NOT_ASSESSABLE"
        elif mode == "replay":  # the spec gives no replay rule for ClinVar (section 6): an archived snapshot would be needed
            list_status, join_status = "NOT_ASSESSABLE", "NOT_ASSESSABLE"
        elif len(target.variants) != 1:  # v1 joins one variant per target; the spec does not say how to combine several (UNVERIFIED)
            list_status, join_status = "NOT_APPLICABLE", "NOT_ASSESSABLE"
        else:
            gw.ask("clinvar_eutils", "gene_symbol", symbol)
            fetched = True
            try:
                truncated, rows = sources.clinvar_gene_list(symbol)
                list_status = "NOT_ASSESSABLE" if (truncated or not rows) else "ASSESSED"
            except SourceError as err:
                list_status = err.status
            if list_status == "ASSESSED":
                joined = join_gene_list(rows, target.variants[0].id, target.variants[0].consequence)
                n_variant, n_group, join_status = joined.n_variant_observations, joined.n_group_variants, "ASSESSED"
            else:
                join_status = "NOT_ASSESSABLE"
    counts_status = "ASSESSED" if join_status == "ASSESSED" else (list_status if list_status not in ("ASSESSED", "NOT_APPLICABLE") else join_status)
    label, rule_id, basis = classify(gd, n_variant, n_group)
    sources_used = [{"name": "clinvar_gene_list", "retrieved_utc": pin.retrieved_utc}] if (fetched and pin is not None and list_status == "ASSESSED") else []
    if label == "not_assessable":
        message = fill("frame_not_assessable")
    else:
        message = fill(
            "frame",
            label=label,
            rule_id=rule_id,
            group=GROUP_PHRASE[gd or ""],
            n=n_variant if gd == "variant" else n_group,
            sources=", ".join(s["name"] for s in sources_used),
            date=sources_used[0]["retrieved_utc"][:10],
        )
    out: dict[str, Any] = {
        "node": "addressable_population",
        "status": "SUCCEEDED",
        "as_of": as_of,
        "target": {"gene": symbol or target.gene.ensembl, "disease": target.disease.id},
        "group_definition": gd,
        "counts": {
            "status": counts_status,
            "unit": "independent_reported_observations",
            "lower_bound": True,
            "n_variant_observations": n_variant,
            "n_group_variants": n_group,
            "sources": sources_used,
        },
        "frame": {"label": label, "rule_id": rule_id, "basis": basis},
        "message": message,
        "coverage": [{"component": "gene_level_list", "status": list_status}, {"component": "local_join", "status": join_status}],
        "abstentions": [],
        "resources": [pin.to_plain()] if (fetched and pin is not None) else [],
        "outbound_queries": gw.ordered(),
        "risk_ledger": {"stage": "S21", "guarantee": "none", "stratum": None, "n_cal": None, "alpha_spent": None},
        "ruo": RUO,
    }
    if gd == "variant":
        out["hints"] = [{"code": HAPLOSPECIFIC_HINT, "refs": list(HAPLOSPECIFIC_REFS)}]
    return PopulationOutput.model_validate(out)


def run_population(raw: Union[Mapping[str, Any], PopulationInput], sources: Sources) -> PopulationRun:
    """Node 2: one frame label per target. It never abstains; a count that cannot be made gives `not_assessable` (spec section 5). Variants stay local."""
    inp = raw if isinstance(raw, PopulationInput) else PopulationInput.model_validate(raw)
    mode = asof_mod.asof_mode(inp.as_of, sources.retrieved_date())
    return PopulationRun(tuple(_population_target(t, inp.as_of, mode, sources) for t in inp.targets))
