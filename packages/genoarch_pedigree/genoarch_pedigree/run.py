"""The Step 16 driver (S16 section 2): a request with a family block, genotypes and a candidate in, a research triage output out.

`run(request)` follows the order of the S16 reference: parse and validate the pedigree (errors give PEDIGREE_INVALID), refuse an unsupported inheritance
model or
an as-of date before the published rules (MODEL_UNSUPPORTED), check identity and genotypes against the pedigree (PEDIGREE_INCONSISTENT), read the
proband's origin
(a de novo candidate is NOT_APPLICABLE for PP1, its evidence belongs to PS2 and PM6), compute the Bayes factor with its 36-setting grid, abstain when the family
is too small or the result changes direction, and otherwise convert the worst case of the grid to fractional points. Every output carries the research-use-only
notice, is labelled a research triage item and asks for human confirmation; no input yields a clinical classification. No clock, no network, no randomness
unless the seed is passed (it matters only for the Monte Carlo estimate of attainable evidence, S16-07).
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace
from typing import Any, Optional

from genoarch_interop import is_canonical_key
from genoarch_schema import identifier_shape

from .abstain import make_abstention
from .engine import DEFAULT_MU, DEFAULT_PEN, DEFAULT_Q, LikelihoodEngine, Model, check_model
from .genotype import clean_genotypes, genotype_checks, origin
from .kinship import check_relatedness
from .model import (
    DATE_SHAPE,
    ID_PATTERN,
    INHERITANCE_MODES,
    Check,
    EngineLimitError,
    PedigreeParseError,
    S16InputError,
)
from .parse import apply_ext, read_family
from .rules import (
    RESOURCE_PINS,
    RULESETS,
    SUPPORTING_ODDS,
    criterion_for,
    jarvik_strength_single_family,
    parse_as_of,
    points_from_bf,
    ruleset_for,
    tavtigian_strength,
)
from .segregation import DEFAULT_SEED, MAX_EXACT_PATTERNS, attainable_evidence, bayes_factor, rank_tests, sensitivity
from .shims import S02Report
from .summary import family_summary
from .validate import errors_of, has_loop, make_check, validate

SCHEMA_IN = "udp.s16.in/1"  # the envelope names of the spec's example files
SCHEMA_OUT = "udp.s16.out/1"
NOTICE = "Research use only. This is a research triage item for a human reviewer: not a clinical result, and not advice for any person or family."
ANALYTIC_BOUND = "P_null(BF>=c)<=1/c under the neutral transmission model"  # S16 section 5: nothing is calibrated empirically in v0
REQUEST_KEYS = {
    "schema", "synthetic", "family", "proband_id", "ext", "candidate", "genotypes", "relatedness", "model", "as_of", "case_id", "parentage_confirmed",
}
CANDIDATE_KEYS = {"variant_id", "gene", "inheritance"}
MODEL_KEYS = {"q", "mu", "pen"}
_LABEL = re.compile(r"^[A-Za-z0-9_-]{1,12}$")
_DETAIL_PHRASE = {
    "E_MENDELIAN_ERROR": "Mendelian error at", "E_PLOIDY_MISMATCH": "sex or ploidy mismatch at", "E_MZ_TWIN_DISCORDANT": "twin genotypes differ at",
    "E_RELATEDNESS_MISMATCH": "kinship does not match the pedigree for", "E_SEX_REQUIRED_XL": "sex needed for",
}


def _request(request: Any) -> Mapping[str, Any]:
    """Check the shape of a request (the caller's bug raises `S16InputError`; domain problems become abstentions)."""
    if not isinstance(request, Mapping):
        raise S16InputError("E_REQUEST_TYPE", "request")
    if any(not isinstance(k, str) for k in request) or any(k not in REQUEST_KEYS and not k.startswith("_") for k in request):
        raise S16InputError("E_REQUEST_FIELD", "request")
    if "family" not in request:
        raise S16InputError("E_NO_FAMILY", "family")
    if "schema" in request and request["schema"] != SCHEMA_IN:
        raise S16InputError("E_REQUEST_SCHEMA", "schema")
    for key in ("candidate", "model"):
        value = request.get(key, {})
        if not isinstance(value, Mapping) or set(value) - (CANDIDATE_KEYS if key == "candidate" else MODEL_KEYS):
            raise S16InputError("E_REQUEST_FIELD", key)
    if "synthetic" in request and not isinstance(request["synthetic"], bool):
        raise S16InputError("E_REQUEST_TYPE", "synthetic")
    for key in ("proband_id", "as_of", "case_id"):
        if key in request and not isinstance(request[key], str):
            raise S16InputError("E_REQUEST_TYPE", key)
    case_id = request.get("case_id")
    if case_id is not None and (len(case_id) > 64 or identifier_shape(case_id) is not None):
        raise S16InputError("E_REQUEST_FIELD", "case_id")
    variant = request.get("candidate", {}).get("variant_id")
    if variant is not None and not (isinstance(variant, str) and is_canonical_key(variant)):
        raise S16InputError("E_VARIANT_KEY", "candidate.variant_id")
    return request


def _model(spec: Mapping[str, Any], mode: str) -> Model:
    raw = spec.get("pen", DEFAULT_PEN[mode])
    if not isinstance(raw, Mapping):
        raise S16InputError("E_MODEL", "pen")
    pen: dict[str, Any] = {}
    for label, row in raw.items():
        if isinstance(row, Mapping):
            pen[label] = {sex: (tuple(v) if isinstance(v, (list, tuple)) else v) for sex, v in row.items()}
        elif isinstance(row, (list, tuple)):
            pen[label] = tuple(row)
        else:
            raise S16InputError("E_MODEL", "pen")
    model = Model(mode=mode, q=spec.get("q", DEFAULT_Q), mu=spec.get("mu", DEFAULT_MU), pen=pen)
    check_model(model)
    return model


def _safe_family_id(family_id: str) -> str:
    """The family id only when it looks like a pseudonym; otherwise a fixed label (a family id is often a surname)."""
    if ID_PATTERN.match(family_id) and not DATE_SHAPE.match(family_id) and identifier_shape(family_id) is None:
        return family_id
    return "FAMILY"


def _detail(checks: list[Check]) -> str:
    parts = []
    for check in checks:
        parts.append(f"{_DETAIL_PHRASE.get(check.code, check.code)} {','.join(check.ids)}".strip())
    return "; ".join(parts)


def _pedigree_block(pedigree: Any, geno: Mapping[str, str], checks: list[Check], identity_checked: bool = False) -> dict[str, Any]:
    """The `pedigree` block of the output; the info check "identity not checked" is shown as the flag `identity_checked`, so the list of checks is
    empty for a clean family, as in the spec's example."""
    shown = [c for c in checks if c.code != "I_IDENTITY_NOT_CHECKED"]
    return {"n_persons": len(pedigree.persons), "n_affected": sum(p.status == "A" for p in pedigree.persons),
            "n_typed": sum(1 for p in pedigree.persons if p.id in geno),
            "has_loop": has_loop(pedigree)[0], "consanguineous": any(c.code == "I_CONSANGUINEOUS_MATING" for c in checks),
            "checks": [c.to_dict() for c in shown], "identity_checked": identity_checked}


def run(request: Mapping[str, Any], *, default_as_of: Optional[str] = None, max_persons: Optional[int] = 12, s02: Optional[S02Report] = None,
        seed: int = DEFAULT_SEED, max_exact_patterns: int = MAX_EXACT_PATTERNS) -> dict[str, Any]:
    """Run Step 16 on one request. `default_as_of` stands in for the run date when the request has no `as_of` (the library reads no clock; without either the
    newest ruleset applies and `knowledge_asof` is None). `max_persons` is the size cap of D-S16-8 (12; None switches it off). `s02` is the Step 2 report
    (integration shim) whose `permits.segregation` and relatedness rows are used when the request carries no `relatedness`."""
    req = _request(request)
    mode_raw = req.get("candidate", {}).get("inheritance")
    as_of = parse_as_of(req["as_of"]) if "as_of" in req else (parse_as_of(default_as_of, "default_as_of") if default_as_of else None)
    out: dict[str, Any] = {
        "schema": SCHEMA_OUT, "stage": "S16", "research_use_only": True, "notice": NOTICE, "synthetic": bool(req.get("synthetic", False)),
        "family_id": None, "knowledge_asof": as_of, "segregation": None, "resources": [dict(pin) for pin in RESOURCE_PINS],
    }
    abstentions: list[dict[str, Any]] = []

    def finish(verdict: Optional[str] = None) -> dict[str, Any]:
        seg = out.get("segregation") or {}
        out["verdict"] = verdict or ("abstained" if abstentions else ("partial" if seg.get("status") == "NOT_APPLICABLE" else "complete"))
        out["abstentions"] = abstentions
        ordered = {k: out[k] for k in ("schema", "stage", "verdict", "abstentions", "research_use_only", "notice", "synthetic", "family_id", "knowledge_asof")}
        ordered.update({k: v for k, v in out.items() if k not in ordered})
        return ordered

    try:
        parsed = read_family(req["family"])
    except PedigreeParseError as error:
        abstentions.append(make_abstention("PEDIGREE_INVALID", f"{error.code}{' ' + error.detail if error.detail else ''}"))
        out["pedigree"] = {"n_persons": 0, "n_affected": 0, "n_typed": 0, "has_loop": False, "consanguineous": False, "checks": [],
                           "identity_checked": False}
        out["risk_ledger"] = _ledger(mode_raw, 0)
        return finish()
    pedigree = parsed.pedigree
    proband = req.get("proband_id") or pedigree.proband
    pedigree = replace(pedigree, proband=proband)
    pedigree, ext_checks = apply_ext(pedigree, req.get("ext"))
    out["family_id"] = _safe_family_id(pedigree.family_id)
    mode = mode_raw if mode_raw in INHERITANCE_MODES else None
    model = _model(req.get("model", {}), mode) if mode else None
    checks = validate(pedigree, mode=mode, max_persons=max_persons, require_proband=True) + ext_checks
    geno, genotype_input_checks = clean_genotypes(pedigree, req.get("genotypes"))
    checks += genotype_input_checks
    out["pedigree"] = _pedigree_block(pedigree, geno, checks)
    out["risk_ledger"] = _ledger(mode_raw, len(pedigree.persons))
    errors = errors_of(checks)
    if errors:
        abstentions.append(make_abstention("PEDIGREE_INVALID", "; ".join(f"{c.code} {','.join(c.ids)}".strip() for c in errors)))
        return finish()
    if mode is None:
        label = mode_raw if isinstance(mode_raw, str) and _LABEL.match(mode_raw) else "unknown"
        abstentions.append(make_abstention("MODEL_UNSUPPORTED", f"inheritance={label}"))
        return finish()
    ruleset = ruleset_for(as_of) if as_of else {"id": RULESETS[0][1], "cap_pos": RULESETS[0][2]}
    if ruleset is None:
        abstentions.append(make_abstention("MODEL_UNSUPPORTED", f"as-of {as_of} predates the published segregation rules"))
        return finish()
    rows = req.get("relatedness")
    if rows is None and s02 is not None:
        rows = [dict(r) for r in s02.relatedness]
    relatedness = check_relatedness(pedigree, rows)
    consistency = [c for c in genotype_checks(pedigree, geno, mode) if c.severity != "info"] + list(relatedness.checks)
    # VER12-008: a permit that is present and is not True (False, or the S02 word "n/a") withholds segregation, as the Step 4 bridge and SB4 section 7 do;
    # a permits block that does not mention segregation holds no value to read, so it does not block.
    s02_blocks = s02 is not None and s02.permits.get("segregation", True) is not True
    out["pedigree"] = _pedigree_block(pedigree, geno, checks + consistency, relatedness.identity_checked)
    if relatedness.rows:
        out["relatedness"] = {"identity_checked": relatedness.identity_checked, "rows": [dict(r) for r in relatedness.rows]}
    hard = [c for c in consistency if c.severity == "error"]
    if hard or s02_blocks:
        detail = "; ".join([_detail(hard)] * bool(hard) + ["Step 2 did not permit segregation"] * bool(s02_blocks))
        abstentions.append(make_abstention("PEDIGREE_INCONSISTENT", detail, [{"action": "run_sample_swap_check", "quantity": "kinship from S02"}]))
        return finish()
    proband_call = geno.get(proband)
    if proband_call is None or proband_call == "ref":
        abstentions.append(make_abstention("PROBAND_GENOTYPE_UNUSABLE", "proband not typed" if proband_call is None else "proband typed a non-carrier"))
        return finish()
    out["origin"] = origin(pedigree, geno, proband, mode)
    out["family_summary"] = _safe_summary(pedigree, geno, proband, mode)
    if out["origin"]["proband_origin"] == "de_novo_candidate":
        out["segregation"] = {"status": "NOT_APPLICABLE", "why": "de novo candidate: origin evidence belongs to PS2/PM6, not PP1",
                              "ps2_pm6_inputs": {"parents_typed_non_carrier": True, "parentage_confirmed": req.get("parentage_confirmed"),
                                                 "mosaicism_caveat": True},
                              "research_triage": True, "notice": NOTICE}
        return finish()
    try:
        engine = LikelihoodEngine(pedigree, model)
        result = bayes_factor(engine, geno, proband)
        if result.status != "OK" or result.bf is None:
            abstentions.append(make_abstention("PEDIGREE_INCONSISTENT", "genotype pattern impossible under the transmission model"))
            return finish()
        tested = [p.id for p in pedigree.persons if p.id in geno and p.id != proband]
        attain = attainable_evidence(engine, geno, proband, tested, max_exact_patterns=max_exact_patterns, seed=seed)
        ranked = rank_tests(engine, geno, proband)[:3]
        grid = sensitivity(pedigree, model, geno, proband)
    except EngineLimitError:
        out["pedigree"] = _pedigree_block(pedigree, geno, checks + consistency + [make_check("W_ENGINE_LIMIT")])
        return finish("partial")
    bf = result.bf
    resolves = [{"action": "genotype_relative", "id": r["id"], "needs": r["needs"], "quantity": "expected_log10_bf_gain",
                 "value": round(r["expected_log10_bf_gain"], 3)}
                for r in ranked]
    if attain.method == "exact" and attain.bf_max is not None and 1.0 / SUPPORTING_ODDS < bf < SUPPORTING_ODDS and attain.bf_max < SUPPORTING_ODDS:
        abstentions.append(make_abstention("TOO_FEW_INFORMATIVE_MEIOSES", "", resolves))
        out["segregation_attainable"] = {"bf_observed": bf, "bf_max": attain.bf_max, "bf_min": attain.bf_min}
        return finish()
    direction = "PP1" if bf >= SUPPORTING_ODDS else ("BS4" if bf <= 1.0 / SUPPORTING_ODDS else "none")
    reported = bf
    if grid is not None:
        reported = grid["bf_min"] if direction == "PP1" else (grid["bf_max"] if direction == "BS4" else bf)
        if (direction == "PP1" and grid["bf_min"] < 1.0) or (direction == "BS4" and grid["bf_max"] > 1.0):
            typed_ids = [p.id for p in pedigree.persons if p.id in geno]
            abstentions.append(make_abstention("PHENOTYPE_UNCERTAIN", "", [{"action": "confirm_phenotype_or_supply_penetrance", "ids": typed_ids}]))
            out["segregation_attainable"] = {"bf_nominal": bf, "grid_bf_min": grid["bf_min"], "grid_bf_max": grid["bf_max"]}
            return finish()
    points = points_from_bf(reported, cap_pos=ruleset["cap_pos"])
    assert points is not None
    out["segregation"] = {
        "status": "OK",
        "model": {"mode": mode, "q": model.q, "mu": model.mu, "pen": _pen_json(model.pen)},
        "bayes_factor": bf, "log10_bf": result.log10_bf, "conservative_bf": reported, "points": points, "criterion": criterion_for(points),
        "strength_tavtigian": tavtigian_strength(points),
        "strength_jarvik2016_single_family": jarvik_strength_single_family(reported) if reported >= 1 else "None",
        "sensitivity": ({"n": grid["n"], "bf_min": grid["bf_min"], "bf_max": grid["bf_max"],
                         "grid_basis": "spec section 4.4" if mode == "AD" else "package analogue, UNVERIFIED"} if grid else None),
        "attainable": {"bf_max": attain.bf_max, "bf_min": attain.bf_min, "method": attain.method, "n_patterns": attain.n_patterns},
        "ruleset": ruleset["id"], "pp4_coupled": True, "points_cap": ruleset["cap_pos"], "human_confirmation_required": True, "next_best_tests": ranked,
        "research_triage": True, "notice": NOTICE,
    }
    return finish()


def _safe_summary(pedigree: Any, geno: Mapping[str, str], proband: str, mode: str) -> Optional[dict[str, Any]]:
    try:
        return family_summary(pedigree, geno, proband, mode)
    except EngineLimitError:
        return None


def _pen_json(pen: Mapping[str, Any]) -> dict[str, Any]:
    return {k: ({s: list(x) for s, x in v.items()} if isinstance(v, Mapping) else list(v)) for k, v in pen.items()}


def _ledger(mode: Any, n_persons: int) -> dict[str, Any]:
    """The L1 risk ledger of S16 section 2: no guarantee, the analytic bound quoted, no alpha spent (section 5)."""
    return {"stage": "S16", "guarantee": "none", "stratum": f"{mode if isinstance(mode, str) and _LABEL.match(mode) else 'unknown'}|{n_persons}p",
            "analytic_bound": ANALYTIC_BOUND, "n_cal": 0, "alpha_spent": 0.0}


__all__ = ["ANALYTIC_BOUND", "NOTICE", "REQUEST_KEYS", "SCHEMA_IN", "SCHEMA_OUT", "run"]
